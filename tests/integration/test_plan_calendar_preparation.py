"""Use a saved, inactive Shenzhen draft with only Shanghai's calendar in storage."""

from datetime import timedelta
from uuid import uuid4

import pytest
from tests.integration.test_daily_plan_chain import FRIDAY, Chain

from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.state.daily_accounting import DailyAccounting

ROUTE = "plan-calendar-preparations"
SYMBOL = "000555.SZ"


def days(exchange="SZSE"):
    # A synthetic Friday followed by a three-day closure.
    return tuple(
        TradingDay(
            exchange=exchange,
            cal_date=FRIDAY + timedelta(days=offset),
            previous_trade_date=FRIDAY + timedelta(days=previous),
            is_open=is_open,
        )
        for offset, previous, is_open in [
            (-1, -2, True),
            (0, -1, True),
            (1, 0, False),
            (2, 0, False),
            (3, 0, False),
            (4, 0, True),
            (5, 4, True),
        ]
    )


@pytest.fixture
def draft(tmp_path):
    chain = Chain(tmp_path)
    chain.plan = chain.plan.model_copy(update={"symbol": SYMBOL, "market": "SZSE"})
    with chain.client:
        chain.activate(review=False)
        with chain.plans._unit_of_work() as work:
            work.references.upsert_trading_days(days("SSE"))
            work.commit()
        yield chain


def prepare(chain, **kwargs):
    return chain.post(
        ROUTE,
        {"planVersionId": chain.version["id"], "contentHash": chain.version["contentHash"]},
        **kwargs,
    )


def provider(chain, rows, *, current=lambda: True):
    calls = []

    async def load(exchange, start, end):
        from trade_plan_monitor.runtime.plan_calendar import CalendarBatch

        calls.append((exchange, start, end))
        if callable(rows):
            return CalendarBatch(tuple(rows()), current)
        return CalendarBatch(tuple(rows), current)

    chain.app.state.runtime_lifecycle.load_plan_calendar = load
    return calls


def assert_unchanged(chain, *, no_shenzhen=True):
    with chain.plans._unit_of_work() as work:
        assert work.references.list_trading_days(
            "SSE", FRIDAY - timedelta(days=1), FRIDAY + timedelta(days=5)
        ) == days("SSE")
        if no_shenzhen:
            assert not work.references.list_trading_days(
                "SZSE", FRIDAY - timedelta(days=32), FRIDAY + timedelta(days=32)
            )
        detail = work.plans.get_version_details(chain.version["id"])
        assert detail.status == "DRAFT" and not detail.review_confirmed_at
        assert work.plans.get_active(SYMBOL) is None
        assert not DailyAccounting(work.daily).snapshot(SYMBOL, FRIDAY)["known"]


def test_calendar_before_position_and_before_activation(draft):
    calls = provider(draft, days())
    receipt = prepare(draft, key="calendar-initial-load")
    assert receipt == {
        "planVersionId": draft.version["id"],
        "symbol": SYMBOL,
        "exchange": "SZSE",
        "asOf": "2026-09-18",
        "previousOpen": "2026-09-17",
        "firstOpen": "2026-09-18",
        "nextOpen": "2026-09-22",
        "source": "PROVIDER",
    }
    assert prepare(draft, key="calendar-initial-load") == receipt
    assert prepare(draft) == {**receipt, "source": "CACHE"}
    assert calls == [("SZSE", FRIDAY - timedelta(days=32), FRIDAY + timedelta(days=32))]
    assert_unchanged(draft, no_shenzhen=False)
    draft.position(core=700)
    with draft.plans._unit_of_work() as work:
        current = DailyAccounting(work.daily).snapshot(SYMBOL, FRIDAY)
        assert current["core_qty"] == current["sellable_core"] == 700
        assert work.plans.get_version_details(draft.version["id"]).status == "DRAFT"


def test_no_provider_does_not_guess_or_initialize(draft):
    issue = draft.post(
        "simulation-position-confirmations",
        {"symbol": SYMBOL, "coreQty": 700, "tacticalQty": 0, "expectedRevision": 0},
        status=422,
    )
    assert issue["error"]["code"] == "VALIDATION_ERROR"
    assert issue["error"]["details"][0]["code"] == "TRADING_CALENDAR_MISSING"
    assert prepare(draft, status=503)["error"]["details"][0]["code"] == "PLAN_CALENDAR_UNAVAILABLE"
    assert_unchanged(draft)


