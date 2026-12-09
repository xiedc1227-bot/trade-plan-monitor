"""First-lot A/B technical evidence with an isolated, dated market fixture."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from pydantic import TypeAdapter
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.backtest.loop_dataset import loop_dataset_requirements
from trade_plan_monitor.decision.daily_lifecycle import expire_daily_signal
from trade_plan_monitor.decision.first_buy_pullback import first_buy_execution_end
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan, UnifiedCondition
from trade_plan_monitor.market_data.aggregation import FiveMinuteBar
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.market_data.sessions import expected_minute_ends


SH = ZoneInfo("Asia/Shanghai")
FRIDAY = date(2026, 8, 14)
MONDAY = date(2026, 8, 17)


def at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), SH)


def condition(route="A", effective_from=at(FRIDAY, 9, 30)):
    low, high = (2005, 2020) if route == "A" else (2075, 2095)
    return TypeAdapter(UnifiedCondition).validate_python(dict(
        type="MINUTE_FIRST_BUY_PULLBACK", timeframe_minutes=5, route=route,
        effective_from=effective_from,
        zone=dict(low_fen=low, high_fen=high, include_low=True, include_high=True),
        a_entry_zone=dict(low_fen=2005, high_fen=2020, include_low=True, include_high=True),
        lower_wick_ratio=Decimal("0.50"), reclaim_fen=2000, ema_tolerance_fen=5,
        a_volume_lt=Decimal("1.00"), a_decline_volume_gt=Decimal("1.30"),
        b_retest_volume_lte=Decimal("0.80"), breakout_fen=2095,
        breakout_volume_gte=Decimal("1.50"),
    ))


def calendar_through(end):
    result = []
    day, previous = date(2026, 4, 1), date(2026, 3, 31)
    while day <= end:
        is_open = day.weekday() < 5
        result.append(TradingDay(exchange="SZSE", cal_date=day, is_open=is_open,
                                 previous_trade_date=previous))
        previous = day if is_open else previous
        day += timedelta(days=1)
    return tuple(result)


def market(target, *, daily_changes=None, changes=None):
    calendar = calendar_through(target.date())
    sessions = tuple(row.cal_date for row in calendar if row.is_open)
    prior = sessions[:-1]
    daily_changes = daily_changes or {}
    series = DailySeries(symbol="000833.SZ", basis_id="qfq-fixture", adjustment_as_of=target.date(),
                         provider="fixture", quote_comparable=True, cutoff=target,
                         session_dates=sessions, suspended_dates=(), bars=tuple(
        CertifiedDailyBar(bar_id=day.isoformat(), symbol="000833.SZ", trade_date=day,
                          low=Decimal(close), high=Decimal(close), open=Decimal(close), close=Decimal(close),
                          volume_shares=volume, official=True, provider="fixture", basis_id="qfq-fixture",
                          adjustment_as_of=target.date(), available_at=at(day, 15), received_at=at(day, 15))
        for day in prior for close, volume in (daily_changes.get(day, (2010, 100)),)
    ))
    changes = changes or {}
    bars = tuple(FiveMinuteBar(symbol="000833.SZ", bar_end=end, open_fen=o, high_fen=h, low_fen=l,
                               close_fen=c, volume_shares=v, amount_yuan=Decimal(0))
                 for day in sessions[-9:] for end in expected_minute_ends(day, is_open=True)[4::5]
                 if end <= target for o, h, l, c, v in (changes.get(end, (2100, 2101, 2099, 2100, 100)),))
    return series, bars, calendar


def a_day():
    return {at(FRIDAY, 9, 35): (2030, 2035, 2007, 2010, 100),
            at(FRIDAY, 9, 40): (2010, 2018, 2007, 2020 - 2, 99)}


def evaluate(target, route="A", *, bars, series, calendar):
    return evaluate_unified_condition(condition(route), series, bars=bars, target=target,
                                      trading_calendar=calendar)


def test_a_requires_entry_two_bars_and_same_slot_volume_with_explicit_expiry():
    target = at(FRIDAY, 9, 40)
    series, bars, calendar = market(target, changes=a_day())
    result = evaluate(target, bars=bars, series=series, calendar=calendar)
    assert result.outcome == "SATISFIED"
    assert result.execution_expires_at == at(FRIDAY, 9, 50)
    assert at(FRIDAY, 9, 35).isoformat() in result.bar_ids
    same_day = at(FRIDAY, 9, 35)
    assert evaluate(same_day, bars=bars, series=series, calendar=calendar).outcome == "UNSATISFIED"

    equal_volume = {**a_day(), target: (2010, 2018, 2007, 2018, 100)}
    series, bars, calendar = market(target, changes=equal_volume)
    assert evaluate(target, bars=bars, series=series, calendar=calendar).outcome == "UNSATISFIED"

    missing_baseline = tuple(b for b in bars if b.bar_end != at(date(2026, 8, 13), 9, 40))
    assert evaluate(target, bars=missing_baseline, series=series, calendar=calendar).outcome == "MISSING_INPUT"


def test_a_rejects_expired_episode_and_volume_selloff():
    target = at(FRIDAY, 9, 50)
    changes = {**a_day(), at(FRIDAY, 9, 45): (2018, 2019, 2007, 2017, 99),
               target: (2017, 2019, 2007, 2018, 99)}
    series, bars, calendar = market(target, changes=changes)
    assert evaluate(target, bars=bars, series=series, calendar=calendar).outcome == "UNSATISFIED"
    t = at(FRIDAY, 9, 45)
    changes = {at(FRIDAY, 9, 35): (2030, 2035, 2007, 2018, 100),
               at(FRIDAY, 9, 40): (2018, 2019, 2007, 2010, 131),
               t: (2010, 2020, 2007, 2020, 99)}
    series, bars, calendar = market(t, changes=changes)
    assert evaluate(t, bars=bars, series=series, calendar=calendar).outcome == "UNSATISFIED"


@pytest.mark.parametrize(("entry_low", "confirmation", "expected"), (
    (2007, (2012, 2015, 2007, 2011, 99), "SATISFIED"),  # lower wick exactly 50%
    (2007, (2012, 2016, 2007, 2011, 99), "UNSATISFIED"),
    (1999, (2018, 2019, 2008, 2011, 99), "SATISFIED"),  # same-bar reclaim at entry
    (2007, (2010, 2010, 2010, 2010, 99), "MISSING_INPUT"),
))
def test_a_uses_exact_wick_ratio_reclaim_and_zero_range(entry_low, confirmation, expected):
    target = at(FRIDAY, 9, 40)
    series, bars, calendar = market(target, changes={at(FRIDAY, 9, 35): (2030, 2035, entry_low, 2010, 100),
                                                     target: confirmation})
    assert evaluate(target, bars=bars, series=series, calendar=calendar).outcome == expected


@pytest.mark.parametrize(("breakout", "volume", "expected"), (
    (2095, 150, "UNSATISFIED"), (2096, 149, "UNSATISFIED"), (2096, 150, "SATISFIED"),
))
def test_b_binds_price_and_volume_to_friday_breakout_and_monday_retest(breakout, volume, expected):
    target = at(MONDAY, 9, 35)
    changes = {target: (2101, 2102, 2075, 2095, 80)}
    series, bars, calendar = market(target, daily_changes={FRIDAY: (breakout, volume)}, changes=changes)
    result = evaluate(target, "B", bars=bars, series=series, calendar=calendar)
    assert result.outcome == expected
    if expected == "SATISFIED":
        assert result.execution_expires_at == at(MONDAY, 9, 45)
        assert FRIDAY in result.session_dates
        # A missing historical bar cannot prove A never entered before the breakout.
        missing = tuple(b for b in bars if b.bar_end != at(FRIDAY, 10, 10))
        assert evaluate(target, "B", bars=missing, series=series, calendar=calendar).outcome == "MISSING_INPUT"
        changes.update(a_day())
        series, bars, calendar = market(target, daily_changes={FRIDAY: (breakout, volume)}, changes=changes)
        assert evaluate(target, "B", bars=bars, series=series, calendar=calendar).outcome == "UNSATISFIED"


@pytest.mark.parametrize(("route", "day"), [("A", FRIDAY), ("B", MONDAY)])
def test_first_buy_rejects_evaluation_before_the_target_bucket_closes(route, day):
    target = at(day, 9, 40)
    if route == "A":
        series, bars, calendar = market(target, changes=a_day())
    else:
        series, bars, calendar = market(
            target, daily_changes={FRIDAY: (2096, 150)},
            changes={target: (2100, 2101, 2075, 2095, 80)},
        )
    inputs = dict(bars=bars, target=target, trading_calendar=calendar)
    assert (
        evaluate_unified_condition(condition(route), series, evaluated_at=target, **inputs).outcome
        == "SATISFIED"
    )
    early = evaluate_unified_condition(
        condition(route), series, evaluated_at=target - timedelta(seconds=1), **inputs,
    )
    assert (early.outcome, early.reason) == ("MISSING_INPUT", "COMPLETE_5M_BAR_WINDOW")


def test_signal_with_native_two_interval_cutoff_expires_inside_trading_day():
    assert first_buy_execution_end(at(FRIDAY, 11, 25)) == at(FRIDAY, 13, 5)
    assert first_buy_execution_end(at(FRIDAY, 14, 55)) == at(FRIDAY, 15)
    signal = {"state": "READY", "execution_date": FRIDAY.isoformat(), "executable_qty": 100,
              "execution_expires_at": at(FRIDAY, 13, 5).isoformat()}
    assert expire_daily_signal(signal, at(FRIDAY, 13, 4))["state"] == "READY"
    expired = expire_daily_signal(signal, at(FRIDAY, 13, 5))
    assert expired["state"] == "EXPIRED" and expired["executable_qty"] == 0


def test_first_buy_flows_through_plan_codec_signal_confirmation_and_execution():
    raw = unified_payload()
    raw.update(schema_version=10, execution_version="condition-plan-v6", symbol="000833.SZ",
               name="Fixture", market="SZSE", levels=None, risk_branches=[],
               position={"max_qty": 300, "core_target_qty": 100})
    rule = raw["ordinary_rules"][0]
    rule.update(zone=None, quantity=100, validity={"mode": "PLAN_ACTIVE"},
                condition={"type": "ANY", "conditions": [condition(route).model_dump(mode="json") for route in "AB"]},
                confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
                execution_window="CURRENT_SESSION", independent_signal={"mode": "ONCE_PER_RULE"})
    plan = load_plan_json(dump_plan_json(BuySuspensionTradePlan.model_validate(raw)))
    assert loop_dataset_requirements(plan).model_dump() == {
        "requires_daily": True, "requires_minutes": True, "daily_observations": 60, "minute_observations": 240,
    }
    target = at(FRIDAY, 9, 40)
    series, bars, calendar = market(target, changes=a_day())
    args = dict(series=series, facts=(), session_dates=series.session_dates, plan_version_id="fixture",
                review_id="fixture", bars=bars, target=target, trading_calendar=calendar)
    assert confirm_signal(
        plan, plan.ordinary_rules[0], previous=(),
        evaluated_at=target - timedelta(seconds=1), **args,
    ) is None
    signal = confirm_signal(plan, plan.ordinary_rules[0], previous=(), evaluated_at=target, **args)
    assert signal["execution_expires_at"] == at(FRIDAY, 9, 50).isoformat()
    assert confirm_signal(plan, plan.ordinary_rules[0], previous=(signal,), **args) is None

    wrong_symbol = "000001.SZ"
    wrong_series = series.model_copy(update={
        "symbol": wrong_symbol,
        "bars": tuple(bar.model_copy(update={"symbol": wrong_symbol}) for bar in series.bars),
    })
    wrong_bars = tuple(bar.model_copy(update={"symbol": wrong_symbol}) for bar in bars)
    wrong_inputs = {**args, "series": wrong_series, "bars": wrong_bars}
    assert confirm_signal(plan, plan.ordinary_rules[0], previous=(), **wrong_inputs) is None

    for change in (
        {"quantity": 200},
        {"condition": {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 2200}},
    ):
        foreign = BuySuspensionTradePlan.model_validate({
            **raw, "plan_id": "foreign-first-buy", "ordinary_rules": [{**rule, **change}],
        })
        assert confirm_signal(plan, foreign.ordinary_rules[0], previous=(), **args) is None, change

    inputs = dict(
        inventory={"known": True, "total_qty": 100, "tactical_qty": 100, "sellable_tactical": 100},
        quote_fen=2018, tradable=True, risk_blocked=False, risk_known=True,
    )
    execution_at = at(FRIDAY, 9, 49)
    ready = check_execution(plan, signal, evaluated_at=execution_at, **inputs)
    assert ready["executable_qty"] == 100

    other_plan = BuySuspensionTradePlan.model_validate({**raw, "plan_id": "other-first-buy"})
    foreign_signal = check_execution(other_plan, signal, evaluated_at=execution_at, **inputs)
    assert foreign_signal["executable_qty"] == 0
    assert foreign_signal["blockers"] == ["SIGNAL_RULE_REPLACED"]

    other_symbol = BuySuspensionTradePlan.model_validate({**raw, "symbol": "000001.SZ"})
    for owner, candidate in (
        (other_symbol, signal),
        (plan, {**signal, "signal_id": "0" * 64}),
    ):
        mismatched = check_execution(owner, candidate, evaluated_at=execution_at, **inputs)
        assert mismatched["executable_qty"] == 0
        assert mismatched["blockers"] == ["SIGNAL_RULE_REPLACED"]

    wrong_day = {**signal, "confirmed_trade_date": (FRIDAY - timedelta(days=1)).isoformat()}
    mismatched_day = check_execution(plan, wrong_day, evaluated_at=execution_at, **inputs)
    assert mismatched_day["executable_qty"] == 0
    assert mismatched_day["blockers"] == ["FIRST_BUY_EXECUTION_WINDOW_UNVERIFIED"]

    for replacement in (
        {"planned_qty": 200},
        {"side": "SELL"},
        {"confirmation_kind": "OFFICIAL_DAILY_CLOSE"},
    ):
        mismatched = check_execution(
            plan, {**signal, **replacement}, evaluated_at=execution_at, **inputs,
        )
        assert mismatched["executable_qty"] == 0, replacement
        assert mismatched["blockers"] == ["SIGNAL_RULE_REPLACED"]
    assert check_execution(plan, signal, evaluated_at=at(FRIDAY, 9, 50), **inputs)["executable_qty"] == 0
    changed = {**signal, "execution_expires_at": at(FRIDAY, 10).isoformat()}
    assert check_execution(plan, changed, evaluated_at=at(FRIDAY, 9, 51), **inputs)["executable_qty"] == 0


def test_b_does_not_reuse_a_breakout_on_its_own_day_or_after_three_sessions():
    later = date(2026, 8, 20)
    for day in (FRIDAY, later):
        target = at(day, 9, 35)
        series, bars, calendar = market(target, daily_changes={FRIDAY: (2096, 150)},
                                        changes={target: (2101, 2102, 2075, 2095, 80)})
        result = evaluate(target, "B", bars=bars, series=series, calendar=calendar)
        assert result.outcome == "UNSATISFIED"
        assert result.reason == ("B_PRIOR_BREAKOUT_NOT_CONFIRMED" if day == FRIDAY
                                 else "B_BREAKOUT_WINDOW_EXPIRED")


def test_b_cannot_use_close_from_before_rule_activation():
    target = at(MONDAY, 9, 35)
    series, bars, calendar = market(target, daily_changes={FRIDAY: (2096, 150)},
                                    changes={target: (2101, 2102, 2075, 2095, 80)})
    result = evaluate_unified_condition(condition("B", at(FRIDAY, 15, 1)), series, bars=bars,
                                       target=target, trading_calendar=calendar)
    assert result.outcome == "UNSATISFIED"
    assert result.reason == "B_PRIOR_BREAKOUT_NOT_CONFIRMED"
