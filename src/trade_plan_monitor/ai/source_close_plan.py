"""Independent, closed proof for a dated official-close exit and/or reminder plan.

Every source clause must match a complete registered form in order. The proof
is only a comparator for an independently extracted candidate. No inventory,
signal or unmentioned policy can be supplied by these statements.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from trade_plan_monitor.ai.models import SourceClause
from trade_plan_monitor.ai.review import server_source_clauses

_TITLE = re.compile(r"(?:#{1,6} +)?(?:A[：:]精简提取正文|\*\*A[：:]精简提取正文\*\*)")
_SYMBOL = re.compile(
    r"标的[：:]\s*(?P<name>[A-Za-z0-9*一-龥]{1,16})\s+"
    r"(?P<symbol>[0-9]{6}\.(?P<exchange>SH|SZ|BJ))\s+(?P<board>沪市主板|深市主板|科创板|创业板|北交所)"
)
_MARKETS = {"SH": ("SSE", ("沪市主板", "科创板")), "SZ": ("SZSE", ("深市主板", "创业板")),
            "BJ": ("BSE", ("北交所",))}
_START = re.compile(r"计划生效日[：:]\s*([0-9]{4}-[0-9]{2}-[0-9]{2})")
_CAP = re.compile(r"持仓上限[：:]\s*([1-9][0-9]{0,8})\s*股[；;]")
_QTY = r"(0|[1-9][0-9]{0,8})\s*股"
_ALLOCATION = re.compile(
    rf"当前持仓[：:]\s*{_QTY}（核心仓\s*{_QTY}、机动仓\s*{_QTY}）"
)
_CONDITION = re.compile(
    r"规则(?P<number>[1-9][0-9]{0,2})（(?P<role>提醒|严重风险)）[：:]"
    r"(?P<quote>收盘价(?P<op>[＜<＞>])(?P<price>[0-9]{1,9}(?:\.[0-9]{1,2})?)元)"
    r"(?P<volume>且成交量(?:≥|>=)前(?P<window>[1-9][0-9]{0,2})日均量[×*]"
    r"(?P<ratio>[0-9]{1,6}(?:\.[0-9]{1,6})?))?(?P<separator>[，,；;])"
)


@dataclass(frozen=True)
class DeclaredPosition:
    """Share counts copied from the two adjacent A-section header clauses."""

    max_qty: int
    current_qty: int
    core_qty: int
    tactical_qty: int
    limit: SourceClause
    holding: SourceClause

    def quantities(self) -> dict[str, int]:
        return {
            "max_qty": self.max_qty, "current_qty": self.current_qty,
            "core_qty": self.core_qty, "tactical_qty": self.tactical_qty,
        }


@dataclass(frozen=True)
class ClosePlanProof:
    name: str
    values: dict[str, object]
    citations: dict[str, tuple[str, ...]]
    position: DeclaredPosition


def _read_header(
    clauses: tuple[SourceClause, ...],
) -> tuple[re.Match[str], str, str, DeclaredPosition] | None:
    if len(clauses) < 4:
        return None
    identity, effective, limit, holding = clauses[:4]
    instrument = _SYMBOL.fullmatch(identity.excerpt)
    start = _START.fullmatch(effective.excerpt)
    cap = _CAP.fullmatch(limit.excerpt)
    allocation = _ALLOCATION.fullmatch(holding.excerpt)
    if not (instrument and start and cap and allocation):
        return None
    market, boards = _MARKETS[instrument["exchange"]]
    if instrument["board"] not in boards or re.search(
        r"买入|卖出|清仓|止损|减仓|加仓|提醒|禁止|不得|不买|不卖", instrument["name"]
    ):
        return None
    try:
        date.fromisoformat(start[1])
    except ValueError:
        return None
    current, core, tactical = map(int, allocation.groups())
    maximum = int(cap[1])
    if current != core + tactical or current > maximum or any(
        q % 100 for q in (maximum, core, tactical)
    ):
        return None
    position = DeclaredPosition(maximum, current, core, tactical, limit, holding)
    return instrument, market, start[1], position


def _body(source: str) -> tuple[SourceClause, ...]:
    clauses = server_source_clauses(source)
    return clauses[1:] if clauses and _TITLE.fullmatch(clauses[0].excerpt) else clauses


def declared_position(source: str) -> DeclaredPosition | None:
    """Recognize a fixed header even when the following rules need the general schema."""
    if not isinstance(source, str) or "持仓上限" not in source or len(source) > 150_000:
        return None
    clauses = _body(source)
    header = _read_header(clauses)
    if header is None:
        return None
    for clause in clauses[4:]:
        if re.fullmatch(r"(?:#{1,6} +)?(?:\*\*)?B[：:]人工研究附件(?:\*\*)?", clause.excerpt):
            break
        if re.match(r"(?:持仓上限|当前持仓)[：:]", clause.excerpt):
            return None
    return header[3]


def close_plan_proof(source: str) -> ClosePlanProof | None:
    """Return exact non-product fields and their owners, or no proof at all."""
    if not isinstance(source, str) or not source.strip() or len(source) > 16_384:
        return None
    clauses = _body(source)
    header = _read_header(clauses)
    if header is None or len(clauses) < 7:
        return None
    instrument, market, start, position = header
    identity, effective, limit, holding = clauses[:4]
    proof = ClosePlanProof(instrument["name"], {}, {}, position)

    def bind(path, value, *owners):
        proof.values[path] = value
        proof.citations[path] = tuple(c.clause_id for c in owners)

    bind("symbol", instrument["symbol"], identity)
    bind("market", market, identity)
    bind("activation.mode", "FROM_TRADING_DAY", effective)
    bind("activation.trading_day", start, effective)
    bind("position.max_qty", position.max_qty, limit)
    bind("position.core_target_qty", position.core_qty, holding)
    bind("position.tactical_target_qty", position.tactical_qty, holding)
    bind("position.allocation_provenance", "EXISTING_CONFIRMED", holding)
    bind("position.allocation_evidence", holding.excerpt, holding)
    numbers = set()
    alert_count = risk_count = 0
    remaining = iter(clauses[4:])
    for clause in remaining:
        match = _CONDITION.fullmatch(clause.excerpt)
        if not match or match["number"] in numbers or Decimal(match["price"]) <= 0:
            return None
        numbers.add(match["number"])
        severe = match["role"] == "严重风险"
        comparator = "LT" if match["op"] in "<＜" else "GT"
        if severe:
            if risk_count or comparator != "LT" or match["volume"]:
                return None
            root = f"risk_branches[{risk_count}]"
            risk_count += 1
        else:
            if alert_count >= 10:
                return None
            root = f"alert_rules[{alert_count}]"
            alert_count += 1
        suffix = "severe-risk" if severe else "alert"
        bind(root + ".rule_id", f"rule-{match['number']}-{suffix}", clause)
        condition = root + ".condition"
        if match["volume"]:
            both = next(remaining, None)
            window, ratio = int(match["window"]), Decimal(match["ratio"])
            if (both is None or both.excerpt not in {"两项同时满足；", "两项同时满足;"}
                    or match["separator"] not in "，," or window > 499 or ratio <= 0):
                return None
            bind(condition, "ALL", clause, both)
            bind(condition + ".type", "ALL", clause, both)
            volume = condition + ".conditions[1]."
            bind(volume + "type", "DAILY_VOLUME_RATIO", clause)
            bind(volume + "offset", 0, clause)
            bind(volume + "baseline", "MEAN", clause)
            bind(volume + "window", window, clause)
            bind(volume + "comparator", "GTE", clause)
            bind(volume + "ratio", format(ratio.normalize(), "f"), clause)
            condition += ".conditions[0]"
        elif match["separator"] not in "；;":
            return None
        bind(condition + ".type", "DAILY_PRICE_COMPARE", clause)
        bind(condition + ".field", "close", clause)
        bind(condition + ".offset", 0, clause)
        bind(condition + ".comparator", comparator, clause)
        bind(condition + ".reference.mode", "FIXED", clause)
        bind(condition + ".reference.value", str(int(Decimal(match["price"]) * 100)), clause)
        bind(condition + ".reference.unit", "FEN", clause)
        bind(condition + ".reference.as_of", start, clause)
        bind(condition + ".reference.source", match["quote"], clause)
        confirm, action = next(remaining, None), next(remaining, None)
        if not confirm or not action or confirm.excerpt not in {"正式收盘确认；", "正式收盘确认;"}:
            return None
        if not severe:
            if action.excerpt != "仅提醒。":
                return None
            bind(root + ".confirmation.kind", "OFFICIAL_DAILY_CLOSE", confirm)
            bind(root + ".kind", "RISK_ALERT", action)
            continue
        deadline, expiry = next(remaining, None), next(remaining, None)
        if (action.excerpt not in {"下一交易日卖出全部持仓；", "下一交易日卖出全部持仓;"}
                or not deadline or deadline.excerpt not in {"仅执行日有效，", "仅执行日有效,"}
                or not expiry or expiry.excerpt != "不顺延。"):
            return None
        bind(root + ".kind", "SEVERE_TECHNICAL", clause)
        bind(root + ".evidence_mode", "STRUCTURE_AND_DETERIORATION", confirm)
        bind(root + ".involves_core", True, action)
        bind(root + ".target_core_qty", 0, action)
        bind(root + ".target_tactical_qty", 0, action)
        bind(root + ".scope_evidence", action.excerpt[:-1], action)
        bind(root + ".execution_window", "NEXT_EXCHANGE_SESSION_ONLY", deadline, expiry)
    return proof
