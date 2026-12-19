"""Offline daily close, one-session exit, and re-arming after an unfilled exit."""

from datetime import datetime, time, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.integration.test_daily_plan_chain import FRIDAY, SH, TUESDAY, WEDNESDAY, Chain
from tests.unit.test_monitor_loop_schedule import version as loop_version
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.decision.daily_risk import (
    SEVERE_RISK_WINDOW_EXPIRED,
    advance_daily_risks,
    risk_execution,
)
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
from trade_plan_monitor.runtime.daily_service import daily_delivery_allowed
from trade_plan_monitor.state.daily_state_models import DailyRiskState
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.state.source_action_authority import _risk_policy_values_match

WINDOW = "NEXT_EXCHANGE_SESSION_ONLY"
SESSIONS = (FRIDAY, TUESDAY, WEDNESDAY)


def plan_for_exit(*, start=FRIDAY, bounded=True):
    raw = unified_payload()
    severe = raw["risk_branches"][1]
    severe["condition"] = dict(
        type="DAILY_PRICE_COMPARE", field="close", offset=0, comparator="LT",
        reference=dict(mode="FIXED", value="4000", unit="FEN",
                       as_of=str(FRIDAY), source="Synthetic threshold"),
    )
    if bounded:
        severe["execution_window"] = WINDOW
    raw.update(activation=dict(mode="FROM_TRADING_DAY", trading_day=start),
               risk_branches=[severe], ordinary_rules=[], levels=None,
               position=dict(max_qty=1600, core_target_qty=800, tactical_target_qty=0))
    return UnifiedTradePlan.model_validate(raw)


@pytest.fixture
def exit_chain(tmp_path, request):
    chain = Chain(tmp_path)
    chain.plan = plan_for_exit(start=getattr(request, "param", FRIDAY))
    with chain.client:
        chain.now = chain.now.replace(hour=10)
        chain.activate()
        chain.now = chain.now.replace(hour=16)
        with chain.plans._unit_of_work() as work:
            for previous, day in zip((FRIDAY - timedelta(days=1), FRIDAY, TUESDAY),
                                     SESSIONS, strict=True):
                work.daily.session.add(TradingCalendar(
                    exchange=chain.plan.market, cal_date=day, is_open=True,
                    previous_trade_date=previous,
                ))
            work.commit()
        chain.position(core=800)
        yield chain


def test_exclusive_window_contract_and_inclusive_activation():
    plan = plan_for_exit(start=TUESDAY)
    draft = UnifiedPlanDraft.from_executable(plan)
    assert draft.to_executable() == plan
    version = loop_version(plan=plan)
    assert [version.permits_date(d) for d in SESSIONS] == [False, True, True]
    single = plan.model_copy(update={"activation": dict(mode="TRADING_DAY", trading_day=TUESDAY)})
    assert [activation_is_eligible_on(single.activation, d) for d in SESSIONS] == [
        False, True, False]
    assert "execution_window" not in plan_for_exit(bounded=False).risk_branches[0].model_dump()
    bad = unified_payload()
    bad["risk_branches"][0]["execution_window"] = WINDOW
    for model in (UnifiedTradePlan, UnifiedPlanDraft):
        with pytest.raises(ValidationError, match="only severe"):
            model.model_validate(bad)


def test_unfilled_exit_expires_at_close_and_fresh_close_starts_new_cause(exit_chain):
    chain = exit_chain
    first = chain.evaluate(series=chain.series(), official=FRIDAY)
    assert first.event_ids == ()
    assert first.snapshot["risks"][0]["earliest_execution_date"] == str(TUESDAY)
    chain.now = datetime.combine(TUESDAY, time(14, 59, 59), SH)
    ready = chain.evaluate(series=chain.series(), price=3990)
    action = ready.snapshot["risk_action"]
    assert (action["core_qty"], action["tactical_qty"]) == (800, 0)
    assert len(ready.event_ids) == 1
    with chain.plans._unit_of_work() as work:
        event = work.alerts.get(UUID(ready.event_ids[0]))
        assert daily_delivery_allowed(work.daily.session, event, chain.now)
        chain.now += timedelta(seconds=1)
        assert not daily_delivery_allowed(work.daily.session, event, chain.now)
    chain.simulate(action, 800, status=409)
    expired = chain.evaluate()
    assert expired.event_ids == ()
    assert expired.snapshot["risks"][0]["status"] == "CLEAR"
    assert expired.snapshot["risks"][0]["blockers"] == [SEVERE_RISK_WINDOW_EXPIRED]
    assert expired.snapshot["risk_action"]["status"] == "NONE"
    chain.now = chain.now.replace(hour=16)
    again = chain.evaluate(series=chain.series(TUESDAY), official=TUESDAY)
    risk = again.snapshot["risks"][0]
    assert (risk["status"], risk["confirmed_trade_date"], risk["earliest_execution_date"]) == (
        "CONFIRMED", str(TUESDAY), str(WEDNESDAY))
    assert risk["blockers"] == []
    chain.now = datetime.combine(WEDNESDAY, time(10), SH)
    second = chain.evaluate(series=chain.series(TUESDAY), price=3940)
    assert len(second.event_ids) == 1 and second.event_ids != ready.event_ids
    assert second.snapshot["inventory"]["core_qty"] == 800
    chain.simulate(action, 800, status=409)
    receipt = chain.simulate(second.snapshot["risk_action"], 800)
    assert receipt["side"] == "SELL" and receipt["inventory"]["totalQty"] == 0


