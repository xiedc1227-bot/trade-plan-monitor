"""Opt-in monitor v2 reads from one committed SQLite snapshot and frozen owner."""

from types import SimpleNamespace
from uuid import UUID, uuid4

from anyio import to_thread
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from trade_plan_monitor.diagnostics.monitor_reads import MonitorReadObservation
from trade_plan_monitor.diagnostics.read_tracing import (
    observe_loop_lag,
    read_span,
    read_timed,
    read_trace,
)
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.plan_models import ExplicitTradePlan
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_index.identity import MAPPING_VERSION
from trade_plan_monitor.market_index.turnover import (
    MARKET_TURNOVER_INDEX_CODES,
    build_market_turnover_summary,
)
from trade_plan_monitor.notifications.recovery_eligibility import RecoveryBarrierEvidence
from trade_plan_monitor.runtime.market_indexes import ALWAYS_ON_INDEX_CODES, DASHBOARD_INDEX_CODES
from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority, capture_input_stamp
from trade_plan_monitor.state.events import MonitorEventLog
from trade_plan_monitor.state.explicit_rules import ExplicitDecisionRepository
from trade_plan_monitor.state.index_evidence_flights import (
    EvidenceFailure,
    EvidenceUnavailable,
    IndexEvidenceFlights,
    index_retry_scope,
)
from trade_plan_monitor.state.models import ActivePlan, PlanActivationState, PlanVersion
from trade_plan_monitor.state.projections import ProjectionError, ProjectionRepository
from trade_plan_monitor.state.recovery_read_session import require_owned_recovery_session
from trade_plan_monitor.state.repositories import MarketHistoryRepository, PlanRepository
from trade_plan_monitor.web import runtime_status_models as views
from trade_plan_monitor.web.errors import ApiError, ApiErrorCode
from trade_plan_monitor.web.monitor_read_consistency import (
    authority_changes,
    due_progress_retry,
    yield_to_due_progress,
)
from trade_plan_monitor.web.monitor_read_ownership import MonitorReadOwner, current_read_lease
from trade_plan_monitor.web.persistent_monitor_read_service import (
    _active_plan_details,
    _complete_symbol_projection,
    _dashboard_market_indexes,
    _list_plan_details,
    _observed_at,
    _pagination,
)
from trade_plan_monitor.web.runtime_status_eligibility import (
    explicit_rule_eligibility,
    legacy_eligibility,
)


class RuntimeProgressBoundaryError(ProjectionError):
    """The owner's projected deadline conflicts with the observation clock."""


class RuntimeAuthorityChangedError(ProjectionError):
    """No stable owner and activation pair was available within the read budget."""


def _failure_reason(error, stage):
    if isinstance(error, EvidenceUnavailable) and type(error.reason) is EvidenceFailure:
        return error.reason.value
    if isinstance(error, RuntimeProgressBoundaryError):
        return "PROGRESS_BOUNDARY"
    if isinstance(error, RuntimeAuthorityChangedError):
        return "AUTHORITY_CHANGED"
    if isinstance(error, SQLAlchemyError):
        return "STORAGE"
    if stage in {"authority_before", "authority_after"}:
        return "AUTHORITY_UNAVAILABLE"
    if isinstance(error, ValidationError):
        return "VALIDATION"
    if isinstance(error, ProjectionError):
        return "PROJECTION"
    return "READ_FAILED"


def _progress_crossed_boundary(progress, observed):
    if progress is None or progress.state not in {"SCHEDULED", "WORKING", "STALLED"}:
        return False
    due = progress.progress_due_at
    return due is not None and (due < observed) != (progress.state == "STALLED")


def _repositories(session, observed, **index_options):
    events = MonitorEventLog(session, clock=lambda: observed)
    return SimpleNamespace(
        events=events,
        projections=ProjectionRepository(session, **index_options),
        plans=PlanRepository(
            session, clock=lambda: observed, id_factory=lambda: str(uuid4()), events=events
        ),
        explicit_rules=ExplicitDecisionRepository(session),
        history=MarketHistoryRepository(session),
    )


def build_dependency_scopes(dependencies):
    """Convert frozen actual owner facts; never discover, schedule or repair work."""
    from trade_plan_monitor.decision.models import IntradayEvaluationTarget
    from trade_plan_monitor.market_index.models import MarketIndexCode
    from trade_plan_monitor.runtime.status_authority import DependencyReadAuthority

    scopes = []
    for item in dependencies:
        if type(item) is not DependencyReadAuthority:
            raise TypeError("Expected frozen dependency authority")
        target = (
            None
            if item.target is None
            else views.IntradayTargetView(kind="INTRADAY", target_end=item.target.bucket_end)
            if isinstance(item.target, IntradayEvaluationTarget)
            else views.OfficialCloseTargetView(
                kind="OFFICIAL_CLOSE", trade_date=item.target.trade_date
            )
        )
        common = dict(
            scope_key=item.scope_key,
            kind=item.kind,
            status=item.status,
            reason_code=item.reason_code,
            required_target=target,
            data_cutoff=item.data_cutoff,
            next_retry_at=item.next_retry_at,
            progress=views.ScopeProgressView(
                required_count=item.required_count, completed_count=item.completed_count
            ),
        )
        if item.kind == "INDEX":
            scope = views.IndexScopeView(**common, index_code=MarketIndexCode(item.index_code))
        elif item.kind == "PROVIDER" and item.index_code is None:
            scope = views.ProviderScopeView(**common)
        elif item.kind == "CALENDAR" and item.index_code is None:
            scope = views.CalendarScopeView(**common)
        else:
            raise ValueError("Unknown dependency authority")
        scopes.append(scope)
    return tuple(scopes)


