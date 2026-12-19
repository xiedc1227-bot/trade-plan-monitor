"""Bounded, display-only reconciliation of a missed exchange close at startup."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from trade_plan_monitor.market_data.sessions import expected_minute_ends
from trade_plan_monitor.market_index.identity import MarketIndexCode
from trade_plan_monitor.market_index.models import MarketIndexHealth, MarketIndexSnapshot
from trade_plan_monitor.market_index.turnover import MARKET_TURNOVER_INDEX_CODES
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.scheduler import DEFAULT_OFFICIAL_CLOSE_ATTEMPTS


@dataclass(frozen=True, slots=True)
class DisplayCloseRequest:
    cutoff: datetime
    codes: frozenset[MarketIndexCode]
    due_at: datetime
    expires_at: datetime
    current: Callable[[], bool]
    retry: bool = False


def display_close_cutoff(work, now: datetime) -> datetime | None:
    """Use the SSE calendar and avoid the existing final-bucket retry window."""
    today = now.date()
    rows = work.references.list_trading_days("SSE", today - timedelta(days=32), today)
    if not rows or rows[-1].cal_date != today:
        return None
    current = rows[-1]
    if current.is_open and now.time() >= time(9, 30):
        if now.time() < time(15, 5):
            return None
        # A scheduled close reconciliation already owns an imminent deadline.
        if any(
            now <= datetime.combine(today, at, SHANGHAI) <= now + timedelta(minutes=1)
            for at in DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
        ):
            return None
        day = today
    else:
        previous = next((row for row in reversed(rows[:-1]) if row.is_open), None)
        if previous is None or previous.cal_date != current.previous_trade_date:
            return None
        day = previous.cal_date
    return datetime.combine(day, time(15), SHANGHAI)


def complete_display_close(snapshot: MarketIndexSnapshot, cutoff: datetime) -> bool:
    """Require a complete chart plus the aligned comparison day for turnover."""
    if (
        snapshot.health is not MarketIndexHealth.LIVE
        or snapshot.decision_cutoff != cutoff
        or snapshot.completed_bucket_at != cutoff
    ):
        return False
    previous = next(
        (
            bar
            for bar in reversed(snapshot.official_daily_bars)
            if bar.bar_at.date() < cutoff.date()
        ),
        None,
    )
    if previous is None:
        return False
    turnover = snapshot.index_code in MARKET_TURNOVER_INDEX_CODES
    dates = (previous.bar_at.date(), cutoff.date()) if turnover else (cutoff.date(),)
    for day in dates:
        expected = tuple(at for at in expected_minute_ends(day, is_open=True) if at.minute % 5 == 0)
        bars = tuple(bar for bar in snapshot.five_minute_bars if bar.bar_at.date() == day)
        if tuple(bar.bar_at for bar in bars) != expected:
            return False
        if turnover and any(bar.amount is None for bar in bars):
            return False
    return True
