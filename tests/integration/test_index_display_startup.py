"""Offline startup recovery for the last completed index display session."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import pytest
from tests.integration.test_index_final_bucket_recovery import (
    LAGGING_INDEX,
    SOURCE_IDENTITY,
    TRADE_DAY,
    _BoundaryProvider,
    _MutableClock,
    _target,
)

from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.market_index.provider import MarketIndexProviderBatch
from trade_plan_monitor.market_index.snapshots import MarketIndexSnapshotCoordinator
from trade_plan_monitor.market_index.turnover import (
    MARKET_TURNOVER_INDEX_CODES,
    build_market_turnover_summary,
)
from trade_plan_monitor.runtime.market_indexes import (
    ALWAYS_ON_INDEX_CODES,
    RuntimeMarketIndexService,
)
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline
from trade_plan_monitor.runtime.scheduler import DeadlineKind, MarketSessionScheduler
from trade_plan_monitor.runtime.service import RuntimeEvaluationService
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork


class _DisplayProvider(_BoundaryProvider):
    """Mirror the adapter's full current-day retention and per-content revisions."""

    async def acquire_index_data(self, **kwargs):
        kwargs["five_minute_bar_count"] = max(48, kwargs["five_minute_bar_count"])
        batch = await super().acquire_index_data(**kwargs)
        values = batch.model_dump()
        revision = 2 if self.mode == "LAG" else 3
        values["content_revision"] = revision
        for bar in values["five_minute_bars"] + values["official_daily_bars"]:
            bar["provider_revision"] = revision
        return MarketIndexProviderBatch.model_validate(values)


@pytest.fixture
def runtime(tmp_path):
    engine = create_sqlite_engine(tmp_path / "display.sqlite3")
    try:
        upgrade_database(engine)
        sessions = create_session_factory(engine)
        clock = _MutableClock(_target(19))
        provider = _DisplayProvider(clock.now())
        provider.mode = "COMPLETE"
        published = []

        def reopen():
            pipeline = object.__new__(ProductionMonitorPipeline)
            pipeline._clock = clock
            pipeline._work = lambda: SqlAlchemyUnitOfWork(sessions, clock=clock.now)
            pipeline.index_source_identity = SOURCE_IDENTITY
            pipeline.index_display_source_current = lambda: True
            pipeline._index_commit_current = lambda batch: True
            pipeline._controller = SimpleNamespace(
                cooldown_until=None,
                is_permission_blocked=lambda op: False,
            )
            pipeline._synchronize_authorized_stock_recovery = lambda: None
            pipeline.index_service = RuntimeMarketIndexService(
                MarketIndexSnapshotCoordinator(provider, clock=clock)
            )
            pipeline.evaluations = RuntimeEvaluationService(
                fetch_minutes=lambda *_: pytest.fail("stock request"),
                unit_of_work_factory=pipeline._work,
                context_builder=lambda *_: pytest.fail("plan evaluation"),
                committed_event_publisher=published.append,
                market_index_service=pipeline.index_service,
                index_commit_admission=pipeline._index_commit_current,
                index_source_identity=SOURCE_IDENTITY,
            )
            return pipeline

        yield reopen, clock, provider, published
    finally:
        engine.dispose()


def _seed(pipeline, *, tomorrow_open=False):
    with pipeline._work() as work:
        work.references.upsert_trading_days(
            [
                TradingDay(
                    exchange="SSE",
                    cal_date=TRADE_DAY + timedelta(days=i),
                    previous_trade_date=TRADE_DAY + timedelta(days=i - 1),
                    is_open=i <= 0 or tomorrow_open,
                )
                for i in (-1, 0, 1)
            ]
        )
        work.commit()


def _run(pipeline, clock, provider):
    scheduler = MarketSessionScheduler(
        clock=clock,
        is_open_on=lambda _: None,
        next_index_recovery_at=lambda: pipeline.index_service.next_recovery_due_at(now=clock.now()),
    )
    deadline = scheduler.next_deadline()
    assert deadline.kind is DeadlineKind.INDEX_RECOVERY
    clock.current = deadline.due_at
    provider.observed = clock.now()
    return asyncio.run(pipeline.run_deadline(deadline))


@pytest.mark.parametrize(
    "hour, next_day, tomorrow_open", [(19, 0, False), (11, 1, False), (8, 1, True)]
)
def test_missing_display_close_is_acquired_once_without_active_plans(
    runtime,
    hour,
    next_day,
    tomorrow_open,
):
    reopen, clock, provider, published = runtime
    clock.current = _target(hour) + timedelta(days=next_day)
    pipeline = reopen()
    _seed(pipeline, tomorrow_open=tomorrow_open)
    pipeline.restore_index_recoveries()
    assert provider.calls == []
    assert pipeline.index_service.next_recovery_due_at() == clock.now()
    batch = _run(pipeline, clock, provider)
    assert set(provider.calls) == {(code, _target(15)) for code in ALWAYS_ON_INDEX_CODES}
    assert len(provider.calls) == len(ALWAYS_ON_INDEX_CODES)
    assert batch.decision_cutoff == _target(15)
    assert all(snapshot.fact_requests == () for snapshot in batch.snapshots_by_index.values())
    turnover = build_market_turnover_summary(
        tuple(batch.snapshots_by_index[code] for code in MARKET_TURNOVER_INDEX_CODES)
    )
    assert turnover is not None and turnover.completed_bucket_at == _target(15)
    assert published
    assert pipeline.index_service.next_recovery_due_at() is None
    clock.current += timedelta(minutes=10)
    restored = reopen()
    restored.restore_index_recoveries()
    assert restored.index_service.next_recovery_due_at() is None
    assert len(restored.index_service.latest_snapshots()) == len(ALWAYS_ON_INDEX_CODES)


