"""Offline standard-v14 rehearsal. Not a dispatch, import or execution path.

Keep this separate from the close-only proof. Full v14 support for opening caps
on *both* entries and a complete draft round trip are still required in M4-06.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class ConfirmedLevel:
    """Only pre-confirmed structural + supporting evidence enters this rehearsal."""

    snapshot_id: str
    level_id: str
    price_fen: int
    structural_ref: str
    supporting_ref: str

    def __post_init__(self):
        if (
            not all((self.snapshot_id, self.level_id, self.structural_ref, self.supporting_ref))
            or self.structural_ref == self.supporting_ref
            or type(self.price_fen) is not int
            or self.price_fen <= 0
        ):
            raise ValueError("incomplete confirmed price evidence")

    @property
    def yuan(self) -> str:
        return format(Decimal(self.price_fen) / 100, ".2f")


@dataclass(frozen=True)
class OrdinaryInput:
    decision: Literal["BUY", "HOLD", "SELL"]
    directional_allowed: bool
    version_id: str
    max_qty: int
    core_qty: int
    tactical_qty: int
    severe: ConfirmedLevel
    stop: ConfirmedLevel
    lower: ConfirmedLevel
    upper: ConfirmedLevel
    pressure: ConfirmedLevel
    # None means unknown. Empty means the verified history contains no A1 attempt.
    first_attempts: tuple[dict, ...] | None
    risk_exited: bool | None
    entry_allowed: bool  # False for breakout day, limit-down proximity or continuing decline.

    def __post_init__(self):
        levels = (self.severe, self.stop, self.lower, self.upper, self.pressure)
        if (
            len({level.snapshot_id for level in levels}) != 1
            or len({level.level_id for level in levels}) != len(levels)
            or not (
                self.severe.price_fen
                < self.stop.price_fen
                < self.lower.price_fen
                <= self.upper.price_fen
                < self.pressure.price_fen
            )
        ):
            raise ValueError("unverified or overlapping price boundaries")
        if (
            any(
                type(q) is not int or q < 0 or q % 100
                for q in (self.max_qty, self.core_qty, self.tactical_qty)
            )
            or self.max_qty == 0
            or self.core_qty + self.tactical_qty > self.max_qty
        ):
            raise ValueError("invalid share allocation")

    def completed_first(self, planned: int) -> bool:
        if not self.version_id or not self.first_attempts:
            return False
        fills = [row for row in self.first_attempts if row.get("state") == "SIMULATED"]
        return len(fills) == 1 and all(
            fills[0].get(key) == value
            for key, value in {
                "plan_version_id": self.version_id,
                "rule_id": "A1",
                "side": "BUY",
                "bucket": "TACTICAL",
                "planned_qty": planned,
                "simulated_qty": planned,
            }.items()
        )


@dataclass(frozen=True)
class OrdinaryRule:
    kind: Literal["SEVERE_EXIT", "ORDINARY_EXIT", "A1", "A2", "REDUCE"]
    quantity: int
    level: ConfirmedLevel
    opening_max: ConfirmedLevel | None = None
    requires_first_fill: bool = False


def build_ordinary_rules(data: OrdinaryInput) -> tuple[OrdinaryRule, ...]:
    """Rank severe before ordinary risk, then tactical actions. Never infer a fill."""
    if data.directional_allowed is not True:
        return ()
    tactical = data.tactical_qty
    current = data.core_qty + tactical
    rules = []
    if current:
        rules.append(OrdinaryRule("SEVERE_EXIT", current, data.severe))
    if tactical:
        rules.append(OrdinaryRule("ORDINARY_EXIT", tactical, data.stop))
    capacity = data.max_qty - data.core_qty
    remaining = capacity - tactical
    if (
        data.decision == "BUY"
        and data.risk_exited is False
        and data.entry_allowed is True
        and remaining >= 100
    ):
        first = max(100, capacity // 200 * 100)
        if tactical == 0 and data.first_attempts == ():
            rules.append(OrdinaryRule("A1", first, data.lower, data.upper))
            if remaining > first:
                rules.append(OrdinaryRule("A2", remaining - first, data.lower, data.upper, True))
        elif tactical == first and data.completed_first(first):
            rules.append(OrdinaryRule("A2", remaining, data.lower, data.upper, True))
    if tactical:
        rules.append(OrdinaryRule("REDUCE", tactical, data.pressure))
    return tuple(rules)


def validate_ordinary_rules(data: OrdinaryInput, rules: tuple[OrdinaryRule, ...]) -> None:
    """Compare the ordered, typed proposal against all locked terms, including quantities."""
    if any(
        type(rule.quantity) is not int or type(rule.requires_first_fill) is not bool
        for rule in rules
    ) or rules != build_ordinary_rules(data):
        raise ValueError("ordinary proposal differs from confirmed terms")


def render_ordinary_rules(data: OrdinaryInput, rules: tuple[OrdinaryRule, ...]) -> str:
    validate_ordinary_rules(data, rules)
    result = []
    for index, rule in enumerate(rules, 1):
        price = rule.level.yuan
        match rule.kind:
            case "SEVERE_EXIT":
                label, condition = "严重风险", f"收盘价＜{price}元"
                action = "卖出全部持仓"
            case "ORDINARY_EXIT":
                label, condition = "普通风险", f"收盘价＜{price}元"
                action = "卖出全部机动仓，保留核心仓"
            case "REDUCE":
                label, condition = "减仓", f"收盘价≥{price}元"
                action = f"卖出{rule.quantity}股机动仓"
            case "A1" | "A2":
                label = "买入"
                upper = rule.opening_max.yuan
                condition = f"最低价≤{upper}元且收盘价≥{price}元且收盘价≤{upper}元，三项同时满足"
                action = f"买入{rule.quantity}股机动仓；执行日开盘价高于{upper}元则不买"
                if rule.requires_first_fill:
                    action += "；首笔整单模拟成交后生效"
        result.append(
            f"规则{index}（{label}）：{condition}；正式收盘确认；下一交易日{action}；"
            "仅执行日有效，不顺延。"
        )
    if result:
        result.append("严重风险优先于普通风险，风险优先于买卖；风险退出后本版计划不再买入。")
    return "\n".join(result) or "暂不提供可导入正文。"
