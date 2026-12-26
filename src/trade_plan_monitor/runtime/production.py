"""Certified live providers bound to the persistent monitoring services."""

import asyncio
import logging
from bisect import bisect_right
from collections.abc import Callable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from threading import Event, Lock, RLock
from typing import Literal
from uuid import UUID

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from trade_plan_monitor.ai.review import load_explicit_plan_draft_json
from trade_plan_monitor.config import TushareConfiguration
from trade_plan_monitor.decision.buy_suspension import BuySuspensionBatch, transition_buy_suspension
from trade_plan_monitor.decision.entry_route_lifecycle import (
    entry_lifecycle_rule,
    route_attempts_are_owned,
)
from trade_plan_monitor.decision.unified_conditions import requires_daily, requires_minutes
from trade_plan_monitor.decision.unified_lifecycle import _signal_occurrence_id
from trade_plan_monitor.domain.daily_plan_models import (
    DailyEnabledRule,
    DailyResetPolicy,
    DailyTradePlan,
    required_daily_observations,
)
from trade_plan_monitor.domain.daily_plan_validation import obsolete_daily_document
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256, plan_sha256
from trade_plan_monitor.domain.plan_models import (
    DateRangeActivation,
    ExecutableTradePlan,
    ExplicitTradePlan,
    TradePlan,
    TradingDayActivation,
    activation_is_eligible_on,
)
from trade_plan_monitor.domain.unified_plan_models import (
    MinutePriceThreshold,
    UnifiedTradePlan,
    capped_pullback,
    condition_leaves,
    daily_history_limit,
    plan_condition_leaves,
)
from trade_plan_monitor.live_profiles import (
    StockLiveCertification,
    load_index_certification,
    load_stock_certification,
)
from trade_plan_monitor.market_data.aggregation import (
    FiveMinuteBar,
    aggregate_five_minute_bar,
    expected_five_minute_ends,
    five_minute_bucket_end,
)
from trade_plan_monitor.market_data.daily_data import (
    DailyAdmissionError,
    DailyExecutionQuote,
    DailySeries,
    admit_qfq_daily,
)
from trade_plan_monitor.market_data.historical_provider import HistoricalMinuteProfile
from trade_plan_monitor.market_data.models import MinuteBar, TradingDay
from trade_plan_monitor.market_data.opening import OfficialSessionOpen
from trade_plan_monitor.market_data.qfq_factors import (
    QFQ_FACTOR_CONTRACT,
    QfqFactorResolutionError,
    resolve_qfq_factors,
)
from trade_plan_monitor.market_data.sdk_call_boundary import (
    PermissionEndpointResolver,
    resolve_permission_endpoint,
)
from trade_plan_monitor.market_data.sessions import (
    DEFAULT_DATA_GRACE,
    SourceTimeLabel,
    expected_minute_ends,
)
from trade_plan_monitor.market_data.tushare import (
    MinutePermissionEvidence,
    TushareMarketDataProvider,
    TushareProviderError,
)
from trade_plan_monitor.market_data.tushare_client import (
    buy_suspension_source_identity,
    create_tushare_client,
)
from trade_plan_monitor.market_data.tushare_historical import TushareHistoricalMinuteProvider
from trade_plan_monitor.market_index.confirmation import confirmation_index_binding
from trade_plan_monitor.market_index.identity import MAPPING_VERSION, MarketIndexCode
from trade_plan_monitor.market_index.models import MarketIndexHealth, MarketIndexSnapshot
from trade_plan_monitor.market_index.snapshots import MarketIndexSnapshotCoordinator
from trade_plan_monitor.market_index.tushare import (
    TushareMarketIndexCapabilityStatus,
    TushareMarketIndexProvider,
    TushareMarketIndexProviderError,
    TushareMarketIndexSourceTimeLabel,
    certified_tushare_market_index_profile,
    unverified_tushare_market_index_profile,
)
from trade_plan_monitor.runtime.clock import Clock, _canonical_shanghai
from trade_plan_monitor.runtime.close_recovery_evidence import _calendar_open_on
from trade_plan_monitor.runtime.daily_service import (
    DailyRuntimeCycleResult,
    DailyRuntimeEvaluationService,
    DailyRuntimeInputs,
    _alert_only,
)
from trade_plan_monitor.runtime.display_close import (
    DisplayCloseRequest,
    complete_display_close,
    display_close_cutoff,
)
from trade_plan_monitor.runtime.explicit_service import ExplicitRuntimeEvaluationService
from trade_plan_monitor.runtime.health import RecoveryIssueSnapshot, SymbolHealthTracker
from trade_plan_monitor.runtime.historical_close_context import (
    HistoricalCloseUnavailableError,
    HistoricalOfficialContextBuilder,
    StaleHistoricalCloseError,
)
from trade_plan_monitor.runtime.historical_close_evidence import (
    DemandCursor,
    DemandReceipt,
    LegacyHistoricalCloseReader,
    UnknownHistoricalClose,
)
from trade_plan_monitor.runtime.market_indexes import (
    ALWAYS_ON_INDEX_CODES,
    RuntimeMarketIndexBatch,
    RuntimeMarketIndexService,
)
from trade_plan_monitor.runtime.minute_observations import minute_rules
from trade_plan_monitor.runtime.official_close_window import (
    before_first_close,
    fixed_close_window,
    is_close_only,
    verify_daily_window,
)
from trade_plan_monitor.runtime.production_context import ProductionContextBuilder
from trade_plan_monitor.runtime.provider_contract import (
    ProviderSemanticContract,
    load_semantic_contract,
)
from trade_plan_monitor.runtime.reconciliation import (
    MAINTENANCE_INTERVAL,
    RecoveryDisposition,
    RecoveryRequirement,
    RecoverySchedule,
    RecoveryStepResult,
)
from trade_plan_monitor.runtime.recovery import (
    RecoveryAdmissionChangedError,
    RecoveryBatchResult,
    RecoveryErrorCode,
    RecoveryMode,
    RecoveryService,
    RecoverySymbolResult,
    ScopedRecoveryResult,
)
from trade_plan_monitor.runtime.recovery_targets import (
    RecoveryCapture,
    check_minute_coverage,
    completed_minute_ends,
    derive_recovery_target,
    select_current_day_rows,
)
from trade_plan_monitor.runtime.request_control import (
    LIVE_TUSHARE_MIN_INTERVAL,
    LIVE_TUSHARE_TIMEOUT_SECONDS,
    RequestControlError,
    RequestControlErrorCode,
    RequestNotStartedError,
    RequestPriority,
    TushareOperation,
    TushareRequestController,
)
from trade_plan_monitor.runtime.scheduler import (
    DEFAULT_OFFICIAL_CLOSE_ATTEMPTS,
    DeadlineKind,
    MarketDeadline,
)
from trade_plan_monitor.runtime.service import (
    CommittedEventPublisher,
    OfficialCloseCycleStatus,
    RuntimeDeadlineCoordinator,
    RuntimeEvaluationService,
    UnitOfWorkFactory,
)
from trade_plan_monitor.runtime.stock_display_close import StockDisplayCloses
from trade_plan_monitor.runtime.symbol_service import SymbolService
from trade_plan_monitor.state.entry_route_attempts import read_entry_route_attempts
from trade_plan_monitor.state.models import (
    ActivePlan,
    AuditLog,
    EvaluationKind,
    EvaluationLedger,
    EvaluationResult,
    MonitorEvent,
    MonitorSequence,
    PlanActivationState,
    PlanVersion,
    PlanVersionStatus,
    TradingCalendar,
)
from trade_plan_monitor.state.models import (
    DailyBar as StoredDailyBar,
)
from trade_plan_monitor.state.recovery_read_session import require_owned_recovery_session
from trade_plan_monitor.state.repositories import (
    MarketDataIdentityConflictError,
    MarketHistoryRepository,
    MarketReferenceRepository,
)
from trade_plan_monitor.state.research_repository import (
    observed_factors_changed,
    stage_observed_factors,
)

_REFERENCE_DAYS = 366
_DAILY_CALENDAR_MAX_DAYS = 3000
_INDEX_PERMISSION_GUARD = (
    timedelta(seconds=2 * LIVE_TUSHARE_TIMEOUT_SECONDS) + LIVE_TUSHARE_MIN_INTERVAL
)
_PERMISSION_SCOPES = (
    TushareOperation.TRADING_CALENDAR,
    TushareOperation.INDEX_HISTORICAL_MINUTES,
    TushareOperation.INDEX_REALTIME_MINUTES,
    TushareOperation.DAILY_LIMITS,
    TushareOperation.DAILY_BARS,
    TushareOperation.INDEX_DAILY,
    TushareOperation.CURRENT_DAY_MINUTES,
    TushareOperation.REALTIME_MINUTES,
)
_STOCK_MINUTE_SCOPES = _PERMISSION_SCOPES[-2:]


@dataclass(frozen=True, slots=True)
class _StockRecoveryDemand:
    """Latest local observation, not authority to fetch or commit a future attempt."""

    requirement: RecoveryRequirement
    capture: RecoveryCapture | None
    missing_ends: tuple[datetime, ...]
    permission_blocked: bool
    permission_epoch: int
    missing_aggregates: bool = False


@dataclass(frozen=True, slots=True)
class _StockRecoveryFailure:
    """Bounded startup evidence only; never retains an exception or traceback."""

    requirement: RecoveryRequirement
    error_code: RecoveryErrorCode
    next_retry_at: datetime | None


@dataclass(frozen=True, slots=True)
class _StockRecoveryOutcome:
    result: ScopedRecoveryResult | None = None
    guard_invalidated: bool = False


class PermissionMaintenanceResult(StrEnum):
    SKIPPED = "SKIPPED"
    DEFERRED = "DEFERRED"
    PROBED = "PROBED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class PermissionProbeCandidate:
    """One read-only, persisted-evidence permission maintenance candidate."""

    operation: TushareOperation
    anchor_date: date
    raw_due_at: datetime
    next_due_at: datetime
    symbol: str | None = None
    index_code: MarketIndexCode | None = None
    daily_bar_pool: Literal["O", "F"] | None = None


@dataclass(frozen=True, slots=True)
class _UnifiedDailyDemandIdentity:
    symbol: str
    plan_version_id: str
    plan_hash: str
    activation_revision: int


@dataclass(frozen=True, slots=True)
class _UnifiedDailyDemandReceipt:
    identity: _UnifiedDailyDemandIdentity
    captured_at: datetime


@dataclass(frozen=True, slots=True)
class _DailyBarPermissionPreparation:
    """Current-snapshot preparation facts, never reservation or execution authority."""

    status: Literal["PREPARED", "UNKNOWN", "SKIPPED"]
    captured_at: datetime
    reason: str
    candidate: PermissionProbeCandidate | None = None
    receipt: DemandReceipt | _UnifiedDailyDemandReceipt | None = None
    semantic_bound: bool = False
    semantic_revision: str | None = None
    calendar_epoch: int | None = None
    reader: LegacyHistoricalCloseReader | None = None
    session_factory: Callable[[], Session] | None = None


@dataclass(frozen=True, slots=True)
class _PermissionRotationState:
    """One atomic in-memory cursor snapshot advanced only after reservation."""

    last_operation: TushareOperation | None = None
    official_pair: tuple[str, date] | None = None
    fallback_pair: tuple[str, date] | None = None
    next_daily_bar_pool: Literal["O", "F"] = "O"
    current_day_minute_symbol: str | None = None
    realtime_minute_symbol: str | None = None


@dataclass(frozen=True, slots=True)
class _StockMinuteConsumer:
    """Exact current activation identity, not business execution authority."""

    symbol: str
    plan_version_id: str
    plan_hash: str
    family: Literal["LEGACY", "EXPLICIT_RULES", "DAILY_CLOSE_PLAN", "CONDITION_PLAN"]
    activation_revision: int
    activated_at: datetime
    request_date: date


@dataclass(frozen=True, slots=True)
class _StockMinutePermissionPreparation:
    """Frozen owner read facts only; never reserves or starts provider work."""

    status: Literal["PREPARED", "UNKNOWN", "SKIPPED"]
    captured_at: datetime
    reason: str
    candidate: PermissionProbeCandidate | None = None
    consumer: _StockMinuteConsumer | None = None
    semantic_bound: bool = False
    semantic_revision: str | None = None
    source_time_label: SourceTimeLabel | None = None
    provider: TushareMarketDataProvider | None = None
    source: object | None = None
    session_factory: Callable[[], Session] | None = None
    calendar_epoch: int | None = None
    calendar_revoked: Event | None = None


@dataclass(frozen=True, slots=True)
class _PermissionEvidence:
    """One short SQLite read snapshot for bounded permission demand and anchors."""

    calendar_anchor: date | None
    historical_anchor: date | None
    completed_open_days: tuple[date, ...]
    current_open: bool
    legacy_symbols: tuple[str, ...]
    legacy_bar_symbols: tuple[str, ...]
    official_pairs: frozenset[tuple[str, date]]
    legacy_plans: tuple[TradePlan, ...] = ()
    stock_minute_consumers: tuple[_StockMinuteConsumer, ...] = ()


@dataclass(frozen=True, slots=True)
class _FrozenPermissionMarketWindow:
    captured_at: datetime
    latest_start_at: datetime
    deadlines: tuple[tuple[datetime, bool], ...]

    def blocker(self, now: datetime) -> tuple[datetime, bool] | None:
        """Check only immutable market times at queue and SDK worker boundaries."""
        if now < self.captured_at or now > self.latest_start_at:
            raise ValueError("permission market window expired or clock moved backward")
        horizon = now + _INDEX_PERMISSION_GUARD
        return min(
            (
                (due, known) for due, known in self.deadlines
                if due <= horizon and (known or due >= now)
            ),
            key=lambda item: item[0],
            default=None,
        )


@dataclass(frozen=True, slots=True)
class SemanticContractBinding:
    """The durable path and interpretation revision captured for one runtime scope."""

    path: Path
    expected_revision: str


@dataclass(frozen=True, slots=True)
class ProductionSemanticBindings:
    """Explicit opt-in; an absent scope blocks only that scope, with no legacy fallback."""

    stock: SemanticContractBinding | None
    index: SemanticContractBinding | None
    installed_sdk_version: Callable[[], str | None] | None = None


class ReferenceDataUnavailableError(RuntimeError):
    """A completed reference request yielded no usable data required for monitoring."""


class ReferenceDependenciesChangedError(ReferenceDataUnavailableError):
    """Reference acquisition no longer belongs to its captured plan activation."""

    def __init__(self) -> None:
        super().__init__("reference dependencies changed during acquisition")


@dataclass(frozen=True, slots=True)
class PlanReferenceDependency:
    """The complete plan hash binds its requirements to its actual active revision."""

    symbol: str
    family: Literal["LEGACY", "EXPLICIT_RULES", "DAILY_CLOSE_PLAN", "CONDITION_PLAN"]
    plan_hash: str
    plan_version_id: str
    activation_revision: int
    activated_at: datetime


@dataclass(frozen=True, slots=True)
class ReferenceDependencyKey:
    """Reference reuse excludes evidence metadata and unrelated display indexes."""

    trade_date: date
    plans: tuple[PlanReferenceDependency, ...]
    stock_semantic_revision: str | None


def _load_active_plan(document: str) -> ExecutableTradePlan:
    """Load only a complete persisted plan; active partial drafts fail closed."""

    try:
        explicit = load_explicit_plan_draft_json(document).to_executable()
    except ValueError:
        return load_plan_json(document)
    if explicit is None:
        raise RuntimeError("active explicit plan is incomplete")
    return explicit


def create_explicit_runtime_evaluation_service(
    unit_of_work_factory: UnitOfWorkFactory,
    *,
    committed_event_publisher: CommittedEventPublisher | None = None,
    recovery_delivery: bool = False,
    commit_admission: Callable[[], bool] | None = None,
    committed_result_observer=None,
    progress_unit=None,
) -> ExplicitRuntimeEvaluationService:
    """Compose the R09 BUY runtime against the production SQLite/event boundary."""

    return ExplicitRuntimeEvaluationService(
        unit_of_work_factory,
        committed_event_publisher=committed_event_publisher,
        recovery_delivery=recovery_delivery,
        commit_admission=commit_admission,
        committed_result_observer=committed_result_observer,
        progress_unit=progress_unit,
    )


class _CertifiedTushareClient(PermissionEndpointResolver):
    """Check evidence in the provider worker immediately before each SDK call."""

    def __init__(self, client: object, current: Callable[[], bool]) -> None:
        self._client = client
        self._current = current

    def __getattr__(self, operation: str):
        def request(**kwargs):
            if not self._current():
                raise RuntimeError("provider certification is not current")
            return getattr(self._client, operation)(**kwargs)

        return request

    def prepare_permission_endpoint(self, operation: str) -> Callable[..., object]:
        """Finish certification and unwrap this call before the provider's final guard."""
        if not self._current():
            raise RequestNotStartedError("provider certification is not current")
        return resolve_permission_endpoint(self._client, operation)


_GAP_REPAIR_RESERVE = (
    timedelta(seconds=2 * LIVE_TUSHARE_TIMEOUT_SECONDS) + LIVE_TUSHARE_MIN_INTERVAL
)


def _ensure_recovery_complete(result: RecoveryBatchResult) -> None:
    """Fail startup closed when current-day or pending-close recovery is incomplete."""

    failures = tuple(item for item in result.results if item.error_code is not None)
    retryable = {
        RecoveryErrorCode.TRANSIENT,
        RecoveryErrorCode.TIMEOUT,
        RecoveryErrorCode.RATE_LIMITED,
    }
    if (
        failures and not result.pending_close_results and not result.yielded_to_realtime
        and all(item.error_code in retryable for item in failures)
    ):
        codes = {item.error_code for item in failures}
        code = next(
            candidate for candidate in (
                RequestControlErrorCode.RATE_LIMITED,
                RequestControlErrorCode.TIMEOUT,
                RequestControlErrorCode.TRANSIENT,
            ) if RecoveryErrorCode(candidate.value) in codes
        )
        deadlines = tuple(
            item.next_retry_at for item in failures if item.next_retry_at is not None
        )
        raise RequestControlError(
            code,
            TushareOperation.CURRENT_DAY_MINUTES,
            attempts=0,
            next_retry_at=max(deadlines) if deadlines else None,
        )
    if (
        failures
        or any(not item.resolved for item in result.pending_close_results)
        or result.yielded_to_realtime
    ):
        raise RuntimeError("startup recovery failed")


class _FreshIndexProvider:
    """Apply the independent evidence gate before every index acquisition."""

    def __init__(self, provider: TushareMarketIndexProvider, current: Callable[[], bool]) -> None:
        self._provider = provider
        self._current = current

    async def acquire_index_data(
        self,
        *,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
        five_minute_bar_count: int,
        official_daily_bar_count: int,
    ):
        if not self._current():
            raise TushareMarketIndexProviderError
        return await self._provider.acquire_index_data(
            index_code=index_code,
            decision_cutoff=decision_cutoff,
            five_minute_bar_count=five_minute_bar_count,
            official_daily_bar_count=official_daily_bar_count,
        )


