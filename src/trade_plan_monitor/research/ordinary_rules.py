"""Fixed quantities, supported levels and standard-v14 daily rule declarations."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from trade_plan_monitor.ai.source_ordinary_plan import ordinary_plan_id, ordinary_source
from trade_plan_monitor.domain.unified_plan_models import first_tactical_quantity
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

ORDINARY_PURPOSES = frozenset({"A1", "A2", "REDUCE", "ORDINARY_EXIT"})
_WINDOW = "NEXT_EXCHANGE_SESSION_ONLY"


def entry_quantities(position: dict) -> dict[str, int]:
    """Only a verified empty history or one completed A1 permits new entries."""
    state = position.get("ordinary", {})
    held = position["tacticalQty"]
    capacity = position["maxQty"] - position["coreQty"]
    remaining = capacity - held
    if (
        state.get("riskExited") is not False
        or state.get("entryAllowed") is not True
        or remaining < 100
    ):
        return {}
    first = first_tactical_quantity(capacity)
    if held == 0 and state.get("firstFill") == "NONE":
        return {"A1": first, **({"A2": remaining - first} if remaining > first else {})}
    if held == first and state.get("firstFill") == "COMPLETE":
        return {"A2": remaining}
    return {}


def ordinary_candidates(levels: list[dict], decision: str, position: dict) -> list[dict]:
    """Assign distinct, sorted levels. Never invent an extra endpoint for a buy zone."""
    lows = [item for item in levels if item["structure"] == "prior_low"]
    highs = [item for item in levels if item["structure"] == "prior_high"]
    entries = entry_quantities(position) if decision == "BUY" and lows else {}
    buy = lows.pop() if entries else None
    tactical = position["tacticalQty"]
    rules = []
    if lows and position["currentQty"]:
        rules.append({**lows.pop(0), "purpose": "SEVERE_EXIT", "quantity": position["currentQty"]})
    if lows and tactical:
        rules.append({**lows.pop(0), "purpose": "ORDINARY_EXIT", "quantity": tactical})
    for purpose, quantity in entries.items():
        rules.append(
            {
                **buy,
                "purpose": purpose,
                "quantity": quantity,
                "direction": "GTE",
                "openingMaxFen": buy["priceFen"],
                "requiresFirstFill": purpose == "A2",
                "priorFillConfirmed": purpose == "A2" and "A1" not in entries,
            }
        )
    if tactical and highs:
        rules.append(
            {
                **highs[0],
                "purpose": "REDUCE",
                "quantity": tactical,
                "direction": "GTE",
                "volumeMultiple": None,
            }
        )
    return rules if any(rule["purpose"] in ORDINARY_PURPOSES for rule in rules) else []


def _price(rule: dict, field: str, comparison: str) -> dict:
    return {
        "type": "DAILY_PRICE_COMPARE",
        "field": field,
        "offset": 0,
        "comparator": comparison,
        "reference": {
            "mode": "FIXED",
            "unit": "FEN",
            "value": str(rule["priceFen"]),
            "as_of": None,
            "source": "计划原文",
        },
    }


def _trade(rule: dict) -> dict:
    buy = rule["purpose"] in ("A1", "A2")
    signal = {"mode": "ONCE_PER_RULE"}
    condition = _price(rule, "close", "GTE")
    if buy:
        condition = {
            "type": "ALL",
            "conditions": [_price(rule, "low", "LTE"), condition, _price(rule, "close", "LTE")],
        }
        if rule["requiresFirstFill"] and not rule["priorFillConfirmed"]:
            signal = {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "A1"}
        # A confirmed half-position A2 keeps ONCE_PER_RULE; activation, signals and fills
        # still bind it to the earlier version's current A1 receipt (carried_first_fill).
    return {
        "status": "ENABLED",
        "side": "BUY" if buy else "SELL",
        "rule_id": rule["purpose"],
        "quantity": rule["quantity"],
        "bucket": "TACTICAL",
        "condition": condition,
        "confirmation": {"kind": "OFFICIAL_DAILY_CLOSE"},
        "execution_window": _WINDOW,
        "zone": None,
        "validity": {"mode": "PLAN_ACTIVE"},
        "invalidation": "RISK_OR_REVIEWED_INVALIDATION",
        "independent_signal": signal,
        **({"execution_open_max_fen": rule["openingMaxFen"]} if buy else {}),
    }


def _risk(rule: dict, core: int) -> dict:
    severe = rule["purpose"] == "SEVERE_EXIT"
    return {
        "kind": "SEVERE_TECHNICAL" if severe else "ORDINARY_TECHNICAL",
        "priority": 2 if severe else 3,
        "rule_id": rule["purpose"],
        "involves_core": severe,
        "target_core_qty": 0 if severe else core,
        "target_tactical_qty": 0,
        "execution_window": _WINDOW,
        "scope_evidence": "严重风险全部退出" if severe else "普通风险保留核心仓",
        "condition": _price(rule, "close", "LT") if severe else None,
        "evidence_mode": "STRUCTURE_AND_DETERIORATION" if severe else "TWO_OFFICIAL_CLOSES",
        "suspension_confirmation_policy": None if severe else "RESTART_ADJACENT_PAIR",
        **({} if severe else {"risk_line_fen": rule["priceFen"], "risk_comparison": "LT"}),
    }


def ordinary_draft(report: dict, position: dict, rules: list[dict]) -> UnifiedPlanDraft:
    """Rebuild expected policy leaves locally for rendering, transfer and draft saving."""
    from .validation import plan_projection

    plan_projection(report, position, rules)
    symbol, day = report["symbol"], report["tradeDate"]
    name = report["snapshot"]["identity"]["name"]
    core, tactical = position["coreQty"], position["tacticalQty"]
    draft = UnifiedPlanDraft.model_validate(
        {
            "plan_id": "cn-pending",
            "version": 1,
            "symbol": symbol,
            "name": name,
            "market": {"SZ": "SZSE", "SH": "SSE"}[symbol[-2:]],
            "metadata": {},
            "activation": {"mode": "FROM_TRADING_DAY", "trading_day": day},
            "levels": None,
            "position": {
                "max_qty": position["maxQty"],
                "core_target_qty": core,
                "tactical_target_qty": tactical,
                "allocation_provenance": "EXISTING_CONFIRMED",
                "allocation_evidence": f"正式收盘持仓 {name} 核心仓{core}股 机动仓{tactical}股",
            },
            "trading_rules": {},
            "monitoring": {
                "indicator_formula_version": "daily-ta-v2",
                "price_basis": "QFQ",
                "source_requirement": "ONE_VERIFIED_PROVIDER",
                "comparability_requirement": "CURRENT_QUOTE_BASIS",
                "macd_min_observations": 500,
            },
            "ordinary_rules": [_trade(r) for r in rules if r["purpose"] in {"A1", "A2", "REDUCE"}],
            "alert_rules": [],
            "risk_branches": [
                _risk(r, core) for r in rules if r["purpose"] in {"SEVERE_EXIT", "ORDINARY_EXIT"}
            ],
            "execution_policy": {
                "same_signal": "ONE_PLANNED_QUANTITY",
                "risk_priority": "SEVERE_THEN_ORDINARY",
                "ordinary_conflict": "BLOCK_BOTH",
            },
        }
    )
    if draft.to_executable() is None:
        raise ValueError("incomplete ordinary plan")
    return draft.model_copy(update={"plan_id": ordinary_plan_id(ordinary_source(draft))})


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
        first = first_tactical_quantity(capacity)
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