def test_regular_close_supersedes_queued_display_recovery(runtime):
    reopen, clock, provider, _ = runtime
    clock.current = _target(15, 15)
    pipeline = reopen()
    _seed(pipeline)
    pipeline.restore_index_recoveries()
    assert pipeline.index_service.next_recovery_due_at() == clock.now()
    provider.observed = clock.now()
    asyncio.run(
        pipeline.evaluations.run_official_close_batch(
            plans=(),
            trade_date=TRADE_DAY,
            evaluated_at=clock.now(),
            close_attempt=1,
        )
    )
    assert pipeline.index_service.next_recovery_due_at() is None
    assert len(provider.calls) == len(ALWAYS_ON_INDEX_CODES)


def test_revocation_during_fetch_does_not_publish_or_write(runtime):
    reopen, clock, provider, published = runtime
    pipeline = reopen()
    _seed(pipeline)
    pipeline.restore_index_recoveries()
    pipeline.index_display_source_current = lambda: not provider.calls
    assert _run(pipeline, clock, provider) is None
    assert provider.calls and not published
    restored = reopen()
    restored.restore_index_recoveries()
    assert not restored.index_service.latest_snapshots()


def test_transient_retries_only_the_missing_index_and_respects_the_bound(runtime):
    reopen, clock, provider, _ = runtime
    pipeline = reopen()
    _seed(pipeline)
    pipeline.restore_index_recoveries()
    provider.mode = "TIMEOUT"
    _run(pipeline, clock, provider)
    assert pipeline.index_service.next_recovery_due_at() > clock.now()
    provider.calls.clear()
    _run(pipeline, clock, provider)
    assert provider.calls == [(LAGGING_INDEX, _target(15))]
    assert pipeline.index_service.next_recovery_due_at() is None
    restored = reopen()
    restored.restore_index_recoveries()
    assert restored.index_service.next_recovery_due_at() is None


def test_older_incomplete_close_only_refreshes_that_index(runtime):
    reopen, clock, provider, _ = runtime
    pipeline = reopen()
    _seed(pipeline)
    provider.mode = "LAG"
    pipeline.restore_index_recoveries()
    _run(pipeline, clock, provider)
    assert pipeline.index_service.next_recovery_due_at() is None
    provider.calls.clear()
    clock.current += timedelta(minutes=10)
    provider.mode = "COMPLETE"
    restored = reopen()
    restored.restore_index_recoveries()
    _run(restored, clock, provider)
    assert provider.calls == [(LAGGING_INDEX, _target(15))]
    latest = restored.index_service.latest_snapshots()
    assert latest[LAGGING_INDEX].completed_bucket_at == _target(15)


@pytest.mark.parametrize("reason", ["changed", "denied", "expired", "opened"])
def test_queued_close_must_still_be_authorized_at_the_deadline(runtime, reason):
    reopen, clock, provider, published = runtime
    pipeline = reopen()
    _seed(pipeline, tomorrow_open=True)
    if reason == "opened":
        clock.current = _target(9, 29) + timedelta(days=1)
    pipeline.restore_index_recoveries()
    assert pipeline.index_service.next_recovery_due_at() == clock.now()
    if reason == "changed":
        pipeline.index_source_identity = "b" * 64
    elif reason == "denied":
        pipeline._controller.is_permission_blocked = lambda _op: True
        pipeline._controller.permission_retry_at = lambda _op: None
    elif reason == "expired":
        clock.current += timedelta(minutes=6)
        assert pipeline.index_service.next_recovery_due_at(now=clock.now()) is None
        return
    else:
        clock.current += timedelta(minutes=1)
    assert _run(pipeline, clock, provider) is None
    assert pipeline.index_service.next_recovery_due_at() is None
    assert provider.calls == published == []


def test_missing_previous_session_cannot_use_an_older_stored_trading_day(runtime):
    reopen, clock, provider, _ = runtime
    pipeline = reopen()
    clock.current = _target(11) + timedelta(days=1)
    with pipeline._work() as work:
        work.references.upsert_trading_days(
            [
                TradingDay(
                    exchange="SSE",
                    cal_date=TRADE_DAY + timedelta(days=i),
                    previous_trade_date=TRADE_DAY + timedelta(days=i - 1),
                    is_open=i < 0,
                )
                for i in (-1, 1)
            ]
        )
        work.commit()
    pipeline.restore_index_recoveries()
    assert pipeline.index_service.next_recovery_due_at() is None
    assert provider.calls == []


def test_unknown_calendar_trading_hours_and_revoked_source_do_not_acquire(runtime):
    reopen, clock, provider, _ = runtime
    pipeline = reopen()
    pipeline.restore_index_recoveries()
    assert pipeline.index_service.next_recovery_due_at() is None
    _seed(pipeline)
    for at in (_target(10), _target(12), _target(15) + timedelta(seconds=120)):
        clock.current = at
        pipeline.restore_index_recoveries()
        assert pipeline.index_service.next_recovery_due_at() is None
    clock.current = _target(19)
    pipeline.index_display_source_current = lambda: False
    pipeline.restore_index_recoveries()
    assert pipeline.index_service.next_recovery_due_at() is None
    assert provider.calls == []
