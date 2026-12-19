"""After-hours activation must never turn historical display data into an evaluation."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from uuid import uuid4

import pytest
from sqlalchemy import event
from tests.integration.test_current_plan_api import coverage_review_payload, review_payload
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate

from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.domain.risk_scope import risk_identity
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.runtime.progress import RuntimeProgress
from trade_plan_monitor.runtime.status_authority import PlanReadAuthority, RuntimeReadAuthority
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.models import DailyBar as DailyBarRow
from trade_plan_monitor.web.errors import ApiError, ApiErrorCode
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=SH)


@pytest.fixture
def active(tmp_path):
    chain = Chain(tmp_path)
    extraction = simulate(candidate(), SOURCE)
    chain.plan = extraction.draft.to_executable()
    chain.now = at(16, 19)
    with chain.client:
        with chain.plans._unit_of_work() as work:
            work.references.upsert_trading_days(tuple(
                TradingDay(exchange=chain.plan.market, cal_date=date(2026, 12, day),
                           is_open=True, previous_trade_date=date(2026, 12, day - 1))
                for day in (15, 16, 17)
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
        chain.now += timedelta(seconds=15)
        yield chain


def _close(chain):
    # The price satisfies the synthetic severe exit and a reminder. Neither may fire.
    return DailyBar(
        symbol=chain.plan.symbol, trade_date=chain.now.date(), received_at=at(16, 15, 23),
        is_official=True, open_fen=1050, high_fen=1070, low_fen=990, close_fen=1000,
        volume_shares=600000, amount_yuan=Decimal("6100000"),
    )


def _state(chain):
    symbol = chain.plan.symbol
    with chain.plans._unit_of_work() as work:
        return (
            work.plans.get_active(symbol),
            work.plans.get_activation_state(symbol),
            DailyAccounting(work.daily).snapshot(symbol, chain.now.date()),
            work.daily.get("evaluation-head-" + symbol),
            work.events.current_sequence(),
        )


def _reader(chain, bar):
    with chain.plans._unit_of_work() as work:
        active = work.plans.get_active(chain.plan.symbol)
        detail = work.plans.get_version_details(active.plan_version_id)
    progress = RuntimeProgress(uuid4(), clock=lambda: chain.now, monotonic=lambda: 5.0)
    progress.complete_step(
        progress.begin_step(timeout_seconds=10), next_wake_at=chain.now + timedelta(seconds=30),
    )
    authority = RuntimeReadAuthority(
        token=progress.authority_token(), lifecycle="RUNNING", progress=progress.snapshot(),
        health=None, standby_reason="SESSION_CLOSED",
        plans=(PlanReadAuthority(
            symbol=chain.plan.symbol, plan_version_id=detail.id, plan_hash=detail.plan_hash,
            activation_revision=active.revision, plan_family="CONDITION_PLAN", display_close=bar,
        ),),
    )
    return RuntimeStatusReadService(
        chain.plans._unit_of_work()._session_factory, lambda: authority, clock=lambda: chain.now,
    )


@pytest.mark.parametrize("source", ["worker", "history"])
def test_after_hours_dashboard_and_detail_are_read_only_without_a_first_evaluation(active, source):
    bar = _close(active)
    if source == "history":
        with active.plans._unit_of_work() as work:
            work.history.upsert_daily_bars((bar,))
            work.commit()
    reader = _reader(active, bar if source == "worker" else None)
    before = _state(active)
    pointer, _, inventory, evaluation, sequence = before
    assert pointer.activated_at == at(16, 19) > bar.received_at
    assert inventory["total_qty"] == 900 and inventory["sellable_core"] == 700
    assert inventory["sellable_tactical"] == 200 and evaluation is None
    writes = []

    def record(_conn, _cursor, sql, _params, _context, _many):
        if sql.lstrip().split()[0].upper() in {"UPDATE", "INSERT", "DELETE", "REPLACE"}:
            writes.append(sql)

    engine = reader._sessions.kw["bind"]
    event.listen(engine, "before_cursor_execute", record)
    try:
        dashboard = active.client.portal.call(reader.get_dashboard)
        detail = active.client.portal.call(partial(reader.get_symbol, symbol=bar.symbol))
    finally:
        event.remove(engine, "before_cursor_execute", record)
        active.client.portal.call(reader.stop)

    assert writes == []
    assert _state(active) == before
    assert dashboard.sequence == detail.sequence == sequence
    assert dashboard.counts.actionable == dashboard.counts.risk == 0
    assert dashboard.runtime_status.reason_code == "SESSION_CLOSED"
    entry, = dashboard.symbols
    assert detail.summary == entry
    assert str(entry.plan_version_id) == pointer.plan_version_id
    assert entry.activation_revision == pointer.revision
    assert entry.current_actionable is False and entry.scope.read_only
    assert entry.availability == "UNAVAILABLE" and entry.projection_state == "WAITING"
    assert entry.reason_code == "AWAITING_FIRST_EVALUATION"
    assert entry.scope.required_target is None
    assert entry.scope.data_cutoff is None and entry.scope.progress.completed_count == 0
    assert "planRuntime" not in entry.model_dump(by_alias=True)
    overview = entry.close_overview
    assert overview.last_session == overview.latest_close.trade_date == bar.trade_date
    assert overview.latest_close.close_fen == 1000
    assert overview.latest_close.volume_shares == 600000
    assert overview.latest_close.received_at == bar.received_at
    assert overview.price_levels_fen == (1125, 1230, 1588)
    assert overview.next_judgment.close_at == at(17, 15)
    assert overview.next_judgment.attempt_at == at(17, 15, 20)
    assert overview.next_judgment.retry_times == (at(17, 16), at(17, 17))
    assert dashboard.runtime_status.next_wake_at != overview.next_judgment.attempt_at


def _seed_blocked_head(chain, *, day, confirmed=False):
    """Simulate a pre-upgrade head without replaying the historical close."""
    symbol = chain.plan.symbol
    with chain.plans._unit_of_work() as work:
        pointer = work.plans.get_active(symbol)
        detail = work.plans.get_version_details(pointer.plan_version_id)
        risks = []
        for branch in chain.plan.risk_branches:
            risk_id = daily_hash("daily-risk-obligation-v1",
                                 {"symbol": symbol, "kind": risk_identity(branch)})
            risk = dict(
                kind=branch.kind, status="CONFIRMED" if confirmed else "CLEAR",
                rule_id=getattr(branch, "rule_id", None), risk_id=risk_id,
                priority=2, target_core_qty=0, target_tactical_qty=0, involves_core=True,
                scope_evidence="synthetic", evidence_ids=[], blockers=[],
                confirmed_trade_date=day.isoformat() if confirmed else None,
                earliest_execution_date="2026-12-17" if confirmed else None,
            )
            row = work.daily.save(risk_id, kind="RISK", symbol=symbol, lineage=symbol,
                                  payload=risk, expected_revision=0)
            risks.append({**risk, "revision": row["revision"]})
        payload = dict(
            symbol=symbol, plan_version_id=detail.id, plan_hash=detail.plan_hash,
            content_hash=detail.content_hash, review_id=detail.review_id,
            activation_revision=pointer.revision, evaluated_at=chain.now.isoformat(),
            official_trade_date=day.isoformat(), daily_evidence=None, quote=None,
            inventory=DailyAccounting(work.daily).snapshot(symbol, chain.now.date()),
            fact_revisions=[], signals=[], alerts=[], risks=risks,
            risk_action=dict(status="WAITING" if confirmed else "NONE", core_qty=0,
                tactical_qty=0, unavailable_core_qty=0, unavailable_tactical_qty=0, blockers=[]),
            data_blockers=["DAILY_QFQ_PROVIDER_UNAVAILABLE"],
            next_action="WAIT_FOR_VERIFIED_INPUT_OR_NEXT_SESSION",
        )
        work.daily.save("evaluation-head-" + symbol, kind="EVALUATION", symbol=symbol,
                        lineage=symbol, payload=payload, expected_revision=0)
        work.commit()


@pytest.mark.parametrize("observed", [at(16, 20), at(17, 10)])
def test_pre_activation_head_is_not_a_cached_evaluation_or_a_required_target(active, observed):
    bar = _close(active)
    _seed_blocked_head(active, day=bar.trade_date)
    active.now = observed
    reader = _reader(active, bar)
    before = _state(active)
    try:
        dashboard = active.client.portal.call(reader.get_dashboard)
        readiness = active.client.portal.call(partial(
            reader.get_plan_readiness, version_id=before[0].plan_version_id,
        ))
        public = active.client.get("/api/v1/plan-runtime/" + bar.symbol).json()
    finally:
        active.client.portal.call(reader.stop)
    assert _state(active) == before
    assert dashboard.counts.stale == dashboard.counts.actionable == 0
    entry, = dashboard.symbols
    assert entry.reason_code == "AWAITING_FIRST_EVALUATION"
    assert entry.scope.required_target is None and entry.scope.read_only
    assert entry.close_overview.latest_close.close_fen == bar.close_fen
    assert entry.close_overview.next_judgment.attempt_at == at(17, 15, 20)
    assert len(readiness.rules) == 3
    assert all(rule.state == "AWAITING_FIRST_EVALUATION"
               and rule.facts.evaluated_at is None for rule in readiness.rules)
    assert public["status"] == "AWAITING_EVALUATION" and public["snapshot"] is None


@pytest.mark.parametrize("confirmed", [False, True])
def test_eligible_blocker_and_older_locked_risk_remain_visible(active, confirmed):
    if not confirmed:
        active.now = at(17, 16)
    _seed_blocked_head(active, day=active.now.date(), confirmed=confirmed)
    before = _state(active)
    reader = _reader(active, None)
    try:
        entry, = active.client.portal.call(reader.get_dashboard).symbols
        public = active.client.get("/api/v1/plan-runtime/" + active.plan.symbol).json()
    finally:
        active.client.portal.call(reader.stop)
    assert _state(active) == before
    assert entry.availability == "CACHED" and not entry.current_actionable
    assert entry.plan_runtime.data_blockers == ("DAILY_QFQ_PROVIDER_UNAVAILABLE",)
    assert public["snapshot"] is not None
    if confirmed:
        assert entry.plan_runtime.risks[0].status == "CONFIRMED"
        assert entry.plan_runtime.risk_action.status == "WAITING"
    else:
        assert entry.scope.required_target.trade_date == active.now.date()


def test_unconfirmed_or_future_quotes_cannot_displace_a_prior_official_close(active):
    bar = _close(active)
    previous = bar.model_copy(update={"trade_date": at(15, 15).date(), "received_at": at(15, 16)})
    with active.plans._unit_of_work() as work:
        work.history.upsert_daily_bars((previous,))
        work.commit()
    before = _state(active)
    for invalid in (
        None,
        bar.model_copy(update={"is_official": False}),
        bar.model_copy(update={"received_at": at(16, 14, 59)}),
        bar.model_copy(update={"received_at": at(16, 21)}),
        bar.model_copy(update={"symbol": "001235.SZ"}),
    ):
        reader = _reader(active, invalid)
        try:
            entry, = active.client.portal.call(reader.get_dashboard).symbols
        finally:
            active.client.portal.call(reader.stop)
        assert entry.close_overview.last_session == bar.trade_date
        assert entry.close_overview.latest_close.trade_date == previous.trade_date
        assert entry.close_overview.latest_close.received_at == previous.received_at
        assert entry.close_overview.next_judgment.attempt_at == at(17, 15, 20)
        assert entry.current_actionable is False
    assert _state(active) == before


def test_malformed_history_does_not_hide_the_plan_or_its_forecast(active):
    bar = _close(active)
    with active.plans._unit_of_work() as work:
        work.history.upsert_daily_bars((bar,))
        row = work.daily.session.get(DailyBarRow, (bar.symbol, bar.trade_date, True))
        row.received_at = "invalid timestamp"
        work.commit()
    before = _state(active)
    reader = _reader(active, None)
    try:
        entry, = active.client.portal.call(reader.get_dashboard).symbols
    finally:
        active.client.portal.call(reader.stop)
    assert entry.close_overview.latest_close is None
    assert entry.close_overview.next_judgment.attempt_at == at(17, 15, 20)
    assert entry.current_actionable is False
    assert _state(active) == before


def test_replaced_daily_owner_cannot_publish_a_close_schedule_for_mixed_rules(active):
    from tests.browser.plan_readiness_server import official_wait_plan

    old = _reader(active, _close(active))
    active.plan = official_wait_plan().model_copy(
        update={"plan_id": active.plan.plan_id, "symbol": active.plan.symbol},
    )
    active.activate(version=2, activation_revision=1)
    _seed_blocked_head(active, day=active.now.date())
    current = _reader(active, _close(active))
    try:
        with pytest.raises(ApiError) as error:
            active.client.portal.call(old.get_dashboard)
        assert error.value.code == ApiErrorCode.SERVICE_UNAVAILABLE
        entry, = active.client.portal.call(current.get_dashboard).symbols
    finally:
        active.client.portal.call(old.stop)
        active.client.portal.call(current.stop)
    assert str(entry.plan_version_id) == active.version["id"]
    assert entry.activation_revision == 2
    assert entry.close_overview is None and "closeOverview" not in entry.model_dump(by_alias=True)
    assert entry.availability == "CACHED"
    assert entry.plan_runtime.data_blockers == ("DAILY_QFQ_PROVIDER_UNAVAILABLE",)
    assert entry.current_actionable is False
