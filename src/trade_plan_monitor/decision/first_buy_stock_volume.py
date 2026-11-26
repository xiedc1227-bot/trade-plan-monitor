"""Exact stock volume calculations for completed first-buy bars."""

from collections.abc import Callable, Sequence
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction

VOLUME_SESSIONS = 5


class StockVolumeUnavailable(ValueError):
    """The prior same-slot stock volume baseline is unavailable."""


def same_slot_volume_ratio(
    bar_end: datetime,
    volume_shares: int,
    prior_sessions: Sequence[date],
    volume_at: Callable[[datetime], int | None],
) -> Fraction:
    """Compare volume to the same slot on the last five ordered prior trading sessions."""
    days = prior_sessions[-VOLUME_SESSIONS:]
    if len(days) != VOLUME_SESSIONS:
        raise StockVolumeUnavailable("SAME_SLOT_VOLUME_HISTORY_REQUIRED")

    total = 0
    for day in days:
        volume = volume_at(datetime.combine(day, bar_end.timetz()))
        if volume is None:
            raise StockVolumeUnavailable("FIRST_BUY_MINUTE_HISTORY_REQUIRED")
        total += volume
    if not total:
        raise StockVolumeUnavailable("ZERO_VOLUME_BASELINE")
    return Fraction(volume_shares * VOLUME_SESSIONS, total)


def is_declining_with_volume(
    close_fen: int,
    previous_close_fen: int | None,
    volume_ratio: Callable[[], Fraction],
    threshold: Decimal,
) -> bool:
    """Read the volume ratio only after a strictly lower close."""
    return (previous_close_fen is not None and close_fen < previous_close_fen
            and volume_ratio() > threshold)