def _identity_rows(session):
    return tuple(
        session.execute(
            select(
                ActivePlan.symbol,
                ActivePlan.plan_version_id,
                ActivePlan.revision,
                PlanVersion.plan_hash,
                ActivePlan.activated_at,
                PlanActivationState.plan_version_id,
                PlanActivationState.revision,
                PlanActivationState.changed_at,
            )
            .join(PlanVersion, ActivePlan.plan_version_id == PlanVersion.id)
            .outerjoin(PlanActivationState, ActivePlan.symbol == PlanActivationState.symbol)
            .order_by(ActivePlan.symbol)
        ).all()
    )


class RuntimeStatusReadService:
    """The authority provider is called only on the async caller's owning loop."""

    monitor_contract_version = 2

    def __init__(
        self, session_factory, authority_provider, *, clock, legacy_read_service=None,
        stopped_only=False, progress_probe=None,
    ):
        self._sessions = session_factory
        self._authority = authority_provider
        self._progress_probe = progress_probe
        self._clock = clock
        self._legacy_read_service = legacy_read_service
        self._index_verifier = IndexEvidenceFlights()
        self._read_owner = MonitorReadOwner()
        self._stopped_only = stopped_only
        self._stopped_health = False

    def allow_stopped_health(self):
        """Called only after composition shutdown and physical database cleanup succeed."""
        self._stopped_health = True

    @property
    def outstanding_work(self):
        return self._read_owner.outstanding_work

    def begin_shutdown(self):
        self._read_owner.begin_shutdown()
        if self._index_verifier is not None:
            self._index_verifier.begin_shutdown()

    async def stop(self, *, timeout=15):
        self.begin_shutdown()
        await self._read_owner.stop(timeout=timeout)
        if self._index_verifier is not None:
            await to_thread.run_sync(lambda: self._index_verifier.drain(timeout=timeout))

    async def suspend_for_storage(self, owner, *, timeout=15):
        """Fence automatic runtime cleanup too; a timeout keeps this owner's pause."""
        self._read_owner.pause_storage(owner)
        await self._read_owner.drain(timeout=timeout)
        await to_thread.run_sync(lambda: self._index_verifier.drain(timeout=timeout))

    def resume_after_storage(self, owner):
        self._read_owner.resume_storage(owner)

    async def _read(self):
        observation = MonitorReadObservation.start_read()
        try:
            with read_span("monitor.observe"):
                result = await self._read_owner.run(lambda: self._read_traced(observation))
            observation.enter("response")
            return result
        except EvidenceUnavailable as error:
            observation.failure(_failure_reason(error, observation.stage),
                                self._index_verifier, self.outstanding_work)
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None

    async def get_plan_readiness(self, *, version_id):
        """Private adapter sharing the current read owner's physical-work lease."""
        try:
            return await self._read_owner.run(lambda: self._plan_readiness_owned(version_id))
        except EvidenceUnavailable:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None

    async def _plan_readiness_owned(self, version_id):
        from time import monotonic

        from trade_plan_monitor.state.source_coverage_store import SourceCoverageIntegrityError
        from trade_plan_monitor.web.plan_readiness_service import (
            changed_readiness,
            read_plan_readiness,
            read_readiness_binding,
            same_readiness_authority,
        )

        def authority():
            try:
                value = self._authority()
            except Exception:
                return None
            if (type(value) is not RuntimeReadAuthority
                    or self._stopped_only and value.lifecycle != "STOPPED"):
                return None
            return value

        def snapshot(owner, observed, *, binding_only=False):
            session = self._sessions()
            require_owned_recovery_session(session, (ActivePlan, PlanVersion, PlanActivationState))
            with session, session.begin():
                reader = read_readiness_binding if binding_only else read_plan_readiness
                return reader(session, owner, version_id, observed)

        def check_lease():
            lease = current_read_lease.get()
            if lease is not None and (lease.cancelled.is_set() or monotonic() >= lease.deadline):
                raise EvidenceUnavailable("Readiness observer cancelled or expired")

        try:
            for _attempt in range(2):
                check_lease()
                before = authority()
                observed = _observed_at(self._clock())
                result, binding = await to_thread.run_sync(
                    lambda before=before, observed=observed: snapshot(before, observed))
                check_lease()
                after_binding = await to_thread.run_sync(
                    lambda before=before, observed=observed: snapshot(
                        before, observed, binding_only=True))
                after = authority()
                check_lease()
                if binding == after_binding and same_readiness_authority(before, after):
                    return result
            return None if result is None else changed_readiness(result)
        except SourceCoverageIntegrityError:
            raise
        except ApiError:
            raise
        except Exception:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None

    async def _read_traced(self, observation):
        with read_trace("monitor.read"), observe_loop_lag(), index_retry_scope():
            return await self._read_owned(observation)

    async def _read_owned(self, observation):
        async def await_turn(progress, lease):
            observation.enter("progress_wait")
            outcome = await yield_to_due_progress(progress, self._progress_probe, lease)
            observation.waited(outcome)

        try:
            for _attempt in range(2):
                observation.attempt = _attempt + 1
                observation.enter("authority_before")
                lease = current_read_lease.get()
                if lease is not None:
                    lease.check()
                with read_span("monitor.authority_before", cpu=True):
                    authority = self._authority()
                if type(authority) is not RuntimeReadAuthority:
                    raise ProjectionError("Runtime authority is unavailable")
                if self._stopped_only and authority.lifecycle != "STOPPED":
                    raise ProjectionError("Stopped diagnostics cannot certify a running owner")
                observed = _observed_at(self._clock())
                if _progress_crossed_boundary(authority.progress, observed):
                    observation.rejected(("progress_boundary",), authority.progress)
                    if _attempt:
                        raise RuntimeProgressBoundaryError("Progress crossed observation deadline")
                    await await_turn(authority.progress, lease)
                    continue
                observation.enter("snapshot")
                result, identity = await to_thread.run_sync(
                    lambda authority=authority, observed=observed: self._assemble(
                        authority, observed
                    ),
                )
                if lease is not None:
                    lease.check()
                observation.enter("activation_reread")
                identity_after = await to_thread.run_sync(self._identities)
                observation.enter("authority_after")
                with read_span("monitor.authority_after", cpu=True):
                    after = self._authority()
                changes = authority_changes(authority, after, identity, identity_after)
                if lease is not None:
                    lease.check()
                if not changes:
                    return result
                observation.rejected(changes, authority.progress, getattr(after, "progress", None))
                if (not _attempt and type(after) is RuntimeReadAuthority
                        and due_progress_retry(authority.progress, after.progress, changes)):
                    await await_turn(authority.progress, lease)
            raise RuntimeAuthorityChangedError("Runtime authority changed during projection")
        except ApiError as error:
            if error.code == ApiErrorCode.SERVICE_UNAVAILABLE:
                observation.failure("SERVICE_UNAVAILABLE", self._index_verifier,
                                    self.outstanding_work)
            raise
        except Exception as error:
            observation.failure(_failure_reason(error, observation.stage),
                                self._index_verifier, self.outstanding_work)
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None

    @read_timed("monitor.activation_reread")
    def _identities(self):
        session = self._sessions()
        require_owned_recovery_session(session, (ActivePlan, PlanVersion, PlanActivationState))
        with session, session.begin():
            return _identity_rows(session)

    @read_timed("monitor.snapshot")
    def _assemble(self, authority, observed):
        session = self._sessions()
        require_owned_recovery_session(session, (ActivePlan, PlanVersion, PlanActivationState))
        with session, session.begin():
            lease = current_read_lease.get()
            work = _repositories(
                session, observed, index_verifier=self._index_verifier,
                index_namespace=(authority.generation, authority.configuration_revision),
                read_cancelled=None if lease is None else lease.cancelled,
                read_deadline=None if lease is None else lease.deadline,
            )
            sequence = work.events.current_sequence()
            details = _list_plan_details(work)
            active = _active_plan_details(work, details)
            scopes, entries, legacy_details, projections = [], [], {}, []
            identities = _identity_rows(session)
            for detail in active:
                plan = load_plan_json(detail.payload_json)
                pointer = work.plans.get_active(plan.symbol)
                activation = work.plans.get_activation_state(plan.symbol)
                if (
                    activation is None
                    or activation.revision != pointer.revision
                    or activation.plan_version_id != pointer.plan_version_id
                    or pointer.activated_at > observed
                    or activation.changed_at > observed
                ):
                    raise ProjectionError("Persisted activation identity is inconsistent")
                evidence = next(
                    (item for item in authority.plans if item.symbol == plan.symbol), None
                )
                if evidence is not None and (
                    evidence.plan_version_id != detail.id
                    or evidence.plan_hash != detail.plan_hash
                    or evidence.activation_revision != pointer.revision
                ):
                    raise ProjectionError("Plan authority crossed activation identity")
                if not isinstance(plan, UnifiedTradePlan):
                    family = (
                        "EXPLICIT_RULES" if type(plan) is ExplicitTradePlan else "LEGACY_LOW_BUY"
                    )
                    scope = views.PlanScopeView(
                        scope_key=f"plan:{plan.symbol}",
                        kind="PLAN",
                        symbol=plan.symbol,
                        plan_family=family,
                        plan_version_id=UUID(detail.id),
                        plan_hash=detail.plan_hash,
                        activation_revision=pointer.revision,
                        status="BLOCKED",
                        reason_code="LEGACY_PLANS_REQUIRE_REVIEW",
                        required_target=None,
                        data_cutoff=None,
                        next_retry_at=None,
                        progress=views.ScopeProgressView(required_count=None, completed_count=None),
                        read_only=True,
                    )
                    scopes.append(scope)
                    entries.append(
                        views.UnavailablePlanEntryView(
                            symbol=plan.symbol,
                            name=plan.name,
                            plan_family=family,
                            plan_version_id=UUID(detail.id),
                            plan_hash=detail.plan_hash,
                            activation_revision=pointer.revision,
                            observed_at=observed,
                            scope=scope,
                            availability="UNAVAILABLE",
                            current_actionable=False,
                            projection_state="BLOCKED",
                            reason_code="LEGACY_PLANS_REQUIRE_REVIEW",
                        )
                    )
                    continue
                if isinstance(plan, UnifiedTradePlan):
                    scope, entry = _condition_entry(
                        session, authority, evidence, plan, detail, pointer, observed
                    )
                    scopes.append(scope)
                    entries.append(entry)
                    continue
                explicit = type(plan) is ExplicitTradePlan
                if explicit:
                    result = work.explicit_rules.latest(
                        plan_hash=detail.plan_hash,
                        activation_revision=pointer.revision,
                        symbol=plan.symbol,
                    )
                    projection = None
                else:
                    projection = _complete_symbol_projection(
                        work, detail, observed_at=observed, runtime_identity=None
                    )
                    head = work.projections.get_decision_head(plan.symbol)
                    result = None if projection is None else head.result
                    if projection is not None:
                        projections.append(projection)
                scope, current, barrier = _plan_scope(
                    session,
                    authority,
                    evidence,
                    plan,
                    detail,
                    pointer,
                    result,
                    observed,
                )
                scopes.append(scope)
                common = dict(
                    symbol=plan.symbol,
                    name=plan.name,
                    plan_family="EXPLICIT_RULES" if explicit else "LEGACY_LOW_BUY",
                    plan_version_id=UUID(detail.id),
                    plan_hash=detail.plan_hash,
                    activation_revision=pointer.revision,
                    observed_at=observed,
                    scope=scope,
                )
                if result is None:
                    entry = views.UnavailablePlanEntryView(
                        **common,
                        availability="UNAVAILABLE",
                        current_actionable=False,
                        projection_state="WAITING" if scope.status == "READY" else scope.status,
                        reason_code="AWAITING_FIRST_EVALUATION"
                        if scope.status == "READY"
                        else scope.reason_code,
                    )
                elif explicit:
                    entry = _explicit_entry(
                        session, plan, result, authority, barrier, current, observed, common
                    )
                else:
                    summary = projection.summary
                    actionable, deadline = legacy_eligibility(
                        session=session,
                        plan=plan,
                        result=result,
                        generation=authority.generation,
                        barrier=barrier,
                        now=observed,
                        current=current,
                    )
                    entry = views.LegacyPlanEntryView(
                        **common,
                        availability="CURRENT" if current else "CACHED",
                        current_actionable=actionable,
                        actionable_until=deadline,
                        decision=summary.decision,
                        risk_distance_fen=summary.risk_distance_fen,
                        satisfied_condition_count=summary.satisfied_condition_count,
                        total_condition_count=summary.total_condition_count,
                        reference_market=summary.reference_market,
                    )
                    legacy_details[plan.symbol] = views.RuntimeLegacyDetailsView(
                        position_lots=projection.detail.position_lots,
                        reference_market=projection.detail.reference_market,
                        index_condition_evidence=projection.detail.index_condition_evidence,
                    )
                entries.append(entry)
            status = _runtime_status(authority, scopes)
            indexes = tuple(
                row.snapshot
                for row in work.projections.list_latest_market_index_snapshots(
                    mapping_version=MAPPING_VERSION, index_codes=ALWAYS_ON_INDEX_CODES
                )
            )
            display = tuple(item for item in indexes if item.index_code in DASHBOARD_INDEX_CODES)
            turnover = build_market_turnover_summary(
                tuple(item for item in indexes if item.index_code in MARKET_TURNOVER_INDEX_CODES)
            )
            from trade_plan_monitor.web.routers.dashboard import MarketTurnoverSummaryView

            turnover_view = (
                None
                if turnover is None
                else MarketTurnoverSummaryView.model_validate(
                    {
                        **turnover.model_dump(mode="python", round_trip=True),
                        "benchmark_codes": MARKET_TURNOVER_INDEX_CODES,
                    }
                )
            )
            dashboard = views.RuntimeDashboardResponse(
                monitor_contract_version=2,
                sequence=sequence,
                runtime_generation=authority.generation,
                observed_at=observed,
                runtime_status=status,
                counts=_counts(entries),
                symbols=tuple(entries),
                market_indexes=_dashboard_market_indexes(
                    tuple(projections), display_snapshots=display
                ),
                market_turnover=turnover_view,
            )
            return (dashboard, legacy_details, details, authority), tuple(identities)

    async def get_dashboard(self):
        return (await self._read())[0]

    async def list_symbol_bars(self, **kwargs):
        if self._legacy_read_service is None:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
        return await self._legacy_read_service.list_symbol_bars(**kwargs)

    async def list_symbol_events(self, **kwargs):
        if self._legacy_read_service is None:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
        return await self._legacy_read_service.list_symbol_events(**kwargs)

    async def list_symbols(self, *, offset, limit):
        _pagination(offset, limit)
        dashboard = await self.get_dashboard()
        return views.RuntimeSymbolCollectionResponse(
            **_envelope(dashboard),
            items=dashboard.symbols[offset : offset + limit],
            offset=offset,
            limit=limit,
            total=len(dashboard.symbols),
        )

    async def get_symbol(self, *, symbol):
        dashboard, details, known, _ = await self._read()
        entry = next((item for item in dashboard.symbols if item.symbol == symbol), None)
        if entry is None:
            if not any(item.symbol == symbol for item in known):
                return None
            return views.RuntimeInactiveSymbolResponse(
                **_envelope(dashboard),
                symbol=symbol,
                availability="UNAVAILABLE",
                reason_code="NO_ACTIVE_PLAN",
            )
        return views.RuntimeSymbolDetailResponse(
            **_envelope(dashboard), summary=entry, legacy_details=details.get(symbol)
        )

    async def get_explicit_plan_runtime(self, *, symbol):
        result = await self.get_symbol(symbol=symbol)
        if isinstance(result, views.RuntimeSymbolDetailResponse):
            return result if result.summary.plan_family == "EXPLICIT_RULES" else None
        return result

    async def get_symbol_health(self, *, symbol):
        dashboard = await self.get_dashboard()
        scope = next((item.scope for item in dashboard.symbols if item.symbol == symbol), None)
        return (
            None
            if scope is None
            else views.RuntimeSymbolHealthResponse(
                **_envelope(dashboard, sequence=False), scope=scope
            )
        )

    async def get_health(self):
        if self._stopped_health:
            diagnostics = RuntimeStatusReadService(
                self._sessions, self._authority, clock=self._clock, stopped_only=True,
            )
            try:
                return await diagnostics.get_health()
            finally:
                await diagnostics.stop()
        dashboard, _, _, authority = await self._read()
        values = authority.health.model_dump(mode="python")
        names = (
            "started_at",
            "stopped_at",
            "last_completed_minute",
            "last_completed_minute_age_seconds",
            "latest_evaluation_at",
            "latest_evaluation_age_seconds",
            "gaps",
            "cooldown_until",
            "providers",
            "executor",
            "database",
            "delivery",
        )
        fields = {name: values[name] for name in names}
        # The legacy diagnostic can omit condition plans. Include only verified
        # observations from this same read, retaining their original timestamps.
        latest = fields["latest_evaluation_at"]
        for entry in dashboard.symbols:
            if (isinstance(entry, views.ConditionPlanEntryView)
                    and entry.availability == "CURRENT"
                    and (latest is None or entry.plan_runtime.evaluated_at > latest)):
                latest = entry.plan_runtime.evaluated_at
        if latest is not None:
            fields["latest_evaluation_at"] = latest
            fields["latest_evaluation_age_seconds"] = int(
                (dashboard.observed_at - latest).total_seconds())
        if authority.owner_absent:
            fields["started_at"] = fields["stopped_at"] = None
        return views.RuntimeHealthV2Response(**_envelope(dashboard, sequence=False), **fields)


