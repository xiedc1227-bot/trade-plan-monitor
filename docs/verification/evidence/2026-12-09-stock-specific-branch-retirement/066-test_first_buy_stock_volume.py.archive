"""Synthetic stock volume tests independent of the Schema10 evaluator and archive."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

from trade_plan_monitor.decision.first_buy_stock_volume import (
    StockVolumeUnavailable,
    is_declining_with_volume,
    same_slot_volume_ratio,
)

_END = datetime(2026, 8, 14, 9, 40, tzinfo=timezone(timedelta(hours=8)))
_PRIOR_SESSIONS = tuple(date(2026, 8, day) for day in (6, 7, 10, 11, 12, 13))
_SAME_SLOT_ENDS = tuple(datetime.combine(day, _END.timetz()) for day in _PRIOR_SESSIONS)
_THRESHOLD = Decimal("1.30")


@pytest.fixture
def volume_by_end():
    return {
        **dict(zip(_SAME_SLOT_ENDS[1:], (90, 95, 100, 105, 110), strict=True)),
        _SAME_SLOT_ENDS[0]: 10000,
        _SAME_SLOT_ENDS[-1] - timedelta(minutes=5): 10000,
        _END: 10000,
    }


@pytest.mark.parametrize(("volume", "expected_block"), [(130, False), (131, True)])
def test_decline_uses_strict_ratio_against_five_prior_same_slot_bars(
    volume_by_end, volume, expected_block,
):
    requested = []

    def volume_at(end):
        requested.append(end)
        return volume_by_end.get(end)

    def ratio():
        return same_slot_volume_ratio(_END, volume, _PRIOR_SESSIONS, volume_at)

    assert is_declining_with_volume(2010, 2018, ratio, _THRESHOLD) is expected_block
    assert requested == list(_SAME_SLOT_ENDS[1:])
    assert same_slot_volume_ratio(_END, volume, _PRIOR_SESSIONS, volume_by_end.get) == Fraction(
        volume, 100,
    )


@pytest.mark.parametrize("previous_close", [None, 2018, 2017])
def test_absent_flat_or_higher_close_does_not_read_volume(previous_close):
    def unavailable_ratio():
        pytest.fail("the price comparison must short-circuit before reading any volume")

    assert not is_declining_with_volume(2018, previous_close, unavailable_ratio, _THRESHOLD)


def test_missing_same_slot_inside_window_cannot_be_replaced(volume_by_end):
    del volume_by_end[_SAME_SLOT_ENDS[1]]
    with pytest.raises(StockVolumeUnavailable, match="^FIRST_BUY_MINUTE_HISTORY_REQUIRED$"):
        same_slot_volume_ratio(_END, 131, _PRIOR_SESSIONS, volume_by_end.get)


def test_volume_ratio_requires_five_prior_sessions(volume_by_end):
    with pytest.raises(StockVolumeUnavailable, match="^SAME_SLOT_VOLUME_HISTORY_REQUIRED$"):
        same_slot_volume_ratio(_END, 131, _PRIOR_SESSIONS[-4:], volume_by_end.get)


def test_zero_same_slot_baseline_is_unavailable():
    volumes = dict.fromkeys(_SAME_SLOT_ENDS[1:], 0)
    with pytest.raises(StockVolumeUnavailable, match="^ZERO_VOLUME_BASELINE$"):
        same_slot_volume_ratio(_END, 131, _PRIOR_SESSIONS, volumes.get)
