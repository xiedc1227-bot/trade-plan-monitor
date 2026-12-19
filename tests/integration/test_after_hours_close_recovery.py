"""Offline startup and risk replay against an isolated, reviewed close-only plan."""

import asyncio
from datetime import date, datetime, time
from itertools import pairwise
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from sqlalchemy import event
from tests.integration.test_close_overview_projection import _seed_blocked_head, _state, at
from tests.integration.test_current_plan_api import coverage_review_payload, review_payload
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate

from trade_plan_monitor.decision.daily_risk import advance_daily_risks
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.runtime.daily_service import (
    DailyRuntimeEvaluationService,
    DailyRuntimeInputs,
)
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline
from trade_plan_monitor.runtime.scheduler import DeadlineKind, MarketDeadline

ACTIVATION_DAY = date(2026, 12, 16)
NEXT_DAY = date(2026, 12, 17)
SESSIONS = tuple(date(2026, 12, day) for day in (9, 10, 11, 14, 15, 16, 17, 18))


@pytest.fixture
def activated(tmp_path, request):
    chain = Chain(tmp_path)
    extraction = simulate(candidate(), SOURCE)
    chain.plan = extraction.draft.to_executable()
    chain.now = datetime.combine(ACTIVATION_DAY, getattr(request, "param", time(19)), SH)
    with chain.client:
        with chain.plans._unit_of_work() as work:
            work.references.upsert_trading_days(tuple(
                TradingDay(exchange=chain.plan.market, cal_date=day, is_open=True,
                           previous_trade_date=previous)
                for previous, day in pairwise(SESSIONS)
            ))
            work.commit()
        chain.position(core=700, tactical=200)
        chain.client.portal.call(
            chain.app.state.plan_operation_service.record_plan_extraction, extraction
        )
        saved = chain.post("plan-drafts", {
            "planJson": daily_draft_json(extraction.draft),
            "sourceText": SOURCE,
            "dailyMapping": extraction.daily_mapping.model_dump(mode="json"),
            "extractionId": str(extraction.request_id),
            "expectedRevision": 0,
        })
        reviewed = chain.post(
            "plan-review-confirmations", coverage_review_payload(chain.client, saved)
        )
        chain.post("plan-activations", review_payload(
            saved, reviewId=reviewed["reviewId"], reviewRevision=reviewed["revision"],
        ))
        assert _state(chain)[0].activated_at == chain.now
        yield chain


@pytest.mark.parametrize(("activated", "restart", "eligible"), [
    (time(19), at(16, 19, 5), False),
    (time(19), at(17, 14, 59), False),
    (time(19), at(17, 15, 19), False),
    (time(19), at(17, 15, 20), True),
    (time(15), at(16, 15, 20), True),
    (time(15, 0, 0, 1), at(16, 15, 20), False),
], indirect=["activated"])
def test_startup_only_schedules_eligible_closes(activated, restart, eligible):
    chain = activated
    chain.now = restart
    pipeline = object.__new__(ProductionMonitorPipeline)
    pipeline._work = chain.plans._unit_of_work
    pipeline._clock = SimpleNamespace(now=lambda: chain.now)
    run = AsyncMock()
    pipeline.daily_evaluations = SimpleNamespace(run_target=run)
    before = _state(chain)
    assert before[3] is None
    writes = []

    def record(_conn, _cursor, sql, _params, _context, _many):
        if sql.lstrip().split()[0].upper() in {"UPDATE", "INSERT", "DELETE", "REPLACE"}:
            writes.append(sql)

    engine = pipeline._work()._session_factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)
    try:
        asyncio.run(pipeline._recover_daily_closes(restart.date()))
    finally:
        event.remove(engine, "before_cursor_execute", record)
    if eligible:
        run.assert_awaited_once()
        assert run.await_args.kwargs["plan"] == chain.plan
        assert run.await_args.kwargs["evaluated_at"] == restart
        assert run.await_args.kwargs["expected_activation_revision"] == before[0].revision
    else:
        run.assert_not_called()
    assert writes == []
    assert _state(chain) == before


@pytest.mark.parametrize(("wake", "locked"), [
    (at(17, 9, 35), False), (at(17, 15), False), (at(18, 9, 35), True),
])
def test_minute_deadline_only_maintains_a_confirmed_exit(activated, wake, locked):
    chain = activated
    if locked:
        chain.now = at(17, 16)
        result = chain.runtime.run_inputs(
            plan=chain.plan, inputs=_replay_inputs(chain, 2700, closing_price=1124),
        )
        assert result.snapshot["risks"][0]["status"] == "CONFIRMED"
    chain.now = wake
    before = _state(chain)
    owner = object.__new__(ProductionMonitorPipeline)
    owner._work = chain.plans._unit_of_work
    owner._clock = SimpleNamespace(now=lambda: chain.now)
    owner.active_plans = lambda day: (chain.plan,)
    owner._cached_unified_minute = lambda *_: None
    owner._stock_certification_current = lambda: True
    owner._reference_key = object()
    owner._reference_dependency_key = lambda *_: owner._reference_key
    owner._recover_historical_closes = AsyncMock()
    owner._historical_blocked = set()
    owner._refresh_dashboard_indexes = AsyncMock()
    owner._synchronize_authorized_stock_recovery = lambda: None
    owner._next_deadline_due_at = lambda _: None
    owner._repair_detected_gaps = AsyncMock()
    owner.coordinator = SimpleNamespace(run_deadline=AsyncMock(return_value=()))
    deadline = MarketDeadline(
        kind=DeadlineKind.REALTIME_MINUTE, trade_date=wake.date(), bar_end=wake, due_at=wake,
    )
    assert asyncio.run(owner.run_deadline(deadline)) == ()
    if locked:
        owner.coordinator.run_deadline.assert_awaited_once_with(deadline)
    else:
        owner.coordinator.run_deadline.assert_not_called()
    assert _state(chain) == before