class ProductionMonitorPipeline:
    """One runtime's providers, batch coordinator and serial recovery ownership."""

    def __init__(
        self,
        *,
        configuration: TushareConfiguration,
        certification_directory: Path,
        stock_certification: StockLiveCertification | None,
        clock: Clock,
        request_controller: TushareRequestController,
        unit_of_work_factory: UnitOfWorkFactory,
        runtime_generation: UUID,
        publisher: CommittedEventPublisher,
        semantic_bindings: ProductionSemanticBindings | None = None,
        recovery_session_factory: Callable[[], Session] | None = None,
        permission_session_factory: Callable[[], Session] | None = None,
        configuration_current: Callable[[], bool] | None = None,
        generation_current: Callable[[], bool] | None = None,
        admission_revoked: Callable[[], bool] | None = None,
        on_semantic_revoked: Callable[[], None] | None = None,
        recovery_authority_lock=None,
        recovery_authority_epoch: Callable[[], int] | None = None,
        recovery_authority_revoked: Event | None = None,
        permission_market_window: (
            Callable[[datetime, datetime], tuple[tuple[datetime, bool], ...]] | None
        ) = None,
        enable_runtime_status: bool = False,
        progress_owner=None,
    ) -> None:
        self._clock = clock
        self._controller = request_controller
        self._qfq_factor_continuity_plan_hashes = frozenset(
            configuration.qfq_factor_continuity_plan_hashes)
        self._configuration_current = configuration_current or (lambda: True)
        self._generation_current = generation_current or (lambda: True)
        self._admission_revoked = admission_revoked or (lambda: False)
        self._on_semantic_revoked = on_semantic_revoked or (lambda: None)
        self._recovery_authority_lock = (
            recovery_authority_lock if recovery_authority_lock is not None else RLock()
        )
        self._recovery_authority_epoch = recovery_authority_epoch or (lambda: 0)
        self._recovery_authority_revoked = (
            recovery_authority_revoked if recovery_authority_revoked is not None else Event()
        )
        self._runtime_generation = runtime_generation
        self._runtime_status_enabled = enable_runtime_status
        self._status_progress_coverage_installed = False
        self._status_progress_owner = progress_owner if enable_runtime_status else None
        self._runtime_status_sessions = recovery_session_factory
        self._runtime_status_proofs = {}
        self._runtime_status_revision = 0
        # Only the current in-memory slot per symbol; no retained source history.
        self._daily_source_slots = {}
        self._daily_source_serial = 0
        self.stock_display_closes = StockDisplayCloses(
            self, lambda plan: _unified_daily_required(plan) and not _unified_minute_required(plan),
        )
        self._active_recovery_attempts: set[Event] = set()
        self._stock_recovery_schedule = RecoverySchedule()
        self._stock_recovery_demands: dict[str, _StockRecoveryDemand] = {}
        self._stock_recovery_next_at: datetime | None = None
        self._stock_recovery_binding: tuple[object, ...] | None = None
        self._stock_recovery_failures: dict[str, _StockRecoveryFailure] = {}
        self._recovery_configuration_revision = sha256(
            configuration.model_dump_json().encode("utf-8")
        ).hexdigest()
        self._permission_market_window = permission_market_window
        self._work = unit_of_work_factory
        self._certifications = certification_directory
        self._endpoint = str(configuration.api_url).rstrip("/")
        self._stock_evidence = stock_certification
        self._semantic_bindings = semantic_bindings
        self._stock_semantics = self._load_semantic_binding("STOCK")
        self._index_semantics = self._load_semantic_binding("BOARD_INDEX")
        if semantic_bindings is None:
            if stock_certification is None:
                raise ValueError("legacy pipeline requires stock certification")
            stock_label = stock_certification.source_time_label
        elif self._stock_semantics is None:
            stock_label = SourceTimeLabel.UNVERIFIED
        else:
            stock_label = SourceTimeLabel(self._stock_semantics.source_time_label)
        self._calendar: dict[date, bool] = {}
        self._calendar_write_lock = Lock()
        self._calendar_epoch_lock = Lock()
        self._calendar_epoch = 0
        self._calendar_revoked = Event()
        self._historical_probe_deferred_until: datetime | None = None
        self._realtime_probe_deferred_until: datetime | None = None
        self._permission_probe_deferred_until: dict[TushareOperation, datetime] = {}
        self._permission_rotation_state = _PermissionRotationState()
        self._permission_maintenance_lock = asyncio.Lock()
        self._reference_key: ReferenceDependencyKey | None = None
        self._deadline_plans: tuple[ExecutableTradePlan, ...] | None = None
        self._running_deadline = False
        self._deadline_minute_target: datetime | None = None
        self._gap_repair_due_at: datetime | None = None
        self._historical_reader = (
            None
            if recovery_session_factory is None
            else LegacyHistoricalCloseReader(recovery_session_factory)
        )
        self._permission_session_factory = (
            permission_session_factory
            if permission_session_factory is not None
            else recovery_session_factory
        )
        self._permission_demand_reader = (
            None
            if self._permission_session_factory is None
            else LegacyHistoricalCloseReader(self._permission_session_factory)
        )
        self._daily_bar_demand_cursors: dict[str, DemandCursor] = {}
        self._daily_bar_demand_receipts: dict[str, DemandReceipt] = {}
        self._daily_bar_history_after: str | None = None
        self._historical_blocked: dict[str, str] = {}
        self._historical_retry_at: dict[str, datetime] = {}
        self._historical_identity: dict[str, tuple[str, int, datetime]] = {}
        self.reference_stage = TushareOperation.TRADING_CALENDAR
        transport = configuration.model_copy(update={"timeout_seconds": 15})
        self.provider = TushareMarketDataProvider(
            _CertifiedTushareClient(
                create_tushare_client(transport), self._stock_certification_current
            ),
            now=clock.now,
            is_open_on=self.is_open_on,
            source_time_label=stock_label,
            adjustment_observer=self._accept_suspension_factors,
        )
        self.suspension_history = TushareHistoricalMinuteProvider(
            self.provider._client, now=clock.now,
            profile=HistoricalMinuteProfile.TUSHARE_STK_MINS_241_END_V1,
            reference_provider=self.provider)
        index_evidence = (
            None
            if semantic_bindings is not None
            else load_index_certification(
                certification_directory / "tushare-board-index-live.json",
                now=clock.now(),
                endpoint_url=self._endpoint,
            )
        )
        index_profile = (
            certified_tushare_market_index_profile(
                capabilities=index_evidence.capabilities,
                source_time_label=index_evidence.source_time_label,
            )
            if index_evidence is not None and index_evidence.ready_indexes
            else unverified_tushare_market_index_profile()
        )
        if semantic_bindings is not None:
            index_profile = unverified_tushare_market_index_profile()
            if self._index_semantics is not None:
                # The adapter's READY enum authorizes routing within verified scope.
                # It is not current permission or runtime health; snapshots still need
                # validated current responses and no health state is copied here.
                index_profile = certified_tushare_market_index_profile(
                    capabilities={
                        code: (
                            TushareMarketIndexCapabilityStatus.READY
                            if code.value in self._index_semantics.capability_scope
                            else TushareMarketIndexCapabilityStatus.DEFERRED
                        )
                        for code in MarketIndexCode
                    },
                    source_time_label=TushareMarketIndexSourceTimeLabel(
                        self._index_semantics.source_time_label
                    ),
                )
        self._index_evidence = index_evidence
        self.index_provider = TushareMarketIndexProvider(
            profile=index_profile,
            client=_CertifiedTushareClient(
                create_tushare_client(transport), self._index_certification_current
            ),
            request_controller=request_controller,
            now=clock.now,
        )
        self.index_service = RuntimeMarketIndexService(
            MarketIndexSnapshotCoordinator(
                _FreshIndexProvider(self.index_provider, self._index_certification_current),
                clock=clock,
                progress_owner=self._status_progress_owner,
            )
        )
        self._confirmation_index: dict[MarketIndexCode, MarketIndexSnapshot] = {}
        self.index_source_identity = sha256((self._recovery_configuration_revision + ":" + (
            self._index_semantics.semantic_revision if self._index_semantics is not None
            else str(self._index_evidence)
        )).encode("utf-8")).hexdigest()
        self.health_tracker = SymbolHealthTracker(stale_after=timedelta(seconds=90))
        self.symbols = SymbolService(
            provider=self.provider,
            request_controller=request_controller,
            active_symbols=self.active_symbols,
            persist_minutes=self.persist_minutes,
            load_minutes=self.load_minutes,
            persist_five_minute=self.persist_five_minute,
            is_open_on=self.is_open_on,
            health_tracker=self.health_tracker,
            clock=clock,
            progress_unit=self._status_progress_unit if enable_runtime_status else None,
        )
        context_builder = ProductionContextBuilder(unit_of_work_factory)
        self.evaluations = RuntimeEvaluationService(
            fetch_minutes=self._reject_refetch,
            fetch_official_daily=self.fetch_official_daily,
            official_observed_at=lambda requested: max(requested, clock.now()),
            unit_of_work_factory=unit_of_work_factory,
            context_builder=context_builder,
            official_context_builder=context_builder,
            committed_event_publisher=publisher,
            market_index_service=self.index_service,
            runtime_generation=runtime_generation,
            clock=clock,
            recovery_delivery=True,
            commit_admission=self._decision_commit_current,
            index_commit_admission=self._index_commit_current,
            index_source_identity=self.index_source_identity,
            committed_result_observer=(
                self._observe_status_commit if enable_runtime_status else None
            ),
            progress_unit=self._status_progress_unit if enable_runtime_status else None,
        )
        self.historical_evaluations = (
            None
            if self._historical_reader is None
            else RuntimeEvaluationService(
                fetch_minutes=self._reject_refetch,
                fetch_official_daily=self.fetch_official_daily,
                official_observed_at=lambda requested: max(requested, clock.now()),
                unit_of_work_factory=unit_of_work_factory,
                context_builder=context_builder,
                official_context_builder=HistoricalOfficialContextBuilder(
                    self._historical_reader,
                ),
                committed_event_publisher=publisher,
                market_index_service=self.index_service,
                runtime_generation=runtime_generation,
                clock=clock,
                recovery_delivery=True,
                commit_admission=self._decision_commit_current,
                index_commit_admission=self._index_commit_current,
                committed_result_observer=(
                    self._observe_status_commit if enable_runtime_status else None
                ),
                progress_unit=self._status_progress_unit if enable_runtime_status else None,
            )
        )
        self.explicit_evaluations = create_explicit_runtime_evaluation_service(
            unit_of_work_factory,
            committed_event_publisher=publisher,
            recovery_delivery=True,
            commit_admission=self._decision_commit_current,
            committed_result_observer=(
                self._observe_status_commit if enable_runtime_status else None
            ),
            progress_unit=self._status_progress_unit if enable_runtime_status else None,
        )
        self.coordinator = RuntimeDeadlineCoordinator(
            clock=clock,
            active_plans=self.deadline_plans,
            symbol_service=self.symbols,
            evaluation_service=self.evaluations,
            explicit_evaluation_service=self.explicit_evaluations,
            daily_evaluation_service=DailyRuntimeEvaluationService(
                unit_of_work_factory,
                buy_suspension_current=self.buy_suspension_current,
                prepare_inputs=self.prepare_daily_inputs,
                committed_event_publisher=publisher,
                committed_result_observer=(
                    self._observe_status_commit if enable_runtime_status else None
                ),
                clock=clock.now,
                commit_admission=self._decision_commit_current,
            ),
        )
        self.daily_evaluations = self.coordinator._daily_evaluation_service
        self._daily_basis_cache = {}
        self.recovery = RecoveryService(
            provider=self.provider,
            request_controller=request_controller,
            active_symbols=self.active_symbols,
            persist_minutes=self.persist_minutes,
            is_open_on=self.is_open_on,
            realtime_pending=self._realtime_pending,
            buy_suspension_pending=self._buy_suspension_pending,
        )
        self._status_progress_coverage_installed = (
            enable_runtime_status
            and self._runtime_status_sessions is not None
            and progress_owner is not None
            and all(
                callable(getattr(progress_owner, method, None))
                for method in (
                    "begin_progress_step",
                    "begin_progress_step_at",
                    "complete_progress_step",
                    "progress_monotonic_now",
                )
            )
        )

    def _observe_status_commit(self, plan, result, consumed_inputs) -> None:
        """Publish proof only from a real commit, never from a GET or duplicate."""
        if not self._runtime_status_enabled or self._runtime_status_sessions is None:
            return
        from trade_plan_monitor.runtime.status_authority import capture_completion_proof
        epoch = self._recovery_authority_epoch()
        proof = None
        if self._decision_commit_current():
            with self._runtime_status_sessions() as session, session.begin():
                proof = capture_completion_proof(session, plan=plan, result=result,
                    runtime_generation=self._runtime_generation,
                    configuration_revision=self._recovery_configuration_revision,
                    now=self._clock.now(), consumed_inputs=consumed_inputs,
                    daily_admission=self._daily_source_current(plan, self._clock.now()))
        if (epoch != self._recovery_authority_epoch() or not self._decision_commit_current()):
            proof = None
        self._runtime_status_proofs[plan.symbol] = proof
        self._runtime_status_revision += 1

    def _daily_source_scope(self, plan, now, target):
        """Exact existing owner/source identities, independent of provider labels."""
        if (not self._runtime_status_enabled or not isinstance(plan, UnifiedTradePlan)
                or not self._decision_commit_current()
                or self._recovery_authority_revoked.is_set()
                or self._controller.is_permission_blocked(TushareOperation.DAILY_BARS)):
            return None
        with self._work() as work:
            identity = self._recovery_identity(work, plan.symbol, now)
            days = work.references.list_trading_days(
                plan.market, now.date() - timedelta(days=366), now.date())
        latest = next((day.cal_date for day in reversed(days)
            if day.is_open and datetime.combine(day.cal_date, time(15), now.tzinfo) <= now), None)
        if (identity is None or identity[3] != plan_sha256(plan)
                or latest is None or target != latest):
            return None
        client = self.provider._client
        return (identity, self._runtime_generation, self._recovery_configuration_revision,
            self._recovery_authority_epoch(), id(self._recovery_authority_revoked),
            id(self.provider), id(client), id(getattr(client, "_client", client)),
            # Retain the objects so their identity integers cannot be recycled.
            self.provider, client, getattr(client, "_client", client),
            self.provider._source_time_label, now.date(), target)

    def _daily_source_begin(self, plan, now, target, *, complete):
        if not self._runtime_status_enabled:
            return None
        scope = self._daily_source_scope(plan, now, target)
        old = self._daily_source_slots.get(plan.symbol)
        if scope is None:
            if old is not None:
                self._daily_source_slots.pop(plan.symbol)
                self._runtime_status_revision += 1
            return None
        if old is None or old[0] != scope:
            self._daily_source_serial += 1
            old = (scope, self._daily_source_serial, 0, None)
            self._runtime_status_revision += 1
        # Successful historical reuse cannot supersede an in-flight full admission.
        slot = (scope, old[1], old[2] + int(complete), old[3])
        self._daily_source_slots[plan.symbol] = slot
        return slot[:3]

    def _daily_source_finish(self, plan, captured, series, now):
        """A late obsolete success or failure cannot replace a newer slot."""
        if captured is None:
            return
        slot = self._daily_source_slots.get(plan.symbol)
        if slot is None or slot[:3] != captured:
            return
        from trade_plan_monitor.decision.models import OfficialCloseEvaluationTarget
        from trade_plan_monitor.runtime.status_authority import DailySourceAdmission, _fingerprint

        current = self._daily_source_scope(plan, now, captured[0][-1]) == captured[0]
        admission = None
        if (current and series is not None and series.adjustment_as_of == now.date()
                and series.cutoff <= now and series.bars[-1].trade_date == captured[0][-1]):
            admission = DailySourceAdmission(_fingerprint("condition-daily-source-v1", series),
                now, OfficialCloseEvaluationTarget(trade_date=series.bars[-1].trade_date))
        if admission is None or slot[3] != admission:
            # A real revocation also fences earlier full work, even if already unknown.
            self._daily_source_slots[plan.symbol] = (
                *slot[:2], slot[2] + int(admission is None), admission)
            self._runtime_status_revision += 1

    def _daily_source_current(self, plan, now):
        slot = self._daily_source_slots.get(plan.symbol)
        if slot is None:
            return None
        if self._daily_source_scope(plan, now, slot[0][-1]) != slot[0]:
            self._daily_source_slots.pop(plan.symbol)
            self._runtime_status_revision += 1
            return None
        return slot[3]

    @contextmanager
    def _status_progress_unit(self, *, timeout_seconds: float):
        """One actual sequential unit, with no timer-based progress touching."""
        owner = self._status_progress_owner
        token = (None if owner is None else
                 owner.begin_progress_step(timeout_seconds=timeout_seconds))
        try:
            yield
        except RequestControlError as error:
            # The awaited controller has returned and installed its retry/permission
            # facts; observation of that bounded failure is genuine local progress.
            retry_at = error.next_retry_at
            if (owner is not None and retry_at is None
                    and error.code is RequestControlErrorCode.BLOCKED_PERMISSION):
                retry_at = self._controller.permission_retry_at(error.operation)
            if (owner is not None and retry_at is not None
                    and error.code in {
                        RequestControlErrorCode.BLOCKED_PERMISSION,
                        RequestControlErrorCode.RATE_LIMITED,
                        RequestControlErrorCode.TRANSIENT,
                        RequestControlErrorCode.TIMEOUT,
                    }):
                owner.complete_progress_step(
                    token, next_wake_at=self._clock.now() + MAINTENANCE_INTERVAL,
                )
            raise
        else:
            if owner is not None:
                owner.complete_progress_step(
                    token, next_wake_at=self._clock.now() + MAINTENANCE_INTERVAL,
                )

    @property
    def runtime_status_progress_coverage_ready(self) -> bool:
        """Complete installed unit instrumentation, independent of bootstrap completion."""
        return self._status_progress_coverage_installed

    @property
    def runtime_status_progress_ready(self) -> bool:
        return self.runtime_status_progress_coverage_ready

    def runtime_status_snapshot(self):
        """Retain the plan-only callers' three-part snapshot interface."""
        token, revision, plans, _dependencies = self.runtime_status_capture()
        return token, revision, plans

    def runtime_status_capture(self):
        """Freeze real installed identities/work on the owner loop; never synchronize queues."""
        if not self._runtime_status_enabled or self._runtime_status_sessions is None:
            raise RuntimeError("Runtime status authority is not enabled")
        from trade_plan_monitor.decision.models import (
            IntradayEvaluationTarget,
            OfficialCloseEvaluationTarget,
        )
        from trade_plan_monitor.market_index.requirements import plan_index_fact_requests
        from trade_plan_monitor.notifications.current_delivery import _current_bucket
        from trade_plan_monitor.runtime.status_authority import PlanReadAuthority
        from trade_plan_monitor.state.models import ActivePlan, PendingOfficialClose, PlanVersion

        scopes = []
        schedule = {
            item.requirement.scope_key: item for item in self._stock_recovery_schedule.snapshot()
        }
        now = self._clock.now()
        with self._runtime_status_sessions() as session, session.begin():
            rows = session.scalars(select(ActivePlan).order_by(ActivePlan.symbol).limit(11)).all()
            if len(rows) > 10:
                raise RuntimeError("Too many active plans for runtime status")
            for symbol in self._daily_source_slots.keys() - {row.symbol for row in rows}:
                self._daily_source_slots.pop(symbol)
                self._runtime_status_revision += 1
            for row in rows:
                version = session.get(PlanVersion, row.plan_version_id)
                if version is None:
                    raise RuntimeError("Active runtime plan is unavailable")
                if obsolete_daily_document(version.payload_json):
                    continue
                plan = _load_active_plan(version.payload_json)
                if not isinstance(plan, UnifiedTradePlan):
                    scopes.append(PlanReadAuthority(symbol=row.symbol,
                        plan_version_id=row.plan_version_id, plan_hash=version.plan_hash,
                        activation_revision=row.revision,
                        plan_family="EXPLICIT_RULES" if type(plan) is ExplicitTradePlan
                            else "LEGACY_LOW_BUY",
                        target=None, pending_reason="LEGACY_PLANS_REQUIRE_REVIEW",
                        blocked=True))
                    continue
                from trade_plan_monitor.runtime.status_authority import condition_status_target
                proof = self._runtime_status_proofs.get(row.symbol)
                target = condition_status_target(
                    session, plan=plan, now=now, proof=proof,
                    activated_at=datetime.fromisoformat(row.activated_at),
                )
                valid = (proof is not None and proof.runtime_generation == self._runtime_generation
                    and proof.configuration_revision == self._recovery_configuration_revision
                    and proof.plan_version_id == row.plan_version_id
                    and proof.plan_hash == version.plan_hash
                    and proof.activation_revision == row.revision and proof.target == target
                    and self._configuration_current() and self._generation_current()
                    and not self._admission_revoked())
                reason = ("NEEDS_RESTART" if not self._configuration_current()
                    else "SEMANTICS_INCOMPATIBLE" if not self._stock_certification_current()
                    else "GENERATION_CHANGED"
                    if not self._generation_current() or self._admission_revoked()
                    else "AWAITING_FIRST_EVALUATION")
                valid = valid and reason == "AWAITING_FIRST_EVALUATION"
                scopes.append(PlanReadAuthority(symbol=row.symbol,
                    plan_version_id=row.plan_version_id, plan_hash=version.plan_hash,
                    activation_revision=row.revision, plan_family="CONDITION_PLAN",
                    target=target, completion=proof if valid else None,
                    daily_admission=self._daily_source_current(plan, now),
                    display_close=(self.stock_display_closes.get(row, version.plan_hash, now)
                                   if reason == "AWAITING_FIRST_EVALUATION" else None),
                    blocked=reason != "AWAITING_FIRST_EVALUATION", pending_reason=reason))
                continue
                explicit = type(plan) is ExplicitTradePlan
                target_end = _current_bucket(session, plan, now)
                target = (
                    None if target_end is None else IntradayEvaluationTarget(bucket_end=target_end)
                )
                proof = self._runtime_status_proofs.get(row.symbol)
                pending = session.scalar(
                    select(PendingOfficialClose).where(PendingOfficialClose.symbol == row.symbol)
                )
                if pending is not None:
                    target = OfficialCloseEvaluationTarget(trade_date=pending.trade_date)
                elif (
                    not explicit
                    and proof is not None
                    and isinstance(proof.target, OfficialCloseEvaluationTarget)
                    and proof.runtime_generation == self._runtime_generation
                    and proof.configuration_revision == self._recovery_configuration_revision
                    and proof.symbol == row.symbol
                    and proof.plan_family == "LEGACY_LOW_BUY"
                    and proof.plan_version_id == row.plan_version_id
                    and proof.plan_hash == version.plan_hash
                    and proof.activation_revision == row.revision
                    and target_end is not None
                    and target_end.time() == time(15)
                    and proof.target.trade_date == target_end.date()
                ):
                    # A real committed close clears its pending row. Its owned
                    # target remains official until a new applicable bucket;
                    # a historical result alone cannot install this authority.
                    target = proof.target
                key = f"stock-prefix:{row.symbol}"
                demand, step = self._stock_recovery_demands.get(key), schedule.get(key)
                if proof is not None and proof.target != target:
                    proof = None
                reason, blocked, recovery = "AWAITING_FIRST_EVALUATION", False, False
                if not self._configuration_current():
                    reason, blocked, proof = "NEEDS_RESTART", True, None
                elif not self._stock_certification_current():
                    reason, blocked, proof = "SEMANTICS_INCOMPATIBLE", True, None
                elif not self._generation_current() or self._admission_revoked():
                    reason, blocked, proof = "GENERATION_CHANGED", True, None
                elif (
                    not explicit
                    and plan_index_fact_requests(plan)
                    and not self._index_certification_current()
                ):
                    reason, blocked, proof = "SEMANTICS_INCOMPATIBLE", True, None
                elif pending is not None or row.symbol in self._historical_blocked:
                    reason, recovery, proof = "CLOSE_PENDING", True, None
                elif demand is not None and demand.permission_blocked:
                    reason, blocked, proof = "PERMISSION_DENIED", True, None
                elif demand is not None and (demand.missing_ends or demand.missing_aggregates):
                    reason, recovery, proof = "COVERAGE_INCOMPLETE", True, None
                scopes.append(
                    PlanReadAuthority(
                        symbol=row.symbol,
                        plan_version_id=row.plan_version_id,
                        plan_hash=version.plan_hash,
                        activation_revision=row.revision,
                        plan_family="EXPLICIT_RULES" if explicit else "LEGACY_LOW_BUY",
                        target=target,
                        completion=proof,
                        evaluation_due=(
                            target_end is not None
                            and now.date() == target_end.date()
                            and time(9, 35) <= now.time() < time(15)
                            and not time(11, 30) <= now.time() < time(13)
                        ),
                        pending_reason=reason,
                        recovery_pending=recovery,
                        blocked=blocked,
                        next_retry_at=None if step is None else step.next_retry_at,
                    )
                )
        dependencies = self.runtime_status_dependencies_snapshot()
        token = (
            self._runtime_generation,
            self._runtime_status_revision,
            self._recovery_authority_epoch(),
            self._calendar_epoch,
            self._configuration_current(),
            self._generation_current(),
            self._admission_revoked(),
            self._reference_key,
            dependencies,
        )
        return token, self._recovery_configuration_revision, tuple(scopes), dependencies

    def runtime_status_dependencies_snapshot(self):
        """Freeze actual desired dependencies without fetching or advancing queues."""
        from trade_plan_monitor.decision.models import IntradayEvaluationTarget
        from trade_plan_monitor.runtime.status_authority import DependencyReadAuthority

        now = self._clock.now()
        capture = derive_recovery_target(now=now, is_open_on=self.is_open_on)
        ends = completed_minute_ends(capture)
        target_end = next((end for end in reversed(ends) if end.minute % 5 == 0), None)
        target = None if target_end is None else IntradayEvaluationTarget(bucket_end=target_end)
        current_calendar = self._calendar.get(now.date())
        dependencies = [DependencyReadAuthority(
            scope_key="calendar:SSE", kind="CALENDAR",
            status="READY" if current_calendar is not None else "WAITING",
            reason_code=None if current_calendar is not None else "CALENDAR_UNKNOWN",
            target=target, data_cutoff=None,
            required_count=1, completed_count=int(current_calendar is not None),
        )]
        latest = self.index_service.latest_snapshots()
        retries = {code: due for code, _cutoff, _first, _attempts, due
                   in self.index_service.recovery_records()}
        desired = set(ALWAYS_ON_INDEX_CODES)
        plans = self.active_plans()
        for plan in plans:
            if isinstance(plan, TradePlan) and plan.reference_market is not None:
                desired.add(plan.reference_market.index_code)
        index_ready = []
        index_certified = self._index_certification_current()
        for code in sorted(desired, key=lambda code: code.value):
            snapshot = latest.get(code)
            current = (snapshot is not None and target_end is not None
                       and snapshot.decision_cutoff == target_end)
            ready = current and snapshot.health is MarketIndexHealth.LIVE
            index_ready.append(bool(ready))
            if not index_certified:
                state, reason = "BLOCKED", "SEMANTICS_INCOMPATIBLE"
            elif self.index_provider._profile.capabilities[code] is not (
                TushareMarketIndexCapabilityStatus.READY
            ):
                state, reason = "BLOCKED", "HISTORY_UNAVAILABLE"
            elif ready:
                state, reason = "READY", None
            elif code in retries:
                state, reason = "RECOVERING", "PROVIDER_UNAVAILABLE"
            elif current and snapshot.health is MarketIndexHealth.BLOCKED:
                state, reason = "BLOCKED", "PROVIDER_UNAVAILABLE"
            else:
                state, reason = "WAITING", "PUBLICATION_PENDING"
            dependencies.append(DependencyReadAuthority(
                scope_key=f"index:{code.value}", kind="INDEX", index_code=code.value,
                status=state, reason_code=reason, target=target,
                data_cutoff=None if snapshot is None else snapshot.completed_bucket_at,
                next_retry_at=retries.get(code),
                required_count=None if target is None else 1,
                completed_count=None if target is None else int(bool(ready)),
            ))
        # Current immutable validated snapshots prove both declared index source
        # operations; permission blocks remain independent of cached inputs.
        for operation, label in (
            (TushareOperation.INDEX_HISTORICAL_MINUTES, "idx_mins"),
            (TushareOperation.INDEX_REALTIME_MINUTES, "rt_idx_min_daily"),
            (TushareOperation.INDEX_DAILY, "index_daily"),
        ):
            denied = self._controller.is_permission_blocked(operation)
            ready = bool(index_ready) and all(index_ready) and not denied
            dependencies.append(DependencyReadAuthority(
                scope_key=f"provider:index:{label}", kind="PROVIDER",
                status="BLOCKED" if denied else "READY" if ready else "WAITING",
                reason_code=("PERMISSION_DENIED" if denied else None if ready
                             else "PUBLICATION_PENDING"),
                target=target, data_cutoff=target_end if ready else None,
                next_retry_at=self._controller.permission_retry_at(operation),
                required_count=None if target is None else len(index_ready),
                completed_count=None if target is None else sum(index_ready),
            ))
        exchanges = sorted({"SSE", *(plan.market for plan in plans)})
        with self._work() as work:
            calendars = {
                exchange: work.references.list_trading_days(exchange, now.date(), now.date())
                for exchange in exchanges
            }
        for exchange in exchanges:
            if exchange == "SSE":
                continue
            known = len(calendars[exchange]) == 1
            dependencies.append(DependencyReadAuthority(
                scope_key=f"calendar:{exchange}", kind="CALENDAR",
                status="READY" if known else "WAITING",
                reason_code=None if known else "CALENDAR_UNKNOWN",
                target=target, required_count=1, completed_count=int(known),
            ))
        desired_stock = []
        if plans:
            desired_stock.append((TushareOperation.REALTIME_MINUTES, "rt_min"))
            if self._stock_recovery_demands:
                desired_stock.append((TushareOperation.CURRENT_DAY_MINUTES, "stk_mins"))
        if any(isinstance(plan, TradePlan) for plan in plans):
            desired_stock.extend((
                (TushareOperation.DAILY_LIMITS, "stk_limit"),
                (TushareOperation.DAILY_BARS, "daily"),
            ))
        elif (self._controller.is_permission_blocked(TushareOperation.DAILY_BARS)
              and any(_unified_daily_required(plan) for plan in plans)):
            # Daily bars and adjustment factors share a permission. A close-only plan
            # has no intraday reference count, even when the calendar is current.
            dependencies.append(DependencyReadAuthority(
                scope_key="provider:stock:daily", kind="PROVIDER", status="BLOCKED",
                reason_code="PERMISSION_DENIED", target=None, data_cutoff=None,
                next_retry_at=self._controller.permission_retry_at(TushareOperation.DAILY_BARS),
                required_count=None, completed_count=None,
            ))
        references_current = self._reference_key == self._reference_dependency_key(
            now.date(), plans,
        )
        for operation, label in [(TushareOperation.TRADING_CALENDAR, "trade_cal"), *desired_stock]:
            denied = self._controller.is_permission_blocked(operation)
            if operation is TushareOperation.TRADING_CALENDAR:
                required = len(exchanges)
                completed = sum(len(rows) == 1 for rows in calendars.values())
                exact = True
            elif operation in (TushareOperation.DAILY_LIMITS, TushareOperation.DAILY_BARS):
                required = sum(isinstance(plan, TradePlan) for plan in plans)
                completed = required if references_current else 0
                exact = target is not None
            else:
                required = len(plans)
                completed = 0
                for plan in plans:
                    proof = self._runtime_status_proofs.get(plan.symbol)
                    demand = self._stock_recovery_demands.get(f"stock-prefix:{plan.symbol}")
                    verified = (proof is not None and proof.target == target
                                and proof.plan_hash == plan_sha256(plan))
                    verified = verified or (
                        demand is not None and demand.capture is not None
                        and target_end is not None and not demand.missing_ends
                        and demand.capture.target.completed_minute_end >= target_end
                        and not demand.permission_blocked
                    )
                    completed += int(verified)
                exact = target is not None
            ready = exact and completed == required and not denied
            cooldown = self._controller.cooldown_until
            cooling = cooldown is not None and cooldown > now
            dependencies.append(DependencyReadAuthority(
                scope_key=f"provider:stock:{label}", kind="PROVIDER",
                status=("BLOCKED" if denied else "READY" if ready else
                        "RECOVERING" if cooling else "WAITING"),
                reason_code=("PERMISSION_DENIED" if denied else None if ready else
                             "RATE_LIMITED" if cooling else "REFERENCE_PENDING"
                             if operation is TushareOperation.TRADING_CALENDAR else
                             "COVERAGE_INCOMPLETE"),
                target=target, data_cutoff=target_end if ready else None,
                next_retry_at=(self._controller.permission_retry_at(operation)
                               if denied else cooldown if cooling else None),
                required_count=required if exact else None,
                completed_count=completed if exact else None,
            ))
        return tuple(sorted(dependencies, key=lambda item: item.scope_key))

    def _load_semantic_binding(self, surface: str) -> ProviderSemanticContract | None:
        bindings = self._semantic_bindings
        if bindings is None:
            return None
        binding = bindings.stock if surface == "STOCK" else bindings.index
        if binding is None:
            return None
        version_options = (
            {}
            if bindings.installed_sdk_version is None
            else {"installed_sdk_version": bindings.installed_sdk_version}
        )
        record = load_semantic_contract(
            binding.path, now=self._clock.now(), endpoint_url=self._endpoint, **version_options
        )
        if (
            record is None
            or record.surface != surface
            or record.semantic_revision != binding.expected_revision
        ):
            return None
        return record

    def _stock_certification_current(self) -> bool:
        if not self._configuration_current():
            return False
        if self._semantic_bindings is not None:
            current = (
                self._stock_semantics is not None
                and self._load_semantic_binding("STOCK") is not None
            )
            if not current and self._stock_semantics is not None:
                self._on_semantic_revoked()
            return current
        evidence = load_stock_certification(
            self._certifications / "tushare-stock-live.json",
            now=self._clock.now(),
            endpoint_url=self._endpoint,
        )
        return evidence is not None and evidence.ready and evidence == self._stock_evidence

    def _decision_commit_current(self) -> bool:
        """Check frozen production authority just before a synchronous decision commit."""

        return (
            self._configuration_current()
            and self._stock_certification_current()
            and self._generation_current()
            and not self._admission_revoked()
        )

    def _index_commit_current(self, prepared: RuntimeMarketIndexBatch) -> bool:
        """Permit independent index status; require index evidence for nonblocked captures."""

        if not self._configuration_current() or not self._generation_current():
            return False
        if all(
            snapshot.health is MarketIndexHealth.BLOCKED
            for snapshot in prepared.snapshots_by_index.values()
        ):
            return not self._admission_revoked()
        return self._index_certification_current() and not self._admission_revoked()

    def _index_certification_current(self) -> bool:
        if not self._configuration_current():
            return False
        if self._semantic_bindings is not None:
            current = (
                self._index_semantics is not None
                and self._load_semantic_binding("BOARD_INDEX") is not None
            )
            if not current and self._index_semantics is not None:
                self._on_semantic_revoked()
            return current
        evidence = load_index_certification(
            self._certifications / "tushare-board-index-live.json",
            now=self._clock.now(),
            endpoint_url=self._endpoint,
        )
        return evidence is not None and evidence == self._index_evidence

    def index_display_source_current(self) -> bool:
        """Read source authority without probing or publishing a revocation."""
        if (
            not self._configuration_current() or not self._generation_current()
            or self._admission_revoked()
        ):
            return False
        if self._semantic_bindings is not None:
            return (
                self._index_semantics is not None
                and self._load_semantic_binding("BOARD_INDEX") is not None
            )
        evidence = load_index_certification(
            self._certifications / "tushare-board-index-live.json",
            now=self._clock.now(),
            endpoint_url=self._endpoint,
        )
        return evidence is not None and evidence == self._index_evidence

    def _persisted_active_plans(self) -> tuple[ExecutableTradePlan, ...]:
        with self._work() as work:
            records, _ = work.plans.list_version_details(
                offset=0,
                limit=11,
                status=PlanVersionStatus.ACTIVE,
            )
        if len(records) > 10:
            raise ValueError("production supports at most ten active plans")
        return tuple(
            sorted(
                (
                    _load_active_plan(record.payload_json)
                    for record in records
                    if not obsolete_daily_document(record.payload_json)
                    and isinstance(load_plan_json(record.payload_json), UnifiedTradePlan)
                ),
                key=lambda plan: plan.symbol,
            )
        )

    def active_plans(
        self,
        market_date: date | None = None,
    ) -> tuple[ExecutableTradePlan, ...]:
        """Return persisted ACTIVE plans eligible for one market date."""

        effective_date = self._clock.now().date() if market_date is None else market_date
        if isinstance(effective_date, datetime) or not isinstance(effective_date, date):
            raise TypeError("market_date must be a date")
        plans = self._persisted_active_plans()
        with self._work() as work:
            return tuple(
                plan
                for plan in plans
                if activation_is_eligible_on(plan.activation, effective_date)
                or _daily_risk_monitoring_required(work.daily.session, plan, self._clock.now())
            )


    def active_symbols(self) -> tuple[str, ...]:
        return tuple(plan.symbol for plan in self.active_plans())

    def deadline_plans(self) -> tuple[ExecutableTradePlan, ...]:
        if self._deadline_plans is None:
            raise RuntimeError("deadline plan capture is unavailable")
        return self._deadline_plans

    def is_open_on(self, trade_date: date) -> bool | None:
        # Called inside provider workers: deliberately no database access.
        return self._calendar.get(trade_date)

    def _realtime_pending(self) -> bool:
        if (
            self._running_deadline
            or self._controller.active_count
            or self._controller.waiting_count
        ):
            return True
        due_at = self._gap_repair_due_at
        return due_at is not None and self._clock.now() + _GAP_REPAIR_RESERVE >= due_at

    def _buy_suspension_pending(self) -> bool:
        """The current duty's required guard must not yield to that same duty.

        Keep controller contention and the next realtime reservation intact;
        ordinary background recovery still yields while a duty is running.
        """
        if self._controller.active_count or self._controller.waiting_count:
            return True
        due_at = self._gap_repair_due_at
        return due_at is not None and self._clock.now() + _GAP_REPAIR_RESERVE >= due_at

    def _next_deadline_due_at(self, deadline: MarketDeadline) -> datetime | None:
        if deadline.bar_end is None:
            return None
        grace = deadline.due_at - deadline.bar_end
        next_minute = next(
            (
                bar_end + grace
                for bar_end in expected_minute_ends(
                    deadline.trade_date,
                    is_open=self.is_open_on(deadline.trade_date),
                )
                if bar_end > deadline.bar_end
            ),
            None,
        )
        if next_minute is not None:
            return next_minute
        return datetime.combine(
            deadline.trade_date,
            DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0],
            deadline.due_at.tzinfo,
        )

    async def _repair_detected_gaps(
        self,
        *,
        deadline: MarketDeadline,
        plans: tuple[ExecutableTradePlan, ...],
    ) -> None:
        # Market work records demand only. Physical repair belongs to a later
        # owned stock ticket, preserving its scope, retry floor and reserve.
        self._synchronize_authorized_stock_recovery()

    async def _request(self, operation: TushareOperation, call: Callable[[], object], key: str):
        self.reference_stage = operation
        return await self._controller.execute(
            operation,
            call,
            work_key=key,
            priority=RequestPriority.RECOVERY,
        )

    def _calendar_permission_anchor(self) -> date | None:
        """Choose a completed locally persisted day; absence never authorizes a probe."""

        yesterday = self._clock.now().date() - timedelta(days=1)
        with self._work() as work:
            days = work.references.list_trading_days(
                "SSE", yesterday - timedelta(days=6), yesterday,
            )
        return None if not days else days[-1].cal_date

    def _read_permission_evidence(
        self, now: datetime, *, include_legacy: bool, include_history: bool,
    ) -> _PermissionEvidence:
        """Read calendar, demand and official rows inside one bounded transaction."""

        with self._work() as work:
            active_plans: tuple[ExecutableTradePlan, ...] = ()
            if include_legacy:
                records, _ = work.plans.list_version_details(
                    offset=0, limit=11, status=PlanVersionStatus.ACTIVE,
                )
                if len(records) > 10:
                    raise ValueError("production supports at most ten active plans")
                active_plans = tuple(
                    _load_active_plan(record.payload_json)
                    for record in records
                    if not obsolete_daily_document(record.payload_json)
                )
            return self._permission_evidence_from_repositories(
                now, work.references, work.history, active_plans, include_history=include_history,
            )

    @staticmethod
    def _permission_evidence_from_repositories(
        now: datetime, references: MarketReferenceRepository, history: MarketHistoryRepository,
        active_plans: tuple[ExecutableTradePlan, ...], *, include_history: bool,
    ) -> _PermissionEvidence:
        """Use only repositories already bound to the caller's single snapshot."""
        yesterday = now.date() - timedelta(days=1)
        oldest = yesterday - timedelta(days=365)
        days = references.list_trading_days("SSE", oldest, yesterday)
        today_rows = references.list_trading_days("SSE", now.date(), now.date())
        legacy_plans = tuple(plan for plan in active_plans if isinstance(plan, TradePlan))
        daily_plans = tuple(plan for plan in active_plans if (
            isinstance(plan, TradePlan) or _unified_daily_required(plan)
        ))
        legacy_symbols = tuple(sorted({
            plan.symbol for plan in legacy_plans
            if activation_is_eligible_on(plan.activation, now.date())
        }))
        legacy_bar_symbols = (
            tuple(sorted({plan.symbol for plan in daily_plans})) if include_history else ()
        )
        open_days = tuple(
            day.cal_date for day in reversed(days)
            if day.cal_date.weekday() < 5 and day.is_open is True
        )
        official: set[tuple[str, date]] = set()
        if include_history and legacy_bar_symbols and open_days:
            open_set = set(open_days)
            for symbol in legacy_bar_symbols:
                official.update(
                    (symbol, bar.trade_date)
                    for bar in history.list_daily_bars(symbol, start=oldest, end=yesterday)
                    if bar.is_official is True and bar.trade_date in open_set
                )
        recent = tuple(day for day in days if day.cal_date >= yesterday - timedelta(days=6))
        return _PermissionEvidence(
            calendar_anchor=recent[-1].cal_date if recent else None,
            historical_anchor=next(
                (
                    day.cal_date for day in reversed(recent)
                    if day.cal_date.weekday() < 5 and day.is_open is True
                ), None,
            ),
            completed_open_days=open_days,
            current_open=(
                now.date().weekday() < 5
                and len(today_rows) == 1
                and today_rows[0].is_open is True
            ),
            legacy_symbols=legacy_symbols,
            legacy_bar_symbols=legacy_bar_symbols,
            official_pairs=frozenset(official),
            legacy_plans=legacy_plans,
        )

    def _permission_index_code(self, endpoint: str) -> MarketIndexCode | None:
        semantics = self._index_semantics
        if (
            semantics is None
            or endpoint not in semantics.interface_scope
            or not self._index_certification_current()
            or not self._generation_current()
            or self._admission_revoked()
        ):
            return None
        return next((
            code for code in (MarketIndexCode.SSE_COMPOSITE, MarketIndexCode.STAR_50)
            if code.value in semantics.capability_scope
            and self.index_provider.profile.capabilities[code]
            is TushareMarketIndexCapabilityStatus.READY
        ), None)

    def _daily_bar_permission_pools(
        self,
        symbols: tuple[str, ...],
        open_days: tuple[date, ...],
        official_pairs: frozenset[tuple[str, date]],
    ) -> tuple[tuple[tuple[str, date], ...], tuple[tuple[str, date], ...]]:
        """Build disjoint official and fallback pairs in a bounded 366-day window."""

        if not symbols or not open_days:
            return (), ()
        relevant_symbols = set(symbols)
        relevant_days = set(open_days)
        preferred = tuple(sorted(
            (
                pair for pair in official_pairs
                if pair[0] in relevant_symbols and pair[1] in relevant_days
            ),
            key=lambda pair: (-pair[1].toordinal(), pair[0]),
        ))
        fallback = tuple(
            (symbol, day) for day in sorted(relevant_days, reverse=True)
            for symbol in sorted(relevant_symbols)
            if (symbol, day) not in official_pairs
        )
        return preferred, fallback

    @staticmethod
    def _next_daily_bar_pair(
        pool: tuple[tuple[str, date], ...],
        last_pair: tuple[str, date] | None,
    ) -> tuple[str, date] | None:
        """Choose the strict sorted successor, including when a prior pair vanished."""

        if not pool:
            return None
        if last_pair is None:
            return pool[0]
        def sort_key(pair: tuple[str, date]) -> tuple[int, str]:
            return -pair[1].toordinal(), pair[0]
        keys = tuple(sort_key(pair) for pair in pool)
        return pool[bisect_right(keys, sort_key(last_pair)) % len(pool)]

    def _permission_probe_reservation_callback(
        self, candidate: PermissionProbeCandidate,
    ) -> Callable[[], None]:
        """Precompute one immutable cursor transition for controller on_reserved."""

        if not isinstance(candidate, PermissionProbeCandidate):
            raise TypeError("candidate must be a PermissionProbeCandidate")
        current = self._permission_rotation_state
        if candidate.operation is TushareOperation.DAILY_BARS:
            if candidate.symbol is None or candidate.daily_bar_pool not in ("O", "F"):
                raise ValueError("daily-bar candidate must identify its pool and symbol")
            pair = (candidate.symbol, candidate.anchor_date)
            next_state = replace(
                current,
                last_operation=candidate.operation,
                official_pair=pair if candidate.daily_bar_pool == "O" else current.official_pair,
                fallback_pair=pair if candidate.daily_bar_pool == "F" else current.fallback_pair,
                next_daily_bar_pool="F" if candidate.daily_bar_pool == "O" else "O",
            )
        else:
            if candidate.daily_bar_pool is not None:
                raise ValueError("only daily-bar candidates can identify a pool")
            next_state = replace(current, last_operation=candidate.operation)
            if candidate.operation in _STOCK_MINUTE_SCOPES:
                if candidate.symbol is None:
                    raise ValueError("stock-minute candidate must identify its symbol")
                field = (
                    "current_day_minute_symbol"
                    if candidate.operation is TushareOperation.CURRENT_DAY_MINUTES
                    else "realtime_minute_symbol"
                )
                next_state = replace(next_state, **{field: candidate.symbol})

        def on_reserved() -> None:
            self._permission_rotation_state = next_state

        return on_reserved

    def _permission_probe_state(
        self, *, now: datetime | None = None, evidence: _PermissionEvidence | None = None,
    ) -> tuple[tuple[PermissionProbeCandidate, ...], tuple[TushareOperation, ...]]:
        """Read candidate and missing-anchor needs without reserving provider work."""

        now = self._clock.now() if now is None else now
        scopes = _PERMISSION_SCOPES
        blocked = tuple(
            operation for operation in scopes
            if self._controller.is_permission_blocked(operation)
            and self._controller.raw_permission_retry_at(operation) is not None
        )
        if not blocked:
            return (), ()
        stock_authorized = (
            self._stock_certification_current()
            and self._generation_current()
            and not self._admission_revoked()
        ) if any(operation in blocked for operation in (
            TushareOperation.TRADING_CALENDAR,
            TushareOperation.DAILY_LIMITS,
            TushareOperation.DAILY_BARS,
        )) else False
        include_legacy = stock_authorized and any(
            operation in blocked for operation in (
                TushareOperation.DAILY_LIMITS, TushareOperation.DAILY_BARS,
            )
        )
        if evidence is None:
            if any(operation in blocked for operation in _STOCK_MINUTE_SCOPES):
                evidence = self._read_stock_minute_permission_evidence(now)
            else:
                evidence = self._read_permission_evidence(
                    now,
                    include_legacy=include_legacy,
                    include_history=include_legacy and TushareOperation.DAILY_BARS in blocked,
                )
        open_days = evidence.completed_open_days
        legacy_symbols = evidence.legacy_symbols
        legacy_bar_symbols = evidence.legacy_bar_symbols
        shared = self._controller.cooldown_until
        candidates: list[PermissionProbeCandidate] = []
        missing: list[TushareOperation] = []
        for operation in blocked:
            anchor: date | None = None
            symbol: str | None = None
            index_code: MarketIndexCode | None = None
            daily_bar_pool: Literal["O", "F"] | None = None
            demanded = False
            local_defer = self._permission_probe_deferred_until.get(operation)
            if operation is TushareOperation.TRADING_CALENDAR:
                demanded = stock_authorized
                anchor = evidence.calendar_anchor if demanded else None
            elif operation is TushareOperation.INDEX_HISTORICAL_MINUTES:
                index_code = self._permission_index_code("idx_mins")
                if index_code is not None:
                    demanded = True
                    anchor = evidence.historical_anchor
                    if self._historical_probe_deferred_until is not None:
                        local_defer = max(
                            local_defer or self._historical_probe_deferred_until,
                            self._historical_probe_deferred_until,
                        )
            elif operation is TushareOperation.INDEX_REALTIME_MINUTES:
                index_code = self._permission_index_code("rt_idx_min_daily")
                if index_code is not None:
                    demanded = True
                if index_code is not None and evidence.current_open:
                    anchor = now.date()
                    first_bar_due = datetime.combine(
                        anchor, time(9, 35), now.tzinfo,
                    ) + DEFAULT_DATA_GRACE
                    local_defer = max(local_defer or first_bar_due, first_bar_due)
                    if self._realtime_probe_deferred_until is not None:
                        local_defer = max(local_defer, self._realtime_probe_deferred_until)
            elif operation is TushareOperation.DAILY_LIMITS:
                demanded = stock_authorized and bool(legacy_symbols)
                anchor = open_days[0] if demanded and open_days else None
            elif operation is TushareOperation.DAILY_BARS:
                demanded = stock_authorized and bool(legacy_bar_symbols)
                official, fallback = self._daily_bar_permission_pools(
                    legacy_bar_symbols, open_days, evidence.official_pairs,
                )
                if official and fallback:
                    daily_bar_pool = self._permission_rotation_state.next_daily_bar_pool
                elif official:
                    daily_bar_pool = "O"
                elif fallback:
                    daily_bar_pool = "F"
                if daily_bar_pool is not None:
                    pair = self._next_daily_bar_pair(
                        official if daily_bar_pool == "O" else fallback,
                        (
                            self._permission_rotation_state.official_pair
                            if daily_bar_pool == "O"
                            else self._permission_rotation_state.fallback_pair
                        ),
                    )
                    if pair is not None:
                        symbol, anchor = pair
            elif operation is TushareOperation.INDEX_DAILY:
                index_code = self._permission_index_code("index_daily")
                demanded = index_code is not None
                anchor = open_days[0] if index_code is not None and open_days else None
            elif operation in _STOCK_MINUTE_SCOPES:
                consumers = evidence.stock_minute_consumers
                demanded = bool(consumers) and self._stock_minute_authorized(operation)
                earliest = self._stock_minute_start_at(now)
                if demanded and evidence.current_open and earliest is not None:
                    anchor = now.date()
                    if earliest > now:
                        local_defer = max(local_defer or earliest, earliest)
                    symbols = tuple(consumer.symbol for consumer in consumers)
                    last_symbol = (
                        self._permission_rotation_state.current_day_minute_symbol
                        if operation is TushareOperation.CURRENT_DAY_MINUTES
                        else self._permission_rotation_state.realtime_minute_symbol
                    )
                    symbol = (
                        symbols[bisect_right(symbols, last_symbol) % len(symbols)]
                        if last_symbol is not None else symbols[0]
                    )
            if anchor is None:
                if demanded:
                    missing.append(operation)
                continue
            raw = self._controller.raw_permission_retry_at(operation)
            if raw is None:
                continue
            next_due = max(
                deadline for deadline in (raw, local_defer, shared)
                if deadline is not None
            )
            candidates.append(PermissionProbeCandidate(
                operation=operation, anchor_date=anchor,
                raw_due_at=raw, next_due_at=next_due,
                symbol=symbol, index_code=index_code,
                daily_bar_pool=daily_bar_pool,
            ))
        ordered = tuple(sorted(candidates, key=lambda candidate: self._permission_priority(
            candidate.operation, candidate.raw_due_at,
        )))
        return ordered, tuple(missing)

    def _permission_priority(
        self, operation: TushareOperation, raw: datetime,
    ) -> tuple[datetime, int]:
        scopes = _PERMISSION_SCOPES
        last = self._permission_rotation_state.last_operation
        last_index = scopes.index(last) if last in scopes else -1
        return raw, (scopes.index(operation) - last_index - 1) % len(scopes)

    def permission_probe_candidates(self) -> tuple[PermissionProbeCandidate, ...]:
        """Peek bounded, currently justified permission probes without side effects."""

        return self._permission_probe_state()[0]

    def next_permission_probe_due_at(self) -> datetime | None:
        """Cheap pure deadline read; evidence is checked only by maintenance work."""

        scopes = _PERMISSION_SCOPES
        deadlines: list[datetime] = []
        for operation in scopes:
            if not self._controller.is_permission_blocked(operation):
                continue
            raw = self._controller.raw_permission_retry_at(operation)
            if raw is not None:
                deadlines.append(self._permission_effective_due(operation, raw))
        return min(deadlines, default=None)

    def _permission_effective_due(self, operation: TushareOperation, raw: datetime) -> datetime:
        """Read all established local/shared floors without evidence or clock I/O."""
        legacy = (
            self._historical_probe_deferred_until
            if operation is TushareOperation.INDEX_HISTORICAL_MINUTES else
            self._realtime_probe_deferred_until
            if operation is TushareOperation.INDEX_REALTIME_MINUTES else None
        )
        return max(value for value in (
            raw, self._permission_probe_deferred_until.get(operation), legacy,
            self._controller.cooldown_until,
        ) if value is not None)

    def select_due_permission_probe(self) -> PermissionProbeCandidate | None:
        """Peek only currently due candidates; repeated reads never rotate ties."""

        now = self._clock.now()
        return next((
            item for item in self.permission_probe_candidates()
            if item.next_due_at <= now
        ), None)

    def _persisted_completed_sse_open_on(self, anchor: date) -> bool:
        """Check the exact completed anchor on the owner thread."""

        if anchor.weekday() >= 5 or anchor >= self._clock.now().date():
            return False
        with self._work() as work:
            days = work.references.list_trading_days("SSE", anchor, anchor)
        return len(days) == 1 and days[0].is_open is True

    @staticmethod
    def _stock_minute_start_at(now: datetime) -> datetime | None:
        """Earliest legal start today, including the first minute's 12-second grace."""
        at = now.time()
        if at < time(9, 31, 12):
            return datetime.combine(now.date(), time(9, 31, 12), now.tzinfo)
        if time(11, 30) <= at < time(13):
            return datetime.combine(now.date(), time(13), now.tzinfo)
        return now if at < time(15) else None

    def _stock_minute_authorized(self, operation: TushareOperation) -> bool:
        endpoint = (
            "rt_min_daily" if operation is TushareOperation.CURRENT_DAY_MINUTES else "rt_min"
        )
        semantics = self._stock_semantics
        if self._semantic_bindings is not None:
            if semantics is None or endpoint not in semantics.interface_scope:
                return False
            label = SourceTimeLabel(semantics.source_time_label)
        else:
            if semantics is not None or self._stock_evidence is None:
                return False
            label = self._stock_evidence.source_time_label
        return (
            label is not SourceTimeLabel.UNVERIFIED
            and self.provider._source_time_label is label
            and self._stock_certification_current()
            and self._generation_current() and not self._admission_revoked()
        )

    def _stock_minute_consumers_in_session(
        self,
        session: Session,
        now: datetime,
    ) -> tuple[tuple[_StockMinuteConsumer, ...], tuple[ExecutableTradePlan, ...]]:
        """Check bounded current three-table identity without historical audit scans."""
        versions = session.execute(
            select(
                PlanVersion.id,
                PlanVersion.plan_id,
                PlanVersion.version,
                PlanVersion.symbol,
                PlanVersion.plan_hash,
                func.substr(PlanVersion.payload_json, 1, 1_048_577),
            )
            .where(PlanVersion.status == PlanVersionStatus.ACTIVE)
            .order_by(PlanVersion.symbol)
            .limit(11)
        ).all()
        if len(versions) > 10:
            raise ValueError("production supports at most ten active plans")
        if any(len(row[5]) > 1_048_576 for row in versions):
            raise ValueError("active plan payload exceeds the recovery read limit")
        symbols = tuple(row.symbol for row in versions)
        active = {
            row.symbol: row
            for row in session.scalars(
                select(ActivePlan).where(ActivePlan.symbol.in_(symbols)).limit(11),
            )
        }
        states = {
            row.symbol: row
            for row in session.scalars(
                select(PlanActivationState)
                .where(PlanActivationState.symbol.in_(symbols))
                .limit(11),
            )
        }
        consumers, plans = [], []
        for version in versions:
            try:
                plan = load_plan_json(version[5])
            except PlanDocumentError:
                continue
            if not isinstance(plan, UnifiedTradePlan):
                continue
            current, state = active.get(version.symbol), states.get(version.symbol)
            if current is None or state is None:
                continue
            if not (
                current.plan_version_id == state.plan_version_id == version.id
                and current.symbol == state.symbol == version.symbol == plan.symbol
                and type(current.revision) is int
                and type(state.revision) is int
                and current.revision == state.revision > 0
                and current.activated_at == state.changed_at
                and version.plan_id == plan.plan_id
                and version.version == plan.version
                and version.plan_hash == plan_sha256(plan)
                and version[5] == dump_plan_json(plan)
            ):
                continue
            try:
                activated_at = _canonical_shanghai(datetime.fromisoformat(current.activated_at))
            except ValueError:
                continue
            if activated_at.isoformat() != current.activated_at or activated_at > now:
                continue
            plans.append(plan)
            minute_required = _unified_minute_required(plan)
            if (minute_required and self.daily_evaluations is not None
                and (activation_is_eligible_on(plan.activation, now.date())
                or _daily_risk_monitoring_required(session, plan, now))):
                consumers.append(
                    _StockMinuteConsumer(
                        plan.symbol,
                        version.id,
                        version.plan_hash,
                        "CONDITION_PLAN",
                        current.revision,
                        activated_at,
                        now.date(),
                    )
                )
        return tuple(consumers), tuple(plans)

    def _stock_minute_evidence_in_session(
        self, session: Session, now: datetime,
    ) -> _PermissionEvidence:
        consumers, plans = self._stock_minute_consumers_in_session(session, now)
        # Read today's exact raw fact, avoiding SQLAlchemy's truthy coercion of bad booleans.
        rows = session.scalars(select(cast(TradingCalendar.is_open, Integer)).where(
            TradingCalendar.exchange == "SSE", TradingCalendar.cal_date == now.date(),
        ).limit(2)).all()
        current_open = now.date().weekday() < 5 and rows == [1]
        if any(self._controller.is_permission_blocked(op) for op in _PERMISSION_SCOPES[:-2]):
            evidence = self._permission_evidence_from_repositories(
                now, MarketReferenceRepository(session), MarketHistoryRepository(session), plans,
                include_history=self._controller.is_permission_blocked(TushareOperation.DAILY_BARS),
            )
            return replace(evidence, current_open=current_open, stock_minute_consumers=consumers)
        return _PermissionEvidence(None, None, (), current_open, (), (), frozenset(),
                                   stock_minute_consumers=consumers)

    def _read_stock_minute_permission_evidence(self, now: datetime) -> _PermissionEvidence:
        factory = self._permission_session_factory
        if factory is None:
            if any(self._controller.is_permission_blocked(op) for op in _PERMISSION_SCOPES[:-2]):
                return self._read_permission_evidence(
                    now, include_legacy=True, include_history=True,
                )
            return _PermissionEvidence(None, None, (), False, (), (), frozenset())
        session = factory()
        require_owned_recovery_session(session, (
            ActivePlan, PlanActivationState, PlanVersion, TradingCalendar, StoredDailyBar,
        ))
        with session, session.no_autoflush:
            return self._stock_minute_evidence_in_session(session, now)

    def _prepare_stock_minute_permission_locked(
        self, operation: TushareOperation,
    ) -> _StockMinutePermissionPreparation:
        """Prepare under the shared owner lock; no reservation, SDK or business writes."""
        if operation not in _STOCK_MINUTE_SCOPES:
            raise ValueError("stock-minute preparation requires a stock-minute operation")
        now = _canonical_shanghai(self._clock.now())

        def defer(
            reason: str, until: datetime | None = None,
        ) -> _StockMinutePermissionPreparation:
            self._permission_probe_deferred_until[operation] = until or now + timedelta(seconds=30)
            return _StockMinutePermissionPreparation("UNKNOWN", now, reason)

        raw = self._controller.raw_permission_retry_at(operation)
        if not self._controller.is_permission_blocked(operation) or raw is None:
            return _StockMinutePermissionPreparation("SKIPPED", now, "not_blocked")
        if now < max(value for value in (
            raw, self._permission_probe_deferred_until.get(operation),
            self._controller.cooldown_until,
        ) if value is not None):
            return _StockMinutePermissionPreparation("SKIPPED", now, "not_due")
        provider, factory = self.provider, self._permission_session_factory
        source = provider._client
        semantics, bound = self._stock_semantics, self._semantic_bindings is not None
        label = provider._source_time_label

        def authority_current() -> bool:
            at = self._clock.now()
            return (
                self.provider is provider and self._permission_session_factory is factory
                and provider._client is source
                and self._stock_semantics is semantics
                and (self._semantic_bindings is not None) == bound
                and provider._source_time_label is label
                and at >= now and at.date() == now.date()
                and self._stock_minute_authorized(operation)
            )

        if not authority_current():
            return defer("authority_unavailable")
        if factory is None:
            return defer("no_safe_session")
        session = factory()
        require_owned_recovery_session(session, (
            ActivePlan, PlanActivationState, PlanVersion, TradingCalendar, StoredDailyBar,
        ))
        with self._calendar_epoch_lock:
            epoch, revoked = self._calendar_epoch, self._calendar_revoked
        with session, session.no_autoflush:
            evidence = self._stock_minute_evidence_in_session(session, now)
            own_rank = self._permission_priority(operation, raw)
            candidates, _ = self._permission_probe_state(now=now, evidence=evidence)
            if any(item.operation is not operation and item.next_due_at <= now
                   and self._permission_priority(item.operation, item.raw_due_at) < own_rank
                   for item in candidates):
                return _StockMinutePermissionPreparation("SKIPPED", now, "other_scope_due")
            if not evidence.current_open or not evidence.stock_minute_consumers:
                return defer("no_consumer_or_calendar")
            earliest = self._stock_minute_start_at(now)
            if earliest != now:
                return defer("outside_request_window", earliest)
            candidate = next((item for item in candidates if item.operation is operation), None)
            if candidate is None or not authority_current():
                return defer("authority_unavailable")
            with self._calendar_epoch_lock:
                if self._calendar_epoch != epoch or self._calendar_revoked is not revoked:
                    return defer("calendar_changed")
                if revoked.is_set():
                    self._calendar_revoked = Event()
                token = self._calendar_revoked
            consumer = next(item for item in evidence.stock_minute_consumers
                            if item.symbol == candidate.symbol)
            return _StockMinutePermissionPreparation(
                status="PREPARED", captured_at=now, reason="current_snapshot",
                candidate=candidate, consumer=consumer, semantic_bound=bound,
                semantic_revision=semantics.semantic_revision if semantics is not None else None,
                source_time_label=label, provider=provider, source=source, session_factory=factory,
                calendar_epoch=epoch, calendar_revoked=token,
            )

    async def _maybe_recheck_current_day_minutes_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.CURRENT_DAY_MINUTES)

    async def _maybe_recheck_realtime_minutes_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.REALTIME_MINUTES)

    @staticmethod
    def _stock_minute_evidence_matches(
        evidence: object, prepared: _StockMinutePermissionPreparation,
        operation: TushareOperation, actual_start: datetime | None,
    ) -> bool:
        """Validate the frozen proof envelope without reclassifying its A/B/C rows."""
        if type(evidence) is not MinutePermissionEvidence or prepared.consumer is None:
            return False
        endpoint = "rt_min_daily" if operation is TushareOperation.CURRENT_DAY_MINUTES else "rt_min"
        limit = 241 if endpoint == "rt_min_daily" else 1000
        counts = (evidence.completed_count, evidence.opening_count, evidence.incomplete_count)
        dates = evidence.source_dates
        if not (
            evidence.operation == endpoint and evidence.symbol == prepared.consumer.symbol
            and type(evidence.request_date) is date
            and evidence.request_date == prepared.consumer.request_date
            and evidence.source_label is prepared.source_time_label
            and all(type(count) is int and 0 <= count <= limit for count in counts)
            and evidence.completed_count > 0 and sum(counts) <= limit
            and type(dates) is tuple and 1 <= len(dates) <= min(limit, sum(counts))
            and all(type(day) is date and day <= evidence.request_date for day in dates)
        ):
            return False
        if dates != tuple(sorted(set(dates))) or (endpoint == "rt_min_daily"
                                                 and dates != (evidence.request_date,)):
            return False
        if (evidence.incomplete_count > 2
                or (evidence.incomplete_count and evidence.request_date not in dates)
                or evidence.completed_count + evidence.incomplete_count > 240 * len(dates)
                or evidence.opening_count > (
                    len(dates) if evidence.source_label is SourceTimeLabel.END else 0
                )):
            return False
        for at in (evidence.started_at, evidence.received_at):
            if (type(at) is not datetime or at.tzinfo is None
                    or at.utcoffset() != timedelta(hours=8) or at.date() != evidence.request_date):
                return False
        return (
            actual_start is not None and evidence.started_at == actual_start
            and prepared.captured_at <= actual_start <= prepared.captured_at + timedelta(seconds=15)
            and timedelta(0) <= evidence.received_at - actual_start <= timedelta(seconds=15)
        )

    @staticmethod
    def _stock_minute_dates_open(session: Session, dates: tuple[date, ...]) -> bool:
        """Read up to 1,001 exact SSE facts in chunks within the owner's one transaction."""
        if not 1 <= len(dates) <= 1001 or any(day.weekday() >= 5 for day in dates):
            return False
        for offset in range(0, len(dates), 250):
            chunk = dates[offset:offset + 250]
            rows = session.execute(select(
                TradingCalendar.cal_date, cast(TradingCalendar.is_open, Integer),
            ).where(TradingCalendar.exchange == "SSE", TradingCalendar.cal_date.in_(chunk))
                .limit(len(chunk) + 1)).all()
            if len(rows) != len(chunk) or {day: opened for day, opened in rows} != {
                day: 1 for day in chunk
            }:
                return False
        return True

    async def _recheck_stock_minute_permission_locked(
        self, operation: TushareOperation, owner_task: asyncio.Task | None, cancelled: Event,
        prepared: _StockMinutePermissionPreparation,
    ) -> PermissionMaintenanceResult:
        if prepared.status == "SKIPPED":
            return PermissionMaintenanceResult.SKIPPED
        if prepared.status == "UNKNOWN":
            return PermissionMaintenanceResult.DEFERRED
        candidate, consumer = prepared.candidate, prepared.consumer
        provider, source = prepared.provider, prepared.source
        factory = prepared.session_factory
        sdk_source = (
            source._client if isinstance(source, _CertifiedTushareClient) else source
        )
        revoked = prepared.calendar_revoked

        def defer_local() -> PermissionMaintenanceResult:
            self._permission_probe_deferred_until[operation] = (
                self._clock.now() + timedelta(seconds=30)
            )
            return PermissionMaintenanceResult.DEFERRED

        if (candidate is None or consumer is None or provider is None or factory is None
                or revoked is None or candidate.operation is not operation
                or candidate.symbol != consumer.symbol
                or candidate.anchor_date != consumer.request_date):
            return defer_local()
        semantics, stock_evidence = self._stock_semantics, self._stock_evidence
        authority_revoked = Event()

        def authority_io() -> bool:
            if cancelled.is_set() or authority_revoked.is_set():
                return False
            if not self._stock_minute_authorized(operation):
                authority_revoked.set()
                return False
            return True

        def memory_current(at: datetime) -> bool:
            semantic_current = (
                self._semantic_bindings is not None and self._stock_semantics is semantics
                and semantics is not None
                and semantics.semantic_revision == prepared.semantic_revision
            ) if prepared.semantic_bound else (
                self._semantic_bindings is None and self._stock_semantics is None
                and self._stock_evidence is stock_evidence and stock_evidence is not None
                and stock_evidence.observed_at <= at <= stock_evidence.valid_until
            )
            valid = (
                not cancelled.is_set() and not authority_revoked.is_set()
                and semantic_current and self.provider is provider
                and provider._client is source
                and (not isinstance(source, _CertifiedTushareClient)
                     or source._client is sdk_source)
                and provider._source_time_label is prepared.source_time_label
                and self._permission_session_factory is factory
                and at >= prepared.captured_at and at.date() == consumer.request_date
                and self._generation_current() and not self._admission_revoked()
            )
            with self._calendar_epoch_lock:
                valid = valid and (
                    prepared.calendar_epoch == self._calendar_epoch
                    and revoked is self._calendar_revoked and not revoked.is_set()
                )
            if not valid:
                authority_revoked.set()
            return valid

        if self._permission_market_window is None:
            return defer_local()
        latest_start = prepared.captured_at + timedelta(seconds=15)
        market_window = _FrozenPermissionMarketWindow(
            prepared.captured_at, latest_start,
            self._permission_market_window(
                prepared.captured_at, latest_start + _INDEX_PERMISSION_GUARD,
            ),
        )

        def time_to_start(at: datetime) -> bool:
            try:
                return (self._stock_minute_start_at(at) == at
                        and market_window.blocker(at) is None)
            except ValueError:
                return False

        def start_current() -> bool:
            if not authority_io():
                return False
            at = self._clock.now()
            return memory_current(at) and time_to_start(at)

        def defer_start() -> PermissionMaintenanceResult:
            at = self._clock.now()
            try:
                blocker = market_window.blocker(at)
            except ValueError:
                blocker = None
            if blocker is not None:
                self._permission_probe_deferred_until[operation] = (
                    max(at, blocker[0]) + timedelta(microseconds=1)
                )
                return PermissionMaintenanceResult.DEFERRED
            return defer_local()

        evidence_slot: list[object] = []
        started: list[datetime] = []
        provider_probe = (
            provider.probe_current_day_minutes_permission
            if operation is TushareOperation.CURRENT_DAY_MINUTES
            else provider.probe_realtime_minutes_permission
        )

        def probe() -> None:
            if not start_current():
                raise RequestNotStartedError("stock minute authority changed at worker")

            def physical_start() -> datetime:
                # Resolver checks are finished. Complete final authority I/O before one S.
                if not authority_io():
                    raise RequestNotStartedError("stock minute authority changed pre-SDK")
                at = _canonical_shanghai(self._clock.now())
                # Nothing below this sample performs authority I/O or resamples S.
                if started or not memory_current(at) or not time_to_start(at):
                    raise RequestNotStartedError("stock minute final start fence changed")
                started.append(at)
                return at

            evidence_slot.append(provider_probe(
                consumer.symbol, consumer.request_date, physical_start=physical_start,
            ))

        def owner_current(received_at: datetime) -> bool:
            if owner_task is None or owner_task.cancelling() or not authority_io():
                return False
            if owner_task.cancelling():
                return False
            at = self._clock.now()
            return at >= received_at and memory_current(at)

        def validate_after() -> bool:
            if len(evidence_slot) != 1 or len(started) != 1:
                return False
            proof = evidence_slot[0]
            if not self._stock_minute_evidence_matches(
                proof, prepared, operation, started[0],
            ):
                return False
            if not owner_current(proof.received_at):
                return False
            dates = tuple(sorted(set(proof.source_dates) | {consumer.request_date}))
            session = factory()
            require_owned_recovery_session(session, (
                ActivePlan, PlanActivationState, PlanVersion, TradingCalendar,
            ))
            with session, session.no_autoflush:
                consumers, _ = self._stock_minute_consumers_in_session(
                    session, self._clock.now(),
                )
                valid = (consumer in consumers
                         and self._stock_minute_dates_open(session, dates))
            return valid and owner_current(proof.received_at)

        callback = self._permission_probe_reservation_callback(candidate)
        admitted = start_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not admitted:
            return defer_start()
        try:
            await self._controller.recheck_permission(
                operation, probe,
                work_key=f"permission:{operation.value}:{consumer.symbol}:{consumer.request_date}",
                priority=RequestPriority.RECOVERY, validate_after=validate_after,
                can_start=start_current, on_reserved=callback,
            )
        except RequestNotStartedError:
            return defer_start()
        except RequestControlError as error:
            return self._permission_failure_result(operation, error)
        self._permission_probe_deferred_until.pop(operation, None)
        return PermissionMaintenanceResult.PROBED

    async def _prepare_daily_bar_permission(self) -> _DailyBarPermissionPreparation:
        """Prepare one due candidate under the shared maintenance lock."""
        async with self._permission_maintenance_lock:
            return self._prepare_daily_bar_permission_locked()

    def _prepare_daily_bar_permission_locked(self) -> _DailyBarPermissionPreparation:
        """Prepare once while the caller holds the shared maintenance lock."""
        operation = TushareOperation.DAILY_BARS
        now = self._clock.now()

        def defer(reason: str) -> _DailyBarPermissionPreparation:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return _DailyBarPermissionPreparation("UNKNOWN", now, reason)

        if not self._controller.is_permission_blocked(operation):
            return _DailyBarPermissionPreparation("SKIPPED", now, "not_blocked")
        raw = self._controller.raw_permission_retry_at(operation)
        if raw is None:
            return _DailyBarPermissionPreparation("SKIPPED", now, "no_due")
        due = max(value for value in (
            raw, self._permission_probe_deferred_until.get(operation),
            self._controller.cooldown_until,
        ) if value is not None)
        if now < due:
            return _DailyBarPermissionPreparation("SKIPPED", now, "not_due")
        bound_mode = self._semantic_bindings is not None
        semantics = self._stock_semantics
        revision = semantics.semantic_revision if semantics is not None else None

        def authority_current() -> bool:
            current = self._stock_semantics
            semantic_current = (
                self._semantic_bindings is not None
                and current is not None and current.semantic_revision == revision
                and "daily" in current.interface_scope
            ) if bound_mode else (self._semantic_bindings is None and current is None)
            return (
                semantic_current and self._stock_certification_current()
                and self._generation_current() and not self._admission_revoked()
                and self._clock.now() >= now and self._clock.now().date() == now.date()
            )

        if not authority_current():
            return defer("authority_unavailable")
        factory = self._permission_session_factory
        reader = self._permission_demand_reader
        if factory is None or reader is None:
            return defer("no_safe_session")
        session = factory()
        try:
            require_owned_recovery_session(session, (
                ActivePlan, AuditLog, EvaluationLedger, EvaluationResult, MonitorEvent,
                MonitorSequence, PlanActivationState, PlanVersion, TradingCalendar,
                StoredDailyBar,
            ))
        except ValueError:
            # A borrowed session remains its caller's property, including its transaction.
            return defer("no_safe_session")
        with self._calendar_epoch_lock:
            epoch = self._calendar_epoch
        with session, session.no_autoflush:
            documents = session.scalars(select(func.substr(
                PlanVersion.payload_json, 1, 1_048_577,
            )).where(PlanVersion.status == PlanVersionStatus.ACTIVE)
                .order_by(PlanVersion.symbol).limit(11)).all()
            if len(documents) > 10:
                raise ValueError("production supports at most ten active plans")
            if any(len(document) > 1_048_576 for document in documents):
                raise ValueError("active plan payload exceeds the recovery read limit")
            plans = tuple(
                _load_active_plan(document)
                for document in documents
                if not obsolete_daily_document(document)
            )
            evidence = self._permission_evidence_from_repositories(
                now, MarketReferenceRepository(session), MarketHistoryRepository(session),
                plans, include_history=True,
            )
            if any(self._controller.is_permission_blocked(op) for op in _STOCK_MINUTE_SCOPES):
                consumers, _ = self._stock_minute_consumers_in_session(session, now)
                evidence = replace(evidence, stock_minute_consumers=consumers)
            # The synthetic own rank also applies when no broad DAILY_BARS anchor exists.
            own_rank = self._permission_priority(operation, raw)
            candidates, _ = self._permission_probe_state(now=now, evidence=evidence)
            if any(item.operation is not operation and item.next_due_at <= now
                   and self._permission_priority(item.operation, item.raw_due_at) < own_rank
                   for item in candidates):
                return _DailyBarPermissionPreparation("SKIPPED", now, "other_scope_due")
            self._refresh_daily_bar_demand(session, plans, now, reader)
            valid_symbols = []
            # This <=10 receipt point-check budget is separate from the one historical page.
            for symbol, receipt in tuple(self._daily_bar_demand_receipts.items()):
                if self._validate_daily_bar_demand(session, receipt, now, reader):
                    valid_symbols.append(symbol)
                else:
                    del self._daily_bar_demand_receipts[symbol]
            narrowed = replace(evidence, legacy_bar_symbols=tuple(sorted(valid_symbols)))
            candidates, _ = self._permission_probe_state(now=now, evidence=narrowed)
            candidate = next((item for item in candidates if item.operation is operation), None)
            if candidate is None:
                return defer("no_demand_or_anchor")
            if not authority_current():
                return defer("authority_unavailable")
            with self._calendar_epoch_lock:
                if self._calendar_epoch != epoch or self._calendar_revoked.is_set():
                    return defer("calendar_changed")
            return _DailyBarPermissionPreparation(
                "PREPARED", now, "current_snapshot", candidate,
                self._daily_bar_demand_receipts[candidate.symbol],
                bound_mode, revision, epoch, reader, factory,
            )

    def _refresh_daily_bar_demand(
        self, session: Session, plans: tuple[ExecutableTradePlan, ...], now: datetime,
        reader: LegacyHistoricalCloseReader,
    ) -> None:
        """Maintain <=10 receipts/cursors and inspect one strict-successor history symbol."""
        plans = tuple(plan for plan in plans if isinstance(plan, TradePlan)
            or _unified_daily_required(plan))
        symbols = {plan.symbol for plan in plans}
        self._daily_bar_demand_cursors = {
            symbol: cursor for symbol, cursor in self._daily_bar_demand_cursors.items()
            if symbol in symbols
        }
        self._daily_bar_demand_receipts = {
            symbol: receipt for symbol, receipt in self._daily_bar_demand_receipts.items()
            if symbol in symbols and receipt.captured_at.date() == now.date()
        }
        today = tuple(sorted(plan.symbol for plan in plans
                             if activation_is_eligible_on(plan.activation, now.date())))
        historical = tuple(sorted(plan.symbol for plan in plans if (
            isinstance(plan.activation, TradingDayActivation)
            and plan.activation.trading_day < now.date()
        ) or (
            isinstance(plan.activation, DateRangeActivation)
            and plan.activation.end_date < now.date()
        )))
        selected = None
        if historical:
            index = (0 if self._daily_bar_history_after is None else
                     bisect_right(historical, self._daily_bar_history_after) % len(historical))
            selected = historical[index]
        for symbol in (*today, *((selected,) if selected is not None else ())):
            receipt = self._daily_bar_demand_receipts.get(symbol)
            if receipt is not None and now < receipt.captured_at and symbol in today:
                # Do not replace a future receipt with a fresh TODAY receipt on clock rollback.
                continue
            plan = next(plan for plan in plans if plan.symbol == symbol)
            if isinstance(plan, UnifiedTradePlan):
                active = session.get(ActivePlan, symbol)
                version = None if active is None else session.get(
                    PlanVersion, active.plan_version_id)
                if (active is not None and version is not None
                    and version.plan_hash == plan_sha256(plan)
                    and version.status == PlanVersionStatus.ACTIVE):
                    self._daily_bar_demand_receipts[symbol] = _UnifiedDailyDemandReceipt(
                        _UnifiedDailyDemandIdentity(symbol, version.id, version.plan_hash,
                            active.revision), now)
                continue
            result = reader.inspect_permission_demand_in_session(
                session, symbol, now, self._daily_bar_demand_cursors.get(symbol),
            )
            if symbol == selected:
                self._daily_bar_history_after = symbol
            if result.next_cursor is not None:
                self._daily_bar_demand_cursors[symbol] = result.next_cursor
            elif result.reason in {"invalid_cursor", "checkpoint_rollback"}:
                self._daily_bar_demand_cursors.pop(symbol, None)
            if result.receipt is not None:
                self._daily_bar_demand_receipts[symbol] = result.receipt

    @staticmethod
    def _validate_daily_bar_demand(session, receipt, now, reader):
        if isinstance(receipt, DemandReceipt):
            return reader.validate_permission_demand_in_session(session, receipt, now)
        if (not isinstance(receipt, _UnifiedDailyDemandReceipt)
            or now < receipt.captured_at
            or now.date() != receipt.captured_at.date()):
            return False
        identity = receipt.identity
        active = session.get(ActivePlan, identity.symbol)
        version = None if active is None else session.get(PlanVersion, active.plan_version_id)
        if (active is None or version is None
            or active.plan_version_id != identity.plan_version_id
            or active.revision != identity.activation_revision
            or version.plan_hash != identity.plan_hash
            or version.status != PlanVersionStatus.ACTIVE):
            return False
        try:
            plan = _load_active_plan(version.payload_json)
        except (ValueError, PlanDocumentError):
            return False
        return (isinstance(plan, UnifiedTradePlan)
            and plan_sha256(plan) == identity.plan_hash
            and _unified_daily_required(plan)
            and activation_is_eligible_on(plan.activation, now.date()))

    async def _maybe_recheck_daily_bars_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.DAILY_BARS)

    async def _recheck_daily_bars_permission_locked(
        self, owner_task: asyncio.Task | None, cancelled: Event,
        prepared: _DailyBarPermissionPreparation,
    ) -> PermissionMaintenanceResult:
        operation = TushareOperation.DAILY_BARS
        if prepared.status == "SKIPPED":
            return PermissionMaintenanceResult.SKIPPED
        if prepared.status == "UNKNOWN":
            return PermissionMaintenanceResult.DEFERRED
        candidate, receipt = prepared.candidate, prepared.receipt
        reader, factory = prepared.reader, prepared.session_factory

        def defer_local() -> PermissionMaintenanceResult:
            self._permission_probe_deferred_until[operation] = (
                self._clock.now() + timedelta(seconds=30)
            )
            return PermissionMaintenanceResult.DEFERRED

        if (candidate is None or receipt is None or reader is None or factory is None
                or candidate.operation is not operation
                or candidate.symbol != receipt.identity.symbol
                or candidate.daily_bar_pool not in {"O", "F"}):
            return defer_local()
        anchor, symbol = candidate.anchor_date, candidate.symbol
        stock_evidence = self._stock_evidence
        with self._calendar_epoch_lock:
            revoked = self._calendar_revoked

        def authority_current() -> bool:
            current = self._stock_semantics
            semantic_current = (
                self._semantic_bindings is not None and current is not None
                and current.semantic_revision == prepared.semantic_revision
                and "daily" in current.interface_scope
            ) if prepared.semantic_bound else (
                self._semantic_bindings is None and current is None
            )
            now = self._clock.now()
            if (cancelled.is_set() or now < prepared.captured_at
                    or now.date() != prepared.captured_at.date()
                    or self._permission_demand_reader is not reader
                    or self._permission_session_factory is not factory
                    or not semantic_current or not self._stock_certification_current()
                    or not self._generation_current() or self._admission_revoked()):
                return False
            with self._calendar_epoch_lock:
                return (prepared.calendar_epoch == self._calendar_epoch
                        and revoked is self._calendar_revoked and not revoked.is_set())

        authorized = authority_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not authorized or self._permission_market_window is None:
            return defer_local()
        try:
            latest_start = prepared.captured_at + timedelta(
                seconds=LIVE_TUSHARE_TIMEOUT_SECONDS,
            )
            market_window = _FrozenPermissionMarketWindow(
                captured_at=prepared.captured_at, latest_start_at=latest_start,
                deadlines=self._permission_market_window(
                    prepared.captured_at, latest_start + _INDEX_PERMISSION_GUARD,
                ),
            )
            blocker = market_window.blocker(self._clock.now())
        except ValueError:
            return defer_local()
        if blocker is not None:
            self._permission_probe_deferred_until[operation] = (
                max(self._clock.now(), blocker[0]) + timedelta(microseconds=1)
            )
            return PermissionMaintenanceResult.DEFERRED

        def start_current() -> bool:
            if not authority_current():
                return False
            at = self._clock.now()
            if not prepared.semantic_bound and (
                stock_evidence is None or self._stock_evidence is not stock_evidence
                or not stock_evidence.observed_at <= at <= stock_evidence.valid_until
            ):
                return False
            try:
                with self._calendar_epoch_lock:
                    return (
                        not cancelled.is_set()
                        and prepared.calendar_epoch == self._calendar_epoch
                        and revoked is self._calendar_revoked and not revoked.is_set()
                        and at.date() == prepared.captured_at.date()
                        and market_window.blocker(at) is None
                    )
            except ValueError:
                return False

        def defer_start() -> PermissionMaintenanceResult:
            now = self._clock.now()
            try:
                blocker = market_window.blocker(now)
            except ValueError:
                blocker = None
            if blocker is not None:
                self._permission_probe_deferred_until[operation] = (
                    max(now, blocker[0]) + timedelta(microseconds=1)
                )
                return PermissionMaintenanceResult.DEFERRED
            return defer_local()

        provider_probe = self.provider.probe_daily_bars_permission

        def probe() -> None:
            if not start_current():
                raise RequestNotStartedError("daily bars authority changed at worker entry")

            def physical_start() -> None:
                if not start_current():
                    raise RequestNotStartedError("daily bars authority changed before SDK")

            provider_probe(symbol, anchor, _physical_start=physical_start)

        def owner_current() -> bool:
            return (owner_task is not None and owner_task.cancelling() == 0
                    and authority_current() and owner_task.cancelling() == 0)

        def validate_after() -> bool:
            if not owner_current():
                return False
            response_at = self._clock.now()
            if anchor.weekday() >= 5 or anchor >= response_at.date():
                return False
            session = factory()
            require_owned_recovery_session(session, (
                ActivePlan, AuditLog, EvaluationLedger, EvaluationResult, MonitorEvent,
                MonitorSequence, PlanActivationState, PlanVersion, TradingCalendar,
            ))
            with session, session.no_autoflush:
                valid = (
                    self._validate_daily_bar_demand(session, receipt, response_at, reader)
                    and _calendar_open_on(session, anchor, anchor)(anchor) is True
                )
            # The read snapshot ends before the controller's separate recovery write.
            return valid and owner_current()

        callback = self._permission_probe_reservation_callback(candidate)
        admitted = start_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not admitted:
            return defer_start()
        try:
            await self._controller.recheck_permission(
                operation, probe, work_key=f"permission:daily:{symbol}:{anchor}",
                validate_after=validate_after, can_start=start_current,
                on_reserved=callback,
            )
        except RequestNotStartedError:
            return defer_start()
        except RequestControlError as error:
            return self._permission_failure_result(operation, error)
        self._permission_probe_deferred_until.pop(operation, None)
        return PermissionMaintenanceResult.PROBED

    async def _maybe_recheck_index_daily_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.INDEX_DAILY)

    async def _recheck_index_daily_permission_locked(
        self, owner_task: asyncio.Task | None, cancelled: Event,
    ) -> PermissionMaintenanceResult:
        operation = TushareOperation.INDEX_DAILY
        now = self._clock.now()
        if not self._controller.is_permission_blocked(operation):
            return PermissionMaintenanceResult.SKIPPED
        raw = self._controller.raw_permission_retry_at(operation)
        if raw is None or now < max(
            deadline for deadline in (
                raw,
                self._permission_probe_deferred_until.get(operation),
                self._controller.cooldown_until,
            ) if deadline is not None
        ):
            return PermissionMaintenanceResult.SKIPPED
        candidates, missing = self._permission_probe_state()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if operation in missing:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return PermissionMaintenanceResult.DEFERRED
        candidate = next(
            (item for item in candidates if item.next_due_at <= now), None,
        )
        if candidate is None or candidate.operation is not operation:
            return PermissionMaintenanceResult.SKIPPED
        semantics = self._index_semantics
        if semantics is None or candidate.index_code is None:
            return PermissionMaintenanceResult.SKIPPED
        request_date = now.date()
        revision = semantics.semantic_revision
        anchor = candidate.anchor_date
        index_code = candidate.index_code

        def authority_current() -> bool:
            current = self._index_semantics
            return (
                self._clock.now().date() == request_date
                and current is not None
                and current.semantic_revision == revision
                and self._permission_index_code("index_daily") is index_code
            )

        authorized = authority_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not authorized:
            return PermissionMaintenanceResult.SKIPPED
        with self._calendar_epoch_lock:
            read_epoch = self._calendar_epoch
        anchor_current = self._persisted_completed_sse_open_on(anchor)
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not anchor_current:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return PermissionMaintenanceResult.DEFERRED
        with self._calendar_epoch_lock:
            if read_epoch != self._calendar_epoch:
                return PermissionMaintenanceResult.DEFERRED
            if self._calendar_revoked.is_set():
                self._calendar_revoked = Event()
            epoch = self._calendar_epoch
            revoked = self._calendar_revoked
        if self._permission_market_window is None:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return PermissionMaintenanceResult.DEFERRED
        try:
            latest_start = now + timedelta(seconds=LIVE_TUSHARE_TIMEOUT_SECONDS)
            market_window = _FrozenPermissionMarketWindow(
                captured_at=now,
                latest_start_at=latest_start,
                deadlines=self._permission_market_window(
                    now, latest_start + _INDEX_PERMISSION_GUARD,
                ),
            )
            blocker = market_window.blocker(now)
        except ValueError:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return PermissionMaintenanceResult.DEFERRED
        if blocker is not None:
            self._permission_probe_deferred_until[operation] = (
                max(now, blocker[0]) + timedelta(microseconds=1)
            )
            return PermissionMaintenanceResult.DEFERRED

        def calendar_current() -> bool:
            with self._calendar_epoch_lock:
                return (
                    epoch == self._calendar_epoch
                    and revoked is self._calendar_revoked
                    and not revoked.is_set()
                )

        def start_current() -> bool:
            if cancelled.is_set() or not authority_current() or not calendar_current():
                return False
            at = self._clock.now()
            try:
                return (
                    at.date() == request_date and calendar_current()
                    and market_window.blocker(at) is None
                )
            except ValueError:
                return False

        def probe() -> None:
            if not start_current():
                raise RequestNotStartedError("index daily authority or market time changed")

            def physical_start() -> None:
                if not start_current():
                    raise RequestNotStartedError(
                        "index daily authority or market time changed before SDK call"
                    )

            self.index_provider.probe_official_daily_permission(
                index_code, anchor, _physical_start=physical_start,
            )

        def owner_current() -> bool:
            return (
                owner_task is not None and not owner_task.cancelling() and not cancelled.is_set()
                and authority_current() and not owner_task.cancelling()
                and not cancelled.is_set() and calendar_current()
            )

        def validate_after() -> bool:
            return (
                self._clock.now() >= market_window.captured_at
                and owner_current() and self._persisted_completed_sse_open_on(anchor)
                and owner_current()
            )

        callback = self._permission_probe_reservation_callback(candidate)
        try:
            await self._controller.recheck_permission(
                operation, probe,
                work_key=f"permission:index_daily:{index_code.value}:{anchor}",
                validate_after=validate_after,
                can_start=start_current,
                on_reserved=callback,
            )
            self._permission_probe_deferred_until.pop(operation, None)
            return PermissionMaintenanceResult.PROBED
        except RequestNotStartedError:
            return PermissionMaintenanceResult.DEFERRED
        except RequestControlError as error:
            return self._permission_failure_result(operation, error)

    async def _maybe_recheck_daily_limits_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.DAILY_LIMITS)

    async def _recheck_daily_limits_permission_locked(
        self, owner_task: asyncio.Task | None, cancelled: Event,
    ) -> PermissionMaintenanceResult:
        operation = TushareOperation.DAILY_LIMITS
        now = self._clock.now()

        def defer_local() -> PermissionMaintenanceResult:
            self._permission_probe_deferred_until[operation] = now + timedelta(seconds=30)
            return PermissionMaintenanceResult.DEFERRED

        if not self._controller.is_permission_blocked(operation):
            return PermissionMaintenanceResult.SKIPPED
        raw = self._controller.raw_permission_retry_at(operation)
        if raw is None or now < max(
            deadline for deadline in (
                raw,
                self._permission_probe_deferred_until.get(operation),
                self._controller.cooldown_until,
            ) if deadline is not None
        ):
            return PermissionMaintenanceResult.SKIPPED
        bound_mode = self._semantic_bindings is not None
        semantics = self._stock_semantics
        stock_evidence = self._stock_evidence
        if bound_mode and (
            semantics is None or "stk_limit" not in semantics.interface_scope
        ):
            return defer_local()
        if not bound_mode and semantics is not None:
            return defer_local()
        request_date = now.date()
        revision = semantics.semantic_revision if semantics is not None else None

        def authority_current() -> bool:
            current = self._stock_semantics
            semantic_current = (
                self._semantic_bindings is not None
                and current is not None
                and current.semantic_revision == revision
                and "stk_limit" in current.interface_scope
            ) if bound_mode else (
                self._semantic_bindings is None and current is None
            )
            return (
                self._clock.now().date() == request_date
                and semantic_current
                and self._stock_certification_current()
                and self._generation_current()
                and not self._admission_revoked()
            )

        authorized = authority_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not authorized:
            return defer_local()
        candidates, _missing = self._permission_probe_state()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        own = next((item for item in candidates if item.operation is operation), None)
        if own is None:
            return defer_local()
        candidate = next(
            (item for item in candidates if item.next_due_at <= now), None,
        )
        if candidate is None or candidate.operation is not operation:
            return PermissionMaintenanceResult.SKIPPED
        anchor = candidate.anchor_date

        def demand_current() -> bool:
            evidence = self._read_permission_evidence(
                self._clock.now(), include_legacy=True, include_history=False,
            )
            return bool(evidence.legacy_symbols) and anchor in evidence.completed_open_days

        with self._calendar_epoch_lock:
            read_epoch = self._calendar_epoch
        demanded = demand_current()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not demanded:
            return defer_local()
        with self._calendar_epoch_lock:
            if read_epoch != self._calendar_epoch:
                return PermissionMaintenanceResult.DEFERRED
            if self._calendar_revoked.is_set():
                self._calendar_revoked = Event()
            epoch = self._calendar_epoch
            revoked = self._calendar_revoked
        if self._permission_market_window is None:
            return defer_local()
        try:
            latest_start = now + timedelta(seconds=LIVE_TUSHARE_TIMEOUT_SECONDS)
            market_window = _FrozenPermissionMarketWindow(
                captured_at=now,
                latest_start_at=latest_start,
                deadlines=self._permission_market_window(
                    now, latest_start + _INDEX_PERMISSION_GUARD,
                ),
            )
            blocker = market_window.blocker(now)
        except ValueError:
            return defer_local()
        if blocker is not None:
            self._permission_probe_deferred_until[operation] = (
                max(now, blocker[0]) + timedelta(microseconds=1)
            )
            return PermissionMaintenanceResult.DEFERRED

        def calendar_current() -> bool:
            with self._calendar_epoch_lock:
                return (
                    epoch == self._calendar_epoch
                    and revoked is self._calendar_revoked
                    and not revoked.is_set()
                )

        def start_current() -> bool:
            if cancelled.is_set() or not authority_current() or not calendar_current():
                return False
            at = self._clock.now()
            if not bound_mode and (
                stock_evidence is None or self._stock_evidence is not stock_evidence
                or not stock_evidence.observed_at <= at <= stock_evidence.valid_until
            ):
                return False
            try:
                return (
                    at.date() == request_date and calendar_current()
                    and market_window.blocker(at) is None
                )
            except ValueError:
                return False

        def probe() -> None:
            if not start_current():
                raise RequestNotStartedError("daily limits authority or market time changed")

            def physical_start() -> None:
                if not start_current():
                    raise RequestNotStartedError(
                        "daily limits authority or market time changed before SDK call"
                    )

            self.provider.probe_daily_limits_permission(
                anchor, _physical_start=physical_start,
            )

        def owner_current() -> bool:
            return (
                owner_task is not None and not owner_task.cancelling() and not cancelled.is_set()
                and authority_current() and not owner_task.cancelling()
                and not cancelled.is_set() and calendar_current()
            )

        def validate_after() -> bool:
            return (
                self._clock.now() >= market_window.captured_at
                and owner_current() and demand_current() and owner_current()
            )

        callback = self._permission_probe_reservation_callback(candidate)
        try:
            await self._controller.recheck_permission(
                operation, probe,
                work_key=f"permission:stk_limit:{anchor}",
                validate_after=validate_after,
                can_start=start_current,
                on_reserved=callback,
            )
            self._permission_probe_deferred_until.pop(operation, None)
            return PermissionMaintenanceResult.PROBED
        except RequestNotStartedError:
            return PermissionMaintenanceResult.DEFERRED
        except RequestControlError as error:
            return self._permission_failure_result(operation, error)

    def _permission_failure_result(
        self, operation: TushareOperation, error: RequestControlError,
    ) -> PermissionMaintenanceResult:
        if error.code not in {
            RequestControlErrorCode.BLOCKED_PERMISSION, RequestControlErrorCode.RATE_LIMITED,
            RequestControlErrorCode.TRANSIENT, RequestControlErrorCode.TIMEOUT,
            RequestControlErrorCode.INVALID_RESPONSE,
        }:
            raise error
        if error.next_retry_at is not None:
            self._defer_legacy_permission(operation, error.next_retry_at)
        return PermissionMaintenanceResult.FAILED

    def _permission_owner_current(self) -> bool:
        if self._admission_revoked():
            raise RecoveryAdmissionChangedError("permission maintenance authority changed")
        return self._generation_current()

    def _defer_legacy_permission(
        self, operation: TushareOperation, until: datetime | None = None,
    ) -> PermissionMaintenanceResult:
        due = until or self._clock.now() + timedelta(seconds=30)
        self._permission_probe_deferred_until[operation] = due
        if operation is TushareOperation.INDEX_HISTORICAL_MINUTES:
            self._historical_probe_deferred_until = due
        elif operation is TushareOperation.INDEX_REALTIME_MINUTES:
            self._realtime_probe_deferred_until = due
        return PermissionMaintenanceResult.DEFERRED

    async def run_permission_maintenance_unit(self) -> PermissionMaintenanceResult:
        """Perform at most one globally selected read-only permission attempt."""
        return await self._run_permission_maintenance()

    async def _run_permission_maintenance(
        self, requested_operation: TushareOperation | None = None,
    ) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance_owned(requested_operation)

    async def _run_permission_maintenance_owned(
        self, requested_operation: TushareOperation | None = None,
    ) -> PermissionMaintenanceResult:
        owner, cancelled = asyncio.current_task(), Event()
        try:
            async with self._permission_maintenance_lock:
                with self._status_progress_unit(timeout_seconds=90):
                    now = self._clock.now()
                    due = {}
                    for operation in _PERMISSION_SCOPES:
                        raw = self._controller.raw_permission_retry_at(operation)
                        if raw is None or not self._controller.is_permission_blocked(operation):
                            continue
                        floor = self._permission_effective_due(operation, raw)
                        if floor <= now:
                            due[operation] = raw
                    if not due:
                        return PermissionMaintenanceResult.SKIPPED
                    if not self._permission_owner_current():
                        return PermissionMaintenanceResult.SKIPPED
                    candidates, _ = self._permission_probe_state(now=now)
                    if not self._permission_owner_current():
                        return PermissionMaintenanceResult.SKIPPED
                    checked_at = self._clock.now()
                    available = {item.operation: item for item in candidates}
                    runnable = []
                    deferred = False
                    for operation in due:
                        candidate = available.get(operation)
                        # The scope rank is synthetic; only its one preparation
                        # may select a receipt.
                        if operation is TushareOperation.DAILY_BARS:
                            runnable.append(operation)
                        elif candidate is None or candidate.next_due_at > now:
                            self._defer_legacy_permission(
                                operation, candidate.next_due_at if candidate is not None
                                and candidate.next_due_at > checked_at
                                else checked_at + timedelta(seconds=30),
                            )
                            deferred = True
                        else:
                            runnable.append(operation)
                    if not runnable:
                        return (PermissionMaintenanceResult.DEFERRED if deferred
                                else PermissionMaintenanceResult.SKIPPED)
                    operation = min(runnable, key=lambda op: self._permission_priority(op, due[op]))
                    if requested_operation is not None and operation is not requested_operation:
                        return PermissionMaintenanceResult.SKIPPED
                    if operation in (*_STOCK_MINUTE_SCOPES, TushareOperation.DAILY_BARS):
                        prior_defer = self._permission_probe_deferred_until.get(operation)
                        prepared = (
                            self._prepare_daily_bar_permission_locked()
                            if operation is TushareOperation.DAILY_BARS
                            else self._prepare_stock_minute_permission_locked(operation)
                        )
                        if not self._permission_owner_current():
                            # Only this synchronous preparation's own timing write is unwound.
                            if prior_defer is None:
                                self._permission_probe_deferred_until.pop(operation, None)
                            else:
                                self._permission_probe_deferred_until[operation] = prior_defer
                            return PermissionMaintenanceResult.SKIPPED
                        if prepared.status == "UNKNOWN":
                            self._defer_legacy_permission(operation, max(
                                self._clock.now() + timedelta(seconds=30),
                                self._permission_probe_deferred_until.get(operation, now),
                            ))
                    if operation in _PERMISSION_SCOPES[:3]:
                        result = await self._recheck_legacy_permission_locked(
                            operation, owner, cancelled,
                        )
                    elif operation in _STOCK_MINUTE_SCOPES:
                        result = await self._recheck_stock_minute_permission_locked(
                            operation, owner, cancelled, prepared,
                        )
                    elif operation is TushareOperation.DAILY_BARS:
                        result = await self._recheck_daily_bars_permission_locked(
                            owner, cancelled, prepared,
                        )
                    elif operation is TushareOperation.DAILY_LIMITS:
                        result = await self._recheck_daily_limits_permission_locked(
                            owner, cancelled,
                        )
                    else:
                        result = await self._recheck_index_daily_permission_locked(owner, cancelled)
                    if (result is PermissionMaintenanceResult.SKIPPED
                            and not self._permission_owner_current()):
                        return result
                    if result in {
                        PermissionMaintenanceResult.SKIPPED, PermissionMaintenanceResult.DEFERRED,
                    }:
                        completed_at = self._clock.now()
                        if (self._controller.is_permission_blocked(operation)
                                and self._permission_effective_due(
                                    operation, due[operation],
                                ) <= completed_at):
                            return self._defer_legacy_permission(
                                operation, completed_at + timedelta(seconds=30),
                            )
                    return result
        except asyncio.CancelledError:
            cancelled.set()
            raise
        finally:
            cancelled.set()

    async def _maybe_recheck_calendar_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.TRADING_CALENDAR)

    async def _recheck_legacy_permission_locked(
        self, operation: TushareOperation, owner: asyncio.Task | None, cancelled: Event,
    ) -> PermissionMaintenanceResult:
        """Freeze one selected invocation; share fences, not the three proof parsers."""
        captured_at = _canonical_shanghai(self._clock.now())
        raw = self._controller.permission_retry_at(operation)
        local = self._permission_probe_deferred_until.get(operation)
        if (not self._controller.is_permission_blocked(operation) or raw is None
                or captured_at < max(raw, local or raw)):
            return PermissionMaintenanceResult.SKIPPED
        with self._calendar_epoch_lock:
            epoch, prior_token = self._calendar_epoch, self._calendar_revoked
        candidates, _ = self._permission_probe_state(now=captured_at)
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        candidate = next((item for item in candidates if item.next_due_at <= captured_at), None)
        if candidate is None:
            own = next((item for item in candidates if item.operation is operation), None)
            if own is not None and own.next_due_at > captured_at:
                return PermissionMaintenanceResult.SKIPPED
            return self._defer_legacy_permission(operation)
        if candidate.operation is not operation:
            return PermissionMaintenanceResult.SKIPPED
        calendar = operation is TushareOperation.TRADING_CALENDAR
        realtime = operation is TushareOperation.INDEX_REALTIME_MINUTES
        provider = self.provider if calendar else self.index_provider
        source, factory = provider._client, self._permission_session_factory
        sdk_source = source._client if isinstance(source, _CertifiedTushareClient) else source
        semantics = self._stock_semantics if calendar else self._index_semantics
        evidence = self._stock_evidence if calendar else self._index_evidence
        binding = self._semantic_bindings
        label = provider._source_time_label if calendar else provider.profile.source_time_label
        profile = None if calendar else provider.profile
        revoked, authority_revoked = prior_token, Event()
        anchor = candidate.anchor_date

        def authority_io() -> bool:
            if cancelled.is_set() or authority_revoked.is_set():
                return False
            valid = (self._stock_certification_current() if calendar
                     else self._index_certification_current())
            if not valid:
                authority_revoked.set()
            return valid

        def memory_current(at: datetime) -> bool:
            current_semantics = self._stock_semantics if calendar else self._index_semantics
            valid = (
                not cancelled.is_set() and not authority_revoked.is_set()
                and self._semantic_bindings is binding and current_semantics is semantics
                and (self.provider if calendar else self.index_provider) is provider
                and provider._client is source
                and (not isinstance(source, _CertifiedTushareClient)
                     or source._client is sdk_source)
                and self._permission_session_factory is factory
                and captured_at <= at and at.date() == captured_at.date()
                and self._generation_current() and not self._admission_revoked()
            )
            if calendar:
                valid = valid and provider._source_time_label is label
                if binding is None:
                    valid = (valid and self._stock_evidence is evidence and evidence is not None
                             and evidence.observed_at <= at <= evidence.valid_until)
            else:
                valid = (valid and provider.profile is profile
                         and profile.source_time_label is label and semantics is not None
                         and at < semantics.provenance.valid_until)
            with self._calendar_epoch_lock:
                valid = valid and (
                    epoch == self._calendar_epoch and revoked is self._calendar_revoked
                    and not revoked.is_set()
                )
            if not valid:
                authority_revoked.set()
            return valid

        def read_anchor():
            session = factory()
            require_owned_recovery_session(session, (TradingCalendar,))
            with session, session.no_autoflush:
                row = session.execute(select(
                    TradingCalendar.exchange, TradingCalendar.cal_date,
                    TradingCalendar.is_open, TradingCalendar.previous_trade_date,
                ).where(TradingCalendar.exchange == "SSE",
                        TradingCalendar.cal_date == anchor)).one_or_none()
                return None if row is None else tuple(row)

        if factory is None:
            return self._defer_legacy_permission(operation)
        authorized = authority_io()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not authorized:
            return self._defer_legacy_permission(operation)
        original_anchor = read_anchor()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if (original_anchor is None
                or (not realtime and anchor >= captured_at.date())
                or (not calendar and (anchor.weekday() >= 5 or original_anchor[2] is not True))
                or (realtime and anchor != captured_at.date())):
            return self._defer_legacy_permission(operation)
        with self._calendar_epoch_lock:
            if epoch != self._calendar_epoch or self._calendar_revoked is not prior_token:
                return self._defer_legacy_permission(operation)
            if prior_token.is_set():
                self._calendar_revoked = Event()
            revoked = self._calendar_revoked
        if self._permission_market_window is None:
            return self._defer_legacy_permission(operation)
        try:
            latest_start = captured_at + timedelta(seconds=LIVE_TUSHARE_TIMEOUT_SECONDS)
            window = _FrozenPermissionMarketWindow(
                captured_at, latest_start,
                self._permission_market_window(captured_at, latest_start + _INDEX_PERMISSION_GUARD),
            )
        except ValueError:
            return self._defer_legacy_permission(operation)

        def start_time(at: datetime) -> bool:
            try:
                return window.blocker(at) is None
            except ValueError:
                return False

        def defer_start() -> PermissionMaintenanceResult:
            at = self._clock.now()
            try:
                blocker = window.blocker(at)
            except ValueError:
                blocker = None
            return self._defer_legacy_permission(
                operation, max(at, blocker[0]) + timedelta(microseconds=1)
                if blocker is not None else None,
            )

        def can_start() -> bool:
            if not authority_io():
                return False
            at = _canonical_shanghai(self._clock.now())
            return memory_current(at) and start_time(at)

        started: list[datetime] = []

        def physical_start() -> datetime:
            # All wrapper/resolver and authority I/O precede this invocation's single S.
            if not authority_io():
                raise RequestNotStartedError("permission authority changed before SDK")
            at = _canonical_shanghai(self._clock.now())
            if started or not memory_current(at) or not start_time(at):
                raise RequestNotStartedError("permission final entry fence changed")
            started.append(at)
            return at

        def probe() -> None:
            if not can_start():
                raise RequestNotStartedError("permission authority changed at worker")
            if calendar:
                provider.probe_trading_calendar_permission(
                    "SSE", anchor, _physical_start=physical_start,
                )
            elif realtime:
                provider.probe_realtime_minutes_permission(
                    candidate.index_code, anchor, physical_start,
                )
            else:
                provider.probe_historical_minutes_permission(
                    candidate.index_code, anchor, _physical_start=physical_start,
                )

        def owner_current() -> bool:
            if owner is None or owner.cancelling() or not authority_io():
                return False
            if owner.cancelling():
                return False
            at = _canonical_shanghai(self._clock.now())
            return memory_current(at) and (not realtime or start_time(at))

        def validate_after() -> bool:
            if len(started) != 1 or not owner_current():
                return False
            valid = read_anchor() == original_anchor
            return valid and owner_current()

        # Recheck the original row, never select a substitute date before reservation.
        anchor_current = read_anchor() == original_anchor
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not anchor_current:
            return defer_start()
        admitted = can_start()
        if not self._permission_owner_current():
            return PermissionMaintenanceResult.SKIPPED
        if not admitted:
            return defer_start()
        callback = self._permission_probe_reservation_callback(candidate)
        try:
            await self._controller.recheck_permission(
                operation, probe,
                work_key=("permission:trade_cal:SSE" if calendar else
                          f"permission:{operation.value}:{candidate.index_code}:{anchor}"),
                can_start=can_start, validate_after=validate_after, on_reserved=callback,
            )
        except RequestNotStartedError:
            return defer_start()
        except RequestControlError as error:
            if error.code not in {
                RequestControlErrorCode.BLOCKED_PERMISSION, RequestControlErrorCode.RATE_LIMITED,
                RequestControlErrorCode.TRANSIENT, RequestControlErrorCode.TIMEOUT,
                RequestControlErrorCode.INVALID_RESPONSE,
            }:
                raise
            if error.next_retry_at is not None:
                self._defer_legacy_permission(operation, error.next_retry_at)
            return PermissionMaintenanceResult.FAILED
        self._permission_probe_deferred_until.pop(operation, None)
        if operation is TushareOperation.INDEX_HISTORICAL_MINUTES:
            self._historical_probe_deferred_until = None
        elif realtime:
            self._realtime_probe_deferred_until = None
        return PermissionMaintenanceResult.PROBED

    def _historical_index_permission_anchor(self) -> date | None:
        """Use only a persisted, already completed SSE open session."""

        yesterday = self._clock.now().date() - timedelta(days=1)
        with self._work() as work:
            days = work.references.list_trading_days(
                "SSE", yesterday - timedelta(days=6), yesterday,
            )
        return next((
            day.cal_date for day in reversed(days)
            if day.cal_date.weekday() < 5 and day.is_open is True
        ), None)

    def next_historical_index_permission_due_at(self) -> datetime | None:
        """Expose one independent permission maintenance deadline while authority holds."""
        operation = TushareOperation.INDEX_HISTORICAL_MINUTES
        if not self._controller.is_permission_blocked(operation):
            return None
        now = self._clock.now()
        semantics = self._index_semantics
        if semantics is None or not self._historical_index_probe_current(
            now.date(), semantics.semantic_revision,
        ):
            return None
        if not any(
            code.value in semantics.capability_scope
            and self.index_provider.profile.capabilities[code]
            is TushareMarketIndexCapabilityStatus.READY
            for code in (MarketIndexCode.SSE_COMPOSITE, MarketIndexCode.STAR_50)
        ):
            return None
        due = self._controller.permission_retry_at(operation)
        if due is None:
            return None
        if self._historical_probe_deferred_until is not None:
            due = max(due, self._historical_probe_deferred_until)
        return due

    def next_realtime_index_permission_due_at(self) -> datetime | None:
        """Keep an independently blocked realtime endpoint on the maintenance clock."""

        operation = TushareOperation.INDEX_REALTIME_MINUTES
        if not self._controller.is_permission_blocked(operation):
            return None
        now = self._clock.now()
        semantics = self._index_semantics
        if semantics is None or not self._realtime_index_probe_current(
            now.date(), semantics.semantic_revision,
        ):
            return None
        if not any(
            code.value in semantics.capability_scope
            and self.index_provider.profile.capabilities[code]
            is TushareMarketIndexCapabilityStatus.READY
            for code in (MarketIndexCode.SSE_COMPOSITE, MarketIndexCode.STAR_50)
        ):
            return None
        due = self._controller.permission_retry_at(operation)
        if due is None:
            return None
        first_bar_due = datetime.combine(now.date(), time(9, 35), now.tzinfo)
        first_bar_due += DEFAULT_DATA_GRACE
        due = max(due, first_bar_due)
        if self._realtime_probe_deferred_until is not None:
            due = max(due, self._realtime_probe_deferred_until)
        return due

    def _realtime_index_probe_current(self, request_date: date, revision: str) -> bool:
        now = self._clock.now()
        semantics = self._index_semantics
        return (
            self._semantic_bindings is not None
            and semantics is not None
            and semantics.semantic_revision == revision
            and "rt_idx_min_daily" in semantics.interface_scope
            and now.date() == request_date
            and now < semantics.provenance.valid_until
            and self._configuration_current()
            and self._index_certification_current()
            and self._generation_current()
            and not self._admission_revoked()
        )

    def _persisted_sse_open_on(self, trade_date: date) -> bool:
        """Read the current SSE row on the owner thread, never in an SDK worker."""

        with self._work() as work:
            days = work.references.list_trading_days("SSE", trade_date, trade_date)
        return trade_date.weekday() < 5 and len(days) == 1 and days[0].is_open is True

    async def _maybe_recheck_realtime_index_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.INDEX_REALTIME_MINUTES)

    def _historical_index_probe_current(self, request_date: date, revision: str) -> bool:
        now = self._clock.now()
        semantics = self._index_semantics
        return (
            self._semantic_bindings is not None
            and semantics is not None
            and semantics.semantic_revision == revision
            and "idx_mins" in semantics.interface_scope
            and now.date() == request_date
            and now < semantics.provenance.valid_until
            and self._configuration_current()
            and self._generation_current()
            and not self._admission_revoked()
            and self._index_certification_current()
        )

    async def _maybe_recheck_historical_index_permission(self) -> PermissionMaintenanceResult:
        return await self._run_permission_maintenance(TushareOperation.INDEX_HISTORICAL_MINUTES)

    def _defer_permission_blocked_index_recoveries(self, now: datetime) -> None:
        """A zero-call historical block cannot spend an index recovery attempt."""
        records = self.index_service.recovery_records()
        if self._controller.cooldown_until is not None and self._controller.cooldown_until > now:
            self.index_service.defer_due_recoveries(now=now, until=self._controller.cooldown_until,
                index_codes=frozenset(record[0] for record in records))
        if self._controller.is_permission_blocked(TushareOperation.INDEX_REALTIME_MINUTES):
            due = self._controller.permission_retry_at(TushareOperation.INDEX_REALTIME_MINUTES)
            self.index_service.defer_due_recoveries(now=now,
                until=max(now + timedelta(seconds=30), due or now),
                index_codes=frozenset(record[0] for record in records))
        if not self._controller.is_permission_blocked(
            TushareOperation.INDEX_HISTORICAL_MINUTES
        ):
            return
        records = self.index_service.recovery_records()
        affected = frozenset(
            code for code, _cutoff, _first, _attempts, due in records
            if due <= now
            and not self.index_provider.historical_minutes_cached(code, _cutoff.date())
        )
        if affected:
            permission_due = self.next_historical_index_permission_due_at()
            self.index_service.defer_due_recoveries(
                now=now,
                until=max(now + timedelta(seconds=30), permission_due or now),
                index_codes=affected,
            )

    async def load_plan_calendar(self, exchange: str, start: date, end: date):
        """Load only trade_cal on explicit request, without subscribing the draft."""
        from trade_plan_monitor.runtime.plan_calendar import CalendarBatch

        if not self._decision_commit_current():
            return None
        rows = await self._controller.execute(
            TushareOperation.TRADING_CALENDAR,
            lambda: self.provider.historical_trading_calendar_for_exchange(exchange, start, end),
            work_key=f"plan-calendar:{exchange}:{start}:{end}",
            priority=RequestPriority.RECOVERY,
        )
        return CalendarBatch(
            tuple(rows), self._decision_commit_current,
            lambda window: self._publish_calendar(window, extend=True),
        )

    async def refresh_references(self, trade_date: date) -> None:
        plans = self.active_plans(trade_date)
        captured_key = self._reference_dependency_key(trade_date, plans)
        self._reference_key = None
        legacy_plans = tuple(plan for plan in plans if isinstance(plan, TradePlan))
        start = trade_date - timedelta(days=_REFERENCE_DAYS)
        end = trade_date + timedelta(days=32)
        for exchange in sorted({"SSE", *(plan.market for plan in plans)}):
            daily_exchange = any(
                isinstance(plan, UnifiedTradePlan) and plan.market == exchange
                and _unified_daily_required(plan) for plan in plans
            )
            history_limit = max(
                (daily_history_limit(plan) for plan in plans if plan.market == exchange),
                default=500,
            )
            calendar_start = (
                trade_date - timedelta(days=750)
                if daily_exchange
                else start
            )
            with self._status_progress_unit(timeout_seconds=90):
                days = await self._request(
                    TushareOperation.TRADING_CALENDAR,
                    lambda exchange=exchange, calendar_start=calendar_start: (
                        self.provider.trading_calendar_for_exchange(exchange, calendar_start, end)
                    ),
                    f"calendar:{exchange}:{trade_date}",
                )
                if not any(day.cal_date == trade_date for day in days):
                    raise ReferenceDataUnavailableError("current trading calendar is unavailable")
                calendar_lookback = 750
                while (
                    daily_exchange
                    and sum(day.is_open and day.cal_date < trade_date for day in days)
                    < history_limit
                    and calendar_lookback < _DAILY_CALENDAR_MAX_DAYS
                ):
                    calendar_lookback = min(calendar_lookback * 2, _DAILY_CALENDAR_MAX_DAYS)
                    calendar_start = trade_date - timedelta(days=calendar_lookback)
                    days = await self._request(
                        TushareOperation.TRADING_CALENDAR,
                        lambda exchange=exchange, calendar_start=calendar_start: (
                            self.provider.trading_calendar_for_exchange(
                                exchange, calendar_start, end
                            )
                        ),
                        f"daily-calendar-warmup:{exchange}:{trade_date}:{calendar_lookback}",
                    )
                self._commit_trading_days(
                    days, trade_date=trade_date, captured_key=captured_key,
                )
        if legacy_plans and self.is_open_on(trade_date):
            with self._status_progress_unit(timeout_seconds=90):
                limits = await self._request(
                    TushareOperation.DAILY_LIMITS,
                    lambda: self.provider.daily_limits(trade_date),
                    f"limits:{trade_date}",
                )
                with self._work() as work:
                    active_symbols = {plan.symbol for plan in legacy_plans}
                    work.references.upsert_daily_limits(
                        tuple(row for row in limits if row.symbol in active_symbols)
                    )
                    self._assert_reference_generation(trade_date, captured_key)
                    work.commit()
        for plan in legacy_plans:
            with self._status_progress_unit(timeout_seconds=90):
                bars = await self._request(
                    TushareOperation.DAILY_BARS,
                    lambda plan=plan: self.provider.daily_bars(
                        plan.symbol, start, trade_date - timedelta(days=1)
                    ),
                    f"daily-history:{plan.symbol}:{trade_date}",
                )
                if not bars:
                    raise ReferenceDataUnavailableError("official reference history is unavailable")
                with self._work() as work:
                    work.history.upsert_daily_bars(bars)
                    self._assert_reference_generation(trade_date, captured_key)
                    work.commit()
        current_key = self._reference_dependency_key(trade_date, self.active_plans(trade_date))
        if captured_key != current_key:
            raise ReferenceDependenciesChangedError
        self._reference_key = captured_key

    @contextmanager
    def _publish_calendar(self, days: Sequence[TradingDay], *, extend: bool):
        """Fence SSE readers before commit and only publish committed sessions."""
        from trade_plan_monitor.runtime.plan_calendar import CalendarBusy

        sse_days = tuple(day for day in days if day.exchange == "SSE")
        if not sse_days:
            yield
            return
        # Draft preparation already owns an SQLite transaction. It must never wait
        # on the periodic refresh, which acquires this lock before opening its UOW.
        if not self._calendar_write_lock.acquire(blocking=not extend):
            raise CalendarBusy
        try:
            with self._calendar_epoch_lock:
                self._calendar_epoch += 1
                self._calendar_revoked.set()
            yield
            published = {day.cal_date: day.is_open for day in sse_days}
            with self._calendar_epoch_lock:
                self._calendar = self._calendar | published if extend else published
                self._calendar_revoked = Event()
        finally:
            self._calendar_write_lock.release()

    def _commit_trading_days(
        self, days: Sequence[TradingDay], *, trade_date: date,
        captured_key: ReferenceDependencyKey,
    ) -> None:
        """The regular reference refresh owns the complete Shanghai window."""

        with self._publish_calendar(days, extend=False), self._work() as work:
            for offset in range(0, len(days), 1000):
                work.references.upsert_trading_days(days[offset:offset + 1000])
            self._assert_reference_generation(trade_date, captured_key)
            work.commit()

    def _assert_reference_generation(
        self, trade_date: date, captured_key: ReferenceDependencyKey,
    ) -> None:
        if (
            not self._configuration_current()
            or not self._stock_certification_current()
            or not self._generation_current()
            or captured_key != self._reference_dependency_key(
                trade_date, self.active_plans(trade_date)
            )
            or self._admission_revoked()
        ):
            raise ReferenceDependenciesChangedError

    def _reference_dependency_key(
        self,
        trade_date: date,
        plans: tuple[ExecutableTradePlan, ...],
    ) -> ReferenceDependencyKey:
        """Read activation and immutable version together; never trust symbol alone.

        Plan content captures the required dependency set, including family and
        conditions. Only stock semantics govern these calendar/limits/history
        references. Operational observation metadata is deliberately excluded.
        """
        dependencies = []
        if plans:
            with self._work() as work:
                for plan in plans:
                    active = work.plans.get_active(plan.symbol)
                    version = work.plans.get_version(plan.plan_id, plan.version)
                    plan_hash = plan_sha256(plan)
                    if (
                        active is None
                        or version is None
                        or active.plan_version_id != version.id
                        or version.plan_hash != plan_hash
                    ):
                        raise ReferenceDependenciesChangedError
                    dependencies.append(
                        PlanReferenceDependency(
                            symbol=plan.symbol,
                            family=(
                                "CONDITION_PLAN"
                                if isinstance(plan, UnifiedTradePlan)
                                else "DAILY_CLOSE_PLAN"
                                if isinstance(plan, DailyTradePlan)
                                else "EXPLICIT_RULES"
                                if isinstance(plan, ExplicitTradePlan)
                                else "LEGACY"
                            ),
                            plan_hash=plan_hash,
                            plan_version_id=active.plan_version_id,
                            activation_revision=active.revision,
                            activated_at=active.activated_at,
                        )
                    )
        semantics = (
            self._load_semantic_binding("STOCK")
            if getattr(self, "_stock_semantics", None) is not None
            else None
        )
        return ReferenceDependencyKey(
            trade_date,
            tuple(sorted(dependencies, key=lambda item: item.symbol)),
            semantics.semantic_revision if semantics is not None else None,
        )

    def next_stock_recovery_at(self) -> datetime | None:
        """Read the owner cache only; never observe time, SQL, files or permissions."""
        return self._stock_recovery_next_at

    def _synchronize_authorized_stock_recovery(self) -> None:
        # Absence at composition construction is not revocation of installed authority.
        if self._stock_semantics is not None:
            self._synchronize_stock_recovery()

    def _synchronize_stock_recovery(self) -> None:
        """Explicit bounded local observation; no requests, loops or default wiring."""
        now = self._clock.now()
        if (not self._decision_commit_current() or self._admission_revoked()
                or not self._generation_current() or self._recovery_authority_revoked.is_set()):
            self._stock_recovery_next_at = None
            raise RecoveryAdmissionChangedError("stock recovery owner authority changed")
        client = self.provider._client
        # Source/Event identity is exact; semantic metadata is not a dependency.
        binding = (
            self.provider, client, getattr(client, "_client", client),
            self._recovery_authority_revoked, self._recovery_configuration_revision,
            self._runtime_generation, self._recovery_authority_epoch(),
            self.provider._source_time_label,
            None if self._stock_semantics is None else self._stock_semantics.semantic_revision,
        )
        if self._stock_recovery_binding is not None and (
            any(old is not new for old, new in zip(
                self._stock_recovery_binding[:4], binding[:4], strict=True,
            ))
            or self._stock_recovery_binding[4:] != binding[4:]
        ):
            self._stock_recovery_next_at = None
            raise RecoveryAdmissionChangedError("stock recovery owner binding changed")
        previous = {item.requirement.scope_key: item
                    for item in self._stock_recovery_schedule.snapshot()}
        blocked = self._controller.is_permission_blocked(TushareOperation.CURRENT_DAY_MINUTES)
        desired: dict[str, _StockRecoveryDemand] = {}
        requirements = []
        with self._work() as work:
            records, total = work.plans.list_version_details(
                offset=0, limit=10, status=PlanVersionStatus.ACTIVE,
            )
            if total > 10:
                raise ValueError("production supports at most ten active plans")
            target = self._recovery_target_in_work(work, now)
            for record in sorted(records, key=lambda item: item.symbol):
                identity = self._recovery_identity(work, record.symbol, now)
                if identity is None:
                    continue
                key = f"stock-prefix:{record.symbol}"
                old = self._stock_recovery_demands.get(key)
                epoch = 0 if old is None else old.permission_epoch
                if old is not None and old.permission_blocked and not blocked:
                    epoch += 1
                capture = None
                missing = ()
                missing_aggregates = False
                if target.completed_minute_end is not None:
                    client = self.provider._client
                    capture = RecoveryCapture(
                        record.symbol, target, completed_minute_ends(target), *identity,
                        self._recovery_configuration_revision,
                        None if self._stock_semantics is None
                        else self._stock_semantics.semantic_revision,
                        self._runtime_generation, self._recovery_authority_epoch(),
                        self._recovery_authority_revoked, self.provider, client,
                        getattr(client, "_client", client), self.provider._source_time_label,
                    )
                    missing = check_minute_coverage(
                        required_ends=capture.required_ends,
                        persisted_ends=self._recovery_covered_ends(work, capture),
                        cutoff=target.completed_minute_end,
                    ).missing_ends
                    existing_buckets = {
                        bar.bar_end for bar in work.history.list_five_minute(
                            record.symbol, start=capture.required_ends[0],
                            end=capture.required_ends[-1], formula_version="ta-v1",
                        )
                    }
                    missing_aggregates = any(
                        end == five_minute_bucket_end(end) and end not in existing_buckets
                        for end in capture.required_ends
                    )
                revision = sha256(repr((
                    identity, target.trade_date, target.completed_minute_end, epoch,
                    tuple(id(item) for item in binding[:4]), binding[4:], missing_aggregates,
                )).encode("utf-8")).hexdigest()
                requirement = RecoveryRequirement(key, revision)
                desired[key] = _StockRecoveryDemand(
                    requirement, capture, missing, blocked, epoch, missing_aggregates,
                )
                requirements.append(
                    previous[key].requirement if blocked and key in previous else requirement
                )
        if (self._recovery_authority_revoked.is_set()
                or self._recovery_authority_epoch() != binding[6]
                or self._admission_revoked() or not self._generation_current()):
            self._stock_recovery_next_at = None
            raise RecoveryAdmissionChangedError("stock recovery authority changed during read")
        self._stock_recovery_binding = binding
        for key in tuple(self._stock_recovery_failures):
            demand = desired.get(key)
            failure = self._stock_recovery_failures[key]
            old = self._stock_recovery_demands.get(key)
            if demand is None or (
                failure.error_code is RecoveryErrorCode.BLOCKED_PERMISSION
                and old is not None and old.permission_blocked and not demand.permission_blocked
            ) or (
                failure.error_code in {
                    RecoveryErrorCode.TRANSIENT, RecoveryErrorCode.TIMEOUT,
                    RecoveryErrorCode.RATE_LIMITED,
                }
                and demand.capture is not None and not demand.missing_ends
            ):
                del self._stock_recovery_failures[key]
        self._stock_recovery_demands = desired
        self._stock_recovery_schedule.synchronize(tuple(requirements))
        # Local observation cannot consume the executor's round-robin turn.
        for requirement in requirements:
            demand = desired[requirement.scope_key]
            if demand.permission_blocked:
                result = RecoveryStepResult.blocked()
            elif demand.capture is None:
                result = RecoveryStepResult.retry(now + MAINTENANCE_INTERVAL)
            elif not demand.missing_ends and not demand.missing_aggregates:
                result = RecoveryStepResult.ready()
            else:
                continue
            self._stock_recovery_schedule.resolve_local(requirement, result, now=now)
        self._stock_recovery_next_at = (
            self._stock_recovery_schedule.next_wake_at(now=now) if desired else None
        )

    async def run_stock_recovery_unit(self) -> ScopedRecoveryResult | None:
        """Own one fresh, bounded maintenance attempt; never loop or replay decisions."""
        return (await self._run_stock_recovery_unit(maintenance=True)).result

    async def _run_stock_recovery_unit(
        self, *, maintenance: bool, startup_trade_date: date | None = None,
    ) -> _StockRecoveryOutcome:
        with self._status_progress_unit(timeout_seconds=90):
            return await self._run_stock_recovery_unit_owned(
                maintenance=maintenance, startup_trade_date=startup_trade_date,
            )

    async def _run_stock_recovery_unit_owned(
        self, *, maintenance: bool, startup_trade_date: date | None = None,
    ) -> _StockRecoveryOutcome:
        """Share one ticket/accounting path without imposing maintenance policy on startup."""
        if self._stock_recovery_owner_retired():
            return _StockRecoveryOutcome()
        self._synchronize_stock_recovery()
        if startup_trade_date is not None and not any(
            demand.capture is not None and demand.capture.target.trade_date == startup_trade_date
            for demand in self._stock_recovery_demands.values()
        ):
            return _StockRecoveryOutcome()
        ticket = self._stock_recovery_schedule.claim(now=self._clock.now())
        if ticket is None:
            return _StockRecoveryOutcome()
        result = None
        guard_invalidated = False
        startup_date_skipped = False
        step = RecoveryStepResult(RecoveryDisposition.PENDING)
        deferred_until: list[datetime] = []
        try:
            desired = self._stock_recovery_demands[ticket.requirement.scope_key]
            if desired.capture is None:
                raise RecoveryAdmissionChangedError("stock recovery target is still unknown")
            capture = self._capture_recovery_scope(desired.capture.symbol)
            if (startup_trade_date is not None and capture is not None
                    and capture.target.trade_date != startup_trade_date):
                startup_date_skipped = True
                raise RecoveryAdmissionChangedError("scope is outside the startup trade date")
            if (capture is None or not self._stock_recovery_schedule.is_current(ticket)
                    or capture.target.observed_at < desired.capture.target.observed_at
                    or capture.target.trade_date != desired.capture.target.trade_date
                    or capture.target.completed_minute_end
                    != desired.capture.target.completed_minute_end
                    or replace(capture, target=desired.capture.target) != desired.capture):
                raise RecoveryAdmissionChangedError("stock recovery ticket changed before fetch")
            observed_at = self._clock.now()
            latest_start = observed_at + timedelta(seconds=15)
            window = (
                None if not maintenance or self._permission_market_window is None else
                _FrozenPermissionMarketWindow(
                    observed_at, latest_start,
                    self._permission_market_window(
                        observed_at, latest_start + _INDEX_PERMISSION_GUARD,
                    ),
                )
            )

            def maintenance_start() -> None:
                at = self._clock.now()
                try:
                    blocker = None if window is None else window.blocker(at)
                except ValueError:
                    blocker = None
                    expired = True
                else:
                    expired = window is None
                if expired or blocker is not None:
                    wake = (at + MAINTENANCE_INTERVAL if blocker is None else
                            max(at, blocker[0]) + timedelta(microseconds=1))
                    deferred_until[:] = [wake]
                    raise RequestNotStartedError("stock maintenance yielded its market window")

            result = await self._recover_frozen_scope(
                capture, physical_start_guard=maintenance_start if maintenance else None,
            )
            if (not isinstance(result, ScopedRecoveryResult) or result.symbol != capture.symbol
                    or result.target != capture.target
                    or result.coverage.required_ends != capture.required_ends):
                raise RuntimeError("stock recovery result does not match its capture")
            if result.persistence_error is not None:
                raise result.persistence_error
            guard_invalidated = result.retarget_required or result.yielded_to_realtime
            completed_at = self._clock.now()
            if result.error_code in {
                RecoveryErrorCode.RATE_LIMITED,
                RecoveryErrorCode.TRANSIENT,
                RecoveryErrorCode.TIMEOUT,
            }:
                # A simultaneous target invalidation cannot erase an established cooldown.
                step = RecoveryStepResult.retry(max(
                    completed_at + MAINTENANCE_INTERVAL,
                    result.next_retry_at or completed_at,
                ))
            elif result.error_code is RecoveryErrorCode.BLOCKED_PERMISSION:
                step = RecoveryStepResult.blocked()
            elif result.error_code is not None:
                if maintenance:
                    if result.request_error is not None:
                        raise result.request_error
                    raise RuntimeError(f"stock recovery failed ({result.error_code.value})")
            else:
                step = (RecoveryStepResult.ready() if result.ready else RecoveryStepResult.retry(
                    deferred_until[0] if deferred_until else completed_at + MAINTENANCE_INTERVAL,
                ))
        except (RecoveryAdmissionChangedError, RequestNotStartedError):
            guard_invalidated = not startup_date_skipped
            if not startup_date_skipped:
                step = RecoveryStepResult.retry(
                    deferred_until[0]
                    if deferred_until else self._clock.now() + MAINTENANCE_INTERVAL,
                )
        except BaseException:
            self._stock_recovery_schedule.complete(ticket, step)
            self._stock_recovery_next_at = None
            raise
        try:
            retired = self._stock_recovery_owner_retired()
        except BaseException:
            self._stock_recovery_schedule.complete(ticket, step)
            self._stock_recovery_next_at = None
            raise
        if retired and (result is None or result.error_code not in {
            RecoveryErrorCode.RATE_LIMITED, RecoveryErrorCode.TRANSIENT, RecoveryErrorCode.TIMEOUT,
        }):
            step = RecoveryStepResult(RecoveryDisposition.PENDING)
        self._stock_recovery_schedule.complete(ticket, step)
        key = ticket.requirement.scope_key
        if result is not None and result.error_code is not None:
            effective_floor = next((
                item.next_retry_at for item in self._stock_recovery_schedule.snapshot()
                if item.requirement.scope_key == key
            ), None)
            self._stock_recovery_failures[key] = _StockRecoveryFailure(
                ticket.requirement, result.error_code, effective_floor or result.next_retry_at,
            )
        elif result is not None and not guard_invalidated:
            previous = self._stock_recovery_failures.get(key)
            if previous is not None and previous.error_code in {
                RecoveryErrorCode.TRANSIENT, RecoveryErrorCode.TIMEOUT,
                RecoveryErrorCode.RATE_LIMITED,
            }:
                del self._stock_recovery_failures[key]
        if retired:
            return _StockRecoveryOutcome(guard_invalidated=guard_invalidated)
        self._synchronize_stock_recovery()
        return _StockRecoveryOutcome(result, guard_invalidated)

    def _stock_recovery_owner_retired(self) -> bool:
        """Retire only the obsolete lifecycle, never hide authority or recorded faults."""
        if self._generation_current():
            return False
        self._stock_recovery_next_at = None
        if (not self._configuration_current() or not self._stock_certification_current()
                or self._admission_revoked() or self._recovery_authority_revoked.is_set()):
            raise RecoveryAdmissionChangedError(
                "stock recovery authority revoked during retirement",
            )
        previous = self._stock_recovery_binding
        client = self.provider._client
        if previous is not None and (
            self.provider is not previous[0] or client is not previous[1]
            or getattr(client, "_client", client) is not previous[2]
            or self._recovery_authority_revoked is not previous[3]
            or previous[4:] != (
                self._recovery_configuration_revision, self._runtime_generation,
                self._recovery_authority_epoch(), self.provider._source_time_label,
                None if self._stock_semantics is None else self._stock_semantics.semantic_revision,
            )
        ):
            raise RecoveryAdmissionChangedError("stock recovery binding changed during retirement")
        return True

    def restore_startup_snapshot(self, trade_date: date) -> None:
        """Hydrate local history without fetching, evaluating or dispatching anything."""
        with self._status_progress_unit(timeout_seconds=30):
            # Hydrate the calendar even if the independent refresh stage failed.
            with self._work() as work:
                days = work.references.list_trading_days(
                    "SSE",
                    trade_date - timedelta(days=_REFERENCE_DAYS),
                    trade_date + timedelta(days=32),
                )
            self._calendar = {day.cal_date: day.is_open for day in days}
            symbols = self.active_symbols()
            self.symbols.restore_health(
                symbols=symbols, states=self.evaluations.load_persisted_symbol_health(symbols)
            )
            self.restore_index_recoveries()

    async def recover_startup(self, trade_date: date) -> None:
        self.restore_startup_snapshot(trade_date)
        await self._recover_daily_closes(trade_date)
        if self._historical_reader is None:
            await self._recover_pending_close_batches(trade_date)
        else:
            await self._recover_historical_closes(
                before_date=(
                    trade_date
                    if self._clock.now().time() < DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0]
                    else None
                ),
            )
        outcome = await self._run_stock_recovery_unit(
            maintenance=False, startup_trade_date=trade_date,
        )
        if outcome.guard_invalidated:
            raise RuntimeError("startup recovery failed")
        if outcome.result is not None and outcome.result.error_code in {
            RecoveryErrorCode.ERROR, RecoveryErrorCode.QUEUE_FULL,
            RecoveryErrorCode.CLOSED, RecoveryErrorCode.INVALID_RESPONSE,
        }:
            # Concurrently completed facts cannot erase this invocation's failure.
            raise RuntimeError("startup recovery failed")
        results = []
        for key, demand in self._stock_recovery_demands.items():
            capture = demand.capture
            if (capture is None or capture.target.trade_date != trade_date
                    or not demand.missing_ends):
                continue
            failure = self._stock_recovery_failures.get(key)
            error = (RecoveryErrorCode.BLOCKED_PERMISSION if demand.permission_blocked else
                     None if failure is None else failure.error_code)
            results.append(RecoverySymbolResult(
                symbol=capture.symbol, error_code=error,
                next_retry_at=None if failure is None else failure.next_retry_at,
            ))
        _ensure_recovery_complete(RecoveryBatchResult(
            mode=RecoveryMode.STARTUP, trade_date=trade_date, results=tuple(results),
        ))

    @staticmethod
    def _recovery_identity(work, symbol: str, observed_at: datetime):
        """Read all current identity components in the caller's owned transaction."""
        active = work.plans.get_active(symbol)
        state = work.plans.get_activation_state(symbol)
        if active is None or state is None:
            return None
        version = work.plans.get_version_details(active.plan_version_id)
        if version is None or version.status != PlanVersionStatus.ACTIVE:
            return None
        if obsolete_daily_document(version.payload_json):
            return None
        plan = load_plan_json(version.payload_json)
        if not isinstance(plan, UnifiedTradePlan):
            return None
        if not (
            active.plan_version_id == state.plan_version_id == version.id
            and active.symbol == state.symbol == version.symbol == plan.symbol == symbol
            and active.revision == state.revision > 0
            and active.activated_at == state.changed_at <= observed_at
            and version.plan_id == plan.plan_id and version.version == plan.version
            and version.plan_hash == plan_sha256(plan)
            and version.payload_json == dump_plan_json(plan)
            and (activation_is_eligible_on(plan.activation, observed_at.date())
                or _daily_risk_monitoring_required(work.daily.session, plan, observed_at))
        ):
            return None
        return (plan.plan_id, plan.version, version.id, version.plan_hash,
                version.payload_json, active.revision, active.activated_at)

    @staticmethod
    def _recovery_target_in_work(work, observed_at: datetime):
        days = work.references.list_trading_days("SSE", observed_at.date(), observed_at.date())
        known = None if len(days) != 1 else days[0].is_open
        if observed_at.weekday() >= 5 and known is True:
            known = None
        return derive_recovery_target(now=observed_at, is_open_on=lambda _: known)

    def _capture_recovery_scope(self, symbol: str) -> RecoveryCapture | None:
        observed_at = self._clock.now()
        if not self._decision_commit_current():
            raise RecoveryAdmissionChangedError("recovery authority changed before capture")
        with self._recovery_authority_lock:
            epoch = self._recovery_authority_epoch()
            revoked = self._recovery_authority_revoked
        with self._work() as work:
            identity = self._recovery_identity(work, symbol, observed_at)
            target = self._recovery_target_in_work(work, observed_at)
        if identity is None or target.completed_minute_end is None:
            return None
        client = self.provider._client
        capture = RecoveryCapture(
            symbol, target, completed_minute_ends(target), *identity,
            self._recovery_configuration_revision,
            None if self._stock_semantics is None else self._stock_semantics.semantic_revision,
            self._runtime_generation, epoch, revoked,
            self.provider, client, getattr(client, "_client", client),
            self.provider._source_time_label,
        )
        if not self._recovery_memory_current(capture, Event()):
            raise RecoveryAdmissionChangedError("recovery authority changed during capture")
        return capture

    def _recovery_memory_current(self, capture: RecoveryCapture, cancelled: Event) -> bool:
        """Thread-safe memory/clock only; never load a file, query SQL or inspect a Task."""
        now = self._clock.now()
        return (
            not cancelled.is_set()
            and capture.target.observed_at <= now
            and now.date() == capture.target.observed_at.date()
            and self._recovery_authority_revoked is capture.authority_revoked
            and not capture.authority_revoked.is_set()
            and self._recovery_authority_epoch() == capture.authority_epoch
            and not self._admission_revoked() and self._generation_current()
            and self._runtime_generation == capture.runtime_generation
            and self._recovery_configuration_revision == capture.configuration_revision
            and (None if self._stock_semantics is None else self._stock_semantics.semantic_revision)
            == capture.semantic_revision
            and self.provider is capture.source_provider
            and self.provider._client is capture.source_client
            and getattr(self.provider._client, "_client", self.provider._client)
            is capture.source_inner_client
            and self.provider._source_time_label is capture.source_time_label
        )

    def _require_recovery_capture(self, work, capture: RecoveryCapture) -> None:
        identity = self._recovery_identity(work, capture.symbol, capture.target.observed_at)
        if identity != (
            capture.plan_id, capture.plan_version, capture.plan_version_id, capture.plan_hash,
            capture.payload_json, capture.activation_revision, capture.activated_at,
        ) or self._recovery_target_in_work(work, capture.target.observed_at) != capture.target:
            raise RecoveryAdmissionChangedError("recovery identity changed")

    @staticmethod
    def _recovery_covered_ends(work, capture: RecoveryCapture) -> tuple[datetime, ...]:
        if not capture.required_ends:
            return ()
        rows = work.history.list_minutes(
            capture.symbol, start=capture.required_ends[0], end=capture.required_ends[-1],
        )
        return tuple(row.bar_end for row in rows if row.bar_end in capture.required_ends)

    def _read_recovery_coverage(self, capture: RecoveryCapture) -> tuple[datetime, ...]:
        with self._work() as work:
            self._require_recovery_capture(work, capture)
            return self._recovery_covered_ends(work, capture)

    def _persist_recovery_capture(
        self, capture: RecoveryCapture, rows: tuple[MinuteBar, ...], *, cancelled: Event,
    ) -> None:
        # All potentially reentrant/file-based validation precedes the final lock.
        if (not self._decision_commit_current()
                or not self._recovery_memory_current(capture, cancelled)):
            raise RecoveryAdmissionChangedError("recovery authority changed")
        selected = select_current_day_rows(
            rows=rows, symbol=capture.symbol, target=capture.target, now=self._clock.now(),
        )
        with self._work() as work:
            self._require_recovery_capture(work, capture)
            coverage = check_minute_coverage(
                required_ends=capture.required_ends,
                persisted_ends=self._recovery_covered_ends(work, capture),
                cutoff=capture.target.completed_minute_end,
            )
            missing = frozenset(coverage.missing_ends)
            selected = tuple(row for row in selected if row.bar_end in missing)
            if selected:
                # Both minute and latest_quote statements are flushed by this repository.
                work.history.upsert_minutes(selected)
            aggregates_written = self._materialize_recovered_buckets(work, capture)
            if not selected and not aggregates_written:
                return
            if not self._decision_commit_current():
                raise RecoveryAdmissionChangedError("recovery authority changed during staging")
            with self._recovery_authority_lock:
                if not self._recovery_memory_current(capture, cancelled):
                    raise RecoveryAdmissionChangedError("recovery authority changed before commit")
                work.commit()

    @staticmethod
    def _materialize_recovered_buckets(work, capture: RecoveryCapture) -> bool:
        """Fill missing derived history from exact frozen source minutes, without decisions."""
        if not capture.required_ends:
            return False
        start, cutoff = capture.required_ends[0], capture.required_ends[-1]
        existing = {
            bar.bar_end for bar in work.history.list_five_minute(
                capture.symbol, start=start, end=cutoff, formula_version="ta-v1",
            )
        }
        minutes = {
            bar.bar_end: bar for bar in work.history.list_minutes(
                capture.symbol, start=start, end=cutoff,
            )
        }
        required = frozenset(capture.required_ends)
        written = False
        for bucket in sorted({five_minute_bucket_end(end) for end in required}):
            if bucket > cutoff or bucket in existing:
                continue
            ends = expected_five_minute_ends(bucket)
            if not all(end in required and end in minutes for end in ends):
                continue
            aggregate = aggregate_five_minute_bar(
                tuple(minutes[end] for end in ends), bucket_end=bucket, is_open=True,
            )
            if aggregate is not None:
                work.history.upsert_five_minute(**aggregate.model_dump())
                written = True
        return written

    async def _recover_frozen_scope(
        self, capture: RecoveryCapture, *, physical_start_guard: Callable[[], None] | None = None,
    ):
        cancelled = Event()
        local_history_checked = False
        self._active_recovery_attempts.add(cancelled)

        def persist_selected(rows: tuple[MinuteBar, ...]) -> None:
            nonlocal local_history_checked
            self._persist_recovery_capture(capture, rows, cancelled=cancelled)
            local_history_checked = True

        def physical_start() -> None:
            if not self._recovery_memory_current(capture, cancelled):
                raise RequestNotStartedError("recovery authority changed before SDK start")
            if physical_start_guard is not None:
                physical_start_guard()

        def fetch_current_day():
            physical_start()
            return capture.source_provider.current_day_minutes(
                capture.symbol, _physical_start=physical_start,
            )

        try:
            if not self._recovery_memory_current(capture, cancelled):
                cancelled.set()
                raise RecoveryAdmissionChangedError("recovery authority changed before attempt")
            if physical_start_guard is not None:
                physical_start_guard()
            result = await self.recovery.recover_scope(
                symbol=capture.symbol, target=capture.target, required_ends=capture.required_ends,
                read_persisted_ends=lambda _symbol, _required: self._read_recovery_coverage(
                    capture,
                ),
                now=self._clock.now,
                persist_selected=persist_selected,
                admission_current=lambda: self._recovery_memory_current(capture, cancelled),
                fetch_current_day=fetch_current_day,
                cancelled=cancelled,
            )
            if result.ready and not local_history_checked:
                # Complete source coverage can predate this invocation. Validate its
                # missing derived history even when no provider acquisition was needed.
                self._persist_recovery_capture(capture, (), cancelled=cancelled)
            return result
        finally:
            cancelled.set()
            self._active_recovery_attempts.discard(cancelled)

    def revoke_active_recovery_attempts(self) -> None:
        """Owner-loop publication only; cancellation and physical drain belong to lifecycle."""
        for cancelled in self._active_recovery_attempts:
            cancelled.set()

    def restore_index_recoveries(self) -> None:
        """Restore persisted display-index retries without stock recovery work."""

        now = self._clock.now()
        with self._work() as work:
            latest = work.projections.list_latest_market_index_snapshots(
                mapping_version=MAPPING_VERSION,
                index_codes=ALWAYS_ON_INDEX_CODES,
            )
            snapshots = {record.snapshot.index_code: record.snapshot for record in latest}
            display = self._missing_display_close(work, snapshots, now)
            records = work.projections.list_market_index_recoveries(include_exhausted=True)
            kinds = work.projections.market_index_recovery_kinds(
                source_identity=self.index_source_identity
            )
            records = tuple(record for record in records if record[0] in kinds)
        self.index_service.restore_recoveries(
            snapshots=snapshots,
            records=records,
            now=now,
            kinds=kinds,
        )
        self.index_service.schedule_display_close(display)

    def _missing_display_close(self, work, snapshots, now) -> DisplayCloseRequest | None:
        cutoff = display_close_cutoff(work, now)
        identity = self.index_source_identity
        if cutoff is None or not identity or not self.index_display_source_current():
            return None
        # Avoid restarting a recent acquisition on a rapid process restart.
        recent = {
            snapshot.index_code
            for snapshot, observed in work.projections.list_market_index_acquisitions(
                mapping_version=MAPPING_VERSION
            )
            if snapshot.decision_cutoff == cutoff and observed > now - timedelta(minutes=5)
        }
        missing = set()
        for code in ALWAYS_ON_INDEX_CODES:
            snapshot = snapshots.get(code)
            if code in recent or (snapshot is not None and snapshot.decision_cutoff > cutoff):
                continue
            if (snapshot is None or not complete_display_close(snapshot, cutoff)
                    or not work.projections.market_index_source_matches(snapshot, identity)):
                missing.add(code)
        if not missing:
            return None
        expires_at = now + timedelta(minutes=5)

        def current() -> bool:
            observed = self._clock.now()
            if (observed >= expires_at or self.index_source_identity != identity
                    or not self.index_display_source_current()
                    or any(self._controller.is_permission_blocked(operation) for operation in (
                        TushareOperation.INDEX_HISTORICAL_MINUTES,
                        TushareOperation.INDEX_REALTIME_MINUTES,
                        TushareOperation.INDEX_DAILY,
                    ))):
                return False
            with self._work() as check:
                return display_close_cutoff(check, observed) == cutoff

        due = max(now, self._controller.cooldown_until or now)
        if due >= expires_at:
            return None
        return DisplayCloseRequest(cutoff, frozenset(missing), due, expires_at, current)

    async def _recover_historical_closes(self, *, before_date: date | None) -> None:
        """Resume each legacy plan independently after its last committed close."""

        reader = self._historical_reader
        evaluator = self.historical_evaluations
        if reader is None or evaluator is None:
            return
        observed_at = self._clock.now()
        active_plans = self._persisted_active_plans()
        current_symbols = {plan.symbol for plan in active_plans}
        for stale_symbol in set(self._historical_identity) - current_symbols:
            self._historical_identity.pop(stale_symbol, None)
            self._historical_blocked.pop(stale_symbol, None)
            self._historical_retry_at.pop(stale_symbol, None)
        for plan in active_plans:
            if not isinstance(plan, TradePlan):
                self._historical_identity.pop(plan.symbol, None)
                self._historical_blocked.pop(plan.symbol, None)
                self._historical_retry_at.pop(plan.symbol, None)
                continue
            with self._work() as work:
                active = work.plans.get_active(plan.symbol)
            if active is None:
                raise ReferenceDependenciesChangedError
            identity = (plan_sha256(plan), active.revision, active.activated_at)
            if self._historical_identity.get(plan.symbol) != identity:
                self._historical_identity[plan.symbol] = identity
                self._historical_blocked.pop(plan.symbol, None)
                self._historical_retry_at.pop(plan.symbol, None)
            retry_at = self._historical_retry_at.get(plan.symbol)
            if retry_at is not None and observed_at < retry_at:
                continue
            try:
                missing = reader.missing_targets(plan.symbol, observed_at)
                if isinstance(missing, UnknownHistoricalClose):
                    self._historical_blocked[plan.symbol] = missing.reason.value
                    self._historical_retry_at[plan.symbol] = observed_at + timedelta(minutes=5)
                    continue
                due = tuple(day for day in missing if before_date is None or day < before_date)
                for day in due:
                    with self._work() as work:
                        current = work.plans.get_active(plan.symbol)
                    current_identity = (
                        None if current is None
                        else (plan_sha256(plan), current.revision, current.activated_at)
                    )
                    if current_identity != identity:
                        raise ReferenceDependenciesChangedError
                    outcome = await evaluator.run_official_close(
                        plan=plan, trade_date=day,
                        evaluated_at=max(self._clock.now(), datetime.combine(
                            day, DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0], observed_at.tzinfo,
                        )),
                        close_attempt=1,
                    )
                    if outcome.status not in {
                        OfficialCloseCycleStatus.COMMITTED,
                        OfficialCloseCycleStatus.DUPLICATE,
                    }:
                        raise HistoricalCloseUnavailableError("Historical close remains incomplete")
            except ReferenceDependenciesChangedError:
                self._historical_identity.pop(plan.symbol, None)
                self._historical_blocked.pop(plan.symbol, None)
                self._historical_retry_at.pop(plan.symbol, None)
            except (HistoricalCloseUnavailableError, StaleHistoricalCloseError):
                self._historical_blocked[plan.symbol] = "HISTORICAL_EVIDENCE_UNAVAILABLE"
                self._historical_retry_at[plan.symbol] = observed_at + timedelta(minutes=5)
            except Exception:
                self._historical_blocked[plan.symbol] = "HISTORICAL_RECOVERY_FAILED"
                self._historical_retry_at[plan.symbol] = observed_at + timedelta(seconds=30)
            else:
                self._historical_blocked.pop(plan.symbol, None)
                self._historical_retry_at.pop(plan.symbol, None)

    def recovery_issues(self) -> tuple[RecoveryIssueSnapshot, ...]:
        """Expose only stable reasons; never leak provider or storage exception text."""

        return tuple(
            RecoveryIssueSnapshot(
                symbol=symbol,
                reason=reason,
                next_retry_at=self._historical_retry_at[symbol],
            )
            for symbol, reason in sorted(self._historical_blocked.items())
        )

    async def _recover_daily_closes(self, startup_date: date) -> None:
        from trade_plan_monitor.runtime.close_recovery import reuse_completed_close

        for plan in self._persisted_active_plans():
            if isinstance(plan, DailyTradePlan):
                if isinstance(plan, UnifiedTradePlan) and not _unified_daily_required(plan):
                    continue
                now = self._clock.now()
                latest = None
                with self._work() as work:
                    active = work.plans.get_active(plan.symbol)
                    if active is None:
                        continue
                    maintenance = _daily_risk_monitoring_required(work.daily.session, plan, now)
                    if maintenance and now.time() >= DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0]:
                        # A confirmed next-session exit can already be complete
                        # tonight. Its execution day still needs normal maintenance.
                        latest = now.date()
                    if not maintenance:
                        if not activation_is_eligible_on(plan.activation, startup_date):
                            continue
                        if is_close_only(plan):
                            days = work.references.list_trading_days(
                                plan.market, now.date() - timedelta(days=_DAILY_CALENDAR_MAX_DAYS),
                                now.date(),
                            )
                            latest = next((day.cal_date for day in reversed(days)
                                if day.is_open and datetime.combine(
                                    day.cal_date, time(15), now.tzinfo) <= now), None)
                            if latest is None or before_first_close(
                                plan, active.activated_at, latest,
                            ):
                                continue
                            if (latest == now.date()
                                    and now.time() < DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0]):
                                # A restart must not turn the 15:00 market close
                                # into an earlier official data acquisition slot.
                                continue
                if await reuse_completed_close(self, plan, latest, now):
                    continue
                await self.daily_evaluations.run_target(
                    plan=plan, evaluated_at=now, official_trade_date=None, minutes=(),
                    expected_activation_revision=active.revision,
                )

    async def _recover_pending_close_batches(self, startup_date: date) -> None:
        grouped: dict[date, list[TradePlan]] = {}
        for plan in self._persisted_active_plans():
            if isinstance(plan, (ExplicitTradePlan, DailyTradePlan)):
                continue
            pending_date = self.evaluations.pending_close_date(plan.symbol)
            if pending_date is None:
                continue
            if pending_date > startup_date:
                raise RuntimeError("startup recovery failed")
            if not activation_is_eligible_on(plan.activation, pending_date):
                continue
            grouped.setdefault(pending_date, []).append(plan)
        for pending_date in sorted(grouped):
            plans = tuple(grouped[pending_date])
            results = await self.evaluations.run_official_close_batch(
                plans=plans,
                trade_date=pending_date,
                evaluated_at=self._clock.now(),
                close_attempt=1,
            )
            if len(results) != len(plans) or any(
                result.status
                not in {
                    OfficialCloseCycleStatus.COMMITTED,
                    OfficialCloseCycleStatus.DUPLICATE,
                }
                for result in results
            ):
                raise RuntimeError("startup recovery failed")
            if any(self.evaluations.pending_close_date(plan.symbol) is not None for plan in plans):
                raise RuntimeError("startup recovery failed")

    async def fetch_official_daily(self, symbol: str, trade_date: date, attempt: int):
        return await self._controller.execute(
            TushareOperation.DAILY_BARS,
            lambda: self.provider.daily_bars(symbol, trade_date, trade_date),
            work_key=f"official:{symbol}:{trade_date}:{attempt}",
            priority=RequestPriority.MARKET_DEADLINE,
        )

    def suspension_generation(self):
        """A process/source fence, never a fabricated provider content revision."""
        return sha256(repr((str(self._runtime_generation), self._recovery_configuration_revision,
            self.suspension_history.profile.value, buy_suspension_source_identity(
                getattr(self.provider._client, "_client", None), self._endpoint),
            id(self.suspension_history), id(self.suspension_history._client))).encode()).hexdigest()

    def buy_suspension_current(self, work, plan, *, expected_revision=None):
        """Guard-only predicate for T07; callers retain the symbol writer transaction.

        This checks actual SQL/current source/clock, never a cached readiness
        projection. It grants no trade permission or other prerequisite.
        """
        from trade_plan_monitor.runtime.recovery import buy_suspension_target
        from trade_plan_monitor.state.activation_history import (
            resolve_buy_suspension_context,
        )

        if work.plans.get_active(plan.symbol) is None:
            return False
        active, binding = self.daily_evaluations._binding(work, plan)
        context = resolve_buy_suspension_context(work.plans, plan.symbol)
        now = self._clock.now()
        if (context.predecessor is None or context.predecessor.id != active.plan_version_id
                or context.strategy_effective_from is not None
                and now < context.strategy_effective_from):
            return False
        if getattr(plan, "buy_suspension", None) is None:
            return context.owner is None
        if (not self._decision_commit_current() or buy_suspension_source_identity(
                getattr(self.provider._client, "_client", None), self._endpoint) is None):
            return False
        if context.owner is None:
            return False
        owner = context.owner
        try:
            row = work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)
        except ValueError:
            return False  # Corrupt/future guard evidence cannot authorize BUY.
        if row is None or expected_revision is not None and row["revision"] != expected_revision:
            return False
        state = row["state"]
        now = self._clock.now()
        days = work.references.list_trading_days(plan.market, now.date(), now.date())
        if days and (not days[0].is_open or now.time() < time(9, 30)):
            days += work.references.list_trading_days(plan.market,
                days[0].previous_trade_date, days[0].previous_trade_date)
        target = buy_suspension_target(now, days)
        return (state.outcome == "CLEAR_THROUGH_TARGET" and state.target == target
            and state.evaluated_at <= now
            and state.definition == plan.buy_suspension
            and (state.content_hash, state.source_hash, state.review_id)
                == (owner.content_hash, owner.source_hash, owner.review_id)
            and state.birth_activation_revision == context.birth_revision
            and state.coverage.generation == self.suspension_generation())

    def _accept_suspension_factors(self, symbol, start, end, factors, received):
        """Actual factor normalization enlists invalidation before publishing its result.

        The same verified Tushare receipt also fences the published research
        series: a changed factor on a date that series carries marks its head
        dirty in this transaction, so no current read keeps the old basis.
        """
        if not self._decision_commit_current():
            raise RecoveryAdmissionChangedError("factor source changed")
        exchange = {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}[symbol[-2:]]
        with self._work() as work:
            guards = work.daily.list(symbol=symbol, kind="BUY_SUSPENSION")
            if not guards and not observed_factors_changed(
                    work.daily.session, symbol, factors):
                return
            work.daily.lock_symbol(symbol)
            # Re-read under the writer lock; a competing rebuild may have published.
            stage_observed_factors(work.daily.session, symbol, factors)
            guards = work.daily.list(symbol=symbol, kind="BUY_SUSPENSION")
            today = work.references.list_trading_days(exchange, received.date(), received.date())
            anchor_day = (None if not today else received.date() if today[0].is_open
                          else today[0].previous_trade_date)
            for record in guards:
                from trade_plan_monitor.state.daily_state_models import DailyBuySuspensionState

                state = DailyBuySuspensionState.model_validate(record["payload"])
                if state.trigger is not None or state.coverage is None:
                    continue
                if (anchor_day is not None and start <= anchor_day <= end
                        and factors.get(anchor_day) != state.coverage.anchor_factor):
                    work.daily.invalidate_buy_suspension_market(symbol=symbol,
                        start=state.definition.effective_from, end=state.target,
                        factor=factors.get(anchor_day))
                    continue
                # A compact comparable prefix proves all checked session factors
                # equal its anchor. Missing requested checked factors also revoke.
                first = max(start, state.definition.effective_from.date())
                last = min(end, state.coverage.through.date())
                days = (() if first > last else
                    work.references.list_trading_days(exchange, first, last))
                for day in days:
                    if day.is_open and factors.get(day.cal_date) != state.coverage.anchor_factor:
                        at = datetime.combine(day.cal_date, time(), received.tzinfo)
                        work.daily.invalidate_buy_suspension_market(symbol=symbol,
                            start=at, end=at + timedelta(days=1), factor=factors.get(day.cal_date))
                        break
            if not self._decision_commit_current():
                raise RecoveryAdmissionChangedError("factor source changed before commit")
            work.commit()

    async def _suspension_calendar(self, exchange, day, current):
        rows = await self.recovery.buy_suspension_request(symbol=exchange,
            operation=TushareOperation.TRADING_CALENDAR,
            call=lambda: self.suspension_history.trading_calendar(exchange, day, day),
            current=current, work_key=f"buy-suspension-calendar:{exchange}:{day}")
        if (rows is None or len(rows) != 1
                or (rows[0].exchange, rows[0].cal_date) != (exchange, day)):
            raise ValueError("suspension calendar is incomplete")
        with self._work() as work:
            if not current():
                raise RecoveryAdmissionChangedError("suspension source changed")
            work.references.upsert_trading_days(rows)
            work.commit()
        return rows[0]

    async def advance_buy_suspension(self, plan, *, quote_basis=None):
        """One owned date per call; missing/late remote history blocks but remains resumable.

        Public activation/inherited-owner resolution remains T08. Here the exact
        current reviewed version is the original owner; no client-selected owner.
        """
        from trade_plan_monitor.runtime.recovery import buy_suspension_target
        from trade_plan_monitor.state.activation_history import resolve_buy_suspension_context
        from trade_plan_monitor.state.daily_repository import buy_suspension_record_id
        from trade_plan_monitor.state.daily_state_models import (
            BuySuspensionPriceBasis,
            DailyBuySuspensionState,
        )

        if getattr(plan, "buy_suspension", None) is None:
            return None
        generation = self.suspension_generation()
        provider = self.provider
        historical = self.suspension_history
        captured_date = self._clock.now().date()
        source_verified = buy_suspension_source_identity(
            getattr(provider._client, "_client", None), self._endpoint) is not None

        def current():
            return (self._decision_commit_current() and self.provider is provider
                and self.suspension_history is historical
                and historical._client is provider._client
                and self.suspension_generation() == generation
                and self._clock.now().date() == captured_date)

        if not current():
            raise RecoveryAdmissionChangedError("suspension source is not current")
        exchange = plan.market
        calendars = []
        try:
            if not source_verified:
                raise ValueError("suspension source semantics are unverified")
            today = await self._suspension_calendar(exchange, captured_date, current)
            calendars.append(today)
            if not today.is_open or self._clock.now().time() < time(9, 30):
                calendars.append(await self._suspension_calendar(
                    exchange, today.previous_trade_date, current))
        except (RequestControlError, TushareProviderError, ValueError):
            today = None
        now = self._clock.now()
        target = buy_suspension_target(now, calendars)
        with self._work() as work:
            work.daily.lock_symbol(plan.symbol)
            active, binding = self.daily_evaluations._binding(work, plan)
            context = resolve_buy_suspension_context(work.plans, plan.symbol)
            owner = context.owner
            if owner is None:
                raise RecoveryAdmissionChangedError("suspension has no actual original owner")
            identity = buy_suspension_record_id(plan.symbol, owner.id)
            row = work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)
            if row is not None and row["state"].trigger is not None:
                return row  # Do not heartbeat immutable breach/replacement review identities.
            if row is None and target is None:
                # Absence is unverified. Do not invent a wall-clock target that
                # could permanently outrun the eventual completed-session target.
                return None
            state = (row["state"] if row else DailyBuySuspensionState(
                symbol=plan.symbol, owner_plan_version_id=owner.id,
                content_hash=owner.content_hash, source_hash=owner.source_hash,
                review_id=owner.review_id, birth_activation_revision=context.birth_revision,
                definition=plan.buy_suspension, target=target, evaluated_at=now))
            if (state.definition != plan.buy_suspension
                    or state.content_hash != owner.content_hash
                    or state.review_id != owner.review_id):
                raise RecoveryAdmissionChangedError("suspension original owner changed")
            retargeted = (None if target is None or target >= state.target else
                work.daily.retarget_buy_suspension_calendar(
                    state, target=target, evaluated_at=now))
            if retargeted is not None:
                changed = retargeted
            elif target is None or target < state.target:
                changed = state.model_copy(update={"coverage": None,
                    "blocker": "CALENDAR_UNVERIFIED" if source_verified else "SOURCE_UNVERIFIED",
                    "evaluated_at": now})
            else:
                changed = transition_buy_suspension(state, target=target, evaluated_at=now,
                    generation=generation)
            if row is None or changed.model_dump(exclude={"evaluated_at"}) != state.model_dump(
                    exclude={"evaluated_at"}):
                work.daily.save(identity, kind="BUY_SUSPENSION", symbol=plan.symbol,
                    lineage=owner.id, payload=changed.model_dump(mode="json"),
                    expected_revision=0 if row is None else row["revision"])
            if not current():
                raise RecoveryAdmissionChangedError("suspension source changed before commit")
            work.commit()
            row = work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)
        state = row["state"]
        if target is None or target < state.target or target < state.definition.effective_from:
            return row
        start = (state.definition.effective_from if state.coverage is None
                 else state.coverage.through)
        # Revalidate a completed prefix's current anchor; no historical rescan is
        # needed while accepted writes and the process/source generation remain fenced.
        through = min(target, datetime.combine(
            start.date() + timedelta(days=1), time(), now.tzinfo))
        window, basis, calendar = None, None, None
        try:
            calendar = (today if start.date() == captured_date else
                await self._suspension_calendar(exchange, start.date(), current))
            expected = tuple(end for end in expected_minute_ends(start.date(),
                is_open=calendar.is_open) if start < five_minute_bucket_end(end) <= through)
            anchor_day = captured_date if today.is_open else today.previous_trade_date
            if expected or state.coverage is not None and state.coverage.anchor_factor is not None:
                factor_result = await self.recovery.buy_suspension_request(symbol=plan.symbol,
                    operation=TushareOperation.DAILY_BARS,
                    call=lambda: provider.daily_adjustment_factors(
                        plan.symbol, start.date(), start.date()), current=current,
                    work_key=f"buy-suspension-factor:{plan.symbol}:{start.date()}")
                anchor_result = await self.recovery.buy_suspension_request(symbol=plan.symbol,
                    operation=TushareOperation.DAILY_BARS,
                    call=lambda: provider.daily_adjustment_factors(
                        plan.symbol, anchor_day, anchor_day),
                    current=current, work_key=f"buy-suspension-anchor:{plan.symbol}:{anchor_day}")
                if factor_result is None or anchor_result is None:
                    raise ValueError("suspension factor acquisition yielded")
                factors, _ = factor_result
                anchors, receipt = anchor_result
                basis = BuySuspensionPriceBasis(source_contract=historical.profile.value,
                    trade_date=start.date(), anchor_date=anchor_day,
                    trade_date_factor=factors.get(start.date()),
                    anchor_factor=anchors.get(anchor_day),
                    verified_at=receipt)
                if quote_basis is not None and (
                        quote_basis.symbol != plan.symbol or quote_basis.provider != "Tushare"
                        or quote_basis.basis_id != sha256(("Tushare" + plan.symbol
                            + str(basis.anchor_factor.normalize())).encode()).hexdigest()):
                    basis = None
                    raise ValueError("suspension anchor differs from actual daily quote basis")
            if expected:
                window = await self.recovery.buy_suspension_window(historical, symbol=plan.symbol,
                    through=min(through, datetime.combine(start.date(), time(15), now.tzinfo)),
                    current=current, source_key=generation)
        except (RequestControlError, TushareProviderError, ValueError):
            window = None
        with self._work() as work:
            work.daily.lock_symbol(plan.symbol)
            latest_active, latest_binding = self.daily_evaluations._binding(work, plan)
            fresh = work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)
            if (not current() or latest_active.revision != active.revision
                    or latest_active.plan_version_id != active.plan_version_id
                    or latest_binding != binding):
                raise RecoveryAdmissionChangedError("suspension owner changed during acquisition")
            if fresh["revision"] != row["revision"]:
                return fresh  # An accepted concurrent correction revoked this capture.
            if basis is not None:
                work.daily.invalidate_buy_suspension_market(symbol=plan.symbol,
                    start=state.definition.effective_from, end=target, factor=basis.anchor_factor)
                work.daily.invalidate_buy_suspension_market(symbol=plan.symbol,
                    start=start, end=through, factor=basis.trade_date_factor)
            if window is not None:
                try:
                    with work.daily.session.begin_nested():
                        work.history.upsert_minutes(window.bars)
                except MarketDataIdentityConflictError:
                    work.daily.invalidate_buy_suspension_market(symbol=plan.symbol,
                        start=state.definition.effective_from, end=target)
                    work.commit()
                    return work.daily.get_buy_suspension(symbol=plan.symbol,
                        owner_plan_version_id=owner.id)
            fresh = work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)
            committed = (() if window is None else work.history.list_minutes(plan.symbol,
                start=window.bars[0].bar_end, end=window.through))
            if window is not None and tuple(bar.model_dump(exclude={"received_at"})
                    for bar in committed) != tuple(bar.model_dump(exclude={"received_at"})
                    for bar in window.bars):
                raise RecoveryAdmissionChangedError("suspension committed source changed")
            current_days = work.references.list_trading_days(exchange, captured_date, captured_date)
            if current_days and (not current_days[0].is_open
                    or self._clock.now().time() < time(9, 30)):
                current_days += work.references.list_trading_days(exchange,
                    current_days[0].previous_trade_date, current_days[0].previous_trade_date)
            latest_target = buy_suspension_target(self._clock.now(), current_days)
            if latest_target is None or latest_target < target:
                raise RecoveryAdmissionChangedError("suspension applicable target changed")
            actual_calendar = work.references.list_trading_days(
                exchange, start.date(), start.date())
            if calendar is not None and actual_calendar != (calendar,):
                raise RecoveryAdmissionChangedError("suspension calendar changed during request")
            value = BuySuspensionBatch(start=start, through=through, minutes=committed,
                calendar=calendar, basis=basis, generation=generation)
            changed = transition_buy_suspension(fresh["state"], target=latest_target,
                evaluated_at=self._clock.now(), generation=generation, batch=value)
            if changed.model_dump(exclude={"evaluated_at"}) != fresh["state"].model_dump(
                    exclude={"evaluated_at"}):
                work.daily.save(identity, kind="BUY_SUSPENSION", symbol=plan.symbol,
                    lineage=owner.id, payload=changed.model_dump(mode="json"),
                    expected_revision=fresh["revision"])
            if not current():
                raise RecoveryAdmissionChangedError("suspension source changed before commit")
            work.commit()
            return work.daily.get_buy_suspension(symbol=plan.symbol,
                owner_plan_version_id=owner.id)

    @staticmethod
    def _execution_opening_request(work, plan, observed, active, head, sessions, suspended):
        day, clock = observed.date(), observed.time()
        first = next(iter(plan.ordinary_rules), None)
        if (active is None or day not in sessions or day in suspended
                or not (time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15))
                or getattr(first, "execution_open_max_fen", None) is None):
            return None
        if first == entry_lifecycle_rule(plan):
            attempts = read_entry_route_attempts(work.daily, plan, active.plan_version_id)
            if not route_attempts_are_owned(plan, first, active.plan_version_id, attempts):
                return None
        elif capped_pullback(plan):
            # Capped A1 / half-position A2 occurrences are keyed by the active version.
            rows = (work.daily.get(_signal_occurrence_id(plan, rule, active.plan_version_id))
                    for rule in plan.ordinary_rules
                    if rule.side == "BUY"
                    and getattr(rule, "execution_open_max_fen", None) is not None)
            attempts = tuple(row["payload"] for row in rows
                             if row is not None and row["kind"] == "SIGNAL")
        else:
            row = work.daily.get(_signal_occurrence_id(plan, first))
            attempts = (row["payload"],) if row is not None and row["kind"] == "SIGNAL" else ()
        due = [signal for signal in attempts
               if signal["plan_version_id"] == active.plan_version_id
               and signal["execution_date"] == str(day)
               and signal["state"] in {"CONFIRMED", "READY"}]
        if len(due) != 1:
            return None
        retained = (head["payload"].get("session_open") if head is not None
                    and head["payload"]["plan_version_id"] == active.plan_version_id else None)
        return day, retained

    async def _prepare_execution_opening(self, provider, symbol, observed, request, source_key):
        if request is None:
            return None
        day, retained = request
        if retained is not None:
            try:
                candidate = OfficialSessionOpen.model_validate(retained)
                if (candidate.symbol == symbol and candidate.trade_date == day
                        and candidate.available_at <= observed
                        and candidate.source == "TUSHARE_OPENING_SNAPSHOT"):
                    return candidate
            except ValueError:
                pass
        try:
            return await self._controller.execute(
                TushareOperation.CURRENT_DAY_MINUTES,
                lambda: provider.official_session_open(symbol, day),
                work_key=f"execution-opening:{symbol}:{day}{source_key}",
                priority=RequestPriority.MARKET_DEADLINE,
            )
        except RequestControlError:
            return None

    async def _prepare_confirmation_index(self, plan, day, session_dates, observed):
        binding = confirmation_index_binding(plan)
        if binding is None or day is None or not self._index_certification_current():
            return None
        expected = tuple(session for session in session_dates if session <= day)[-60:]
        if len(expected) != 60 or expected[-1] != day:
            return None
        code = binding.index_code
        cutoff = datetime.combine(day, time(15), observed.tzinfo)
        retained = self._confirmation_index.get(code)
        if (retained is not None and retained.decision_cutoff == cutoff
                and retained.observed_at <= observed):
            return retained
        try:
            snapshot = await self.index_provider.acquire_confirmation_snapshot(
                index_code=code, decision_cutoff=cutoff,
            )
        except TushareMarketIndexProviderError:
            return None
        if not self._index_certification_current():
            return None
        if set(expected) <= {bar.bar_at.date() for bar in snapshot.official_daily_bars}:
            self._confirmation_index[code] = snapshot
        return snapshot

    async def _prepare_revocation_closes(self, plan, observed, session_dates, suspended, raw):
        from trade_plan_monitor.decision.official_close_revocation import (
            official_close_is_usable,
            revocation_close_at,
        )

        definitions = {definition.trade_date: definition for rule in plan.ordinary_rules
                       if (definition := getattr(rule, "official_close_revocation", None))
                       is not None}
        acquired = []
        for day, definition in sorted(definitions.items()):
            if day not in session_dates or day in suspended or observed < revocation_close_at(
                definition
            ):
                continue
            candidates = tuple(bar for bar in raw if bar.trade_date == day)
            if not candidates:
                with self._work() as work:
                    stored = work.history.list_daily_bars(plan.symbol, start=day, end=day)
                if any(official_close_is_usable(definition, plan.symbol, bar, observed)
                       for bar in stored):
                    continue
                try:
                    candidates = tuple(await self._controller.execute(
                        TushareOperation.DAILY_BARS,
                        lambda day=day: self.provider.historical_daily_bars(plan.symbol, day, day),
                        work_key=f"rule-revocation-close:{plan.symbol}:{day}",
                        priority=RequestPriority.MARKET_DEADLINE,
                    ))
                except asyncio.CancelledError:
                    raise
                except Exception:
                    continue
                observed = max(observed, self._clock.now())
            if len(candidates) == 1 and official_close_is_usable(
                definition, plan.symbol, candidates[0], observed
            ):
                acquired.append(candidates[0])
        return tuple(acquired), observed

    async def prepare_daily_inputs(self, plan, evaluated_at, official_trade_date, minutes):
        """Real same-provider adapter; offline tests inject the SDK, not another runtime."""
        blockers = []
        observed = max(evaluated_at, self._clock.now())
        with self._work() as work:
            from trade_plan_monitor.state.daily_accounting import DailyAccounting

            alert_only = (isinstance(plan, UnifiedTradePlan) and bool(plan.alert_rules)
                and not plan.ordinary_rules and not plan.risk_branches)
            unsupported = (None if alert_only
                else DailyAccounting(work.daily).legacy_reason(plan.symbol))
            if unsupported:
                return DailyRuntimeInputs(evaluated_at=observed, official_trade_date=None,
                    series=None, session_dates=(), suspended_dates=(), quote=None,
                    data_blockers=(unsupported,))
            days = work.references.list_trading_days(
                plan.market,
                observed.date() - timedelta(days=_DAILY_CALENDAR_MAX_DAYS),
                observed.date() + timedelta(days=32),
            )
            session_dates = tuple(d.cal_date for d in days if d.is_open)
            minute_needed = _unified_five_minute_required(plan)
            minute_target = (minutes[-1].bar_end if minutes and minute_needed else (
                self._deadline_minute_target
                if minute_needed and self._running_deadline
                    and self._deadline_minute_target is not None
                    and self._deadline_minute_target <= observed else (
                datetime.combine(official_trade_date, time(15), observed.tzinfo)
                if official_trade_date is not None and minute_needed else None)))
            minute_prefix, minute_bars = (), ()
            if minute_target is not None:
                expected = expected_five_minute_ends(minute_target)
                prefix = work.history.list_minutes(
                    plan.symbol, start=expected[0], end=minute_target)
                if (tuple(m.bar_end for m in prefix) == expected
                    and all(m.symbol == plan.symbol and m.received_at <= observed for m in prefix)):
                    minute_prefix = prefix
                    current_bar = aggregate_five_minute_bar(
                        prefix, bucket_end=minute_target, is_open=True)
                    minute_roots = (
                        *(rule.condition for rule in plan.ordinary_rules),
                        *(rule.condition for rule in plan.alert_rules
                            if not isinstance(rule.condition, MinutePriceThreshold)),
                        *(branch.condition for branch in plan.risk_branches
                            if branch.condition is not None),
                    )
                    volume_windows = (
                        leaf.window_bars
                        for root in minute_roots
                        for leaf in condition_leaves(root)
                        if leaf.type == "MINUTE_VOLUME_TO_MEAN_GTE"
                    )
                    required_history = max(volume_windows, default=0)
                    if required_history:
                        rows = work.history.list_five_minute(
                            plan.symbol, start=minute_target - timedelta(days=60),
                            end=minute_target - timedelta(minutes=1),
                            formula_version="ta-v1")
                        prior = tuple(FiveMinuteBar.model_validate(r.model_dump())
                            for r in rows[-required_history:])
                        minute_bars = (*prior, current_bar)
                    else:
                        minute_bars = (current_bar,)
                else:
                    blockers.append("CURRENT_DAY_MINUTE_PREFIX_MISSING")
            head = work.daily.get("evaluation-head-" + plan.symbol)
            active = work.plans.get_active(plan.symbol)
            daily_facts = work.daily.list(symbol=plan.symbol, kind="FACT")
            usable_facts = tuple(
                row["payload"]
                for row in daily_facts
                if active is not None
                and "reviewed_fact_target" not in row["payload"]
                and row["payload"]["plan_version_id"] == active.plan_version_id
                and datetime.fromisoformat(row["payload"]["available_at"]) <= observed
                and datetime.fromisoformat(row["payload"]["verified_at"]) <= observed
            )
            suspended = tuple(
                sorted(
                    {
                        date.fromisoformat(f["trade_date"])
                        for f in usable_facts
                        if f["kind"] == "FULL_SESSION_SUSPENSION" and f.get("verified") is True
                    }
                )
            )
            opening_request = None
            first = next(iter(plan.ordinary_rules), None)
            if getattr(first, "execution_open_max_fen", None) is not None:
                opening_request = self._execution_opening_request(
                    work, plan, observed, active, head, session_dates, suspended,
                )
        needs_daily = not isinstance(plan, UnifiedTradePlan) or _unified_daily_required(plan)
        series = None
        stored = None if not needs_daily or head is None else head["payload"].get("daily_evidence")
        continuity_hashes = getattr(self, "_qfq_factor_continuity_plan_hashes", ())
        continuity = bool(continuity_hashes) and plan_sha256(plan) in continuity_hashes
        qfq_evidence = None
        route_stop_close = None
        has_route_stop = any(getattr(branch, "route_stop", None) is not None
                             for branch in plan.risk_branches)
        same_activation = (
            head is not None and active is not None
            and head["payload"].get("plan_version_id") == active.plan_version_id
            and head["payload"].get("activation_revision") == active.revision
            and head["payload"].get("plan_hash") == plan_sha256(plan)
        )
        current_owner = (same_activation and head["payload"].get("runtime_generation")
                         == str(self._runtime_generation))
        if not same_activation:
            # A previous revision may only have acquired a short volume window.
            stored = None
        if stored is not None:
            prior_proof = head["payload"].get("qfq_factor_evidence")
            if continuity:
                if (prior_proof is not None and current_owner
                        and head["payload"].get("plan_hash") == plan_sha256(plan)
                        and prior_proof.get("contract") == QFQ_FACTOR_CONTRACT
                        and prior_proof.get("blocker") is None
                        and prior_proof.get("anchor_date") == str(observed.date())):
                    qfq_evidence = prior_proof
                else:
                    stored = None
            elif prior_proof is not None:
                # A strict plan cannot inherit a series admitted only under opt-in.
                stored = None
        history_limit = daily_history_limit(plan)
        if stored is not None:
            series = DailySeries.model_validate(stored)
            if len(series.bars) > history_limit:
                series = series.model_copy(update={"bars": series.bars[-history_limit:]})
        latest_completed = next((day for day in reversed(session_dates)
            if datetime.combine(day, time(15), observed.tzinfo) <= observed), None)
        incoming_official_target = official_trade_date is not None
        if needs_daily and latest_completed is None:
            series = None
            official_trade_date = None
            blockers.append("OFFICIAL_DAILY_SESSION_UNVERIFIED")
        if needs_daily and official_trade_date is None and latest_completed is not None:
            official_trade_date = latest_completed
        required_dates = None
        calendar_complete = official_trade_date in session_dates
        if (needs_daily and official_trade_date is not None and active is not None
                and not continuity):
            required_dates = fixed_close_window(
                plan, activated_at=active.activated_at, target=official_trade_date,
                sessions=session_dates, suspended=suspended, limit=history_limit,
            )
            if required_dates:
                # A gap in the calendar must not silently replace a missing volume
                # sample with an older bar. Include verified suspensions in the chain.
                covered = (d for d in days if d.is_open
                           and required_dates[0] <= d.cal_date <= official_trade_date)
                calendar_complete = all(
                    current.previous_trade_date == previous.cal_date
                    for previous, current in pairwise(covered)
                )
        stored_current = (
            not incoming_official_target and series is not None and calendar_complete
            and official_trade_date is not None
            and series.bars[-1].trade_date == official_trade_date
            and series.cutoff <= observed
            and (required_dates is None or tuple(b.trade_date for b in series.bars)
                 == required_dates)
            # A short series may be complete for this listing, but an old plan's
            # 500-bar window cannot satisfy the first 501-bar acquisition.
            and (history_limit == 500 or len(series.bars) == history_limit
                 or (current_owner and head["payload"].get("plan_hash") == plan_sha256(plan)))
        )
        if stored_current and current_owner and has_route_stop:
            route_stop_close = head["payload"].get("route_stop_nominal_close")
        captured = (self._daily_source_begin(plan, observed, official_trade_date,
                        complete=official_trade_date is not None and not stored_current)
                    if needs_daily else None)
        provider = self.provider
        raw = ()
        # Preserve same-context admission/backoff keys; isolate different source contexts.
        source_key = "" if captured is None else f":owner-{captured[1]}"
        if needs_daily and official_trade_date is not None and not stored_current:
            qfq_evidence = None
            stage = "calendar"
            try:
                if not calendar_complete:
                    raise DailyAdmissionError("DAILY_CALENDAR_GAP")
                historical_sessions = tuple(
                    day for day in session_dates if day <= official_trade_date
                    and (history_limit == 500 or day not in suspended)
                )
                start = required_dates[0] if required_dates else (
                    historical_sessions[-history_limit]
                    if len(historical_sessions) >= history_limit
                    else historical_sessions[0] if historical_sessions
                    else official_trade_date - timedelta(days=_DAILY_CALENDAR_MAX_DAYS)
                )
                conditions = ([leaf for leaf in plan_condition_leaves(plan)
                    if not leaf.type.startswith("MINUTE_") and leaf.type != "REVIEWED_FACT"]
                    if isinstance(plan, UnifiedTradePlan) else [condition
                    for rule in plan.ordinary_rules if isinstance(rule, DailyEnabledRule)
                    for condition in (rule.price_structure, rule.volume_or_candle, rule.technical,
                                      *rule.prerequisites,
                                      *((rule.independent_signal.reset_condition,)
                                        if isinstance(rule.independent_signal, DailyResetPolicy)
                                        else ()))])
                required = max(
                    (required_daily_observations(c, (500 if plan.monitoring is None
                        else plan.monitoring.macd_min_observations))
                     for c in conditions), default=0,
                )
                if required_dates and len(required_dates) < required:
                    raise DailyAdmissionError("DAILY_WARMUP_SESSION_COVERAGE_INSUFFICIENT")
                if len(historical_sessions) < required:
                    blockers.append("DAILY_WARMUP_SESSION_COVERAGE_INSUFFICIENT")
                stage = "daily"
                raw = tuple(
                    await self._controller.execute(
                        TushareOperation.DAILY_BARS,
                        lambda: provider.historical_daily_bars(
                            plan.symbol, start, official_trade_date
                        ),
                        work_key=f"daily-qfq-bars:{plan.symbol}:{official_trade_date}{source_key}",
                        priority=RequestPriority.MARKET_DEADLINE,
                    )
                )[-history_limit:]
                verify_daily_window(
                    raw, target=official_trade_date, required_dates=required_dates,
                    sessions=historical_sessions, suspended=suspended,
                )
                anchor_date = observed.date()
                stage = "adj_factor"
                if continuity:
                    factor_start = next(
                        (day for day in reversed(session_dates) if day < start), start)
                    batch = await self._controller.execute(
                        TushareOperation.DAILY_BARS,
                        lambda: provider.daily_adjustment_factor_candidates(
                            plan.symbol, factor_start, anchor_date),
                        work_key=(f"daily-qfq-factor-candidates:{plan.symbol}:"
                                  f"{official_trade_date}:{anchor_date}{source_key}"),
                        priority=RequestPriority.MARKET_DEADLINE,
                    )
                    observed = max(observed, batch.received_at, self._clock.now())
                    resolved = resolve_qfq_factors(
                        batch=batch, raw_bars=raw,
                        session_dates=tuple(day for day in session_dates
                                            if factor_start <= day <= anchor_date),
                        adjustment_as_of=anchor_date, cutoff=observed,
                    )
                    factors, qfq_evidence = resolved.factors, resolved.evidence
                else:
                    factors, receipt = await self._controller.execute(
                        TushareOperation.DAILY_BARS,
                        lambda: provider.daily_adjustment_factors(plan.symbol, start, anchor_date),
                        work_key=f"daily-qfq-factors:{plan.symbol}:{official_trade_date}{source_key}",
                        priority=RequestPriority.MARKET_DEADLINE,
                    )
                    observed = max(observed, receipt, self._clock.now())
                if observed.date() != anchor_date:
                    raise DailyAdmissionError("CURRENT_QUOTE_BASIS_UNVERIFIED")
                if anchor_date not in factors or any(b.trade_date not in factors for b in raw):
                    raise DailyAdmissionError("DAILY_QFQ_FACTOR_MISSING")
                stage = "admission"
                series = admit_qfq_daily(
                    raw_bars=raw,
                    factors=factors,
                    adjustment_as_of=observed.date(),
                    quote_basis_factor=factors.get(observed.date()),
                    provider="Tushare",
                    history_limit=history_limit,
                    session_dates=tuple(
                        day for day in session_dates
                        if raw and raw[0].trade_date <= day <= raw[-1].trade_date
                    ),
                    suspended_dates=tuple(
                        day for day in suspended
                        if raw and raw[0].trade_date <= day <= raw[-1].trade_date
                    ),
                    cutoff=observed,
                )
                if has_route_stop and raw[-1].trade_date == official_trade_date:
                    route_stop_close = raw[-1]
                self._daily_source_finish(plan, captured, series, self._clock.now())
            except asyncio.CancelledError:
                self._daily_source_finish(plan, captured, None, self._clock.now())
                raise
            except DailyAdmissionError as error:
                blocker = error.code
                series = None
                if isinstance(error, QfqFactorResolutionError):
                    qfq_evidence = error.evidence
                    if qfq_evidence.get("invalid_candidates"):
                        blocker = "DAILY_QFQ_FACTOR_INVALID"
                    elif qfq_evidence.get("missing_dates"):
                        blocker = "DAILY_QFQ_FACTOR_MISSING"
                if qfq_evidence is not None:
                    qfq_evidence = {**qfq_evidence, "blocker": blocker}
                blockers.append(blocker)
                self._daily_source_finish(plan, captured, None, self._clock.now())
            except Exception as error:
                code = (error.code.value if isinstance(error, (RequestControlError,
                        TushareProviderError)) else "ERROR")
                logging.getLogger(__name__).warning(
                    "Daily QFQ preparation failed at %s (%s)", stage, code,
                )
                invalid = code == "INVALID_RESPONSE"
                if stage == "adj_factor":
                    blocker = ("DAILY_QFQ_FACTOR_INVALID" if invalid
                               else "DAILY_QFQ_FACTOR_UNAVAILABLE")
                elif stage == "daily" and invalid:
                    blocker = "DAILY_BAR_RESPONSE_INVALID"
                else:
                    blocker = "DAILY_QFQ_PROVIDER_UNAVAILABLE"
                blockers.append(blocker)
                series = None
                if continuity:
                    qfq_evidence = {
                        "contract": QFQ_FACTOR_CONTRACT, "symbol": plan.symbol,
                        "anchor_date": str(observed.date()), "cutoff": observed.isoformat(),
                        "blocker": blocker,
                    }
                self._daily_source_finish(plan, captured, None, self._clock.now())
        elif series is not None and not continuity:
            key = (plan.symbol, observed.date())
            try:
                cached = self._daily_basis_cache.get(key)
                if cached is None:
                    cached = await self._controller.execute(
                        TushareOperation.DAILY_BARS,
                        lambda: provider.daily_adjustment_factors(
                            plan.symbol, series.adjustment_as_of, observed.date()
                        ),
                        work_key=f"daily-quote-basis:{plan.symbol}:{observed.date()}{source_key}",
                        priority=RequestPriority.MARKET_DEADLINE,
                    )
                    self._daily_basis_cache[key] = cached
                factors, receipt = cached
                observed = max(observed, receipt, self._clock.now())
                if factors.get(observed.date()) is None or factors.get(
                    observed.date()
                ) != factors.get(series.adjustment_as_of):
                    series = None
                    blockers.append("CURRENT_QUOTE_BASIS_UNVERIFIED")
                    self._daily_source_finish(plan, captured, None, self._clock.now())
            except asyncio.CancelledError:
                self._daily_source_finish(plan, captured, None, self._clock.now())
                raise
            except Exception:
                series = None
                blockers.append("CURRENT_QUOTE_BASIS_UNVERIFIED")
                self._daily_source_finish(plan, captured, None, self._clock.now())
        revocation_closes, observed = await self._prepare_revocation_closes(
            plan, observed, session_dates, suspended, raw,
        )
        session_open = None
        if opening_request is not None:
            session_open = await self._prepare_execution_opening(
                provider, plan.symbol, observed, opening_request, source_key,
            )
            observed = max(observed, self._clock.now())
        confirmation_index = None
        if series is not None and confirmation_index_binding(plan) is not None:
            confirmation_index = await self._prepare_confirmation_index(
                plan, latest_completed, session_dates, observed,
            )
            observed = max(observed, self._clock.now())
        quote = None
        trading_fact = next(
            (
                f
                for f in usable_facts
                if f["kind"] == "TRADABILITY"
                and f.get("trade_date") == str(observed.date())
                and f.get("verified") is True
            ),
            None,
        )
        if minutes:
            latest = minutes[-1]
            if (
                latest.symbol == plan.symbol
                and latest.bar_end.date() == observed.date()
                and latest.received_at <= observed
            ):
                try:
                    quote = DailyExecutionQuote(
                        symbol=plan.symbol,
                        price_fen=latest.close_fen,
                        quote_at=latest.bar_end,
                        available_at=latest.received_at,
                        evaluated_at=observed,
                        tradable=self.is_open_on(observed.date()) is True
                        and observed.date() not in suspended,
                        special_state_verified=trading_fact is not None,
                        liquidity_available=latest.volume_shares > 0 and trading_fact is not None,
                    )
                except ValueError:
                    blockers.append("EXECUTION_QUOTE_UNVERIFIED")
        guard = None
        if getattr(plan, "buy_suspension", None) is not None:
            try:
                guard = await self.advance_buy_suspension(plan, quote_basis=series)
            except RecoveryAdmissionChangedError:
                guard = None
            observed = max(observed, self._clock.now())
        return DailyRuntimeInputs(
            evaluated_at=observed,
            official_trade_date=official_trade_date,
            series=series,
            official_revocation_closes=revocation_closes,
            session_dates=session_dates,
            suspended_dates=suspended,
            quote=quote,
            session_open=session_open,
            data_blockers=tuple(blockers),
            minute_prefix=minute_prefix, five_minute_bars=minute_bars,
            trading_calendar=days, minute_target=minute_target,
            runtime_generation=str(self._runtime_generation),
            buy_suspension_revision=None if guard is None else guard["revision"],
            confirmation_index=confirmation_index,
            qfq_factor_evidence=qfq_evidence,
            route_stop_nominal_close=route_stop_close if series is not None else None,
            linked_index=(self.index_service.latest_snapshots().get(plan.reference_market.index_code)
                          if plan.schema_version in {6, 7, 8, 9} else None),
        )

    @staticmethod
    async def _reject_refetch(symbol: str, bucket_end: datetime):
        raise RuntimeError("production evaluation requires the captured stock batch")

    def persist_minutes(self, bars: tuple[MinuteBar, ...]) -> None:
        with self._work() as work:
            work.history.upsert_minutes(bars)
            if not self._decision_commit_current():
                raise ReferenceDependenciesChangedError
            work.commit()

    def load_minutes(self, symbol: str, *, start: datetime, end: datetime):
        with self._work() as work:
            return work.history.list_minutes(symbol, start=start, end=end)

    def persist_five_minute(self, bar: FiveMinuteBar) -> None:
        with self._work() as work:
            work.history.upsert_five_minute(**bar.model_dump())
            if not self._decision_commit_current():
                raise ReferenceDependenciesChangedError
            work.commit()

    def _cached_unified_minute(self, plans, deadline):
        """Reuse a current completed bucket when every consumed revision still matches."""
        from trade_plan_monitor.runtime.daily_service import minute_source_current
        from trade_plan_monitor.state.daily_accounting import DailyAccounting

        if not plans or not all(isinstance(plan, UnifiedTradePlan) for plan in plans):
            return None
        if any(getattr(plan, "buy_suspension", None) is not None or minute_rules(plan)
               for plan in plans):
            return None
        if not self._decision_commit_current():
            return None
        now = self._clock.now()
        if now < deadline.bar_end:
            return None
        cached = []
        with self._work() as work:
            accounting = DailyAccounting(work.daily)
            for plan in plans:
                active = work.plans.get_active(plan.symbol)
                head = work.daily.get("evaluation-head-" + plan.symbol)
                if active is None or head is None or active.activated_at > deadline.bar_end:
                    return None
                version = work.plans.get_version_details(active.plan_version_id)
                review = work.daily.get("review-" + active.plan_version_id)
                binding = None if review is None else review["payload"]
                if (version is None or version.plan_hash != plan_sha256(plan)
                    or binding is None or not binding.get("confirmed")
                    or binding.get("content_hash") != daily_plan_content_sha256(plan)):
                    return None
                snapshot = head["payload"]
                if (snapshot.get("minute_target") != deadline.bar_end.isoformat()
                    or snapshot.get("plan_version_id") != active.plan_version_id
                    or snapshot.get("plan_hash") != plan_sha256(plan)
                    or snapshot.get("activation_revision") != active.revision
                    or snapshot.get("review_id") != binding.get("review_id")
                    or snapshot.get("runtime_generation") != str(self._runtime_generation)
                    or snapshot.get("data_blockers")
                    or _unified_daily_required(plan) and snapshot.get("daily_evidence") is None):
                    return None
                evaluated = datetime.fromisoformat(snapshot["evaluated_at"])
                if not evaluated <= now < evaluated + timedelta(minutes=5):
                    return None
                alert_only = (bool(plan.alert_rules) and not plan.ordinary_rules
                    and not plan.risk_branches)
                inventory = ({"symbol": plan.symbol, "revision": 0}
                    if alert_only else accounting.snapshot(plan.symbol, now.date()))
                if not accounting.evaluation_current(snapshot,
                    plan_version_id=active.plan_version_id,
                    content_hash=binding["content_hash"], inventory=inventory,
                    now=now, require_daily_data=False):
                    return None
                if not minute_source_current(work.daily.session, snapshot, now):
                    return None
                risks = (() if alert_only
                    else work.daily.list(symbol=plan.symbol, kind="RISK"))
                if {(r["id"], r["revision"]) for r in risks} != {
                    (r["risk_id"], r["revision"]) for r in snapshot.get("risks", ())}:
                    return None
                cached.append(DailyRuntimeCycleResult(symbol=plan.symbol,
                    plan_hash=plan_sha256(plan), activation_revision=active.revision,
                    evaluated_at=now, duplicate=True, snapshot=snapshot, event_ids=()))
        return tuple(cached) if self._decision_commit_current() else None

    async def run_deadline(self, deadline: MarketDeadline):
        if deadline.kind is DeadlineKind.STOCK_RECOVERY:
            return await self.run_stock_recovery_unit()
        if deadline.kind is DeadlineKind.INDEX_PERMISSION:
            result = await self.run_permission_maintenance_unit()
            self._synchronize_authorized_stock_recovery()
            return result
        if deadline.kind is DeadlineKind.INDEX_RECOVERY:
            self._defer_permission_blocked_index_recoveries(self._clock.now())
            result = await self.evaluations.recover_transient_market_indexes(
                evaluated_at=max(self._clock.now(), deadline.due_at)
            )
            self._synchronize_authorized_stock_recovery()
            return result
        plans = self.active_plans(deadline.trade_date)
        if not plans:
            await self._refresh_dashboard_indexes(deadline)
            self._synchronize_authorized_stock_recovery()
            return ()
        if deadline.kind is DeadlineKind.REALTIME_MINUTE and deadline.bar_end is not None:
            cached = self._cached_unified_minute(plans, deadline)
            if cached is not None:
                await self._refresh_dashboard_indexes(deadline, exact_boundary=False)
                self._synchronize_authorized_stock_recovery()
                return cached
        if not self._stock_certification_current():
            raise RuntimeError("stock certification must be refreshed before execution")
        if (
            deadline.kind is DeadlineKind.REALTIME_MINUTE
            and deadline.bar_end is not None
            and plans
            and all(isinstance(plan, ExplicitTradePlan) for plan in plans)
        ):
            with self._work() as work:
                complete = all(
                    (active := work.plans.get_active(plan.symbol)) is not None
                    and active.activated_at <= deadline.bar_end
                    and work.explicit_rules.get(
                        plan_hash=plan_sha256(plan), symbol=plan.symbol,
                        target_bucket_end=deadline.bar_end,
                        activation_revision=active.revision,
                    ) is not None
                    for plan in plans
                )
            if complete:
                await self._refresh_dashboard_indexes(deadline)
                self._synchronize_authorized_stock_recovery()
                return ()
        reference_key = self._reference_dependency_key(deadline.trade_date, plans)
        if self._reference_key != reference_key:
            await self.refresh_references(deadline.trade_date)
        if self._reference_key != reference_key:
            raise ReferenceDependenciesChangedError
        await self._recover_historical_closes(before_date=deadline.trade_date)
        plans = self.active_plans(deadline.trade_date)
        if reference_key != self._reference_dependency_key(deadline.trade_date, plans):
            raise ReferenceDependenciesChangedError
        cutoff = deadline.bar_end or datetime.combine(
            deadline.trade_date, time(15), deadline.due_at.tzinfo
        )
        selected = []
        with self._work() as work:
            for plan in plans:
                if plan.symbol in self._historical_blocked:
                    continue
                active = work.plans.get_active(plan.symbol)
                if active is None or active.activated_at > cutoff:
                    continue
                if (
                    isinstance(plan, ExplicitTradePlan)
                    and deadline.kind is DeadlineKind.OFFICIAL_CLOSE
                ):
                    continue
                if isinstance(plan, UnifiedTradePlan):
                    if (deadline.kind is DeadlineKind.REALTIME_MINUTE
                            and not plan.ordinary_rules and is_close_only(plan)
                            and not _daily_risk_monitoring_required(
                                work.daily.session, plan, cutoff)):
                        # Without an execution to maintain, a five-minute wake-up
                        # must not pull yesterday's close or race the 15:20 attempt.
                        continue
                    selected.append(plan)
                    continue
                evaluation_due = (
                    deadline.bar_end is None or five_minute_bucket_end(cutoff) == cutoff
                )
                if evaluation_due:
                    if isinstance(plan, ExplicitTradePlan):
                        if (
                            deadline.bar_end is not None
                            and work.explicit_rules.get(
                                plan_hash=plan_sha256(plan),
                                symbol=plan.symbol,
                                target_bucket_end=deadline.bar_end,
                                activation_revision=active.revision,
                            )
                            is not None
                        ):
                            continue
                    elif work.evaluations.has_claim(
                        plan_hash=plan_sha256(plan),
                        symbol=plan.symbol,
                        evaluation_kind=(
                            EvaluationKind.INTRADAY
                            if deadline.bar_end
                            else EvaluationKind.OFFICIAL_CLOSE
                        ),
                        bucket_end=deadline.bar_end,
                        official_trade_date=(None if deadline.bar_end else deadline.trade_date),
                        formula_version=plan.monitoring.indicator_formula_version,
                    ):
                        continue
                selected.append(plan)
        if deadline.kind is DeadlineKind.OFFICIAL_CLOSE:
            from trade_plan_monitor.runtime.close_recovery import reuse_completed_close

            selected = [plan for plan in selected if not await reuse_completed_close(
                self, plan, deadline.trade_date, self._clock.now())]
        if not selected:
            await self._refresh_dashboard_indexes(deadline)
            self._synchronize_authorized_stock_recovery()
            return ()
        if not self._stock_certification_current():
            raise RuntimeError("stock certification must be refreshed before execution")
        if self._reference_key != reference_key:
            await self.refresh_references(deadline.trade_date)
        if (
            self._reference_key != reference_key
            or reference_key != self._reference_dependency_key(
                deadline.trade_date, self.active_plans(deadline.trade_date),
            )
        ):
            raise ReferenceDependenciesChangedError
        self._deadline_plans = tuple(selected)
        self._running_deadline = True
        self._deadline_minute_target = deadline.bar_end
        self._gap_repair_due_at = self._next_deadline_due_at(deadline)
        try:
            result = await self.coordinator.run_deadline(deadline)
            self._running_deadline = False
            await self._repair_detected_gaps(
                deadline=deadline,
                plans=tuple(selected),
            )
            if deadline.kind is DeadlineKind.REALTIME_MINUTE:
                await self._refresh_dashboard_indexes(deadline, exact_boundary=False)
            return result
        finally:
            self._running_deadline = False
            self._deadline_plans = None
            self._deadline_minute_target = None
            self._gap_repair_due_at = None

    async def _refresh_dashboard_indexes(
        self,
        deadline: MarketDeadline,
        *,
        exact_boundary: bool = True,
    ) -> None:
        """Persist display-only index snapshots when no plan evaluation is due."""

        observed_at = max(self._clock.now(), deadline.due_at)
        if deadline.kind is DeadlineKind.REALTIME_MINUTE:
            if deadline.bar_end is None:
                return
            if five_minute_bucket_end(deadline.bar_end) == deadline.bar_end:
                if not exact_boundary:
                    return
                bucket_end = deadline.bar_end
            else:
                candidate = deadline.bar_end - timedelta(minutes=1)
                try:
                    follows_five_minute_boundary = five_minute_bucket_end(candidate) == candidate
                except ValueError:
                    follows_five_minute_boundary = False
                if not follows_five_minute_boundary:
                    return
                await self.evaluations.retry_intraday_market_indexes(
                    bucket_end=candidate,
                    evaluated_at=observed_at,
                )
                return
            await self.evaluations.prepare_intraday_market_indexes(
                plans=(),
                bucket_end=bucket_end,
                evaluated_at=observed_at,
            )
            return
        if deadline.kind is DeadlineKind.OFFICIAL_CLOSE:
            await self.evaluations.run_official_close_batch(
                plans=(),
                trade_date=deadline.trade_date,
                evaluated_at=observed_at,
                close_attempt=deadline.close_attempt,
            )