def test_missed_session_never_carries_on_stale_history(exit_chain):
    chain = exit_chain
    chain.evaluate(series=chain.series(), official=FRIDAY)
    chain.now = datetime.combine(WEDNESDAY, time(10), SH)
    late = chain.evaluate(series=chain.series(), price=3900)
    assert late.event_ids == ()
    assert late.snapshot["risks"][0]["status"] == "CLEAR"
    assert late.snapshot["risk_action"]["core_qty"] == 0
    chain.now += timedelta(minutes=1)
    fresh = chain.evaluate(series=chain.series(TUESDAY, close=4000), price=3900)
    assert fresh.event_ids == () and fresh.snapshot["inventory"]["core_qty"] == 800


@pytest.mark.parametrize("exit_chain", [TUESDAY], indirect=True)
def test_pre_effective_close_cannot_grant_exit(exit_chain):
    chain = exit_chain
    chain.now = datetime.combine(TUESDAY, time(10), SH)
    result = chain.evaluate(series=chain.series(), price=3900)
    assert result.event_ids == ()
    assert result.snapshot["risks"][0]["status"] == "CLEAR"


def test_missing_exchange_day_never_shifts_the_sale_to_a_later_open_day(exit_chain):
    from trade_plan_monitor.market_data.models import TradingDay
    from trade_plan_monitor.runtime.daily_service import DailyRuntimeInputs

    chain = exit_chain
    # The Wednesday calendar entry proves Tuesday was open despite the missing row.
    calendar = (TradingDay(exchange=chain.plan.market, cal_date=WEDNESDAY,
                           is_open=True, previous_trade_date=TUESDAY),)
    inputs = DailyRuntimeInputs(
        evaluated_at=chain.now, official_trade_date=FRIDAY, series=chain.series(),
        session_dates=(FRIDAY, WEDNESDAY), trading_calendar=calendar, quote=None,
        suspended_dates=(), data_blockers=())
    first = chain.runtime.run_inputs(plan=chain.plan, inputs=inputs)
    risk = first.snapshot["risks"][0]
    assert risk["earliest_execution_date"] is None
    assert risk["blockers"] == ["TRADING_CALENDAR_MISSING"]
    chain.now = datetime.combine(WEDNESDAY, time(10), SH)
    late = chain.runtime.run_inputs(
        plan=chain.plan, inputs=inputs.model_copy(update={"evaluated_at": chain.now}))
    assert late.snapshot["risks"][0]["status"] == "CLEAR"
    assert late.snapshot["risk_action"]["status"] == "NONE"


@pytest.mark.parametrize("bounded", [True, False])
def test_missing_calendar_lunch_and_legacy_latching(bounded, tmp_path):
    plan = plan_for_exit(bounded=bounded)
    branch = plan.risk_branches[0]
    series = Chain(tmp_path).series()
    evidence = evaluate_unified_condition(branch.condition, series)
    common = dict(basis_id=series.basis_id, suspended_dates=(), facts=())
    risks = advance_daily_risks(
        plan, previous=(), close_date=FRIDAY, close_fen=3970, session_dates=(FRIDAY,),
        severe_evidence=evidence, **common)
    assert risks[0]["blockers"] == ["TRADING_CALENDAR_MISSING"]
    risks = advance_daily_risks(
        plan, previous=risks, close_date=None, close_fen=None, session_dates=SESSIONS,
        evaluated_at=datetime.combine(TUESDAY, time(10), SH), **common)
    assert DailyRiskState.model_validate(risks[0]).earliest_execution_date == TUESDAY
    assert _risk_policy_values_match(plan, branch, risks[0])
    assert not _risk_policy_values_match(
        plan, branch, {**risks[0], "execution_window": None if bounded else WINDOW})
    for day, clock in [(TUESDAY, time(12)), (TUESDAY, time(15)), (WEDNESDAY, time(10))]:
        action = risk_execution(
            risks, plan=plan, evaluated_at=datetime.combine(day, clock, SH), tradable=True,
            inventory=dict(known=True, core_qty=800, tactical_qty=0,
                           sellable_core=800, sellable_tactical=0),
        )
        assert action["core_qty"] == (0 if bounded else 800)