def test_explicit_pre_activation_target_stops_before_acquisition_or_publication(activated):
    chain = activated
    chain.now = at(17, 10)
    before = _state(chain)
    prepare, publish = AsyncMock(), AsyncMock()
    runtime = DailyRuntimeEvaluationService(
        chain.plans._unit_of_work, clock=lambda: chain.now,
        prepare_inputs=prepare, committed_event_publisher=publish,
    )
    result = asyncio.run(runtime.run_target(
        plan=chain.plan, evaluated_at=chain.now, official_trade_date=ACTIVATION_DAY,
        expected_activation_revision=before[0].revision,
    ))
    assert result is None
    prepare.assert_not_called()
    publish.assert_not_called()
    assert _state(chain) == before


def test_manual_reevaluation_cannot_reopen_a_pre_activation_failure(activated):
    chain = activated
    _seed_blocked_head(chain, day=ACTIVATION_DAY)
    chain.now = at(17, 10)
    before = _state(chain)
    assert asyncio.run(chain.runtime.reevaluate_version(before[0].plan_version_id)) is None
    assert _state(chain) == before


def _replay_inputs(chain, volume, *, closing_price=1600):
    # Day 16 breaches both the severe stop and the low-price reminder at 15:00.
    # Its volume still contributes to the day 17 baseline (4*1000 + 5000) / 5.
    days = SESSIONS[1:-1]
    bars = []
    for day in days:
        price = {ACTIVATION_DAY: 1124, NEXT_DAY: closing_price}.get(day, 1500)
        shares = {ACTIVATION_DAY: 5000, NEXT_DAY: volume}.get(day, 1000)
        bar = chain.series(day, close=price).bars[0]
        bars.append(bar.model_copy(update={
            "symbol": chain.plan.symbol, "adjustment_as_of": NEXT_DAY, "volume_shares": shares,
        }))
    series = chain.series(NEXT_DAY).model_copy(update={
        "symbol": chain.plan.symbol, "bars": tuple(bars), "session_dates": days,
    })
    with chain.plans._unit_of_work() as work:
        calendar = work.references.list_trading_days(chain.plan.market, days[0], SESSIONS[-1])
    return DailyRuntimeInputs(
        evaluated_at=chain.now, official_trade_date=NEXT_DAY, series=series,
        session_dates=SESSIONS[1:], suspended_dates=(), quote=None, data_blockers=(),
        trading_calendar=calendar,
    )


@pytest.mark.parametrize(("volume", "outcome"), [(2699, "UNSATISFIED"), (2700, "SATISFIED")])
def test_next_close_uses_earlier_volume_without_replaying_earlier_risk(activated, volume, outcome):
    chain = activated
    chain.now = at(17, 16)
    inputs = _replay_inputs(chain, volume)
    before = _state(chain)
    with patch("trade_plan_monitor.runtime.daily_service.advance_daily_risks",
               wraps=advance_daily_risks) as advance:
        result = chain.runtime.run_inputs(plan=chain.plan, inputs=inputs)
    snapshot = result.snapshot
    assert snapshot["signals"] == []
    assert snapshot["risk_action"]["status"] == "NONE"
    risk, = snapshot["risks"]
    assert risk["status"] == "CLEAR" and not risk["evidence_ids"]
    assert not risk.get("confirmed_trade_date") and not risk.get("blockers")
    low, breakout = snapshot["alerts"]
    assert low["outcome"] == "UNSATISFIED" and breakout["outcome"] == outcome
    assert low["confirmed_trade_date"] == breakout["confirmed_trade_date"] == str(NEXT_DAY)
    after = _state(chain)
    assert after[:3] == before[:3]
    assert after[2]["total_qty"] == 900
    assert after[2]["sellable_core"] == 700 and after[2]["sellable_tactical"] == 200
    assert after[3]["payload"]["official_trade_date"] == str(NEXT_DAY)
    assert len(result.event_ids) == (1 if outcome == "SATISFIED" else 0)
    with chain.plans._unit_of_work() as work:
        for event_id in result.event_ids:
            alert = work.alerts.get(UUID(event_id))
            assert alert.signal_type == "REMINDER" and alert.quantity is None
            assert alert.rule_id == chain.plan.alert_rules[1].rule_id
            assert alert.confirmed_trade_date == NEXT_DAY
    repeat = chain.runtime.run_inputs(plan=chain.plan, inputs=inputs)
    assert repeat.event_ids == ()
    assert _state(chain)[4] == after[4]
    assert [call.kwargs["close_date"] for call in advance.call_args_list] == [NEXT_DAY]


def test_first_eligible_breach_retains_its_own_next_session_exit(activated):
    chain = activated
    chain.now = at(17, 16)
    inputs = _replay_inputs(chain, 2700, closing_price=1124)
    before = _state(chain)
    result = chain.runtime.run_inputs(plan=chain.plan, inputs=inputs)
    risk, = result.snapshot["risks"]
    assert risk["status"] == "CONFIRMED"
    assert risk["confirmed_trade_date"] == str(NEXT_DAY)
    assert risk["earliest_execution_date"] == str(SESSIONS[-1])
    assert result.snapshot["risk_action"]["status"] == "WAITING"
    event_id, = result.event_ids
    with chain.plans._unit_of_work() as work:
        alert = work.alerts.get(UUID(event_id))
        assert alert.signal_type == "REMINDER" and alert.quantity is None
        assert alert.rule_id == chain.plan.alert_rules[0].rule_id
        assert alert.confirmed_trade_date == NEXT_DAY
    assert _state(chain)[:3] == before[:3]