def _envelope(dashboard, *, sequence=True):
    fields = dict(
        monitor_contract_version=2,
        runtime_generation=dashboard.runtime_generation,
        observed_at=dashboard.observed_at,
        runtime_status=dashboard.runtime_status,
    )
    if sequence:
        fields["sequence"] = dashboard.sequence
    return fields


def _plan_scope(session, authority, evidence, plan, detail, pointer, result, observed):
    from dataclasses import fields
    from datetime import datetime, time

    from trade_plan_monitor.decision.models import IntradayEvaluationTarget

    progress = authority.progress
    live = (
        authority.lifecycle == "RUNNING"
        and authority.block_reason is None
        and progress is not None
        and progress.state in {"SCHEDULED", "WORKING"}
    )
    target_value = None if evidence is None else evidence.target
    target = (
        None
        if target_value is None
        else target_value.bucket_end
        if isinstance(target_value, IntradayEvaluationTarget)
        else datetime.combine(target_value.trade_date, time(15), observed.tzinfo)
    )
    proof = None if evidence is None else evidence.completion
    family = "EXPLICIT_RULES" if type(plan) is ExplicitTradePlan else "LEGACY_LOW_BUY"
    known = (
        proof is not None
        and proof.runtime_generation == authority.generation
        and proof.configuration_revision == authority.configuration_revision
        and proof.symbol == plan.symbol
        and proof.plan_family == family
        and evidence.plan_family == family
        and proof.plan_version_id == detail.id
        and proof.plan_hash == detail.plan_hash
        and proof.activation_revision == pointer.revision
        and proof.target == target_value
        and result is not None
        and proof.result_hash == result.result_hash
    )
    complete, cutoff, completed, required_count = False, None, None, None
    if known:
        stamp = capture_input_stamp(session, plan=plan, result=result, now=observed)
        obligations = tuple(
            field.name
            for field in fields(proof.input_stamp)
            if field.name.endswith("_fingerprint")
            and getattr(proof.input_stamp, field.name) is not None
        )
        required_count = len(obligations)
        completed = sum(
            stamp is not None and getattr(stamp, name, None) == getattr(proof.input_stamp, name)
            for name in obligations
        )
        complete = stamp == proof.input_stamp
        cutoff = target if complete else None
    result_target = (
        None
        if result is None
        else result.target_bucket_end
        if type(plan) is ExplicitTradePlan
        else getattr(result.evaluation_identity, "bucket_end", None)
        or datetime.combine(
            result.evaluation_identity.official_trade_date, time(15), observed.tzinfo
        )
    )
    if result is not None:
        evaluated = (
            result.evaluated_at if type(plan) is ExplicitTradePlan else result.snapshot.evaluated_at
        )
        if evaluated > observed:
            raise ProjectionError("Persisted result is newer than observation")
    current = live and complete and result_target == target
    status = (
        "READY"
        if complete
        else (
            "BLOCKED"
            if evidence is not None and evidence.blocked
            else "RECOVERING"
            if evidence is not None and evidence.recovery_pending
            else "WAITING"
        )
    )
    reason = (
        None
        if complete
        else ("AWAITING_FIRST_EVALUATION" if evidence is None else evidence.pending_reason)
    )
    if authority.block_reason == "INTERRUPTION_REVIEW_REQUIRED":
        status, reason = "BLOCKED", authority.block_reason
    scope = views.PlanScopeView(
        scope_key=f"plan:{plan.symbol}",
        kind="PLAN",
        symbol=plan.symbol,
        plan_family="EXPLICIT_RULES" if type(plan) is ExplicitTradePlan else "LEGACY_LOW_BUY",
        plan_version_id=UUID(detail.id),
        plan_hash=detail.plan_hash,
        activation_revision=pointer.revision,
        status=status,
        reason_code=reason,
        required_target=(
            None
            if target_value is None
            else views.IntradayTargetView(kind="INTRADAY", target_end=target)
            if isinstance(target_value, IntradayEvaluationTarget)
            else views.OfficialCloseTargetView(
                kind="OFFICIAL_CLOSE", trade_date=target_value.trade_date
            )
        ),
        data_cutoff=cutoff,
        next_retry_at=None if complete or evidence is None else evidence.next_retry_at,
        progress=views.ScopeProgressView(required_count=required_count, completed_count=completed),
        read_only=not (current and evidence.evaluation_due),
    )
    barrier = (
        None
        if not current
        else RecoveryBarrierEvidence(
            symbol=plan.symbol,
            plan_hash=detail.plan_hash,
            activation_revision=pointer.revision,
            runtime_generation=authority.generation,
            target_bucket_end=target,
            reconciled_through=target,
            pending_obligations=0,
            observed_at=observed,
        )
    )
    return scope, current, barrier