def test_closed_day_uses_exchange_sessions_not_weekdays(draft):
    draft.now += timedelta(days=1)
    provider(draft, reversed(days()))
    response = prepare(draft)
    assert response["previousOpen"] == str(FRIDAY)
    assert response["firstOpen"] == "2026-09-22" and response["nextOpen"] == "2026-09-23"
    assert_unchanged(draft, no_shenzhen=False)


def test_only_saved_version_may_choose_market(draft):
    calls = provider(draft, days())
    command = {"planVersionId": draft.version["id"], "contentHash": draft.version["contentHash"]}
    draft.post(ROUTE, {**command, "exchange": "SSE"}, status=422)
    draft.post(ROUTE, {**command, "planVersionId": str(uuid4())}, status=404)
    error = draft.post(ROUTE, {**command, "contentHash": "b" * 64}, status=409)
    assert error["error"]["details"][0]["code"] == "PLAN_CALENDAR_STALE"
    assert not calls
    assert_unchanged(draft)


@pytest.mark.parametrize(
    "invalid",
    [
        (),
        days("SSE"),
        days()[:3] + days()[4:],
        days()[:-2],
        days() + days()[:1],
        (
            *days()[:5],
            days()[5].model_copy(update={"previous_trade_date": FRIDAY - timedelta(days=1)}),
        ),
    ],
)
def test_unverified_data_is_never_written(draft, invalid):
    provider(draft, invalid)
    assert prepare(draft, status=503)["error"]["details"][0]["code"] == "PLAN_CALENDAR_UNAVAILABLE"
    assert_unchanged(draft)


def test_calendar_refresh_never_rewrites_conflicting_history(draft):
    original = days()[1].model_copy(update={"is_open": False})
    with draft.plans._unit_of_work() as work:
        work.references.upsert_trading_days([original])
        work.commit()
    provider(draft, days())
    assert prepare(draft, status=409)["error"]["details"][0]["code"] == "PLAN_CALENDAR_CONFLICT"
    with draft.plans._unit_of_work() as work:
        assert work.references.list_trading_days("SZSE", FRIDAY, FRIDAY + timedelta(days=5)) == (
            original,
        )


def test_date_changed_during_io(draft):
    def after_midnight():
        draft.now += timedelta(days=1)
        return days()

    provider(draft, after_midnight)
    assert prepare(draft, status=409)["error"]["details"][0]["code"] == "PLAN_CALENDAR_STALE"
    assert_unchanged(draft)


def test_runtime_restarted_during_io(draft):
    provider(draft, days(), current=lambda: False)
    prepare(draft, status=503)
    assert_unchanged(draft)


def test_shanghai_update_revokes_old_proofs_and_only_merges_after_commit():
    from threading import Event, Lock

    from trade_plan_monitor.runtime.production import ProductionMonitorPipeline

    pipe = object.__new__(ProductionMonitorPipeline)
    pipe._calendar_epoch_lock = Lock()
    pipe._calendar_write_lock = Lock()
    pipe._calendar_epoch = 2
    pipe._calendar_revoked = old = Event()
    outside = FRIDAY - timedelta(days=200)
    pipe._calendar = {outside: False}
    with pipe._publish_calendar(days(), extend=True):
        assert not old.is_set()
    assert pipe._calendar_epoch == 2 and pipe._calendar == {outside: False}
    with pipe._publish_calendar(days("SSE"), extend=True):
        assert old.is_set() and pipe._calendar_epoch == 3
        assert pipe._calendar == {outside: False}
        from trade_plan_monitor.runtime.plan_calendar import CalendarBusy

        with pytest.raises(CalendarBusy), pipe._publish_calendar(days("SSE"), extend=True):
            pytest.fail("a second calendar writer cannot bypass a pending update")
    assert not pipe._calendar_revoked.is_set()
    assert pipe._calendar[FRIDAY] and not pipe._calendar[outside]
    with pytest.raises(RuntimeError, match="rollback"):
        with pipe._publish_calendar(days("SSE"), extend=False):
            raise RuntimeError("rollback")
    assert pipe._calendar_revoked.is_set() and outside in pipe._calendar


