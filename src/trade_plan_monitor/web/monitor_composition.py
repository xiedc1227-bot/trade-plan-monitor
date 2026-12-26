"""Lazy production composition for the currently certified monitor boundary."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import sqlite3
import time as monotonic_time
from collections.abc import Awaitable, Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as wall_time
from pathlib import Path
from threading import Event, RLock
from typing import Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from anyio import to_thread
from sqlalchemy import Engine, and_, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.config import (
    ApplicationConfiguration,
    CacheConfiguration,
    ChartConfiguration,
    ResearchConfiguration,
    load_application_config,
)
from trade_plan_monitor.diagnostics.read_tracing import read_span, read_timed
from trade_plan_monitor.live_profiles import load_stock_certification
from trade_plan_monitor.market_data.models import (
    ProviderCapabilities,
    ProviderCapabilityStatus,
)
from trade_plan_monitor.market_data.sessions import SourceTimeLabel
from trade_plan_monitor.market_data.tushare import TushareMarketDataProvider
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.notifications.channels import InAppChannel
from trade_plan_monitor.notifications.current_delivery import CurrentDeliveryAdmission
from trade_plan_monitor.notifications.delivery_eligibility import DeliveryMetadataError
from trade_plan_monitor.notifications.dispatcher import (
    NotificationConfigurationSnapshot,
    NotificationDispatcher,
)
from trade_plan_monitor.notifications.external_admission import ExternalAdmission
from trade_plan_monitor.runtime.clock import Clock, SystemClock
from trade_plan_monitor.runtime.health import (
    DatabaseHealthSnapshot,
    DeliveryHealthSnapshot,
    ExecutorHealthSnapshot,
    ProviderHealthSnapshot,
    RuntimeHealthDetails,
    RuntimeHealthSnapshot,
    RuntimeResourceStatus,
    RuntimeServiceStatus,
)
from trade_plan_monitor.runtime.production import (
    ProductionMonitorPipeline,
    ProductionSemanticBindings,
    ReferenceDataUnavailableError,
    SemanticContractBinding,
)
from trade_plan_monitor.runtime.provider_contract import (
    import_index_semantic_contract,
    import_stock_semantic_contract,
    load_semantic_contract,
)
from trade_plan_monitor.runtime.request_control import (
    RequestControlError,
    TushareOperation,
    TushareRequestController,
    create_live_tushare_request_controller,
)
from trade_plan_monitor.runtime.scheduler import (
    DEFAULT_OFFICIAL_CLOSE_ATTEMPTS,
    DeadlineKind,
    MarketDeadline,
    MarketSessionScheduler,
)
from trade_plan_monitor.runtime.service import RuntimeLifecycleService
from trade_plan_monitor.runtime.status_authority import InAppServiceAuthority
from trade_plan_monitor.state.alert_invalidation_sweep import (
    MAX_SWEEP_BATCH,
    latest_alert_sequence,
    sweep_invalidated_alerts,
)
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.external_delivery_repository import ExternalStore
from trade_plan_monitor.state.interruption_review import (
    InterruptionReviewRequired,
    Review,
    ReviewConflict,
    admit_startup,
    confirm_review,
    preview_review,
)
from trade_plan_monitor.state.legacy_plan_invalidation import (
    LegacyMaintenanceUnavailable,
    LegacyPlanPreview,
)
from trade_plan_monitor.state.models import AlertEvent, DeliveryAttempt, PlanVersionStatus
from trade_plan_monitor.state.runtime_liveness import RuntimeLivenessRepository
from trade_plan_monitor.state.runtime_recovery import ProviderRecoveryRepository
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork
from trade_plan_monitor.web.alert_service import PersistentAlertOperationService
from trade_plan_monitor.web.backtest_pagination import BacktestApiCursorSigner
from trade_plan_monitor.web.cursor_keys import load_or_create_cursor_key
from trade_plan_monitor.web.manual_event_risk_service import (
    PersistentManualEventRiskOperationService,
)
from trade_plan_monitor.web.notification_service import NotificationService
from trade_plan_monitor.web.persistent_market_index_history import (
    PersistentMarketIndexHistorySource,
)
from trade_plan_monitor.web.persistent_monitor_read_service import PersistentMonitorReadService
from trade_plan_monitor.web.plan_service import _reject_incompatible_database
from trade_plan_monitor.web.position_service import PersistentPositionOperationService
from trade_plan_monitor.web.research_market_access import ResearchMarketAccess
from trade_plan_monitor.web.routers.market_indexes import SignedMarketIndexHistoryService
from trade_plan_monitor.web.websocket import CommittedMonitorEventStream

_RUNNER_SHUTDOWN_SECONDS = 5.0
_RUNTIME_RESTART_DELAYS_SECONDS = (1.0, 2.0, 4.0)
_ACTIVE_PLAN_READ_LIMIT = 11
_LOGGER = logging.getLogger(__name__)
_PROVIDER_CAPABILITIES = (
    "current_day_minutes",
    "daily_bars",
    "daily_limits",
    "realtime_minutes",
    "trading_calendar",
)
_RECOVERY_PROFILE = "tushare-live-v1"
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_STALE_HEARTBEAT = timedelta(seconds=90)
_CLOSE_AUDIT_GRACE = timedelta(minutes=5)
_CLOSE_AUDIT_RETRY = timedelta(minutes=5)


def _latest_close_audit_day(now: datetime) -> date:
    """Return the latest calendar day whose final close attempt and grace have passed."""
    local = now.astimezone(_SHANGHAI)
    due_at = datetime.combine(
        local.date(), DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[-1], _SHANGHAI,
    ) + _CLOSE_AUDIT_GRACE
    return local.date() if local >= due_at else local.date() - timedelta(days=1)


def _close_gap_message(coverage) -> str | None:
    """Describe one affected plan by closed categories and dates, never by identity."""
    groups = {
        "missing": coverage.missing,
        "incomplete": coverage.incomplete,
        "late": coverage.late,
        "unverified": coverage.unknown_calendar,
    }
    if not any(groups.values()):
        return None
    code = (
        "OFFICIAL_CLOSE_GAP"
        if coverage.missing or coverage.incomplete or coverage.late
        else "OFFICIAL_CLOSE_UNVERIFIED"
    )
    return f"code={code} " + " ".join(
        f"{name}={len(days)}[{','.join(day.isoformat() for day in days)}]"
        for name, days in groups.items()
    )


def _runtime_standby_reason(*, plans, pipeline, observed_at: datetime) -> str:
    """Describe idle session facts from the installed calendar without acquisition."""
    if not plans:
        return "NO_ACTIVE_PLANS"
    if pipeline is None:
        return "CALENDAR_UNKNOWN"
    from trade_plan_monitor.runtime.recovery_targets import RecoveryPhase, derive_recovery_target

    phase = derive_recovery_target(
        now=observed_at, is_open_on=pipeline.is_open_on,
    ).phase
    return {
        RecoveryPhase.PREOPEN: "BEFORE_FIRST_MINUTE",
        RecoveryPhase.LUNCH: "SESSION_BREAK",
        RecoveryPhase.AFTER_CLOSE: "SESSION_CLOSED",
        RecoveryPhase.CLOSED: "SESSION_CLOSED",
        RecoveryPhase.CALENDAR_UNKNOWN: "CALENDAR_UNKNOWN",
        RecoveryPhase.INTRADAY: "AWAITING_FIRST_EVALUATION",
    }[phase]


@dataclass
class _ProcessRuntimeBaseline:
    """Frozen provider configuration shared by every runtime in this process."""

    configuration: ApplicationConfiguration | None = None
    semantics_frozen: bool = False
    stock_semantic_revision: str | None = None
    index_semantic_revision: str | None = None
    revoked: Event = field(default_factory=Event)
    authority_lock: object = field(default_factory=RLock)
    authority_epoch: int = 0


def _provider_recovery_identity(endpoint: str) -> str:
    """Use the same effective endpoint as both live transport adapters."""

    return hashlib.sha256(
        f"{_RECOVERY_PROFILE}\0{endpoint}".encode()
    ).hexdigest()


class MonitorRuntime(Protocol):
    """Runtime surface owned by one monitor Web composition."""

    async def start(self) -> object: ...

    async def run(self) -> None: ...

    async def stop(self) -> None: ...

    def health(self) -> RuntimeHealthSnapshot: ...


class MonitorWebComposition:
    """Own one runtime loop and the services backed by its exact state boundary."""

    def __init__(
        self,
        *,
        runtime: MonitorRuntime,
        read_service: object,
        runtime_factory: Callable[[], MonitorRuntime] | None = None,
        restart_sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        websocket_service: object | None = None,
        position_service: object | None = None,
        manual_event_risk_service: object | None = None,
        alert_service: object | None = None,
        market_index_read_service: object | None = None,
        legacy_maintenance_factory: Callable[[], SqlAlchemyUnitOfWork] | None = None,
        daily_reevaluate=None,
        calendar_loader=None,
        buy_suspension_current=None,
        process_baseline: _ProcessRuntimeBaseline | None = None,
        research_sessions: sessionmaker[Session] | None = None,
        research_access_factory: Callable[[], ResearchMarketAccess] | None = None,
        external_notifications: NotificationService | None = None,
    ) -> None:
        self._process_baseline = process_baseline
        self._research_sessions = research_sessions
        self._research_access_factory = research_access_factory
        self.external_notifications = external_notifications
        self._validate_runtime(runtime)
        if runtime_factory is not None and not callable(runtime_factory):
            raise TypeError("runtime_factory must be callable")
        if not callable(restart_sleep):
            raise TypeError("restart_sleep must be callable")
        if read_service is None:
            raise TypeError("read_service is required")
        self._runtime = runtime
        self._candidate_runtime: MonitorRuntime | None = None
        self._runtime_factory = runtime_factory
        self._restart_sleep = restart_sleep
        self._read_service = read_service
        self._websocket_service = websocket_service
        self._position_service = position_service
        self._manual_event_risk_service = manual_event_risk_service
        self._alert_service = alert_service
        self._market_index_read_service = market_index_read_service
        self._legacy_maintenance_factory = legacy_maintenance_factory
        self._daily_reevaluate = daily_reevaluate
        self._calendar_loader = calendar_loader
        self._buy_suspension_current = buy_suspension_current
        self._maintenance_lock = asyncio.Lock()
        self._runner_task: asyncio.Task[None] | None = None
        self._start_lock = asyncio.Lock()
        self._runtime_stop_lock = asyncio.Lock()
        self._runtime_stopped = False
        self._last_runtime_health: RuntimeHealthSnapshot | None = None
        self._started = False
        self._stopping = False
        self._stopped = False
        self._runner_failed = False
        self._restart_pending = False
        self._restart_attempts = 0
        self._configuration_restart_required = False

    async def reevaluate_daily(self, version_id):
        if self._daily_reevaluate is not None:
            return await self._daily_reevaluate(version_id)

    async def load_plan_calendar(self, exchange, start, end):
        if self._stopping or self._stopped or self._calendar_loader is None:
            return None
        return await self._calendar_loader(exchange, start, end)

    def buy_suspension_current(self, work, plan, *, expected_revision=None):
        """Delegate under the caller's transaction to the presently owned runtime."""
        if self._stopping or self._stopped or not callable(self._buy_suspension_current):
            return False
        return self._buy_suspension_current(work, plan,
            expected_revision=expected_revision) is True

    @property
    def cache_configuration(self) -> CacheConfiguration | None:
        """Reuse the validated startup snapshot without rereading the configuration file."""
        if self._process_baseline is None or self._process_baseline.configuration is None:
            return None
        return self._process_baseline.configuration.cache

    @property
    def chart_configuration(self) -> ChartConfiguration | None:
        if self._process_baseline is None or self._process_baseline.configuration is None:
            return None
        return self._process_baseline.configuration.charts

    @property
    def research_configuration(self) -> ResearchConfiguration | None:
        if self._process_baseline is None or self._process_baseline.configuration is None:
            return None
        return self._process_baseline.configuration.research

    @property
    def research_sessions(self) -> sessionmaker[Session] | None:
        """Share the monitor's admitted engine and migration chain."""
        return self._research_sessions

    @property
    def research_market_access(self) -> ResearchMarketAccess | None:
        """Bind each new job to one generation, even while the monitor has no pipeline."""
        return self._research_access_factory() if self._research_access_factory else None

    @property
    def read_service(self) -> object:
        return self._read_service

    @property
    def websocket_service(self) -> object | None:
        return self._websocket_service

    @property
    def position_service(self) -> object | None:
        return self._position_service

    @property
    def manual_event_risk_service(self) -> object | None:
        return self._manual_event_risk_service

    @property
    def alert_service(self) -> object | None:
        return self._alert_service

    @property
    def market_index_read_service(self) -> object | None:
        return self._market_index_read_service

    async def start(self) -> RuntimeHealthSnapshot:
        """Start once and supervise scheduling only for an honestly ready runtime."""

        async with self._start_lock:
            if self._stopped:
                raise RuntimeError("monitor composition is already stopped")
            if self._stopping:
                raise RuntimeError("monitor composition startup is terminal")
            if self._started:
                return self.health()

            try:
                startup = await self._runtime.start()
                status = self._validate_startup(startup)
                runtime_health = self._validated_health(self._runtime.health())
                if (
                    runtime_health.status is not status
                    or runtime_health.read_only is not startup.read_only
                ):
                    raise ValueError("runtime startup and health readiness are inconsistent")
            except BaseException as startup_error:
                self._stopping = True
                try:
                    await self._stop_runtime()
                except BaseException as cleanup_error:
                    raise cleanup_error from startup_error
                self._stopped = True
                raise
            self._last_runtime_health = runtime_health
            if self._needs_runner(self._runtime, status):
                runner = asyncio.create_task(
                    self._supervise_runtime(),
                    name="trade-plan-monitor-runtime",
                )
                runner.add_done_callback(self._observe_runner)
                self._runner_task = runner
                await asyncio.sleep(0)
                if runner.done():
                    self._runner_failed = True
                    await asyncio.gather(runner, return_exceptions=True)
            self._started = True
            return self.health()

    def health(self) -> RuntimeHealthSnapshot:
        """Return the runtime snapshot, degrading any prematurely exited runner."""

        try:
            snapshot = self._validated_health(self._runtime.health())
        except Exception:
            if not self._runner_failed or self._last_runtime_health is None:
                raise
            snapshot = self._last_runtime_health
        else:
            self._last_runtime_health = snapshot
        self._configuration_restart_required |= getattr(
            self._runtime, "configuration_restart_required", False
        ) is True
        if self._configuration_restart_required and not self._stopping:
            return snapshot.model_copy(
                update={
                    "status": RuntimeServiceStatus.BLOCKED,
                    "read_only": True,
                    "block_reason": "NEEDS_RESTART",
                    "degraded_reason": None,
                    "next_poll_at": None,
                    "next_retry_at": None,
                    "stopped_at": None,
                }
            )
        runner = self._runner_task
        runner_failed = (
            not self._stopping
            and not self._stopped
            and (
                self._runner_failed
                or self._restart_pending
                or (
                    runner is not None
                    and runner.done()
                    and snapshot.status is RuntimeServiceStatus.RUNNING
                )
            )
        )
        if not runner_failed:
            return snapshot
        return snapshot.model_copy(
            update={
                "status": RuntimeServiceStatus.DEGRADED,
                "read_only": True,
                "degraded_reason": "RUNTIME_RUNNER_FAILED",
                "stopped_at": None,
                "next_poll_at": None,
            }
        )

    async def close_history(self):
        """Read a bounded local snapshot on demand, outside the heartbeat path."""
        if not self._started or self._stopping or self._stopped:
            raise RuntimeError("monitor not available")
        return await to_thread.run_sync(self._close_history_sync)

    def _close_history_sync(self):
        from trade_plan_monitor.runtime.close_coverage import audit_closes

        factory = self._legacy_maintenance_factory
        if factory is None:
            raise RuntimeError("local history not available")
        with factory() as work:
            now = work.daily.clock().astimezone(_SHANGHAI)
            return now, audit_closes(work, now)

    async def interruption_review(self, *, fingerprint: str | None = None) -> Review:
        """Only the blocked owner can record consent. Restart rechecks all evidence."""
        async with self._maintenance_lock:
            health = self.health()
            if (
                not self._started or self._stopping or self._stopped
                or health.status is not RuntimeServiceStatus.BLOCKED or not health.read_only
                or health.block_reason != "INTERRUPTION_REVIEW_REQUIRED"
            ):
                raise ReviewConflict("monitor is not paused for interruption review")
            return await to_thread.run_sync(self._interruption_review_sync, fingerprint)

    def _interruption_review_sync(self, fingerprint: str | None) -> Review:
        factory = self._legacy_maintenance_factory
        if factory is None:
            raise ReviewConflict("local storage is unavailable")
        with factory() as work:
            now = work.daily.clock()
            if fingerprint is None:
                return preview_review(work.daily.session, now)
            review = confirm_review(work.daily.session, now, fingerprint)
            work.commit()
            return review

    async def preview_legacy_invalidation(self) -> LegacyPlanPreview:
        """Expose only the reviewable blocked-generation identities."""

        if not self._legacy_maintenance_allowed():
            raise LegacyMaintenanceUnavailable("legacy maintenance is not available")
        return await to_thread.run_sync(self._preview_legacy_sync)

    def _preview_legacy_sync(self) -> LegacyPlanPreview:
        factory = self._legacy_maintenance_factory
        if factory is None:
            raise LegacyMaintenanceUnavailable("legacy maintenance is not configured")
        with factory() as work:
            return work.preview_legacy_invalidation()

    async def invalidate_legacy_plans(self, *, expected_fingerprint: str) -> tuple[str, ...]:
        """Confirm only while this generation remains blocked and unscheduled."""

        async with self._maintenance_lock:
            if not self._legacy_maintenance_allowed():
                raise LegacyMaintenanceUnavailable("legacy maintenance is not available")
            return await to_thread.run_sync(self._invalidate_legacy_sync, expected_fingerprint)

    def _invalidate_legacy_sync(self, expected_fingerprint: str) -> tuple[str, ...]:
        factory = self._legacy_maintenance_factory
        if factory is None:
            raise LegacyMaintenanceUnavailable("legacy maintenance is not configured")
        with factory() as work:
            symbols = work.invalidate_legacy_plans(expected_fingerprint=expected_fingerprint)
            work.commit()
            return symbols

    def _legacy_maintenance_allowed(self) -> bool:
        if not self._started or self._stopping or self._stopped or self._runner_task is not None:
            return False
        snapshot = self.health()
        return (
            snapshot.status is RuntimeServiceStatus.BLOCKED
            and snapshot.read_only
            and snapshot.block_reason == "LEGACY_PLANS_REQUIRE_REVIEW"
        )

    async def stop(self) -> None:
        """Stop the runtime and reclaim the composition-owned runner task."""

        if self._stopped:
            return
        self._stopping = True
        first_error: BaseException | None = None
        # Revoke authority before waiting; read sessions must drain before runtime DB disposal.
        candidate = self._candidate_runtime
        for owner in (self._read_service, self._runtime, candidate):
            try:
                begin_shutdown = getattr(owner, "begin_shutdown", None)
                if callable(begin_shutdown):
                    begin_shutdown()
            except BaseException as error:
                if first_error is None:
                    first_error = error
        stop_reads = getattr(self._read_service, "stop", None)
        if callable(stop_reads):
            await stop_reads()
        try:
            await self._stop_runtime()
        except BaseException as error:
            if first_error is None:
                first_error = error

        if candidate is not None:
            try:
                await self._stop_runtime(candidate)
            except BaseException as error:
                if first_error is None:
                    first_error = error

        runner = self._runner_task
        if runner is not None:
            if self._restart_pending and not runner.done():
                runner.cancel()
            try:
                await asyncio.wait_for(
                    asyncio.shield(runner),
                    timeout=_RUNNER_SHUTDOWN_SECONDS,
                )
            except TimeoutError:
                runner.cancel()
                await asyncio.gather(runner, return_exceptions=True)
                if first_error is None:
                    first_error = RuntimeError("monitor runtime runner did not stop")
            except BaseException as error:
                if first_error is None:
                    first_error = error
        self._runner_task = None
        self._started = False
        self._stopped = first_error is None
        if first_error is not None:
            raise first_error
        allow_stopped_health = getattr(self._read_service, "allow_stopped_health", None)
        if callable(allow_stopped_health):
            allow_stopped_health()

    async def _supervise_runtime(self) -> None:
        """Restart only a post-start failed runner after exact cleanup."""

        while not self._stopping:
            runtime = self._runtime
            try:
                await runtime.run()
            except asyncio.CancelledError:
                if self._stopping:
                    return
                self._runner_failed = True
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_RUNNER_CANCELLED")
                raise
            except Exception:
                _LOGGER.warning("Monitor runner exited: code=RUNTIME_RUNNER_EXCEPTION")
            if self._stopping:
                return

            try:
                exit_health = self._validated_health(runtime.health())
            except Exception:
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_HEALTH_INVALID")
                return
            self._last_runtime_health = exit_health
            unexpected_exit = getattr(runtime, "unexpected_run_exit", False)
            if type(unexpected_exit) is not bool:
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_EXIT_FLAG_INVALID")
                return
            cleanup_failed = getattr(runtime, "cleanup_failed", False)
            if type(cleanup_failed) is not bool or cleanup_failed:
                self._runner_failed = True
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_CLEANUP_FAILED")
                return
            if getattr(runtime, "configuration_restart_required", False) is True:
                self._configuration_restart_required = True
                self._runner_failed = False
                _LOGGER.warning("Monitor recovery halted: code=CONFIGURATION_RESTART_REQUIRED")
                await self._stop_runtime(runtime)
                return
            if not unexpected_exit and exit_health.status is not RuntimeServiceStatus.RUNNING:
                self._runner_failed = False
                return

            self._runner_failed = True
            try:
                await self._stop_runtime(runtime)
            except Exception:
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_CLEANUP_FAILED")
                return
            if self._runtime_factory is None or self._restart_attempts >= len(
                _RUNTIME_RESTART_DELAYS_SECONDS
            ):
                _LOGGER.warning(
                    "Monitor recovery halted: code=%s",
                    "RUNTIME_RESTART_NOT_CONFIGURED" if self._runtime_factory is None
                    else "RUNTIME_RESTART_BUDGET_EXHAUSTED",
                )
                return

            delay = _RUNTIME_RESTART_DELAYS_SECONDS[self._restart_attempts]
            self._restart_attempts += 1
            self._restart_pending = True
            _LOGGER.warning(
                "Monitor recovery: code=RUNTIME_RESTART_SCHEDULED attempt=%s delay_seconds=%s",
                self._restart_attempts, delay,
            )
            try:
                await self._restart_sleep(delay)
            except asyncio.CancelledError:
                if self._stopping:
                    return
                raise
            finally:
                self._restart_pending = False
            if self._stopping:
                return

            if getattr(runtime, "configuration_restart_required", False) is True:
                self._configuration_restart_required = True
                return

            replacement: MonitorRuntime | None = None
            try:
                replacement = self._runtime_factory()
                self._candidate_runtime = replacement
                self._validate_runtime(replacement)
                if getattr(replacement, "configuration_restart_required", False) is True:
                    self._configuration_restart_required = True
                    await self._stop_runtime(replacement)
                    return
                startup = await replacement.start()
                if self._stopping:
                    await self._stop_runtime(replacement)
                    return
                if getattr(replacement, "configuration_restart_required", False) is True:
                    self._configuration_restart_required = True
                    await self._stop_runtime(replacement)
                    return
                status = self._validate_startup(startup)
                replacement_health = self._validated_health(replacement.health())
                if (
                    replacement_health.status is not status
                    or replacement_health.read_only is not startup.read_only
                ):
                    raise ValueError("runtime startup and health readiness are inconsistent")
                self._runtime = replacement
                self._candidate_runtime = None
                self._runtime_stopped = False
                self._last_runtime_health = replacement_health
            except asyncio.CancelledError:
                if self._stopping:
                    return
                raise
            except Exception:
                _LOGGER.warning("Monitor recovery halted: code=RUNTIME_REPLACEMENT_START_FAILED")
                if replacement is not None and getattr(
                    replacement, "configuration_restart_required", False
                ) is True:
                    self._configuration_restart_required = True
                if replacement is not None:
                    try:
                        await self._stop_runtime(replacement)
                    except Exception:
                        pass
                return
            if not self._needs_runner(replacement, status):
                return
            self._runner_failed = False
            _LOGGER.warning("Monitor recovery: code=RUNTIME_REPLACEMENT_STARTED")

    @staticmethod
    def _needs_runner(runtime: MonitorRuntime, status: RuntimeServiceStatus) -> bool:
        # A paused runner only waits for shutdown and records local coordinator
        # progress. No market scheduling, provider probes or durable heartbeat.
        return status is RuntimeServiceStatus.RUNNING or (
            isinstance(runtime, RuntimeLifecycleService)
            and (status is RuntimeServiceStatus.DEGRADED or (
                status is RuntimeServiceStatus.BLOCKED
                and runtime.health().block_reason == "INTERRUPTION_REVIEW_REQUIRED"
            ))
        )

    async def _stop_runtime(self, runtime: MonitorRuntime | None = None) -> None:
        target = self._runtime if runtime is None else runtime
        async with self._runtime_stop_lock:
            if target is self._runtime and self._runtime_stopped:
                return
            await target.stop()
            if target is self._runtime:
                self._runtime_stopped = True
            if target is self._candidate_runtime:
                self._candidate_runtime = None

    def _observe_runner(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()

    @staticmethod
    def _validate_runtime(runtime: object) -> None:
        for name in ("start", "run", "stop", "health"):
            if not callable(getattr(runtime, name, None)):
                raise TypeError(f"runtime must expose {name}")

    @staticmethod
    def _validate_startup(startup: object) -> RuntimeServiceStatus:
        status = getattr(startup, "status", None)
        read_only = getattr(startup, "read_only", None)
        if not isinstance(status, RuntimeServiceStatus) or type(read_only) is not bool:
            raise TypeError("runtime startup must expose typed status and read_only")
        if read_only != (
            status in {RuntimeServiceStatus.DEGRADED, RuntimeServiceStatus.BLOCKED}
        ):
            raise ValueError("runtime startup readiness is inconsistent")
        return status

    @staticmethod
    def _validated_health(value: object) -> RuntimeHealthSnapshot:
        if not isinstance(value, RuntimeHealthSnapshot):
            raise TypeError("runtime health must return RuntimeHealthSnapshot")
        return value


class _HealthBinding:
    """Bind the read façade after its owning composition exists."""

    def __init__(self) -> None:
        self._health: Callable[[], RuntimeHealthSnapshot] | None = None

    def bind(self, health: Callable[[], RuntimeHealthSnapshot]) -> None:
        if self._health is not None:
            raise RuntimeError("monitor health is already bound")
        if not callable(health):
            raise TypeError("health must be callable")
        self._health = health

    def __call__(self) -> RuntimeHealthSnapshot:
        if self._health is None:
            raise RuntimeError("monitor health is not bound")
        return self._health()


class _ProductionRuntimeState:
    """Local, secret-free facts used by the production runtime lifecycle."""

    def __init__(
        self,
        *,
        config_path: Path,
        database_path: Path,
        engine: Engine,
        session_factory: sessionmaker[Session],
        clock: Clock,
        request_controller: TushareRequestController,
        process_baseline: _ProcessRuntimeBaseline | None = None,
        runtime_generation: Callable[[], UUID] | None = None,
        business_commit_admission_open: Callable[[], bool] | None = None,
        publisher: Callable[..., object] | None = None,
        dispatcher: NotificationDispatcher | None = None,
        on_reference_failure: Callable[[str], None] | None = None,
        monitor_contract_version: int = 1,
        progress_owner: Callable[[], RuntimeLifecycleService] | None = None,
    ) -> None:
        self._config_path = config_path
        self._monitor_contract_version = monitor_contract_version
        self._progress_owner = progress_owner
        self._database_path = database_path.expanduser().resolve()
        self._engine = engine
        self._session_factory = session_factory
        self._clock = clock
        self._request_controller = request_controller
        self._process_baseline = process_baseline or _ProcessRuntimeBaseline()
        self._owner_loop: asyncio.AbstractEventLoop | None = None
        self._configuration: ApplicationConfiguration | None = None
        self._database_status = RuntimeResourceStatus.UNVERIFIED
        self._wal_status = RuntimeResourceStatus.UNVERIFIED
        self._last_checkpoint_at: datetime | None = None
        self._provider_checked_at: datetime | None = None
        self._capabilities = ProviderCapabilities()
        self._pipeline: ProductionMonitorPipeline | None = None
        self._display_pipeline: ProductionMonitorPipeline | None = None
        self._permission_scheduler: MarketSessionScheduler | None = None
        self._semantic_reload_blocked = False
        self._configuration_restart_required = False
        self._runtime_generation = runtime_generation
        self._business_commit_admission_open = business_commit_admission_open or (lambda: True)
        self._publisher = publisher
        self._stage_errors: dict[str, str] = {}
        self._stage_retry_at: dict[str, datetime] = {}
        self._dispatcher = dispatcher
        self._notification_service: InAppServiceAuthority | None = None
        self._notification_pipeline = None
        self._notification_owner = None
        self._on_reference_failure = on_reference_failure
        self._liveness = RuntimeLivenessRepository(session_factory)
        self._liveness_revision: int | None = None
        self._alert_sweep_cursor = 0
        self._alert_sweep_target = 0
        self._close_audit_day: date | None = None
        self._close_audit_failed_at: datetime | None = None

    def notification_configuration_snapshot(self) -> NotificationConfigurationSnapshot | None:
        """Proxy the retained real dispatcher; unavailable facts stay unknown."""
        if self._dispatcher is None:
            return None
        try:
            snapshot = self._dispatcher.configuration_snapshot()
            return snapshot if type(snapshot) is NotificationConfigurationSnapshot else None
        except Exception:
            return None

    def notification_service_snapshot(self, *, runtime_generation, configuration_revision, plans):
        """Proxy retained work with already captured owner inputs; never refresh it."""
        retained = self._notification_service
        if retained is None or self._dispatcher is None or self._progress_owner is None:
            return None
        try:
            current = self._dispatcher.in_app_service_check()
            if (
                self._pipeline is self._notification_pipeline
                and self._progress_owner() is self._notification_owner
                and retained.storage == current
                and retained.runtime_generation == runtime_generation
                and retained.configuration_revision == configuration_revision
                and retained.completions == tuple(plan.completion for plan in plans)
            ):
                return retained
        except Exception:
            pass
        self._notification_service = None
        return None

    def _notification_context(self):
        if (self._pipeline is None
                or self._runtime_generation is None or self._progress_owner is None):
            return None
        try:
            owner = self._progress_owner()
            progress = owner.progress_snapshot()
            _token, revision, plans = self._pipeline.runtime_status_snapshot()
            generation = self._runtime_generation()
            proofs = tuple(plan.completion for plan in plans)
            if (progress is None or progress.runtime_generation != generation
                    or progress.state not in {"WORKING", "SCHEDULED"}
                    or progress.last_progress_at is None or progress.progress_due_at is None
                    or not 1 <= len(proofs) <= 10 or any(proof is None or (
                        proof.runtime_generation != generation
                        or proof.configuration_revision != revision) for proof in proofs)):
                return None
            return owner, progress, generation, revision, proofs
        except Exception:
            return None

    def _bind_notification_check(self, before):
        after = self._notification_context()
        if before is None or after is None or self._dispatcher is None:
            return
        owner, progress, generation, revision, proofs = before
        if owner is not after[0] or before[2:] != after[2:]:
            return
        check = self._dispatcher.in_app_service_check()
        if (check is None or not progress.observed_at <= check.started_at <= check.completed_at
                or check.completed_at >= progress.progress_due_at):
            return
        # These are the existing context-day, original progress and target bounds.
        bounds = [progress.progress_due_at, datetime.combine(
            check.started_at.date() + timedelta(days=1), wall_time(), check.started_at.tzinfo)]
        bounds.extend(proof.target.bucket_end + timedelta(seconds=90)
                      for proof in proofs if proof.target.kind == "INTRADAY")
        expiry = min(bounds)
        if check.completed_at >= expiry:
            return
        self._notification_service = InAppServiceAuthority(
            check, generation, revision, proofs, progress.progress_due_at, expiry)
        self._notification_pipeline, self._notification_owner = self._pipeline, owner

    def next_index_recovery_at(self) -> datetime | None:
        if self._pipeline is None:
            return None
        return self._pipeline.index_service.next_recovery_due_at(now=self._clock.now())

    def next_stock_recovery_at(self) -> datetime | None:
        if self._pipeline is None or self._pipeline._stock_semantics is None:
            return None
        return self._pipeline.next_stock_recovery_at()

    def next_index_permission_at(self) -> datetime | None:
        if self._pipeline is None:
            return None
        return self._pipeline.next_permission_probe_due_at()

    def bind_permission_scheduler(self, scheduler: MarketSessionScheduler) -> None:
        self._permission_scheduler = scheduler

    def permission_market_window(
        self, since: datetime, through: datetime,
    ) -> tuple[tuple[datetime, bool], ...]:
        if self._permission_scheduler is None:
            raise RuntimeError("permission scheduler is unavailable")
        return self._permission_scheduler.permission_market_window(
            since=since, through=through,
        )

    async def validate_configuration(self) -> None:
        self._owner_loop = asyncio.get_running_loop()
        try:
            configuration = await to_thread.run_sync(load_application_config, self._config_path)
        except Exception:
            if self._process_baseline.configuration is not None:
                self._revoke_configuration()
            raise
        baseline = self._process_baseline.configuration
        if (
            (baseline is not None and configuration.tushare != baseline.tushare)
            or (
                self._configuration is not None
                and configuration.tushare != self._configuration.tushare
            )
        ):
            self._revoke_configuration()
            raise RuntimeError("monitor configuration changed; safe restart required")
        if baseline is None:
            self._process_baseline.configuration = configuration
        self._configuration = configuration
        self._require_frozen_semantics(configuration)

    def _require_frozen_semantics(self, configuration: ApplicationConfiguration) -> None:
        if self._process_baseline.semantics_frozen:
            directory = self._config_path.resolve().parent.parent / "data" / "live-certification"
            endpoint = str(configuration.tushare.api_url)
            for surface, filename, expected in (
                ("STOCK", "stock-semantic.json", self._process_baseline.stock_semantic_revision),
                (
                    "BOARD_INDEX", "index-semantic.json",
                    self._process_baseline.index_semantic_revision,
                ),
            ):
                observed = load_semantic_contract(
                    directory / filename, now=self._clock.now(), endpoint_url=endpoint,
                )
                revision = (
                    observed.semantic_revision
                    if observed is not None and observed.surface == surface
                    else None
                )
                if revision != expected:
                    self._revoke_semantics()
                    raise RuntimeError("monitor semantics changed; safe restart required")

    async def open_database(self) -> None:
        self._require_startup_baseline()
        await to_thread.run_sync(self._open_database_sync)

    def _require_startup_baseline(self, research: bool = False) -> None:
        configuration = self._configuration
        if configuration is None or not self.configuration_is_current(research=research):
            raise RuntimeError("monitor configuration changed; safe restart required")
        self._require_frozen_semantics(configuration)

    async def admit(self) -> None:
        await to_thread.run_sync(self._admit_sync)

    def _admit_sync(self) -> None:
        observed_at = self._clock.now()
        snapshot = self._liveness.load()
        if snapshot is None:
            snapshot = self._liveness.initialize_empty(observed_at)
        else:
            self._warn_stale_heartbeat(snapshot, observed_at)
        with self._session_factory.begin() as session:
            admitted = admit_startup(session, observed_at, snapshot.revision)
        if admitted is None:
            raise InterruptionReviewRequired("active plans require interruption review")
        self._liveness_revision = admitted.revision
        with self._session_factory() as session:
            self._alert_sweep_target = latest_alert_sequence(session)
        self._alert_sweep_cursor = 0

    @staticmethod
    def _warn_stale_heartbeat(snapshot, observed_at: datetime) -> None:
        """Report an earlier interruption without influencing admission."""
        try:
            stale = observed_at - snapshot.last_alive_at > _STALE_HEARTBEAT
        except Exception:
            return
        if stale:
            _LOGGER.warning("Monitor was interrupted: code=PREVIOUS_HEARTBEAT_STALE")

    def _audit_recent_closes(self, observed_at: datetime) -> None:
        """Warn once per newly due day; a failed audit never fails the heartbeat."""
        try:
            due_day = _latest_close_audit_day(observed_at)
            if self._close_audit_day is not None and due_day <= self._close_audit_day:
                return
            failed_at = self._close_audit_failed_at
            if (failed_at is not None
                    and timedelta(0) <= observed_at - failed_at < _CLOSE_AUDIT_RETRY):
                return
            from trade_plan_monitor.runtime.close_coverage import audit_closes

            with self.unit_of_work_factory() as work:
                coverages = audit_closes(work, observed_at.astimezone(_SHANGHAI))
            messages = [_close_gap_message(coverage) for coverage in coverages.values()]
        except Exception:
            self._close_audit_failed_at = observed_at
            _LOGGER.warning("Official close audit will retry: code=CLOSE_AUDIT_FAILED")
            return
        self._close_audit_day = due_day
        self._close_audit_failed_at = None
        for message in messages:
            if message is not None:
                _LOGGER.warning("Recent official close coverage: %s", message)

    async def heartbeat(self) -> None:
        await to_thread.run_sync(self._heartbeat_sync)
        # A hot activation after the last market deadline must not wait for restart.
        # The heartbeat never awaits a display request or advances monitoring progress.
        if self._display_pipeline is not None and self._display_pipeline is self._pipeline:
            self._display_pipeline.stock_display_closes.schedule()

    def _heartbeat_sync(self) -> None:
        revision = self._liveness_revision
        if revision is None:
            raise RuntimeError("runtime heartbeat requires successful admission")
        observed_at = self._clock.now()
        self._liveness_revision = self._liveness.touch(
            observed_at, expected_revision=revision
        ).revision
        self._audit_recent_closes(observed_at)
        if self._alert_sweep_cursor >= self._alert_sweep_target:
            return
        try:
            with self._session_factory.begin() as session:
                batch = sweep_invalidated_alerts(
                    session,
                    after_sequence=self._alert_sweep_cursor,
                    through_sequence=self._alert_sweep_target,
                    expected_liveness_revision=self._liveness_revision,
                    now=observed_at,
                )
        except (DeliveryMetadataError, SQLAlchemyError, TypeError, ValueError):
            _LOGGER.warning("Alert invalidation sweep will retry: code=ALERT_SWEEP_FAILED")
            return
        self._alert_sweep_cursor = (
            self._alert_sweep_target
            if batch.scanned < MAX_SWEEP_BATCH else batch.next_sequence
        )
        if batch.unclassified:
            _LOGGER.warning(
                "Alert invalidation sweep retained unclassified events: count=%d",
                batch.unclassified,
            )

    def _open_database_sync(self) -> None:
        self._require_startup_baseline()
        _reject_incompatible_database(self._database_path)
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            upgrade_database(self._engine)
            from trade_plan_monitor.state.index_close_repair import repair_current_index_display

            with self.unit_of_work_factory() as work:
                repaired, backfilled = repair_current_index_display(work, now=self._clock.now())
                work.commit()
            if repaired or backfilled:
                _LOGGER.info(
                    "Index display repaired: heads=%d acquisitions=%d", repaired, backfilled
                )
        except BaseException:
            self._engine.dispose()
            raise
        with self._process_baseline.authority_lock:
            self._database_status = RuntimeResourceStatus.READY
            self._wal_status = RuntimeResourceStatus.READY

    async def load_active_symbols(self) -> tuple[str, ...]:
        return await to_thread.run_sync(self._load_active_symbols_sync)

    def _load_active_symbols_sync(self) -> tuple[str, ...]:
        with self.unit_of_work_factory() as work:
            records, _ = work.plans.list_version_details(
                offset=0,
                limit=_ACTIVE_PLAN_READ_LIMIT,
                status=PlanVersionStatus.ACTIVE,
            )
        return tuple(sorted(record.symbol for record in records))

    def probe_capabilities(self) -> ProviderCapabilities:
        if self._semantic_reload_blocked and not self._configuration_restart_required:
            return self._capabilities
        if self._configuration is not None and not self.configuration_is_current():
            raise RuntimeError("monitor configuration changed; safe restart required")
        if self._semantic_reload_blocked:
            return self._capabilities
        if self._pipeline is not None:
            if (
                self._pipeline._stock_semantics is None
                or self._pipeline._stock_certification_current()
            ) and (
                self._pipeline._index_semantics is None
                or self._pipeline._index_certification_current()
            ):
                return self._capabilities
            self._pipeline = None
            self._revoke_semantics()
            self._capabilities = ProviderCapabilities()
            self._stage_errors.update(
                {capability: "STOCK_SEMANTICS_UNAVAILABLE" for capability in _PROVIDER_CAPABILITIES}
            )
            return self._capabilities
        self._capabilities = ProviderCapabilities()
        self._pipeline = None
        self._stage_errors.clear()
        self._stage_retry_at.clear()
        self._provider_checked_at = self._clock.now()
        validated = self._configuration
        if validated is None:
            if self._request_controller.repository_binding_required:
                raise RuntimeError("production configuration must be validated before recovery")
            validated = load_application_config(self._config_path)
        configuration = validated.tushare
        if configuration.api_url is None:
            self._stage_errors.update(
                {capability: "TUSHARE_NOT_CONFIGURED" for capability in _PROVIDER_CAPABILITIES}
            )
            return self._capabilities
        if self._request_controller.repository_binding_required:
            if (
                self._database_status is not RuntimeResourceStatus.READY
                or self._liveness_revision is None
            ):
                raise RuntimeError("provider recovery binding requires local admission")
            if not self._request_controller.repository_bound:
                endpoint_identity = str(configuration.api_url).rstrip("/")
                self._request_controller.bind_recovery_repository(
                    ProviderRecoveryRepository(
                        self._session_factory,
                        provider_identity=_provider_recovery_identity(endpoint_identity),
                    )
                )
        if configuration.token is None:
            self._stage_errors.update(
                {capability: "TUSHARE_NOT_CONFIGURED" for capability in _PROVIDER_CAPABILITIES}
            )
            return self._capabilities
        directory = self._config_path.resolve().parent.parent / "data" / "live-certification"
        endpoint = str(configuration.api_url)
        observed_at = self._clock.now()
        evidence = load_stock_certification(
            directory / "tushare-stock-live.json",
            now=observed_at,
            endpoint_url=endpoint,
        )
        stock_path = directory / "stock-semantic.json"
        stock_semantics = load_semantic_contract(
            stock_path,
            now=observed_at,
            endpoint_url=endpoint,
        )
        if stock_semantics is None and not self._process_baseline.semantics_frozen:
            try:
                stock_semantics = import_stock_semantic_contract(
                    directory / "tushare-stock-live.json",
                    stock_path,
                    now=observed_at,
                    endpoint_url=endpoint,
                )
            except OSError:
                stock_semantics = None
        index_path = directory / "index-semantic.json"
        index_semantics = load_semantic_contract(
            index_path,
            now=observed_at,
            endpoint_url=endpoint,
        )
        if index_semantics is None and not self._process_baseline.semantics_frozen:
            try:
                index_semantics = import_index_semantic_contract(
                    directory / "tushare-board-index-live.json",
                    index_path,
                    now=observed_at,
                    endpoint_url=endpoint,
                )
            except OSError:
                index_semantics = None
        stock_revision = (
            stock_semantics.semantic_revision
            if stock_semantics is not None and stock_semantics.surface == "STOCK"
            else None
        )
        index_revision = (
            index_semantics.semantic_revision
            if index_semantics is not None and index_semantics.surface == "BOARD_INDEX"
            else None
        )
        baseline = self._process_baseline
        if baseline.semantics_frozen:
            if (
                stock_revision != baseline.stock_semantic_revision
                or index_revision != baseline.index_semantic_revision
            ):
                self._revoke_semantics()
                return self._capabilities
        else:
            baseline.stock_semantic_revision = stock_revision
            baseline.index_semantic_revision = index_revision
            baseline.semantics_frozen = True
        if evidence is not None:
            self._capabilities = evidence.capabilities
        if evidence is not None and evidence.source_time_label is SourceTimeLabel.UNVERIFIED:
            self._capabilities = self._capabilities.model_copy(
                update={
                    "realtime_minutes": ProviderCapabilityStatus.UNVERIFIED,
                    "current_day_minutes": ProviderCapabilityStatus.UNVERIFIED,
                }
            )
        if stock_semantics is None or stock_semantics.surface != "STOCK":
            self._stage_errors.update(
                {capability: "STOCK_SEMANTICS_UNAVAILABLE" for capability in _PROVIDER_CAPABILITIES}
            )
        if (
            (stock_revision is not None or index_revision is not None)
            and self._runtime_generation is not None
            and self._publisher is not None
        ):
            generation = self._runtime_generation()
            index_binding = (
                SemanticContractBinding(index_path, index_semantics.semantic_revision)
                if index_semantics is not None and index_semantics.surface == "BOARD_INDEX"
                else None
            )
            self._pipeline = ProductionMonitorPipeline(
                configuration=configuration,
                certification_directory=directory,
                stock_certification=None,
                clock=self._clock,
                request_controller=self._request_controller,
                unit_of_work_factory=self.unit_of_work_factory,
                runtime_generation=generation,
                publisher=self._publisher,
                semantic_bindings=ProductionSemanticBindings(
                    stock=(
                        SemanticContractBinding(stock_path, stock_revision)
                        if stock_revision is not None
                        else None
                    ),
                    index=index_binding,
                ),
                recovery_session_factory=self._session_factory,
                configuration_current=self.configuration_is_current,
                admission_revoked=self._process_baseline.revoked.is_set,
                on_semantic_revoked=self._revoke_semantics,
                recovery_authority_lock=self._process_baseline.authority_lock,
                recovery_authority_epoch=lambda: self._process_baseline.authority_epoch,
                recovery_authority_revoked=self._process_baseline.revoked,
                generation_current=lambda: (
                    self._database_status is RuntimeResourceStatus.READY
                    and self._business_commit_admission_open()
                    and self._runtime_generation() == generation
                ),
                permission_market_window=self.permission_market_window,
                **(
                    {
                        "enable_runtime_status": True,
                        "progress_owner": self._progress_owner(),
                    }
                    if self._progress_owner is not None
                    else {}
                ),
            )
        return self._capabilities

    def can_schedule(self, _capabilities: ProviderCapabilities) -> bool:
        """Semantic compatibility permits guarded requests; health stays observation-based."""

        return self._pipeline is not None

    def revoke_active_recovery_attempts(self) -> None:
        """Also safe while a startup candidate has no published pipeline yet."""
        if self._display_pipeline is not None:
            self._display_pipeline.stock_display_closes.stop()
        if self._pipeline is not None:
            self._pipeline.revoke_active_recovery_attempts()

    async def refresh_references(self, trade_date: date) -> None:
        if self._pipeline is not None and self._pipeline._stock_semantics is not None:
            try:
                await self._pipeline.refresh_references(trade_date)
            except Exception as error:
                stage = self._pipeline.reference_stage.value
                code = "REFERENCE_REFRESH_FAILED"
                if isinstance(error, RequestControlError):
                    code = f"REFERENCE_{error.code.value}"
                elif isinstance(error, SQLAlchemyError):
                    code = "REFERENCE_STORAGE_ERROR"
                elif isinstance(error, ReferenceDataUnavailableError):
                    code = "REFERENCE_DATA_UNAVAILABLE"
                self._stage_errors[stage] = code
                self._stage_retry_at.pop(stage, None)
                if isinstance(error, RequestControlError) and error.next_retry_at is not None:
                    self._stage_retry_at[stage] = error.next_retry_at
                # Only closed categories; never log exception text, traceback or provider data.
                _LOGGER.warning("Reference refresh failed: stage=%s code=%s", stage, code)
                if self._on_reference_failure is not None:
                    self._on_reference_failure(code)
                raise
            else:
                for stage in ("trading_calendar", "daily_limits", "daily_bars"):
                    self._stage_errors.pop(stage, None)
                    self._stage_retry_at.pop(stage, None)

    @property
    def reference_permission_denied(self) -> bool:
        return "REFERENCE_BLOCKED_PERMISSION" in self._stage_errors.values()

    async def recover_startup(self, trade_date: date) -> None:
        self._notification_service = None
        if self._pipeline is not None and self._pipeline._stock_semantics is None:
            self._pipeline.restore_index_recoveries()
        elif self._pipeline is not None and self.reference_permission_denied:
            # Keep local reads and permission maintenance available. Only a successful
            # reference refresh may re-admit close recovery and pending delivery.
            self._pipeline.restore_startup_snapshot(trade_date)
        elif self._pipeline is not None:
            try:
                await self._pipeline.recover_startup(trade_date)
            except Exception:
                self._stage_errors["current_day_minutes"] = "STARTUP_RECOVERY_FAILED"
                raise
            if self._dispatcher is not None:
                await self._dispatcher.dispatch_pending()
            if self._monitor_contract_version == 2 and self._business_commit_admission_open():
                self._display_pipeline = self._pipeline
                self._display_pipeline.stock_display_closes.schedule()

    def is_open_on(self, trade_date: date) -> bool | None:
        if type(trade_date) is not date:
            raise TypeError("trade_date must be a date")
        with self.unit_of_work_factory() as work:
            rows = work.references.list_trading_days("SSE", trade_date, trade_date)
        if not rows:
            return None
        if len(rows) != 1 or rows[0].cal_date != trade_date:
            raise RuntimeError("stored trading calendar is inconsistent")
        return rows[0].is_open

    async def run_deadline(self, deadline: MarketDeadline) -> object:
        self._notification_service = None
        if self._pipeline is None:
            raise RuntimeError("live monitor requires a certified production pipeline")
        if self.configuration_restart_required():
            raise RuntimeError("monitor semantics changed; safe restart required")
        if (self._pipeline._stock_semantics is None
                and deadline.kind is DeadlineKind.STOCK_RECOVERY):
            return None
        if (
            self._pipeline._stock_semantics is None
            and deadline.kind not in (DeadlineKind.INDEX_RECOVERY, DeadlineKind.INDEX_PERMISSION)
        ):
            await self._pipeline._refresh_dashboard_indexes(deadline)
            result = ()
        else:
            result = await self._pipeline.run_deadline(deadline)
        if (
            deadline.kind not in (DeadlineKind.INDEX_PERMISSION, DeadlineKind.STOCK_RECOVERY)
            and self._dispatcher is not None
            and self.stock_delivery_admission_open()
        ):
            context = self._notification_context()
            dispatcher = self._dispatcher
            await dispatcher.dispatch_pending()
            if self._dispatcher is dispatcher:
                try:
                    self._bind_notification_check(context)
                except Exception:
                    # Missing context cannot turn completed native work into a permit.
                    self._notification_service = None
        return result

    async def checkpoint_wal(self) -> None:
        await to_thread.run_sync(self._checkpoint_wal_sync)

    def _checkpoint_wal_sync(self) -> None:
        with closing(sqlite3.connect(self._database_path, timeout=5)) as connection:
            row = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if row is None or len(row) != 3 or row[0] != 0:
            raise RuntimeError("SQLite WAL checkpoint did not complete")
        self._last_checkpoint_at = self._clock.now()

    async def close_database(self) -> None:
        if self._display_pipeline is not None:
            await self._display_pipeline.stock_display_closes.drain()
            self._display_pipeline = None
        await to_thread.run_sync(self._engine.dispose)
        self._database_status = RuntimeResourceStatus.STOPPED
        self._wal_status = RuntimeResourceStatus.STOPPED

    @read_timed("authority.health")
    def health_details(self) -> RuntimeHealthDetails:
        checked_at = self._provider_checked_at or self._clock.now()
        providers = []
        for capability in _PROVIDER_CAPABILITIES:
            operation = TushareOperation(capability)
            blocked = self._request_controller.is_permission_blocked(operation)
            stage_error = self._stage_errors.get(capability)
            permission_due = (
                self._request_controller.permission_retry_at(operation) if blocked else None
            )
            observation_at = self._clock.now() if blocked else checked_at
            providers.append(ProviderHealthSnapshot(
                capability=capability,
                status=(
                    ProviderCapabilityStatus.BLOCKED_PERMISSION if blocked
                    else ProviderCapabilityStatus.ERROR if stage_error is not None
                    else getattr(self._capabilities, capability)
                ),
                checked_at=observation_at,
                latency_ms=0,
                error_code=(
                    "BLOCKED_PERMISSION"
                    if blocked and stage_error != "STOCK_SEMANTICS_UNAVAILABLE"
                    else stage_error
                ),
                next_retry_at=(
                    max(observation_at, permission_due) if permission_due is not None
                    else self._stage_retry_at.get(capability)
                ),
            ))
        return RuntimeHealthDetails(
            recovery_issues=(() if self._pipeline is None else self._pipeline.recovery_issues()),
            providers=tuple(providers),
            executor=ExecutorHealthSnapshot(
                max_workers=self._request_controller.executor_workers,
                active_count=self._request_controller.active_count,
                waiting_count=self._request_controller.waiting_count,
            ),
            database=DatabaseHealthSnapshot(
                status=self._database_status,
                wal_status=self._wal_status,
                last_checkpoint_at=self._last_checkpoint_at,
            ),
            delivery=self._delivery_health(),
            cooldown_until=self._request_controller.cooldown_until,
        )

    @read_timed("authority.delivery")
    def _delivery_health(self) -> DeliveryHealthSnapshot:
        if self._pipeline is None or self._database_status is not RuntimeResourceStatus.READY:
            return DeliveryHealthSnapshot(
                status=RuntimeResourceStatus.UNVERIFIED,
                pending_count=0,
                failed_count=0,
            )
        latest = (
            select(DeliveryAttempt.event_id, func.max(DeliveryAttempt.attempt).label("attempt"))
            .where(DeliveryAttempt.channel == "IN_APP")
            .group_by(DeliveryAttempt.event_id)
            .subquery()
        )
        attempts = (
            select(DeliveryAttempt)
            .join(
                latest,
                and_(
                    DeliveryAttempt.event_id == latest.c.event_id,
                    DeliveryAttempt.attempt == latest.c.attempt,
                    DeliveryAttempt.channel == "IN_APP",
                ),
            )
            .subquery()
        )
        statement = (
            select(attempts.c.status, func.count(AlertEvent.id))
            .select_from(AlertEvent)
            .outerjoin(attempts, attempts.c.event_id == AlertEvent.id)
            .group_by(attempts.c.status)
        )
        with self._session_factory() as session:
            counts = dict(session.execute(statement).all())
        failed = counts.get("FAILED", 0)
        pending = sum(
            count for status, count in counts.items() if status not in {"DELIVERED", "FAILED"}
        )
        return DeliveryHealthSnapshot(
            status=RuntimeResourceStatus.DEGRADED if failed else RuntimeResourceStatus.READY,
            pending_count=pending,
            failed_count=failed,
            error_code="DELIVERY_FAILED" if failed else None,
        )

    def unit_of_work_factory(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(
            self._session_factory,
            clock=self._clock.now,
        )

    def configuration_is_current(self, *, research: bool = False) -> bool:
        if (
            self._configuration is None
            or self._configuration_restart_required
            or self._process_baseline.revoked.is_set()
        ):
            return False
        try:
            observed = load_application_config(self._config_path)
        except Exception:
            observed = None
        if observed is None or observed.tushare != self._configuration.tushare:
            self._revoke_configuration()
            return False
        # Disabling research stops the next physical request without revoking monitoring.
        return not research or (
            observed.research.enabled and observed.research == self._configuration.research
        )

    def _revoke_configuration(self) -> None:
        """Publish revocation now; leave the visible latch to the owning loop."""

        with self._process_baseline.authority_lock:
            self._process_baseline.revoked.set()
            self._process_baseline.authority_epoch += 1
        loop = self._owner_loop
        if loop is None:
            self._configuration_restart_required = True
            return
        try:
            same_loop = asyncio.get_running_loop() is loop
        except RuntimeError:
            same_loop = False
        if same_loop:
            self._configuration_restart_required = True
        else:
            loop.call_soon_threadsafe(self._set_configuration_restart_required)

    def _set_configuration_restart_required(self) -> None:
        self._configuration_restart_required = True

    def _revoke_semantics(self) -> None:
        with self._process_baseline.authority_lock:
            self._process_baseline.revoked.set()
            self._process_baseline.authority_epoch += 1
        loop = self._owner_loop
        if loop is None:
            self._semantic_reload_blocked = True
            return
        try:
            same_loop = asyncio.get_running_loop() is loop
        except RuntimeError:
            same_loop = False
        if same_loop:
            self._semantic_reload_blocked = True
        else:
            loop.call_soon_threadsafe(self._set_semantic_reload_blocked)

    def _set_semantic_reload_blocked(self) -> None:
        self._semantic_reload_blocked = True

    @read_timed("authority.configuration")
    def configuration_restart_required(self) -> bool:
        """Latch relevant configuration or installed semantic drift until stop."""

        if self._configuration is None:
            return self._process_baseline.revoked.is_set()
        if not self.configuration_is_current() or self._semantic_reload_blocked:
            return True
        try:
            self._require_frozen_semantics(self._configuration)
        except RuntimeError:
            return True
        pipeline = self._pipeline
        if pipeline is None:
            return False
        if (
            pipeline._stock_semantics is not None
            and not pipeline._stock_certification_current()
        ) or (
            pipeline._index_semantics is not None
            and not pipeline._index_certification_current()
        ):
            self._revoke_semantics()
        return self._semantic_reload_blocked

    def stock_delivery_admission_open(self) -> bool:
        pipeline = self._pipeline
        return (
            pipeline is not None
            and not self.reference_permission_denied
            and pipeline._stock_semantics is not None
            and pipeline._stock_certification_current()
        )


def create_monitor_composition_factory(
    *,
    config_path: Path,
    database_path: Path,
    on_reference_failure: Callable[[str], None] | None = None,
    monitor_contract_version: int = 1,
) -> Callable[[], MonitorWebComposition]:
    """Capture paths without configuration, database, provider, or task work."""

    if not isinstance(config_path, Path):
        raise TypeError("config_path must be a Path")
    if not isinstance(database_path, Path):
        raise TypeError("database_path must be a Path")
    if on_reference_failure is not None and not callable(on_reference_failure):
        raise TypeError("on_reference_failure must be callable")
    if type(monitor_contract_version) is not int or monitor_contract_version not in (1, 2):
        raise ValueError("unsupported monitor contract version")

    def factory() -> MonitorWebComposition:
        return create_monitor_composition(
            config_path=config_path,
            database_path=database_path,
            on_reference_failure=on_reference_failure,
            monitor_contract_version=monitor_contract_version,
        )

    factory.monitor_contract_version = monitor_contract_version
    return factory


def create_monitor_composition(
    *,
    config_path: Path,
    database_path: Path,
    on_reference_failure: Callable[[str], None] | None = None,
    monitor_contract_version: int = 1,
    progress_monotonic: Callable[[], float] = monotonic_time.monotonic,
) -> MonitorWebComposition:
    """Compose certified providers and the recoverable local monitoring runtime."""

    if not isinstance(config_path, Path):
        raise TypeError("config_path must be a Path")
    if type(monitor_contract_version) is not int or monitor_contract_version not in (1, 2):
        raise ValueError("unsupported monitor contract version")
    if not isinstance(database_path, Path):
        raise TypeError("database_path must be a Path")
    if on_reference_failure is not None and not callable(on_reference_failure):
        raise TypeError("on_reference_failure must be callable")
    clock = SystemClock()
    process_baseline = _ProcessRuntimeBaseline()
    engine = create_sqlite_engine(database_path)
    session_factory = create_session_factory(engine)

    def unit_of_work_factory() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory, clock=clock.now)

    health_binding = _HealthBinding()
    runtime_states: dict[UUID, _ProductionRuntimeState] = {}
    delivery_checks: dict[UUID, Callable] = {}

    def read_authority():
        from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority

        owner = composition._runtime
        if not isinstance(owner, RuntimeLifecycleService):
            raise RuntimeError("Runtime progress authority is unavailable")
        with read_span("authority.progress", cpu=True):
            progress = owner.progress_snapshot()
        if progress is None:
            raise RuntimeError("Runtime progress authority is unavailable")
        state = runtime_states[owner.runtime_generation]
        health = composition.health()
        lifecycle = (
            "STOPPED"
            if progress.state == "STOPPED"
            else "STOPPING"
            if composition._stopping or owner._stopping
            else "STARTING"
            if health.status is RuntimeServiceStatus.STARTING
            else "RUNNING"
        )
        block_reason = health.block_reason
        if block_reason is None and (
            state.reference_permission_denied
            or health.degraded_reason == "PROVIDER_BLOCKED_PERMISSION"
        ):
            block_reason = "PERMISSION_DENIED"
        if health.degraded_reason == "RUNTIME_RUNNER_FAILED":
            block_reason = "RUNTIME_FAULT"
        if health.database.status not in {
            RuntimeResourceStatus.READY,
            RuntimeResourceStatus.STOPPED,
        }:
            block_reason = "STORAGE_UNAVAILABLE"
        pipeline = state._pipeline
        if pipeline is None:
            plans, dependencies = (), ()
            revision = (
                None
                if state._configuration is None
                else hashlib.sha256(
                    state._configuration.model_dump_json().encode("utf-8"),
                ).hexdigest()
            )
            token = (
                revision,
                state._semantic_reload_blocked,
                state._configuration_restart_required,
            )
            if block_reason is None:
                block_reason = (
                    "CREDENTIAL_MISSING"
                    if state._configuration is not None
                    and state._configuration.tushare.api_url is None
                    else "SEMANTICS_INCOMPATIBLE"
                )
        else:
            if not pipeline.runtime_status_progress_ready:
                raise RuntimeError("Runtime progress coverage is unavailable")
            with read_span("authority.plans", cpu=True):
                token, revision, plans, frozen_dependencies = pipeline.runtime_status_capture()
            from trade_plan_monitor.web.runtime_status_read_service import build_dependency_scopes

            with read_span("authority.dependencies", cpu=True):
                dependencies = build_dependency_scopes(frozen_dependencies)
        return RuntimeReadAuthority(
            token=(token, owner.progress_authority_token(), block_reason),
            lifecycle=lifecycle,
            progress=progress,
            # The supervisor's DEGRADED projection clears stopped_at for v1.
            # V2 retains the physically stopped owner's lifecycle timestamps.
            health=owner.health() if lifecycle == "STOPPED" else health,
            configuration_revision=revision or "",
            plans=plans,
            dependencies=dependencies,
            notification_configuration=(
                state.notification_configuration_snapshot()
                if owner.runtime_generation == progress.runtime_generation else None
            ),
            notification_service=(state.notification_service_snapshot(
                runtime_generation=progress.runtime_generation,
                configuration_revision=revision or "", plans=plans)
                if owner.runtime_generation == progress.runtime_generation else None),
            block_reason=block_reason,
            standby_reason=_runtime_standby_reason(
                plans=plans,
                pipeline=pipeline,
                observed_at=clock.now(),
            ),
        )

    from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService

    def progress_probe():
        owner = composition._runtime
        return owner.progress_snapshot() if isinstance(owner, RuntimeLifecycleService) else None

    owned_read_service = RuntimeStatusReadService(
        session_factory,
        read_authority,
        clock=clock.now,
        progress_probe=progress_probe,
        legacy_read_service=PersistentMonitorReadService(
            unit_of_work_factory, health_binding, clock=clock.now,
        ) if monitor_contract_version == 2 else None,
    )
    if monitor_contract_version == 2:
        from trade_plan_monitor.web.runtime_status_websocket import RuntimeStatusEventStream

        read_service = owned_read_service
        stream = RuntimeStatusEventStream(
            unit_of_work_factory=unit_of_work_factory,
            read_service=read_service,
        )
    else:
        read_service = PersistentMonitorReadService(
            unit_of_work_factory,
            health_binding,
            clock=clock.now,
            readiness_service=owned_read_service,
        )
        stream = CommittedMonitorEventStream(
            unit_of_work_factory=unit_of_work_factory,
            runtime_liveness_provider=health_binding,
            clock=clock.now,
        )

    def runtime_factory() -> RuntimeLifecycleService:
        request_controller = create_live_tushare_request_controller(
            clock=clock,
            require_repository_binding=True,
        )
        request_controller.set_runtime_admission(lambda: not process_baseline.revoked.is_set())
        current_delivery_admission = CurrentDeliveryAdmission(
            session_factory,
            runtime_generation=lambda: lifecycle.runtime_generation,
            buy_suspension_current=lambda work, plan, **kwargs:
                composition.buy_suspension_current(work, plan, **kwargs),
        )

        def delivery_admission(event, now) -> bool:
            return (
                not state.configuration_restart_required()
                and current_delivery_admission(event, now)
                and state.stock_delivery_admission_open()
                and not process_baseline.revoked.is_set()
            )

        def delivery_admission_in_session(session, event, now) -> bool:
            # The same runtime switches, with the source read in the caller's writer.
            return (
                not state.configuration_restart_required()
                and current_delivery_admission.in_session(session, event, now)
                and state.stock_delivery_admission_open()
                and not process_baseline.revoked.is_set()
            )

        delivery_admission.in_session = delivery_admission_in_session
        dispatcher = NotificationDispatcher(
            session_factory,
            channels=(InAppChannel(),),
            clock=clock.now,
            enforce_current_plan=True,
            admission=delivery_admission,
        )
        state = _ProductionRuntimeState(
            config_path=config_path,
            database_path=database_path,
            engine=engine,
            session_factory=session_factory,
            clock=clock,
            request_controller=request_controller,
            process_baseline=process_baseline,
            runtime_generation=lambda: lifecycle.runtime_generation,
            business_commit_admission_open=lambda: lifecycle.business_commit_admission_open,
            publisher=stream.publish_committed,
            dispatcher=dispatcher,
            on_reference_failure=on_reference_failure,
            monitor_contract_version=monitor_contract_version,
            progress_owner=lambda: lifecycle,
        )
        scheduler = MarketSessionScheduler(
            clock=clock,
            is_open_on=state.is_open_on,
            next_index_recovery_at=state.next_index_recovery_at,
            next_stock_recovery_at=state.next_stock_recovery_at,
            next_index_permission_at=state.next_index_permission_at,
        )
        state.bind_permission_scheduler(scheduler)

        def local_operation(operation):
            async def observed(*args):
                return await lifecycle.run_local_progress_unit(operation, *args)

            return observed

        async def checkpoint_wal():
            await read_service.suspend_for_storage(lifecycle.runtime_generation)
            await state.checkpoint_wal()

        async def close_database():
            await read_service.suspend_for_storage(lifecycle.runtime_generation)
            await state.close_database()
            read_service.resume_after_storage(lifecycle.runtime_generation)

        lifecycle = RuntimeLifecycleService(
            clock=clock,
            validate_configuration=local_operation(state.validate_configuration),
            configuration_restart_required=state.configuration_restart_required,
            open_database=local_operation(state.open_database),
            load_active_symbols=local_operation(state.load_active_symbols),
            probe_capabilities=local_operation(state.probe_capabilities),
            can_schedule=state.can_schedule,
            refresh_references=state.refresh_references,
            recover_startup=state.recover_startup,
            revoke_active_recovery_attempts=state.revoke_active_recovery_attempts,
            scheduler=scheduler,
            run_deadline=state.run_deadline,
            next_permission_maintenance_at=state.next_index_permission_at,
            dispatcher=dispatcher,
            request_controller=request_controller,
            checkpoint_wal=checkpoint_wal,
            close_database=close_database,
            health_details=state.health_details,
            liveness_owner=state,
            progress_monotonic=progress_monotonic,
        )
        runtime_states[lifecycle.runtime_generation] = state
        delivery_checks[lifecycle.runtime_generation] = delivery_admission
        return lifecycle

    runtime = runtime_factory()
    from trade_plan_monitor.web.market_index_overview import PersistentMarketIndexOverviewService

    def index_display_authority():
        owner = composition._runtime
        state = runtime_states.get(owner.runtime_generation)
        pipeline = None if state is None else state._pipeline
        if pipeline is None:
            return owner.runtime_generation, None, False
        return (owner.runtime_generation, pipeline.index_source_identity,
            pipeline.index_display_source_current()
            and not any(pipeline._controller.is_permission_blocked(operation) for operation in (
                TushareOperation.INDEX_REALTIME_MINUTES, TushareOperation.INDEX_HISTORICAL_MINUTES,
                TushareOperation.INDEX_DAILY,
            )))

    market_index_read_service = SignedMarketIndexHistoryService(
        source=PersistentMarketIndexHistorySource(unit_of_work_factory),
        cursor_signer=BacktestApiCursorSigner(
            load_or_create_cursor_key(database_path.with_suffix(".cursor.key"))
        ),
        overview_service=PersistentMarketIndexOverviewService(
            unit_of_work_factory, clock=clock.now, authority=index_display_authority,
        ),
    )

    def research_access() -> ResearchMarketAccess:
        from trade_plan_monitor.runtime import production

        owner = composition._runtime
        generation = owner.runtime_generation
        state = runtime_states[generation]
        controller = state._request_controller

        def check_generation(research: bool) -> None:
            if (
                composition._runtime is not owner
                or owner.runtime_generation != generation
                or composition._stopping or composition._stopped
                or not owner.business_commit_admission_open
                or process_baseline.revoked.is_set()
                or state._database_status is not RuntimeResourceStatus.READY
                or state._liveness_revision is None
                or state._configuration is None
            ):
                raise ResearchMarketError("MARKET_ADMISSION_CHANGED")
            if research and not state._configuration.research.enabled:
                raise ResearchMarketError("RESEARCH_DISABLED")

        def check_admission(research: bool) -> None:
            check_generation(research)
            configuration = state._configuration
            if not (configuration.tushare.api_url and configuration.tushare.token):
                raise ResearchMarketError("TUSHARE_NOT_CONFIGURED")
            if not process_baseline.stock_semantic_revision:
                raise ResearchMarketError("STOCK_SEMANTICS_UNAVAILABLE")
            if controller.repository_binding_required and not controller.repository_bound:
                raise ResearchMarketError("MARKET_ADMISSION_CHANGED")
            operations = [TushareOperation.TRADING_CALENDAR]
            if research:
                operations.append(TushareOperation.DAILY_BARS)
            for operation in operations:
                if controller.is_permission_blocked(operation) or (
                    getattr(state._capabilities, operation.value)
                    is ProviderCapabilityStatus.BLOCKED_PERMISSION
                ):
                    raise ResearchMarketError(f"{operation.name}_BLOCKED_PERMISSION")

        def provider() -> TushareMarketDataProvider:
            # Independent observations must never update the monitor's live factor observer.
            transport = state._configuration.tushare.model_copy(update={"timeout_seconds": 15})
            return TushareMarketDataProvider(
                production.create_tushare_client(transport),
                now=clock.now, is_open_on=state.is_open_on,
            )

        settings = state._configuration.research if state._configuration else None
        return ResearchMarketAccess(
            supplement_grants=(
                settings.tushare_supplements
                if settings and settings.auto_fetch_company_data
                else ()
            ),
            controller=controller,
            now=clock.now,
            check_generation=check_generation,
            check_admission=check_admission,
            verify_configuration=state._require_startup_baseline,
            provider_factory=provider,
            work=state.unit_of_work_factory,
        )

    async def load_plan_calendar(exchange, start, end):
        owner = composition._runtime
        state = runtime_states.get(owner.runtime_generation)
        if state is None:
            return None
        if state._pipeline is None:
            return await research_access().load_plan_calendar(
                exchange, start, end, no_pipeline=lambda: state._pipeline is None,
            )
        return await state._pipeline.load_plan_calendar(exchange, start, end)

    async def daily_reevaluate(version_id):
        owner = composition._runtime
        state = runtime_states.get(owner.runtime_generation)
        if state is None or state._pipeline is None:
            return None
        # A manual fact can be recorded without granting new market-data authority.
        if (state.reference_permission_denied
                or state._request_controller.is_permission_blocked(TushareOperation.DAILY_BARS)
                or state._request_controller.is_permission_blocked(
                    TushareOperation.TRADING_CALENDAR
                )):
            return None
        return await state._pipeline.daily_evaluations.reevaluate_version(version_id)

    def current_buy_suspension(work, plan, *, expected_revision=None):
        owner = composition._runtime
        state = runtime_states.get(owner.runtime_generation)
        if state is None or state._pipeline is None:
            return False
        return state._pipeline.buy_suspension_current(work, plan,
            expected_revision=expected_revision)

    def external_owner() -> UUID | None:
        owner = composition._runtime
        state = runtime_states.get(owner.runtime_generation)
        if (
            composition._stopping or composition._stopped or not composition._started
            or state is None or state._database_status is not RuntimeResourceStatus.READY
            or not owner.business_commit_admission_open or state._liveness_revision is None
            or process_baseline.revoked.is_set()
        ):
            return None
        return owner.runtime_generation

    def external_configuration():
        # A local kill switch takes effect before the next send. Opting in from
        # a disabled process needs a restart to establish a fresh scan boundary.
        current = load_application_config(config_path).notifications
        baseline = process_baseline.configuration
        if baseline is None or not baseline.notifications.external_enabled:
            return current.model_copy(update={"external_enabled": False})
        return current

    def external_check(event, now):
        generation = external_owner()
        return generation is not None and delivery_checks[generation](event, now)

    def external_check_in_session(session, event, now):
        # Used by the external send-start writer. It must see the same source
        # version that the writer orders against revocations and new evaluations.
        generation = external_owner()
        return generation is not None and delivery_checks[generation].in_session(
            session, event, now
        )

    external_check.in_session = external_check_in_session

    composition = MonitorWebComposition(
        runtime=runtime,
        runtime_factory=runtime_factory,
        read_service=read_service,
        websocket_service=stream,
        position_service=PersistentPositionOperationService(
            unit_of_work_factory=unit_of_work_factory,
            clock=clock.now,
        ),
        manual_event_risk_service=PersistentManualEventRiskOperationService(
            unit_of_work_factory=unit_of_work_factory,
            clock=clock.now,
        ),
        alert_service=PersistentAlertOperationService(
            unit_of_work_factory=unit_of_work_factory,
            clock=clock.now,
        ),
        market_index_read_service=market_index_read_service,
        legacy_maintenance_factory=unit_of_work_factory,
        daily_reevaluate=daily_reevaluate,
        calendar_loader=load_plan_calendar,
        buy_suspension_current=current_buy_suspension,
        process_baseline=process_baseline,
        research_sessions=session_factory,
        research_access_factory=research_access,
        external_notifications=NotificationService(ExternalAdmission(
            ExternalStore(session_factory), configuration=external_configuration,
            generation=external_owner, admission=external_check, clock=clock.now,
        )),
    )
    health_binding.bind(composition.health)
    return composition


__all__ = [
    "MonitorRuntime",
    "MonitorWebComposition",
    "create_monitor_composition",
    "create_monitor_composition_factory",
]
