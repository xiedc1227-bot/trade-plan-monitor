"""Use fixed, certified offline bars to probe both entry routes and absence proofs."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest

from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.sessions import SHANGHAI

DAY_8 = date(2026, 10, 8)
START = date(2026, 10, 9)
PRIOR = tuple(date(2026, 9, day) for day in (23, 24, 25, 28, 29))
AFTER = tuple(date(2026, 10, day) for day in (12, 13, 14, 15, 16, 19, 20, 21))

NEUTRAL = (1940, 1950, 1930, 1940, 1000)
PULLBACK = (1910, 2000, 1901, 1960, 700)
BREAKOUT = (1980, 2010, 1970, 2006, 1500)
RETEST = (1980, 1994, 1960, 1970, 900)
CONFIRM = (1970, 2005, 1970, 1995, 1100)
ABOVE_FLOOR = (1996, 1999, 1996, 1996, 1000)


def make_series(rows, *, calendar=None):
    bars = []
    final = rows[-1][0]
    for day, (open_, high, low, close, volume) in rows:
        timestamp = datetime.combine(day, time(16), SHANGHAI)
        bars.append(CertifiedDailyBar(
            bar_id=f"bar-{day}", symbol="000833.SZ", trade_date=day, open=Decimal(open_),
            high=Decimal(high), low=Decimal(low), close=Decimal(close), volume_shares=volume,
            official=True, provider="synthetic", basis_id="offline-qfq", adjustment_as_of=final,
            available_at=timestamp, received_at=timestamp,
        ))
    dates = tuple(bar.trade_date for bar in bars)
    calendar = dates if calendar is None else calendar
    return DailySeries(
        symbol="000833.SZ", bars=tuple(bars), basis_id="offline-qfq", adjustment_as_of=final,
        provider="synthetic", quote_comparable=True, session_dates=calendar,
        suspended_dates=tuple(day for day in calendar if day not in dates),
        cutoff=bars[-1].received_at,
    )


def pullback(series, **overrides):
    from trade_plan_monitor.domain.unified_plan_models import DailyPullbackRoute

    fields = {
        "type": "DAILY_PULLBACK_ROUTE", "start_date": START,
        "volume_reference_date": DAY_8, "entry_low_max_fen": 1920, "close_floor_fen": 1900,
        "max_volume_ratio": Decimal(".70"), "min_lower_wick_ratio": Decimal(".60"),
        **overrides,
    }
    condition = DailyPullbackRoute.model_validate(fields)
    return evaluate_unified_condition(condition, series).model_dump()


def breakout(series, **overrides):
    from trade_plan_monitor.domain.unified_plan_models import DailyBreakoutRetestRoute

    fields = {
        "type": "DAILY_BREAKOUT_RETEST_ROUTE", "start_date": START,
        "breakout_close_fen": 2005, "breakout_volume_window": 5,
        "min_breakout_volume_ratio": Decimal("1.5"), "retest_sessions": 5,
        "retest_low_max_fen": 1995, "retest_close_floor_fen": 1970,
        "max_retest_volume_ratio": Decimal(".60"), "confirmation_close_floor_fen": 1995,
        **overrides,
    }
    condition = DailyBreakoutRetestRoute.model_validate(fields)
    return evaluate_unified_condition(condition, series).model_dump()


@pytest.mark.parametrize(("volume", "outcome"), [(700, "SATISFIED"), (701, "UNSATISFIED")])
def test_pullback_uses_october_8_full_day_volume_at_the_exact_boundary(volume, outcome):
    rows = [(PRIOR[-1], (*NEUTRAL[:4], 100)), (DAY_8, NEUTRAL),
            (START, (*NEUTRAL[:4], 1200)),
            (AFTER[0], (*PULLBACK[:4], volume))]
    result = pullback(make_series(rows))
    assert result["outcome"] == outcome
    assert f"bar-{DAY_8}" in result["bar_ids"]
    assert f"bar-{AFTER[0]}" in result["bar_ids"]


@pytest.mark.parametrize(("candle", "outcome"), [
    ((1960, 2050, 1920, 1960, 700), "UNSATISFIED"),  # Equal to open.
    ((1930, 2050, 1920, 1940, 700), "UNSATISFIED"),  # Equal to previous close.
    ((1930, 2050, 1920, 1941, 700), "SATISFIED"),
    ((1930, 2050, 1921, 1941, 700), "UNSATISFIED"),  # Does not touch the entry zone.
    ((1960, 2000, 1900, 1960, 700), "SATISFIED"),  # Exactly 60% lower wick.
    ((1959, 2000, 1900, 1959, 700), "UNSATISFIED"),
    ((1920, 2000, 1899, 1900, 700), "SATISFIED"),  # Same-day reclaim, close equals floor.
    ((1920, 2000, 1900, 1900, 700), "UNSATISFIED"),
    ((1900, 1900, 1900, 1900, 700), "UNSATISFIED"),  # No lower wick on a flat candle.
])
def test_pullback_three_confirmation_paths_respect_strict_boundaries(candle, outcome):
    assert pullback(make_series([(DAY_8, NEUTRAL), (START, candle)]))["outcome"] == outcome


def test_pullback_floor_break_remains_invalid_after_recovery():
    breach = (1930, 1940, 1898, 1899, 100)
    bars = make_series([(DAY_8, NEUTRAL), (START, breach), (AFTER[0], PULLBACK)])
    result = pullback(bars)
    assert result["outcome"] == "UNSATISFIED"
    assert result["reason"] == "DAILY_PULLBACK_CLOSE_INVALIDATED"
    assert f"bar-{START}" in result["bar_ids"]


def test_pullback_requires_the_actual_reference_session_when_price_conditions_are_met():
    rows = [(PRIOR[-1], NEUTRAL), (START, PULLBACK)]
    calendar = (PRIOR[-1], DAY_8, START)
    result = pullback(make_series(rows, calendar=calendar))
    assert (result["outcome"], result["reason"]) == ("MISSING_INPUT", "DAILY_VOLUME_DATE_REQUIRED")
    zero_volume = pullback(make_series([(DAY_8, (*NEUTRAL[:4], 0)), (START, PULLBACK)]))
    assert (zero_volume["outcome"], zero_volume["reason"]) == (
        "MISSING_INPUT", "ZERO_VOLUME_BASELINE",
    )


def test_pullback_does_not_skip_the_previous_session_for_bullish_confirmation():
    calendar = (DAY_8, START, AFTER[0])
    missing = make_series([(DAY_8, NEUTRAL), (AFTER[0], PULLBACK)], calendar=calendar)
    result = pullback(missing)
    assert (result["outcome"], result["reason"]) == (
        "MISSING_INPUT", "DAILY_PREVIOUS_CLOSE_REQUIRED",
    )
    reclaim = (1920, 1950, 1899, 1900, 700)
    independently_qualified = make_series([(DAY_8, NEUTRAL), (AFTER[0], reclaim)],
                                          calendar=calendar)
    assert pullback(independently_qualified)["outcome"] == "SATISFIED"


def breakout_series(bars, *, kickoff=BREAKOUT, suspended=()):
    warmup = [(PRIOR[0], (*NEUTRAL[:4], 2400)),
              *((day, NEUTRAL) for day in (*PRIOR[1:], DAY_8))]
    rows = [*warmup, (START, kickoff), *bars]
    return make_series(rows, calendar=tuple(sorted([day for day, _ in rows] + list(suspended))))


@pytest.mark.parametrize(("kickoff", "outcome"), [
    ((1980, 2010, 1970, 2005, 1500), "UNSATISFIED"),
    ((1980, 2010, 1970, 2006, 1499), "UNSATISFIED"),
    (BREAKOUT, "SATISFIED"),
])
def test_breakout_requires_strict_close_and_inclusive_preceding_five_day_mean(kickoff, outcome):
    rows = [(AFTER[0], RETEST), (AFTER[1], CONFIRM)]
    result = breakout(breakout_series(rows, kickoff=kickoff))
    assert result["outcome"] == outcome
    if outcome == "SATISFIED":
        assert {f"bar-{day}" for day in (*PRIOR[-4:], DAY_8, START, AFTER[0], AFTER[1])}.issubset(
            result["bar_ids"]
        )


@pytest.mark.parametrize(("retest", "outcome"), [
    (RETEST, "SATISFIED"),  # Exact close floor and 60% of BREAKOUT's 1500 shares.
    ((*RETEST[:4], 901), "UNSATISFIED"),
    ((1960, 1994, 1960, 1969, 900), "UNSATISFIED"),
])
def test_retest_uses_its_own_breakout_volume_and_keeps_floor(retest, outcome):
    rows = [(AFTER[0], (*ABOVE_FLOOR[:4], 500)), (AFTER[1], retest), (AFTER[2], CONFIRM)]
    result = breakout(breakout_series(rows))
    assert result["outcome"] == outcome


@pytest.mark.parametrize(("retest", "confirmation", "outcome"), [
    ((1995, 2000, 1995, 1996, 900), (2001, 2002, 2001, 2001, 1000), "SATISFIED"),
    ((1996, 2000, 1996, 1997, 900), (2001, 2002, 2001, 2001, 1000), "UNSATISFIED"),
    (RETEST, (1980, 2005, 1971, 1994, 1000), "UNSATISFIED"),
    ((1980, 1995, 1960, 1970, 900), CONFIRM, "UNSATISFIED"),  # Equal to previous high.
])
def test_breakout_touch_is_inclusive_and_confirmation_must_exceed_prior_high(
    retest, confirmation, outcome,
):
    rows = [(AFTER[0], retest), (AFTER[1], confirmation)]
    assert breakout(breakout_series(rows))["outcome"] == outcome


def test_breakout_retest_and_confirmation_cannot_share_a_session():
    # Day two both retests and exceeds day one's high, but another close is required.
    rows = [(AFTER[0], (1975, 1994, 1975, 1975, 1000)),
            (AFTER[1], (1980, 2000, 1960, 1995, 900))]
    result = breakout(breakout_series(rows))
    assert (result["outcome"], result["reason"]) == (
        "UNSATISFIED", "DAILY_BREAKOUT_STRENGTHENING_REQUIRED",
    )


def test_breakout_window_counts_exchange_sessions_and_accepts_day_five_only():
    rows = [(AFTER[0], ABOVE_FLOOR), (AFTER[2], ABOVE_FLOOR), (AFTER[3], RETEST)]
    day_five = [(AFTER[4], CONFIRM)]
    late = [(AFTER[4], (1970, 1994, 1970, 1970, 1000)), (AFTER[5], CONFIRM)]
    confirmed = breakout(breakout_series(rows + day_five, suspended=(AFTER[1],)))
    assert confirmed["outcome"] == "SATISFIED"
    assert AFTER[1] in confirmed["session_dates"]
    assert f"bar-{AFTER[1]}" not in confirmed["bar_ids"]
    expired = breakout(breakout_series(rows + late, suspended=(AFTER[1],)))
    assert (expired["outcome"], expired["reason"]) == (
        "UNSATISFIED", "DAILY_BREAKOUT_WINDOW_EXPIRED",
    )


def test_retest_on_day_five_has_no_later_confirmation_inside_its_window():
    rows = [(day, ABOVE_FLOOR) for day in AFTER[:4]]
    rows.extend(((AFTER[4], RETEST), (AFTER[5], CONFIRM)))
    result = breakout(breakout_series(rows))
    assert (result["outcome"], result["reason"]) == (
        "UNSATISFIED", "DAILY_BREAKOUT_WINDOW_EXPIRED",
    )


def test_breakout_retest_deadline_does_not_restart_on_a_later_breakout():
    rows = [(day, (2000, 2010, 2000, 2000, 1000)) for day in AFTER[:5]]
    rows.extend(zip(AFTER[5:], [(2000, 2010, 2000, 2006, 2400), RETEST, CONFIRM], strict=True))
    result = breakout(breakout_series(rows))
    assert (result["outcome"], result["reason"]) == (
        "UNSATISFIED", "DAILY_BREAKOUT_WINDOW_EXPIRED",
    )


def test_breakout_needs_first_possible_breakout_warmup_and_complete_history():
    narrow = make_series([(DAY_8, NEUTRAL), (START, BREAKOUT), (AFTER[0], RETEST),
                          (AFTER[1], CONFIRM)])
    assert breakout(narrow)["outcome"] == "MISSING_INPUT"
    truncated = make_series([(AFTER[0], BREAKOUT), (AFTER[1], RETEST), (AFTER[2], CONFIRM)])
    assert breakout(truncated)["outcome"] == "MISSING_INPUT"


def test_breakout_does_not_skip_a_prior_exchange_session_without_a_volume_bar():
    rows = ([(day, NEUTRAL) for day in PRIOR]
            + [(START, BREAKOUT), (AFTER[0], RETEST), (AFTER[1], CONFIRM)])
    calendar = (*PRIOR, DAY_8, START, *AFTER[:2])
    result = breakout(make_series(rows, calendar=calendar))
    assert (result["outcome"], result["reason"]) == (
        "MISSING_INPUT", "DAILY_BREAKOUT_VOLUME_HISTORY_REQUIRED",
    )


def test_strengthening_requires_previous_exchange_session_high_after_suspension():
    rows = [(AFTER[0], RETEST), (AFTER[2], CONFIRM)]
    result = breakout(breakout_series(rows, suspended=(AFTER[1],)))
    assert (result["outcome"], result["reason"]) == (
        "MISSING_INPUT", "DAILY_PREVIOUS_HIGH_REQUIRED",
    )
    breach = (1970, 1990, 1960, 1969, 1000)
    rejected = breakout(breakout_series([(AFTER[0], RETEST), (AFTER[2], breach)],
                                       suspended=(AFTER[1],)))
    assert (rejected["outcome"], rejected["reason"]) == (
        "UNSATISFIED", "DAILY_BREAKOUT_CLOSE_INVALIDATED",
    )

def test_breakout_floor_break_invalidates_before_or_after_a_retest():
    breach = (1970, 1990, 1960, 1969, 1000)
    for rows in ([(AFTER[0], breach), (AFTER[1], RETEST), (AFTER[2], CONFIRM)],
                 [(AFTER[0], RETEST), (AFTER[1], breach), (AFTER[2], CONFIRM)]):
        result = breakout(breakout_series(rows))
        assert (result["outcome"], result["reason"]) == (
            "UNSATISFIED", "DAILY_BREAKOUT_CLOSE_INVALIDATED",
        )


def test_a_certified_history_ending_before_route_start_cannot_confirm():
    series = make_series([(DAY_8, NEUTRAL)])
    for result in (pullback(series), breakout(series)):
        assert result["outcome"] == "UNSATISFIED"
        assert result["bar_ids"] == (f"bar-{DAY_8}",)