def _runtime_status(authority, plans):
    scopes = tuple(sorted((*plans, *authority.dependencies), key=lambda item: item.scope_key))
    progress = authority.progress
    state = "STOPPED" if progress is None else progress.state
    if state == "STOPPED":
        mode, reason = "BLOCKED", "RUNTIME_STOPPED"
    elif state == "STALLED":
        mode, reason = "BLOCKED", "COORDINATOR_STALLED"
    elif authority.lifecycle != "RUNNING":
        mode, reason = "BLOCKED", f"RUNTIME_{authority.lifecycle}"
    elif authority.block_reason is not None:
        mode, reason = "BLOCKED", authority.block_reason
    elif any(item.status == "BLOCKED" for item in scopes):
        mode = "DEGRADED" if any(item.status != "BLOCKED" for item in scopes) else "BLOCKED"
        reason = "SCOPED_DEPENDENCY_FAILURE"
    elif any(item.status == "RECOVERING" for item in scopes):
        mode, reason = (
            "RECOVERING",
            next(item.reason_code for item in scopes if item.status == "RECOVERING"),
        )
    elif any(not item.read_only for item in plans):
        mode, reason = "MONITORING", None
    else:
        mode, reason = "STANDBY", authority.standby_reason
    return views.RuntimeStatusView(
        lifecycle=authority.lifecycle,
        mode=mode,
        reason_code=reason,
        next_wake_at=None if progress is None else progress.next_wake_at,
        next_retry_at=None
        if state == "STOPPED"
        else min(
            (item.next_retry_at for item in scopes if item.next_retry_at is not None), default=None
        ),
        last_progress_at=None if progress is None else progress.last_progress_at,
        coordinator=views.CoordinatorStatusView(
            state=state, progress_due_at=None if progress is None else progress.progress_due_at
        ),
        scopes=scopes,
    )


