"""An already-started provider call must not erase a still-fresh market target."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from test_production_certification_gate import _composition

from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.health import RuntimeServiceStatus
from trade_plan_monitor.runtime.request_control import (
    RequestControlError,
    RequestControlErrorCode,
    TushareOperation,
)
from trade_plan_monitor.runtime.scheduler import (
    DeadlineKind,
    MarketDeadline,
    MarketDeadlineReviewError,
    MarketSessionScheduler,
)
from trade_plan_monitor.state.models import (
    AlertEvent,
    EvaluationResult,
    SymbolHealth,
    SymbolHealthProjection,
)


async def _until(predicate) -> None:
    async def poll() -> None:
        while not predicate():
            await asyncio.sleep(0.001)

    await asyncio.wait_for(poll(), timeout=5)


def _release_through(clock, final_due):
    """Allow real scheduler duties through the crossing trigger, then freeze time."""
    parked = asyncio.Event()

    async def sleep_until(deadline):
        clock.sleep_calls.append(deadline)
        if deadline <= final_due:
            assert len(clock.sleep_calls) <= 10, "scheduler failed to reach crossing trigger"
            clock.current = max(clock.current, deadline)
            await asyncio.sleep(0)
            return
        parked.set()
        await asyncio.Event().wait()

    clock.sleep_until = sleep_until
    return parked


def test_runtime_run_consumes_still_fresh_market_target_after_sdk_crosses_due(
    tmp_path, monkeypatch,
) -> None:
    async def scenario() -> None:
        composition, sdk, _ = _composition(
            tmp_path, monkeypatch, active_plan=True, include_index=False,
            stock_certification=True, persisted_calendar=True,
        )
        runtime = composition._runtime
        first_due = datetime(2026, 9, 8, 10, 4, 12, tzinfo=SHANGHAI)
        crossed_due = datetime(2026, 9, 8, 10, 5, 12, tzinfo=SHANGHAI)
        observed: list[tuple[MarketDeadline, object, object]] = []
        completed: list[MarketDeadline] = []
        crossed_in_sdk = False
        health_revision_after_first: int | None = None
        try:
            parked = _release_through(runtime._clock, first_due)
            original_minutes = sdk._stock_minutes

            def cross_due_in_started_sdk(name, kwargs):
                nonlocal crossed_in_sdk
                if (
                    name == "rt_min" and runtime._clock.now() == first_due
                    and not crossed_in_sdk
                ):
                    crossed_in_sdk = True
                    runtime._clock.current = crossed_due.replace(second=13)
                return original_minutes(name, kwargs)

            sdk._stock_minutes = cross_due_in_started_sdk
            original_run = runtime._run_deadline

            async def capture(deadline: MarketDeadline):
                nonlocal health_revision_after_first
                observed.append((deadline, runtime.health().runtime_generation,
                                 runtime._schedule_owner))
                result = await original_run(deadline)
                completed.append(deadline)
                if deadline.due_at == first_due:
                    state = runtime._liveness_owner
                    with state._session_factory() as session:
                        health_revision_after_first = session.scalar(
                            select(SymbolHealthProjection.revision)
                        )
                return result

            runtime._run_deadline = capture
            assert (await composition.start()).status is RuntimeServiceStatus.RUNNING
            generation = runtime.health().runtime_generation
            await _until(lambda: crossed_in_sdk and any(
                deadline.due_at == crossed_due for deadline in completed
            ) and parked.is_set())

            assert all(deadline.kind in {DeadlineKind.REALTIME_MINUTE, DeadlineKind.STOCK_RECOVERY}
                       for deadline, _, _ in observed)
            market = [deadline.due_at for deadline, _, _ in observed
                      if deadline.kind is DeadlineKind.REALTIME_MINUTE]
            assert market == [first_due + timedelta(minutes=offset) for offset in range(-3, 2)]
            assert runtime._clock.now() == crossed_due.replace(second=13)
            assert generation == runtime.health().runtime_generation
            assert all(item_generation == generation for _, item_generation, _ in observed)
            assert all(owner is composition._runner_task for _, _, owner in observed)

            state = runtime._liveness_owner
            with state._session_factory() as session:
                projection = session.scalar(select(SymbolHealthProjection))
                health = session.scalar(select(SymbolHealth))
                assert health_revision_after_first is not None
                assert projection is not None
                assert projection.revision > health_revision_after_first
                assert projection.runtime_generation == str(generation)
                assert health is not None and health.status == "GAPPED"
                assert "2026-09-08T10:04:00+08:00" in health.gap_json
                assert session.scalar(select(func.count()).select_from(EvaluationResult)) == 0
                assert session.scalar(select(func.count()).select_from(AlertEvent)) == 0
        finally:
            await composition.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "clock_after_handler",
    (
        datetime(2026, 9, 8, 10, 4, 11, tzinfo=SHANGHAI),
        datetime(2026, 9, 11, 10, 4, 13, tzinfo=SHANGHAI),
    ),
    ids=("clock-rollback", "beyond-two-day-review"),
)
def test_invalid_elapsed_review_stays_read_only_and_visible_without_runner_exit(
    tmp_path, monkeypatch, clock_after_handler: datetime,
) -> None:
    async def scenario() -> None:
        composition, _, _ = _composition(
            tmp_path, monkeypatch, active_plan=True, include_index=False,
            stock_certification=True, persisted_calendar=True,
        )
        runtime = composition._runtime
        first_due = datetime(2026, 9, 8, 10, 4, 12, tzinfo=SHANGHAI)
        _release_through(runtime._clock, first_due)
        original_run = runtime._run_deadline
        changed = False
        observed = []

        async def jump_after_handler(deadline: MarketDeadline):
            nonlocal changed
            observed.append((deadline, runtime.runtime_generation, runtime._schedule_owner))
            result = await original_run(deadline)
            if deadline.due_at == first_due:
                runtime._clock.current = clock_after_handler
                changed = True
            return result

        runtime._run_deadline = jump_after_handler
        try:
            assert (await composition.start()).status is RuntimeServiceStatus.RUNNING
            generation = runtime.runtime_generation
            await _until(lambda: changed)
            await _until(lambda: (
                composition._runner_task.done()
                or composition.health().status is RuntimeServiceStatus.DEGRADED
            ))
            health = composition.health()
            assert health.status is RuntimeServiceStatus.DEGRADED
            assert health.read_only is True
            assert health.degraded_reason == "MARKET_DEADLINE_REVIEW_UNAVAILABLE"
            assert health.next_poll_at is None
            assert health.next_retry_at is None
            assert not composition._runner_task.done()
            assert runtime._last_deadline_at == first_due
            assert runtime.runtime_generation == generation
            assert all(item_generation == generation and owner is composition._runner_task
                       for _, item_generation, owner in observed)
            assert [deadline.due_at for deadline, _, _ in observed
                    if deadline.kind is DeadlineKind.REALTIME_MINUTE] == [
                first_due + timedelta(minutes=offset) for offset in range(-3, 1)
            ]
            with runtime._liveness_owner._session_factory() as session:
                assert session.scalar(select(func.count()).select_from(AlertEvent)) == 0
                assert session.scalar(select(func.count()).select_from(EvaluationResult)) == 0
        finally:
            await composition.stop()

    asyncio.run(scenario())


def _interrupt_first_wait(runtime, *, wake_at, release_for=timedelta(0), on_deadline=None):
    """Run one synthetic duty, then return its following sleep at ``wake_at(first_due)``."""
    clock = runtime._clock
    state = SimpleNamespace(
        executed=[], rechecks=[], released=asyncio.Event(), parked=asyncio.Event(),
        clock=clock, woke=False, closed_before=None, maintenance_at=None,
    )
    runtime._scheduler = MarketSessionScheduler(
        clock=clock,
        is_open_on=lambda day: state.closed_before is None or day >= state.closed_before,
        next_stock_recovery_at=lambda: state.maintenance_at,
    )
    runtime._next_permission_maintenance_at = lambda: None

    async def run_deadline(deadline: MarketDeadline):
        await state.released.wait()
        state.executed.append(deadline)
        if on_deadline is not None:
            on_deadline(state, deadline)
        return ()

    def recheck(trade_date):
        state.rechecks.append((
            trade_date, runtime._status, runtime._read_only, runtime._accepting_work,
        ))

    async def sleep_until(deadline):
        clock.sleep_calls.append(deadline)
        if state.executed and not state.woke:
            state.woke = True
            # Isolate provider I/O; the real recheck and retry loop still run.
            capabilities = runtime._startup_result.capabilities
            runtime._probe_capabilities = lambda: capabilities
            runtime._can_schedule = lambda _: True
            runtime._refresh_references = lambda _: None
            runtime._recover_startup = recheck
            clock.current = wake_at(state.executed[0].due_at)
        elif not state.woke or deadline <= state.executed[0].due_at + release_for:
            clock.current = max(clock.current, deadline)
        else:
            state.parked.set()
            await asyncio.Event().wait()
        await asyncio.sleep(0)

    runtime._run_deadline = run_deadline
    clock.sleep_until = sleep_until
    return state


def _schedule_codes(caplog) -> list[str]:
    return [
        record.getMessage().split("code=")[1].split()[0] for record in caplog.records
        if record.getMessage().startswith("Runtime schedule state:")
    ]


def _run_interrupted(tmp_path, monkeypatch, caplog, check, **options) -> None:
    async def scenario() -> None:
        composition, _, _ = _composition(
            tmp_path, monkeypatch, active_plan=True, include_index=False,
            stock_certification=True, persisted_calendar=True,
        )
        runtime = composition._runtime
        state = _interrupt_first_wait(runtime, **options)
        try:
            assert (await composition.start()).status is RuntimeServiceStatus.RUNNING
            generation, owner = runtime.runtime_generation, runtime._schedule_owner
            state.released.set()
            await _until(lambda: (
                composition._runner_task.done() or state.parked.is_set()
                or runtime._degraded_reason == "MARKET_DEADLINE_REVIEW_UNAVAILABLE"
            ))
            assert not composition._runner_task.done()
            assert runtime.runtime_generation == generation
            assert runtime._schedule_owner is owner is composition._runner_task
            check(runtime, state)
        finally:
            if state.executed:
                runtime._clock.current = state.executed[0].due_at
            await composition.stop()

    with caplog.at_level(logging.INFO, logger="trade_plan_monitor.runtime.service"):
        asyncio.run(scenario())


def _assert_review_hold(runtime) -> None:
    assert runtime._status is RuntimeServiceStatus.DEGRADED
    assert runtime._degraded_reason == "MARKET_DEADLINE_REVIEW_UNAVAILABLE"
    assert runtime._read_only is True
    assert runtime._accepting_work is False
    assert runtime._next_poll_at is None and runtime._retry_at is None


def test_stale_schedule_wake_drops_old_deadline_and_recovers_once(
    tmp_path, monkeypatch, caplog,
) -> None:
    def check(runtime, state) -> None:
        first_due = state.executed[0].due_at
        assert [item.due_at for item in state.executed] == [
            first_due + timedelta(minutes=offset) for offset in (0, 11, 12)
        ]
        assert state.rechecks == [
            (first_due.date(), RuntimeServiceStatus.DEGRADED, True, False),
        ]
        assert runtime._status is RuntimeServiceStatus.RUNNING
        assert runtime._accepting_work is True and runtime._read_only is False
        assert runtime._last_deadline_at == first_due + timedelta(minutes=12)
        assert _schedule_codes(caplog) == [
            "SCHEDULE_WAKE_INTERRUPTED", "SCHEDULE_WAKE_RECOVERED",
        ]

    _run_interrupted(
        tmp_path, monkeypatch, caplog, check,
        wake_at=lambda first: first + timedelta(minutes=10, seconds=30),
        release_for=timedelta(minutes=12),
    )


@pytest.mark.parametrize(
    ("offset", "codes"),
    (
        (timedelta(hours=121), [
            "SCHEDULE_WAKE_INTERRUPTED", "MARKET_DEADLINE_REVIEW_UNAVAILABLE",
        ]),
        (timedelta(seconds=-1), ["MARKET_DEADLINE_REVIEW_UNAVAILABLE"]),
    ),
    ids=("beyond-120-hours", "clock-rollback"),
)
def test_unsafe_schedule_wake_holds_read_only_without_recheck(
    tmp_path, monkeypatch, caplog, offset, codes,
) -> None:
    def check(runtime, state) -> None:
        _assert_review_hold(runtime)
        assert len(state.executed) == 1
        assert state.rechecks == []
        assert runtime._last_deadline_at == state.executed[0].due_at
        assert _schedule_codes(caplog) == codes

    _run_interrupted(
        tmp_path, monkeypatch, caplog, check, wake_at=lambda first: first + offset,
    )


def test_sleep_beyond_120_hours_holds_before_future_holiday_deadline(
    tmp_path, monkeypatch, caplog,
) -> None:
    reopens_on = datetime(2026, 9, 21, tzinfo=SHANGHAI).date()

    def close_until_reopening(state, _deadline: MarketDeadline) -> None:
        state.closed_before = reopens_on

    def check(runtime, state) -> None:
        # The next duty is still ahead, so its due age cannot reveal the interruption.
        following = runtime._scheduler.next_deadline(after=runtime._last_deadline_at)
        assert following.due_at.date() == reopens_on
        assert runtime._clock.now() < following.due_at
        _assert_review_hold(runtime)
        assert len(state.executed) == 1
        assert state.rechecks == []
        assert runtime._last_deadline_at == state.executed[0].due_at
        assert _schedule_codes(caplog) == [
            "SCHEDULE_WAKE_INTERRUPTED", "MARKET_DEADLINE_REVIEW_UNAVAILABLE",
        ]

    _run_interrupted(
        tmp_path, monkeypatch, caplog, check,
        wake_at=lambda first: first + timedelta(hours=121),
        on_deadline=close_until_reopening,
    )


@pytest.mark.parametrize("jump_during_work", (False, True))
def test_maintenance_after_long_closure_bounds_review_without_moving_market_cursor(
    tmp_path, monkeypatch, caplog, jump_during_work: bool,
) -> None:
    maintenance_at = datetime(2026, 9, 11, 8, 0, tzinfo=SHANGHAI)

    def on_deadline(state, deadline: MarketDeadline) -> None:
        if deadline.kind is DeadlineKind.STOCK_RECOVERY:
            state.maintenance_at = None
            if jump_during_work:
                state.clock.current += timedelta(days=3)
        elif len(state.executed) == 1:
            state.closed_before = maintenance_at.date()
            state.maintenance_at = maintenance_at

    def check(runtime, state) -> None:
        first_due = state.executed[0].due_at
        assert [(item.kind, item.due_at) for item in state.executed] == [
            (DeadlineKind.REALTIME_MINUTE, first_due),
            (DeadlineKind.STOCK_RECOVERY, maintenance_at),
        ]
        assert state.rechecks == []
        assert runtime._last_deadline_at == first_due
        if jump_during_work:
            _assert_review_hold(runtime)
            assert _schedule_codes(caplog) == ["MARKET_DEADLINE_REVIEW_UNAVAILABLE"]
        else:
            assert runtime._status is RuntimeServiceStatus.RUNNING
            assert runtime._next_poll_at.date() == maintenance_at.date()
            assert _schedule_codes(caplog) == []

    _run_interrupted(
        tmp_path, monkeypatch, caplog, check,
        wake_at=lambda _: maintenance_at, on_deadline=on_deadline,
    )


def test_job_sleeps_through_all_closes_rechecks_only_once(tmp_path, monkeypatch):
    async def scenario():
        composition, _, _ = _composition(tmp_path, monkeypatch, active_plan=True,
            include_index=False, stock_certification=True, persisted_calendar=True)
        runtime = composition._runtime
        start = datetime(2026, 9, 8, 14, 59, 12, tzinfo=SHANGHAI)
        clock = runtime._clock
        runtime._scheduler = MarketSessionScheduler(clock=clock, is_open_on=lambda _: True)
        runtime._accepting_work = True
        runtime._status = RuntimeServiceStatus.RUNNING
        calls = []

        async def recheck():
            assert runtime._read_only and not runtime._accepting_work
            calls.append(clock.now())
            runtime._last_close_recheck = clock.now()
            runtime._accepting_work = True

        runtime._retry_degraded_startup = recheck
        clock.current = start.replace(hour=17, minute=5)
        await runtime._review_market_work(started=start, after=start)
        await runtime._review_market_work(started=clock.now(), after=start)
        assert calls == [clock.now()]
        assert runtime._last_deadline_at is None

        # Friday cursor on Sunday maintenance crossing midnight is not a multi-day job.
        friday = start.replace(day=11, hour=17)
        sunday = start.replace(day=13, hour=23, minute=59, second=59)
        clock.current = sunday + timedelta(seconds=2)
        await runtime._review_market_work(started=sunday, after=friday)
        assert len(calls) == 1

        async def jump(_):
            clock.current += timedelta(days=3)

        runtime._run_deadline = jump
        clock.current = start + timedelta(minutes=1)
        with pytest.raises(MarketDeadlineReviewError):
            await runtime._review_market_work(started=start, after=start)

    asyncio.run(scenario())


def test_recheck_revoked_while_recovering_preserves_blocked_health(tmp_path, monkeypatch):
    async def scenario():
        composition, _, _ = _composition(tmp_path, monkeypatch, active_plan=True,
            include_index=False, stock_certification=True, persisted_calendar=True)
        runtime = composition._runtime
        runtime._status = RuntimeServiceStatus.DEGRADED
        runtime._validate_configuration = lambda: None
        runtime._load_active_symbols = lambda: ()
        runtime._configuration_restart_required = lambda: False
        runtime._refresh_references = lambda _: None
        from trade_plan_monitor.runtime.service import ProviderCapabilities
        runtime._probe_capabilities = ProviderCapabilities

        def revoke(_):
            runtime._mark_configuration_restart_required()
            raise RequestControlError(RequestControlErrorCode.TIMEOUT,
                                      TushareOperation.TRADING_CALENDAR, attempts=1)

        runtime._recover_startup = revoke
        await runtime._recheck_degraded_startup()
        assert runtime._status is RuntimeServiceStatus.BLOCKED
        assert runtime._block_reason == "NEEDS_RESTART"
        assert runtime._degraded_reason is None and runtime._retry_at is None
        assert runtime._read_only and not runtime._accepting_work

    asyncio.run(scenario())
