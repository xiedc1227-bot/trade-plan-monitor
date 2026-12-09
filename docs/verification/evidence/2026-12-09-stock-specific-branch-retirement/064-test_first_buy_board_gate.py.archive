"""Completed BK0968 data and the exact dated first-buy replay windows."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from tests.unit.test_first_buy_pullback import FRIDAY, MONDAY, a_day, at, condition, market
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.first_buy_board import FirstBuyBoardBar
from trade_plan_monitor.market_data.sessions import expected_minute_ends

WEDNESDAY = date(2026, 8, 19)


def gated(route):
    return condition(route).model_copy(
        update={
            "board_gate": {
                "index_code": "90.BK0968",
                "return_limit": "-0.01" if route == "A" else "-0.005",
                "selloff_volume_gte": "1.50" if route == "A" else None,
                "expires_at": at(FRIDAY if route == "A" else WEDNESDAY, 15),
                "retest_dates": () if route == "A" else (MONDAY, date(2026, 8, 18), WEDNESDAY),
            }
        }
    )


def board_bar(end, *, close="100", volume=100, interval="FIVE_MINUTE", late=False):
    return FirstBuyBoardBar(
        index_code="90.BK0968",
        source="EASTMONEY",
        interval=interval,
        bar_end=end,
        close_points=Decimal(close),
        volume=Decimal(volume),
        volume_unit="SHARES",
        source_sha256="a" * 64,
        published_at=None,
        received_at=end + timedelta(days=30) if late else end,
    )


def a_market(target):
    series, bars, calendar = market(target, changes=a_day())
    history = series.session_dates[-6:-1]
    board = [board_bar(at(history[-1], 15), interval="OFFICIAL_DAILY")]
    board.extend(
        board_bar(end)
        for day in (*history, FRIDAY)
        for end in expected_minute_ends(day, is_open=True)[4:10:5]
    )
    return series, bars, calendar, board


@pytest.mark.parametrize(
    ("close", "volume", "late", "expected"),
    [
        ("99", 200, False, "UNSATISFIED"),  # cumulative 300 / 200, both limits inclusive
        ("99", 199, False, "SATISFIED"),
        ("99.01", 200, False, "SATISFIED"),
        ("100", 100, True, "MISSING_INPUT"),
    ],
)
def test_a_requires_selloff_return_and_cumulative_ratio_on_the_same_completed_bar(
    close, volume, late, expected
):
    target = at(FRIDAY, 9, 40)
    series, bars, calendar, board = a_market(target)
    board[-1] = board_bar(target, close=close, volume=volume, late=late)
    result = evaluate_unified_condition(
        gated("A"),
        series,
        bars=bars,
        target=target,
        trading_calendar=calendar,
        first_buy_board_bars=tuple(board),
    )
    assert result.outcome == expected


def test_a_daily_data_and_unknown_or_late_availability_cannot_replace_contemporaneous_minutes():
    target = at(FRIDAY, 9, 40)
    series, bars, calendar, board = a_market(target)
    no_timestamp = board[-1].model_copy(update={"received_at": None})
    for bars_of_board in [(board[0],), (*board[:-1], no_timestamp)]:
        result = evaluate_unified_condition(
            gated("A"),
            series,
            bars=bars,
            target=target,
            trading_calendar=calendar,
            first_buy_board_bars=bars_of_board,
        )
        assert result.outcome == "MISSING_INPUT"
        assert result.reason == "BK0968_UNVERIFIED"


def test_a_board_price_and_volume_at_different_buckets_do_not_block():
    target = at(FRIDAY, 9, 40)
    series, bars, calendar, board = a_market(target)
    board[-2] = board_bar(at(FRIDAY, 9, 35), close="99", volume=100)
    board[-1] = board_bar(target, close="100", volume=200)
    result = evaluate_unified_condition(
        gated("A"),
        series,
        bars=bars,
        target=target,
        trading_calendar=calendar,
        first_buy_board_bars=tuple(board),
    )
    assert result.outcome == "SATISFIED"


@pytest.mark.parametrize(
    ("day", "friday_close", "confirming_close", "prior_close", "expected"),
    [
        (MONDAY, 2096, "99.5", "99.5", "SATISFIED"),
        (WEDNESDAY, 2096, "99.5", "99.5", "SATISFIED"),
        (MONDAY, 2096, "99.49", "99.49", "UNSATISFIED"),
        (MONDAY, 2096, "99.5", "99.51", "UNSATISFIED"),
        (WEDNESDAY, 2095, "100", "99.5", "UNSATISFIED"),  # later breakout cannot replace Friday
        (FRIDAY, 2096, "100", "99.5", "UNSATISFIED"),
        (date(2026, 8, 20), 2096, "100", "99.5", "UNSATISFIED"),
    ],
)
def test_b_only_uses_the_bound_friday_breakout_and_requires_both_board_comparisons(
    day, friday_close, confirming_close, prior_close, expected
):
    target = at(day, 9, 40)
    series, bars, calendar = market(
        target,
        daily_changes={FRIDAY: (friday_close, 150), MONDAY: (2100, 200)},
        changes={target: (2100, 2101, 2075, 2095, 80)},
    )
    board = (
        board_bar(at(series.session_dates[-2], 15), interval="OFFICIAL_DAILY"),
        board_bar(at(day, 9, 35), close=prior_close),
        board_bar(target, close=confirming_close),
    )
    result = evaluate_unified_condition(
        gated("B"),
        series,
        bars=bars,
        target=target,
        trading_calendar=calendar,
        first_buy_board_bars=board,
    )
    assert result.outcome == expected


@pytest.mark.parametrize(
    ("route", "day", "future_basis"),
    [("A", FRIDAY, MONDAY), ("B", MONDAY, date(2026, 8, 18))],
)
def test_first_buy_rejects_future_adjustment_basis(route, day, future_basis):
    target = at(day, 9, 40)
    if route == "A":
        series, bars, calendar, board = a_market(target)
    else:
        series, bars, calendar = market(
            target, daily_changes={FRIDAY: (2096, 150)},
            changes={target: (2100, 2101, 2075, 2095, 80)},
        )
        board = (
            board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
            board_bar(at(day, 9, 35)),
            board_bar(target),
        )
    inputs = dict(
        bars=bars, target=target, trading_calendar=calendar, first_buy_board_bars=tuple(board),
    )
    assert evaluate_unified_condition(gated(route), series, **inputs).outcome == "SATISFIED"

    later = series.model_dump()
    later.update(adjustment_as_of=future_basis, cutoff=at(future_basis, 9, 40))
    for daily_bar in later["bars"]:
        daily_bar["adjustment_as_of"] = future_basis
    result = evaluate_unified_condition(gated(route), DailySeries.model_validate(later), **inputs)
    assert (result.outcome, result.reason) == ("MISSING_INPUT", "PRICE_BASIS_UNVERIFIED")


@pytest.mark.parametrize(("route", "day"), [("A", FRIDAY), ("B", WEDNESDAY)])
def test_at_exclusive_cutoff_the_route_cannot_confirm(route, day):
    target = at(day, 15)
    series, bars, calendar = market(target)
    result = evaluate_unified_condition(
        gated(route), series, bars=bars, target=target, trading_calendar=calendar
    )
    assert (result.outcome, result.reason) == ("UNSATISFIED", "FIRST_BUY_OUTSIDE_REVIEWED_WINDOW")


def test_b_cannot_reuse_a_breakout_received_after_the_retest_started():
    target = at(MONDAY, 9, 40)
    series, bars, calendar = market(
        target, daily_changes={FRIDAY: (2096, 150)}, changes={target: (2100, 2101, 2075, 2095, 80)}
    )
    series = series.model_copy(
        update={
            "bars": (*series.bars[:-1], series.bars[-1].model_copy(update={"received_at": target}))
        }
    )
    result = evaluate_unified_condition(
        gated("B"), series, bars=bars, target=target, trading_calendar=calendar
    )
    assert (result.outcome, result.reason) == (
        "MISSING_INPUT",
        "FIRST_BUY_BREAKOUT_NOT_YET_KNOWN_AT_RETEST",
    )


@pytest.mark.parametrize(
    ("trade_date", "lag_seconds", "expected"),
    [
        (date(2026, 8, 13), 0, ("SATISFIED", None)),
        (
            date(2026, 8, 13),
            1,
            ("MISSING_INPUT", "FIRST_BUY_BREAKOUT_NOT_YET_KNOWN_AT_RETEST"),
        ),
        (date(2026, 8, 6), 1, ("SATISFIED", None)),
    ],
)
def test_b_uses_only_breakout_volume_evidence_known_at_retest_start(
    trade_date, lag_seconds, expected,
):
    retest_start = at(MONDAY, 9, 35)
    target = at(MONDAY, 9, 40)
    series, bars, calendar = market(
        target,
        daily_changes={FRIDAY: (2096, 150)},
        changes={target: (2100, 2101, 2075, 2095, 80)},
    )
    delayed = retest_start + timedelta(seconds=lag_seconds)
    series = series.model_copy(update={"bars": tuple(
        bar.model_copy(update={"received_at": delayed}) if bar.trade_date == trade_date else bar
        for bar in series.bars
    )})
    board = (
        board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
        board_bar(retest_start),
        board_bar(target),
    )
    result = evaluate_unified_condition(
        gated("B"),
        series,
        bars=bars,
        target=target,
        trading_calendar=calendar,
        first_buy_board_bars=board,
    )
    assert (result.outcome, result.reason) == expected


@pytest.mark.parametrize(
    ("friday_close", "expected"),
    [
        (None, ("MISSING_INPUT", "FIRST_BUY_DAILY_HISTORY_REQUIRED")),
        (2095, ("UNSATISFIED", "B_PRIOR_BREAKOUT_NOT_CONFIRMED")),
        (2096, ("MISSING_INPUT", "FIRST_BUY_DAILY_HISTORY_REQUIRED")),
    ],
)
def test_b_price_can_rule_out_a_breakout_before_volume_history_is_available(
    friday_close, expected,
):
    target = at(MONDAY, 9, 40)
    series, bars, calendar = market(
        target, daily_changes={FRIDAY: (friday_close or 2095, 150)},
    )
    assert series.bars[-1].trade_date == FRIDAY
    # Only a single certified close is available, never the five-day volume baseline.
    known_close = series.bars[-2] if friday_close is None else series.bars[-1]
    series = series.model_copy(update={"bars": (known_close,)})
    result = evaluate_unified_condition(
        gated("B"), series, bars=bars, target=target, trading_calendar=calendar,
    )
    assert (result.outcome, result.reason) == expected


def test_b_missing_board_volume_or_timing_stays_unverified_after_the_breakout():
    target = at(MONDAY, 9, 40)
    series, bars, calendar = market(
        target,
        daily_changes={FRIDAY: (2096, 150)},
        changes={target: (2100, 2101, 2075, 2095, 80)},
    )
    prior = (
        board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
        board_bar(at(MONDAY, 9, 35)),
    )
    for update in ({"volume": None}, {"received_at": None}):
        current = board_bar(target).model_copy(update=update)
        result = evaluate_unified_condition(
            gated("B"),
            series,
            bars=bars,
            target=target,
            trading_calendar=calendar,
            first_buy_board_bars=(*prior, current),
        )
        assert (result.outcome, result.reason) == ("MISSING_INPUT", "BK0968_UNVERIFIED")


def test_b_does_not_require_a_stock_bucket_at_the_exclusive_a_cutoff():
    target = at(MONDAY, 9, 40)
    series, bars, calendar = market(
        target,
        daily_changes={FRIDAY: (2096, 150)},
        changes={target: (2100, 2101, 2075, 2095, 80)},
    )
    board = (
        board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
        board_bar(at(MONDAY, 9, 35)),
        board_bar(target),
    )
    for missing, expected in ((at(FRIDAY, 15), "SATISFIED"), (at(FRIDAY, 14, 55), "MISSING_INPUT")):
        result = evaluate_unified_condition(
            gated("B"),
            series,
            target=target,
            trading_calendar=calendar,
            bars=tuple(bar for bar in bars if bar.bar_end != missing),
            first_buy_board_bars=board,
        )
        assert result.outcome == expected


def test_coded_first_buy_cannot_confirm_or_execute_before_board_proof_arrives():
    raw = unified_payload()
    raw.update(
        schema_version=10,
        execution_version="condition-plan-v6",
        symbol="000833.SZ",
        name="Fixture",
        market="SZSE",
        levels=None,
        risk_branches=[],
        position={"max_qty": 300, "core_target_qty": 100},
    )
    rule = raw["ordinary_rules"][0]
    rule.update(
        zone=None,
        quantity=100,
        validity={"mode": "PLAN_ACTIVE"},
        condition={
            "type": "ANY",
            "conditions": [gated(route).model_dump(mode="json") for route in "AB"],
        },
        confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        execution_window="CURRENT_SESSION",
        independent_signal={"mode": "ONCE_PER_RULE"},
    )
    plan = load_plan_json(dump_plan_json(BuySuspensionTradePlan.model_validate(raw)))
    target = at(FRIDAY, 9, 40)
    received = target + timedelta(seconds=1)
    series, bars, calendar, board = a_market(target)
    board[-1] = board[-1].model_copy(update={"published_at": target, "received_at": received})
    args = dict(
        series=series,
        facts=(),
        previous=(),
        session_dates=series.session_dates,
        plan_version_id="fixture",
        review_id="fixture",
        bars=bars,
        target=target,
        trading_calendar=calendar,
        first_buy_board_bars=tuple(board),
    )
    assert confirm_signal(plan, plan.ordinary_rules[0], evaluated_at=target, **args) is None
    signal = confirm_signal(plan, plan.ordinary_rules[0], evaluated_at=received, **args)
    assert signal["evidence"][0]["children"][0]["board_known_at"] == received.isoformat()
    execution = dict(
        inventory={"known": True, "total_qty": 100},
        quote_fen=2018,
        tradable=True,
        risk_blocked=False,
        risk_known=True,
    )
    assert check_execution(plan, signal, evaluated_at=target, **execution)["executable_qty"] == 0
    assert (
        check_execution(plan, signal, evaluated_at=received, **execution)["executable_qty"] == 100
    )
    assert (
        check_execution(plan, signal, evaluated_at=at(FRIDAY, 9, 50), **execution)["executable_qty"]
        == 0
    )

    shifted = {
        **signal,
        "confirmed_at": at(FRIDAY, 9, 45).isoformat(),
        "execution_expires_at": at(FRIDAY, 9, 55).isoformat(),
    }
    late = check_execution(plan, shifted, evaluated_at=at(FRIDAY, 9, 51), **execution)
    assert late["executable_qty"] == 0
    assert late["blockers"] == ["FIRST_BUY_EXECUTION_WINDOW_UNVERIFIED"]

    shifted["execution_expires_at"] = signal["execution_expires_at"]
    inconsistent = check_execution(plan, shifted, evaluated_at=at(FRIDAY, 9, 49), **execution)
    assert inconsistent["executable_qty"] == 0
    assert inconsistent["blockers"] == ["FIRST_BUY_EXECUTION_WINDOW_UNVERIFIED"]