def _explicit_entry(session, plan, result, authority, barrier, current, observed, common):
    from trade_plan_monitor.web.plan_service import _explicit_evidence_view
    from trade_plan_monitor.web.routers.plans import (
        ExplicitPlanRuntimeView,
        ExplicitRuleOutcomeView,
    )

    eligibility = explicit_rule_eligibility(
        session=session,
        plan=plan,
        result=result,
        generation=authority.generation,
        barrier=barrier,
        now=observed,
        current=current,
    )
    rules = tuple(views.RuleEligibilityView(**item) for item in eligibility)
    ids = tuple(item.rule_id for item in rules if item.current_actionable)
    runtime = ExplicitPlanRuntimeView(
        symbol=plan.symbol,
        plan_version_id=common["plan_version_id"],
        plan_hash=result.plan_hash,
        activation_revision=result.activation_revision,
        status="CURRENT",
        evaluated_at=result.evaluated_at,
        target_bucket_end=result.target_bucket_end,
        rule_outcomes=tuple(
            ExplicitRuleOutcomeView(
                rule_id=item.rule_id,
                action=item.action.type,
                condition_code=item.condition_evidence.condition.type,
                condition_evidence=_explicit_evidence_view(item.condition_evidence),
                outcome=item.condition_evidence.outcome.value,
                missing_inputs=tuple(
                    value.value for value in item.condition_evidence.missing_inputs
                ),
                blockers=item.blockers,
                suppression_reason=item.suppression_reason,
            )
            for item in result.rule_results
        ),
    )
    return views.ExplicitPlanEntryView(
        **common,
        availability="CURRENT" if current else "CACHED",
        current_actionable=bool(ids),
        explicit_runtime=runtime,
        result_hash=result.result_hash,
        rule_eligibility=rules,
        actionable_rule_ids=ids,
    )