def _daily_risk_monitoring_required(session, plan, now):
    """Only daily locked risk survives activation expiry; old schema policy is unchanged."""
    if not isinstance(plan, DailyTradePlan) or _alert_only(plan):
        return False
    from trade_plan_monitor.state.daily_accounting import DailyAccounting
    from trade_plan_monitor.state.daily_repository import DailyRepository

    return DailyAccounting(
        DailyRepository(session, clock=lambda: now, id_factory=lambda: "unused")
    ).has_latched_risk(plan.symbol)


def _unified_daily_required(plan):
    return isinstance(plan, UnifiedTradePlan) and (bool(plan.risk_branches) or any(
        r.confirmation.kind == "OFFICIAL_DAILY_CLOSE" or requires_daily(r.condition)
        or getattr(r, "official_close_revocation", None) is not None
        or hasattr(r.independent_signal, "reset_condition")
        and requires_daily(r.independent_signal.reset_condition) for r in plan.ordinary_rules)
        or any(r.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
            or requires_daily(r.condition) for r in plan.alert_rules
            if not isinstance(r.condition, MinutePriceThreshold)))


def _unified_minute_required(plan):
    """Both direct observations and aggregated rules consume the same stock feed."""
    return bool(minute_rules(plan)) or _unified_five_minute_required(plan)


def _unified_five_minute_required(plan):
    return isinstance(plan, UnifiedTradePlan) and (
        getattr(plan, "buy_suspension", None) is not None or
        any(r.confirmation.kind == "COMPLETED_BAR_CLOSE"
            or requires_minutes(r.condition)
            or hasattr(r.independent_signal, "reset_condition")
            and requires_minutes(r.independent_signal.reset_condition)
            for r in plan.ordinary_rules)
        or any(r.confirmation.kind == "COMPLETED_BAR_CLOSE"
            or requires_minutes(r.condition) for r in plan.alert_rules
            if not isinstance(r.condition, MinutePriceThreshold))
        or any(b.condition is not None and requires_minutes(b.condition)
            for b in plan.risk_branches))
