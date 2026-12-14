"""Short exchange calendar for the initial position, independent of plan activation."""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import date, timedelta

from trade_plan_monitor.market_data.models import TradingDay

LOOKAROUND = timedelta(days=32)


class CalendarBusy(RuntimeError):
    """An ordinary reference refresh owns publication of the Shanghai calendar."""


@dataclass(frozen=True)
class CalendarBatch:
    rows: tuple[TradingDay, ...]
    current: Callable[[], bool]
    publish: Callable[[tuple[TradingDay, ...]], AbstractContextManager] = nullcontext


def session_window(
    rows: tuple[TradingDay, ...],
    exchange: str,
    today: date,
) -> tuple[TradingDay, ...]:
    """Prove previous open, first open on/after today and its successor with no gaps."""
    if not rows or len(rows) > 2 * LOOKAROUND.days + 1:
        return ()
    by_date = {}
    for day in rows:
        if (
            not isinstance(day, TradingDay)
            or day.exchange != exchange
            or day.cal_date in by_date
            or abs(day.cal_date - today) > LOOKAROUND
        ):
            return ()
        by_date[day.cal_date] = day
    if today not in by_date:
        return ()
    previous = by_date[today].previous_trade_date
    if previous not in by_date or not by_date[previous].is_open:
        return ()
    window = [by_date[previous]]
    current = previous
    last_open = previous
    while current < today + LOOKAROUND:
        current += timedelta(days=1)
        row = by_date.get(current)
        if row is None or row.previous_trade_date != last_open:
            return ()
        window.append(row)
        if row.is_open:
            if last_open >= today:
                return tuple(window)
            last_open = current
    return ()