def _counts(entries):
    from trade_plan_monitor.web.routers.dashboard import DashboardCounts

    counts = dict(actionable=0, blocked=0, stale=0, risk=0, low_zone_watch=0, normal=0)
    for entry in entries:
        blocked = entry.scope.status == "BLOCKED"
        stale, risk, low, normal = entry.availability == "CACHED", False, False, False
        if entry.availability == "CURRENT":
            if entry.plan_family == "LEGACY_LOW_BUY":
                decision = entry.decision
                health = decision.data_health.status.value
                blocked |= health in {"BLOCKED", "GAPPED"}
                stale |= health not in {"LIVE", "BLOCKED", "GAPPED"}
                risk = decision.risk_status.value != "CLEAR"
                low = (
                    entry.scope.status == "READY"
                    and health == "LIVE"
                    and decision.signal_type.value == "LOW_ZONE_WATCH"
                )
                from trade_plan_monitor.decision.models import ActionableSignalType

                normal = health == "LIVE" and decision.signal_type.value not in {
                    item.value for item in ActionableSignalType
                }
            elif entry.plan_family == "CONDITION_PLAN":
                risk = any(r.status != "CLEAR" for r in entry.plan_runtime.risks)
                stale |= bool(entry.plan_runtime.data_blockers)
                normal = not entry.current_actionable
            else:
                stale |= any(
                    item.reason_code == "INTRADAY_EXPIRED" for item in entry.rule_eligibility
                )
                risk = any(
                    item.action == "RISK_ALERT" and item.current_actionable
                    for item in entry.rule_eligibility
                )
                normal = all(
                    item.reason_code == "NO_CURRENT_SIGNAL" for item in entry.rule_eligibility
                )
            normal &= (
                entry.scope.status == "READY"
                and not entry.current_actionable
                and not (blocked or stale or risk or low)
            )
        for name, value in dict(
            actionable=entry.current_actionable,
            blocked=blocked,
            stale=stale,
            risk=risk,
            low_zone_watch=low,
            normal=normal,
        ).items():
            counts[name] += int(value)
    return DashboardCounts(**counts)