def test_duplicate_preparations_serialize_and_recheck_cache(draft):
    import asyncio

    from trade_plan_monitor.runtime.plan_calendar import CalendarBatch
    from trade_plan_monitor.web.routers.daily_plans import PlanCalendarCommand
    from trade_plan_monitor.web.schemas import MutationContext

    calls = []
    command = PlanCalendarCommand(
        plan_version_id=draft.version["id"], content_hash=draft.version["contentHash"]
    )

    async def load(exchange, start, end):
        calls.append(exchange)
        await asyncio.sleep(0)
        return CalendarBatch(days(), lambda: True)

    async def submit(key):
        context = MutationContext(idempotency_key=key, request_id=uuid4().hex)
        return await draft.plans.prepare_plan_calendar(command=command, context=context, load=load)

    async def run():
        return await asyncio.gather(
            submit("calendar-one"), submit("calendar-one"), submit("calendar-two")
        )

    first, same, cached = draft.client.portal.call(run)
    assert calls == ["SZSE"] and first == same
    assert first.source == "PROVIDER" and cached.source == "CACHE"
    assert_unchanged(draft, no_shenzhen=False)


def test_active_version_is_not_a_calendar_preparation_target(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        chain.activate()
        calls = provider(chain, days("SSE"))
        result = prepare(chain, status=409)
        assert result["error"]["details"][0]["code"] == "PLAN_CALENDAR_STALE"
        assert not calls


def test_revoked_immediately_before_commit_rolls_back(draft):
    ownership = iter([True, False])
    provider(draft, days(), current=lambda: next(ownership))
    prepare(draft, key="aborted-calendar", status=503)
    assert_unchanged(draft)
    provider(draft, days())
    assert prepare(draft, key="aborted-calendar")["source"] == "PROVIDER"


def test_provider_error_is_redacted_and_retryable(draft):
    def failed():
        raise RuntimeError("secret_provider_detail")

    provider(draft, failed)
    error = prepare(draft, key="provider-down", status=503)
    assert "secret_provider_detail" not in str(error)
    assert_unchanged(draft)
    provider(draft, days())
    assert prepare(draft, key="provider-down")["source"] == "PROVIDER"


def test_real_pipeline_uses_scoped_provider_and_rechecks_runtime_ownership():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import Mock

    from trade_plan_monitor.runtime.production import ProductionMonitorPipeline

    observed = []

    async def request(operation, call, *, work_key, priority):
        observed.append((operation.name, work_key))
        return call()

    source = Mock()
    source.historical_trading_calendar_for_exchange.return_value = days()
    pipe = SimpleNamespace(
        _decision_commit_current=Mock(return_value=True),
        provider=source,
        _controller=SimpleNamespace(execute=request),
    )
    start, end = FRIDAY - timedelta(days=32), FRIDAY + timedelta(days=32)
    batch = asyncio.run(ProductionMonitorPipeline.load_plan_calendar(pipe, "SZSE", start, end))
    source.historical_trading_calendar_for_exchange.assert_called_once_with("SZSE", start, end)
    assert len(observed) == 1 and observed[0][0] == "TRADING_CALENDAR"
    assert batch.rows == days() and batch.current()
    pipe._decision_commit_current.return_value = False
    assert not batch.current()
    assert (
        asyncio.run(ProductionMonitorPipeline.load_plan_calendar(pipe, "SZSE", start, end)) is None
    )
    assert len(observed) == 1


def test_production_composition_without_active_shenzhen_plan(tmp_path, monkeypatch):
    """Use real startup, SDK adapter, request control and database, with an offline SDK."""
    from test_live_pipeline_acceptance import NOW
    from test_production_certification_gate import _composition

    from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle

    composition, sdk, _ = _composition(tmp_path, monkeypatch, active_plan=False)
    chain = Chain(tmp_path)
    chain.now = NOW
    chain.plans = PersistentPlanWebLifecycle(
        database_path=tmp_path / "monitor.sqlite3", clock=lambda: NOW
    )
    chain.plan = chain.plan.model_copy(update={"symbol": SYMBOL, "market": "SZSE"})
    with chain.client:
        chain.activate(review=False)
        # Do not launch the background supervisor. Dispatch the real preparation on its loop.
        chain.client.portal.call(composition._runtime.start)
        try:
            chain.app.state.runtime_lifecycle.load_plan_calendar = composition.load_plan_calendar
            baseline = len(sdk.calls)
            response = prepare(chain)
            assert response["source"] == "PROVIDER" and response["exchange"] == "SZSE"
            assert prepare(chain)["source"] == "CACHE"
            assert [(name, body.get("exchange")) for name, body in sdk.calls[baseline:]] == [
                ("trade_cal", "SZSE")
            ]
            chain.position(core=700)
            with chain.plans._unit_of_work() as work:
                assert work.plans.get_active(SYMBOL) is None
                position = DailyAccounting(work.daily).snapshot(SYMBOL, NOW.date())
                assert position["total_qty"] == position["sellable_core"] == 700
        finally:
            chain.client.portal.call(composition.stop)
