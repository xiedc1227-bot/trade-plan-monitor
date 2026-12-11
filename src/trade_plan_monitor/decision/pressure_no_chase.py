"""Same-day restriction evaluated on observed trades from one exchange trading day."""

from datetime import datetime
from typing import Literal

from pydantic import TypeAdapter

from trade_plan_monitor.domain.daily_plan_models import DailyValue, DailyZone, Fen
from trade_plan_monitor.market_data.models import ShanghaiDatetime

_TIME = TypeAdapter(ShanghaiDatetime)
PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED = "PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED"


def requires_pressure_trade_source(plan) -> bool:
    return plan.schema_version == 10 and any(
        rule.pressure_no_chase is not None for rule in plan.ordinary_rules
    )


class ObservedTradePrice(DailyValue):
    observed_at: ShanghaiDatetime
    price_fen: Fen


def evaluate_no_chase(
    zone: DailyZone,
    *,
    evaluated_at: datetime,
    trading_open: datetime,
    trading_close: datetime,
    observed_trades: tuple[ObservedTradePrice, ...] = (),
    covered_through: datetime | None = None,
) -> Literal["ACTIVE", "CLEAR", "UNKNOWN"]:
    """Evaluate one day. A complete prefix from session open is needed to prove no touch."""
    evaluated_at, trading_open, trading_close = (
        _TIME.validate_python(value) for value in (evaluated_at, trading_open, trading_close)
    )
    if trading_open.date() != trading_close.date() or trading_open >= trading_close:
        raise ValueError("no-chase requires one ordered exchange trading day")
    if not trading_open <= evaluated_at < trading_close:
        return "CLEAR"
    if any(trading_open <= trade.observed_at <= evaluated_at and zone.contains(trade.price_fen)
           for trade in observed_trades):
        return "ACTIVE"
    if covered_through is not None and _TIME.validate_python(covered_through) == evaluated_at:
        return "CLEAR"
    return "UNKNOWN"