def _condition_entry(session, authority, evidence, plan, detail, pointer, observed):
    import json
    from datetime import timedelta

    from trade_plan_monitor.runtime.close_recovery import closed_session_completion
    from trade_plan_monitor.state.daily_accounting import DailyAccounting
    from trade_plan_monitor.state.daily_repository import DailyRepository
    from trade_plan_monitor.web.close_overview import close_overview
    from trade_plan_monitor.web.routers.daily_plans import DailyEvaluationApiView

    repo = DailyRepository(session, clock=lambda: observed, id_factory=lambda: str(uuid4()))
    head = repo.get("evaluation-head-" + plan.symbol)
    snapshot = None if head is None else head["payload"]
    reviewed = isinstance(plan, UnifiedTradePlan)
    bound = (
        reviewed
        and snapshot is not None
        and (
            snapshot["plan_version_id"] == detail.id
            and snapshot["plan_hash"] == detail.plan_hash
            and snapshot["activation_revision"] == pointer.revision
        )
    )
    from trade_plan_monitor.runtime.status_authority import (
        condition_generation_matches,
        condition_plan_completion_matches,
        condition_status_target,
        pre_activation_close_snapshot,
    )

    # A historical series can still supply the displayed quote, never a judgment.
    display = DailyEvaluationApiView.model_validate_json(json.dumps(snapshot)) if bound else None
    bound = bound and not pre_activation_close_snapshot(plan, pointer.activated_at, snapshot)
    proof = None if evidence is None else evidence.completion
    desired = condition_status_target(
        session, plan=plan, now=observed, proof=proof, activated_at=pointer.activated_at,
    )
    current = (
        bound
        and proof is not None
        and condition_generation_matches(proof, snapshot.get("runtime_generation"))
        and proof.runtime_generation == authority.generation
        and proof.configuration_revision == authority.configuration_revision
        and proof.plan_version_id == detail.id
        and proof.plan_hash == detail.plan_hash
        and proof.activation_revision == pointer.revision
        and proof.target == desired
        and evidence.target == desired
        and desired is not None
        and authority.lifecycle == "RUNNING"
        and authority.block_reason is None
        and condition_plan_completion_matches(session, plan=plan, proof=proof, snapshot=snapshot,
            admission=evidence.daily_admission, now=observed)
    )
    alert_only = bool(plan.alert_rules) and not plan.ordinary_rules and not plan.risk_branches
    inventory = (
        {"symbol": plan.symbol, "revision": 0}
        if alert_only
        else DailyAccounting(repo).snapshot(plan.symbol, observed.date())
    )
    current = current and DailyAccounting(repo).evaluation_current(
        snapshot,
        plan_version_id=detail.id,
        content_hash=detail.content_hash,
        inventory=inventory,
        now=observed,
        require_daily_data=not alert_only,
    )
    if current and snapshot.get("minute_target"):
        cutoff = __import__("datetime").datetime.fromisoformat(snapshot["minute_target"])
        current = cutoff <= observed < cutoff + timedelta(seconds=90)
    # Even a verified completion is historical while coordination is stalled.
    current = current and authority.progress is not None and authority.progress.state in {
        "SCHEDULED", "WORKING"
    }
    status = "READY" if current else "BLOCKED" if not reviewed else "WAITING"
    reason = (
        None
        if current
        else "LEGACY_PLANS_REQUIRE_REVIEW"
        if not reviewed
        else ("AWAITING_FIRST_EVALUATION" if not bound else "STATE_UNAVAILABLE")
    )
    # A completed prior close can explain a rest day. It remains cached, read-only
    # and outside the current generation's completion count.
    if (
        reason == "STATE_UNAVAILABLE"
        and authority.lifecycle == "RUNNING"
        and authority.standby_reason == "SESSION_CLOSED"
        and authority.block_reason is None
        and authority.progress is not None
        and authority.progress.state in {"SCHEDULED", "WORKING"}
        # An unrelated index outage still degrades the aggregate, not a verified
        # stock-only historical comparison. Require the plan's own calendar scope.
        and any(d.scope_key == f"calendar:{plan.market}" and d.status == "READY"
                for d in authority.dependencies)
        and not any(d.scope_key.startswith("provider:stock:")
                    and d.status in {"BLOCKED", "RECOVERING"} for d in authority.dependencies)
        and evidence is not None
        and evidence.plan_family == "CONDITION_PLAN"
        and not evidence.blocked
        and not evidence.recovery_pending
        and evidence.target == desired
        and closed_session_completion(
            repo, plan=plan, version=detail, active=pointer, snapshot=snapshot,
            target=desired, now=observed,
        )
    ):
        reason = "SESSION_CLOSED"
    target = (
        None
        if desired is None
        else views.IntradayTargetView(kind="INTRADAY", target_end=desired.bucket_end)
        if desired.kind == "INTRADAY"
        else views.OfficialCloseTargetView(kind="OFFICIAL_CLOSE", trade_date=desired.trade_date)
    )
    paused = authority.block_reason == "INTERRUPTION_REVIEW_REQUIRED"
    if paused:
        status, reason = "BLOCKED", authority.block_reason
    scope = views.PlanScopeView(
        scope_key="plan:" + plan.symbol,
        kind="PLAN",
        symbol=plan.symbol,
        plan_family="CONDITION_PLAN",
        plan_version_id=UUID(detail.id),
        plan_hash=detail.plan_hash,
        activation_revision=pointer.revision,
        status=status,
        reason_code=reason,
        required_target=target,
        data_cutoff=(display.daily_evidence.cutoff if current and display.daily_evidence
                     and display.minute_target is None else None),
        next_retry_at=None,
        progress=views.ScopeProgressView(required_count=1, completed_count=int(current)),
        read_only=not current or target is None,
    )
    runtime = display if bound else None
    overview = close_overview(
        session, plan=plan, activated_at=pointer.activated_at, observed=observed,
        display_bar=None if evidence is None else evidence.display_close, runtime=display,
    )
    if paused and overview is not None:
        overview = overview.model_copy(update={"next_judgment": None})
    common = dict(
        symbol=plan.symbol,
        name=plan.name,
        plan_family="CONDITION_PLAN",
        close_overview=overview,
        plan_version_id=UUID(detail.id),
        plan_hash=detail.plan_hash,
        activation_revision=pointer.revision,
        observed_at=observed,
        scope=scope,
    )
    if runtime is None:
        return scope, views.UnavailablePlanEntryView(
            **common,
            availability="UNAVAILABLE",
            current_actionable=False,
            projection_state=status,
            reason_code=reason,
        )
    actionable = (
        current
        and snapshot.get("runtime_generation") == str(authority.generation)
        and not scope.read_only
        and (
            any(s.executable_qty > 0 for s in runtime.signals)
            or runtime.risk_action.status == "RISK_EXIT"
            and ((runtime.risk_action.core_qty or 0) + (runtime.risk_action.tactical_qty or 0) > 0)
        )
    )
    return scope, views.ConditionPlanEntryView(
        **common,
        availability="CURRENT" if current else "CACHED",
        current_actionable=bool(actionable),
        plan_runtime=runtime,
    )
