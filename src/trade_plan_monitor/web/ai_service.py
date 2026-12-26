"""Read-only Web composition for configured AI models in application configuration."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Final, Protocol
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from yaml import YAMLError

from trade_plan_monitor.ai.composition import (
    ConfiguredAIProviderBinding,
    compose_configured_ai_providers,
)
from trade_plan_monitor.ai.configured_secrets import create_configured_secret_store
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.loop_plan_extraction import extract_loop_plan
from trade_plan_monitor.ai.models import (
    ExplicitPlanDraft,
    PlanExtractionResult,
    PlanExtractionStatus,
)
from trade_plan_monitor.ai.openai_compatible import OpenAICompatibleProvider
from trade_plan_monitor.ai.plan_update_extraction import PlanUpdateContext, extract_plan_update
from trade_plan_monitor.ai.review import dump_explicit_plan_draft_json
from trade_plan_monitor.ai.secrets import InMemorySecretStore
from trade_plan_monitor.backtest.preparation_worker import PreparationExtractor
from trade_plan_monitor.config import AIConfiguration, load_application_config
from trade_plan_monitor.domain.plan_codec import dump_plan_json
from trade_plan_monitor.web.ai_diagnostics import (
    append_extraction_diagnostic,
    ensure_diagnostic_sink,
)
from trade_plan_monitor.web.errors import ApiError, ApiErrorCode
from trade_plan_monitor.web.research_imports import checked_import
from trade_plan_monitor.web.routers.ai import (
    AIProviderConfiguration,
    AIProviderPage,
    AIProviderView,
    ConfiguredAIProviderRuntimeView,
    ConfiguredAIRuntimeView,
    SecretReferenceView,
    SecretStatusView,
)
from trade_plan_monitor.web.routers.plans import (
    AIUsageView,
    PlanExtractionCommand,
    PlanExtractionOperationStatus,
    PlanExtractionView,
    PlanMappingView,
)
from trade_plan_monitor.web.schemas import (
    MutationContext,
    OperationKind,
    OperationReceipt,
)
from trade_plan_monitor.web.source_coverage_schemas import SourceCoverageSummaryView

_SHANGHAI: Final = ZoneInfo("Asia/Shanghai")
_MAX_RETAINED_OPERATIONS: Final = 1_000
_MAX_CONCURRENT_EXTRACTIONS: Final = 1

AIClientFactory = Callable[[], httpx.AsyncClient]


class PlanExtractionReviewStore(Protocol):
    async def record_plan_extraction(self, result: PlanExtractionResult) -> None: ...


class ConfiguredAIWebLifecycle:
    """Own immutable directly configured AI model bindings for a Web lifetime."""

    def __init__(
        self,
        *,
        config_path: Path,
        client_factory: AIClientFactory | None = None,
        review_store: PlanExtractionReviewStore | None = None,
        diagnostic_path: Path | None = None,
    ) -> None:
        if not isinstance(config_path, Path):
            raise TypeError("config_path must be a Path")
        self._config_path = config_path
        self._client_factory = client_factory or _default_client
        self._review_store = review_store
        self._research_imports = None
        self._diagnostic_path = diagnostic_path
        self._diagnostic_sink_available: bool | None = None
        self._client: httpx.AsyncClient | None = None
        self._settings: AIConfiguration | None = None
        self._secret_store: InMemorySecretStore | None = None
        self._binding: ConfiguredAIProviderBinding | None = None
        self._bindings: dict[UUID, ConfiguredAIProviderBinding] = {}
        self._configured_at: datetime | None = None
        self._operations: dict[UUID, PlanExtractionView] = {}
        self._receipts: dict[str, tuple[str, OperationReceipt]] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._extraction_slots = BoundedSemaphore(_MAX_CONCURRENT_EXTRACTIONS)
        self._priority_lock = Lock()
        self._owned_waiters = 0

    @property
    def ai_operation_service(self) -> ConfiguredAIWebLifecycle:
        return self

    @property
    def plan_extraction_service(self) -> ConfiguredAIWebLifecycle:
        return self

    async def start(self) -> dict[str, object]:
        """Read configuration once and create the provider client before serving requests."""

        if self._client is not None:
            raise RuntimeError("configured AI Web lifecycle is already started")
        application = load_application_config(self._config_path)
        settings = application.ai
        self._research_settings = application.research
        if self._diagnostic_path is not None:
            try:
                await asyncio.to_thread(ensure_diagnostic_sink, self._diagnostic_path)
            except OSError:
                self._diagnostic_sink_available = False
            else:
                self._diagnostic_sink_available = True
        client = self._client_factory()
        if not isinstance(client, httpx.AsyncClient):
            raise TypeError("client_factory must return an httpx.AsyncClient")
        secret_store = create_configured_secret_store(settings=settings)
        self._settings = settings
        self._client = client
        self._secret_store = secret_store
        bindings = compose_configured_ai_providers(
            settings=settings,
            client=client,
            secret_store=secret_store,
        )
        self._binding = bindings[0] if bindings else None
        self._bindings = {binding.config.provider_id: binding for binding in bindings}
        self._configured_at = _now()
        return {
            "configured": self._binding is not None,
            "providerCount": len(self._bindings),
            "diagnosticAvailable": self._diagnostic_sink_available,
        }

    async def stop(self) -> None:
        """Cancel unfinished extraction work and release the provider HTTP client."""

        tasks = tuple(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        self._research_imports = None
        client = self._client
        self._client = None
        self._settings = None
        self._secret_store = None
        self._binding = None
        self._bindings = {}
        self._configured_at = None
        self._diagnostic_sink_available = None
        if client is not None:
            await client.aclose()

    async def list_ai_providers(self, *, offset: int, limit: int) -> AIProviderPage:
        items = tuple(self._provider_view(binding) for binding in self._bindings.values())
        return AIProviderPage(
            items=items[offset : offset + limit],
            offset=offset,
            limit=limit,
            total=len(items),
        )

    async def get_configured_ai(self) -> ConfiguredAIRuntimeView:
        binding = self._require_binding()
        secret_store = self._secret_store
        if secret_store is None:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
        config = binding.config
        alternatives = tuple(
            self._runtime_provider_view(alternative)
            for alternative in self._bindings.values()
            if alternative.config.provider_id != config.provider_id
        )
        return ConfiguredAIRuntimeView(
            provider_id=config.provider_id,
            display_name=config.display_name,
            base_url=config.base_url,
            model=config.model,
            configured=secret_store.status(config.secret_ref).configured,
            enabled=config.enabled,
            max_input_chars=config.max_input_chars,
            max_output_tokens=config.max_output_tokens,
            revision=0,
            alternative_providers=alternatives or None,
        )

    def bind_research_imports(self, service):
        self._research_imports = service

    async def submit_plan_extraction(
        self,
        *,
        command: PlanExtractionCommand,
        context: MutationContext,
    ) -> OperationReceipt:
        binding = self._require_binding(command.provider_id)
        if command.expected_revision != 0:
            raise ApiError(ApiErrorCode.CONFLICT)
        request_hash = _extraction_request_hash(command)
        replay = self._receipts.get(context.idempotency_key)
        if replay is not None:
            previous_hash, previous_receipt = replay
            if previous_hash != request_hash:
                raise ApiError(ApiErrorCode.CONFLICT)
            return previous_receipt
        if len(self._operations) >= _MAX_RETAINED_OPERATIONS:
            raise ApiError(ApiErrorCode.RATE_LIMITED, retry_after_seconds=60)

        new = True
        if command.research_import_id is not None:
            if self._research_imports is None:
                raise ApiError(ApiErrorCode.CONFLICT)
            identity, timestamp, new = await asyncio.to_thread(
                checked_import, self._research_imports.submit, context.idempotency_key,
                context.request_id, command.research_import_id, command.provider_id,
                command.source_text,
            )
            operation_id = UUID(identity)
            submitted_at = _local_time(timestamp)
        else:
            operation_id = uuid4()
            submitted_at = _now()
        receipt = OperationReceipt(
            operation_id=operation_id,
            kind=OperationKind.PLAN_EXTRACTION,
            status="QUEUED",
            submitted_at=submitted_at,
        )
        if not new:
            return receipt
        self._operations[operation_id] = PlanExtractionView(
            id=operation_id,
            provider_id=binding.config.provider_id,
            status=PlanExtractionOperationStatus.QUEUED,
            submitted_at=submitted_at,
        )
        self._receipts[context.idempotency_key] = (request_hash, receipt)
        task = asyncio.create_task(
            self._run_extraction(
                operation_id=operation_id,
                source_text=command.source_text,
                research_import_id=command.research_import_id,
            )
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return receipt

    async def get_plan_extraction(self, *, operation_id: str) -> PlanExtractionView | None:
        try:
            identity = UUID(operation_id)
        except ValueError:
            return None
        existing = self._operations.get(identity)
        if existing is not None or self._research_imports is None:
            return existing
        stored = await asyncio.to_thread(checked_import, self._research_imports.read, identity)
        if stored is None:
            return None
        job, result = stored
        submitted_at = _local_time(job.created_at)
        started_at = _local_time(job.started_at) if job.started_at else None
        completed_at = _local_time(job.finished_at) if job.finished_at else None
        if result is not None:
            return _completed_extraction_view(
                result=result, submitted_at=submitted_at,
                started_at=started_at, completed_at=completed_at,
            )
        return PlanExtractionView(
            id=identity, provider_id=UUID(job.provider_id),
            status=PlanExtractionOperationStatus(
                job.status if job.status in {"QUEUED", "RUNNING"} else "CANCELLED"
            ),
            submitted_at=submitted_at, started_at=started_at, completed_at=completed_at,
        )

    def backtest_extractor(self, provider_id: UUID | None = None) -> PreparationExtractor:
        """Capture immutable settings; each owned call creates and closes its own transport."""
        binding = self._require_binding(provider_id)
        secret_store = self._secret_store
        factory = self._client_factory
        slots = self._extraction_slots
        config = binding.config.model_copy(update={"max_retries": 0,
            "max_output_tokens": self._settings.backtest_max_output_tokens,
            "timeout_seconds": self._settings.backtest_timeout_seconds})

        def call(
            identity, source, token, *, context: PlanUpdateContext | None = None,
            feedback=(), repair_context=None,
        ):
            with self._priority_lock:
                self._owned_waiters += 1
            try:
                while not slots.acquire(timeout=0.05):
                    if token.cancelled:
                        return None
            finally:
                with self._priority_lock:
                    self._owned_waiters -= 1
            try:
                if token.cancelled:
                    return None
                if self._client is None or self._secret_store is not secret_store:
                    raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)

                async def extract():
                    client = factory()
                    if not isinstance(client, httpx.AsyncClient):
                        raise TypeError("client_factory must return an httpx.AsyncClient")
                    async with client:
                        provider = OpenAICompatibleProvider(
                            client=client, secret_store=secret_store, profile=binding.profile,
                        )
                        if context is not None:
                            return await extract_plan_update(
                                request_id=identity, source=source, context=context,
                                config=config, provider=provider, compact=True,
                                feedback=feedback,
                                repair_context=repair_context,
                            )
                        return await extract_loop_plan(
                            request_id=identity, source=source, config=config, provider=provider,
                            compact=True,
                            feedback=feedback,
                            repair_context=repair_context,
                        )

                return asyncio.run(extract())
            finally:
                slots.release()

        return PreparationExtractor(call, max_retries=binding.config.max_retries, max_repairs=2)

    def research_bindings(self) -> tuple[ConfiguredAIProviderBinding, ...]:
        """Reject dispatch on configuration drift until the owning app restarts."""
        if self._client is None or not self._bindings:
            return ()
        try:
            current = load_application_config(self._config_path)
        except (OSError, ValueError, YAMLError):
            return ()
        if current.ai != self._settings or current.research != self._research_settings:
            return ()
        return tuple(self._bindings.values())

    @asynccontextmanager
    async def research_slot(self):
        """Share the single transport slot. Existing interactive and owned work goes first."""
        while True:
            queued = any(
                item.status == PlanExtractionOperationStatus.QUEUED
                for item in self._operations.values()
            )
            with self._priority_lock:
                if not queued and not self._owned_waiters and self._extraction_slots.acquire(False):
                    break
            await asyncio.sleep(0.01)
        try:
            yield
        finally:
            self._extraction_slots.release()

    @asynccontextmanager
    async def _extraction_slot(self):
        # The existing capacity of one is shared across the ordinary and owned event loops.
        while not self._extraction_slots.acquire(blocking=False):
            await asyncio.sleep(0.01)
        try:
            yield
        finally:
            self._extraction_slots.release()

    async def _run_extraction(
        self, *, operation_id: UUID, source_text: str, research_import_id: UUID | None = None
    ) -> None:
        queued = self._operations[operation_id]
        try:
            async with self._extraction_slot():
                started_at = _now()
                self._operations[operation_id] = PlanExtractionView(
                    id=operation_id,
                    provider_id=queued.provider_id,
                    status=PlanExtractionOperationStatus.RUNNING,
                    submitted_at=queued.submitted_at,
                    started_at=started_at,
                )
                binding = self._require_binding(queued.provider_id)
                config = binding.config
                if research_import_id is not None:
                    await asyncio.to_thread(
                        self._research_imports.start, operation_id, research_import_id, source_text
                    )
                    config = config.model_copy(update={"max_retries": 0})
                result = await extract_plan(
                    request_id=operation_id,
                    source_text=source_text,
                    config=config,
                    provider=binding.provider,
                )
                completed_at = _now()
                if result.status is PlanExtractionStatus.SUCCEEDED:
                    review_store = self._review_store
                    if review_store is None:
                        raise RuntimeError("plan extraction review store is unavailable")
                    await review_store.record_plan_extraction(result)
                diagnostic_status = None
                if self._diagnostic_path is not None:
                    try:
                        await asyncio.to_thread(
                            append_extraction_diagnostic,
                            self._diagnostic_path,
                            result=result,
                            configured_model=binding.config.model,
                            completed_at=completed_at,
                        )
                    except OSError, ValueError:
                        self._diagnostic_sink_available = False
                        diagnostic_status = "WRITE_FAILED"
                    else:
                        self._diagnostic_sink_available = True
                        diagnostic_status = "RECORDED"
                completed_view = _completed_extraction_view(
                    result=result,
                    submitted_at=queued.submitted_at,
                    started_at=started_at,
                    completed_at=completed_at,
                    diagnostic_status=diagnostic_status,
                )
                self._operations[operation_id] = completed_view
        except asyncio.CancelledError:
            current = self._operations[operation_id]
            self._operations[operation_id] = PlanExtractionView(
                id=operation_id,
                provider_id=queued.provider_id,
                status=PlanExtractionOperationStatus.CANCELLED,
                submitted_at=queued.submitted_at,
                started_at=current.started_at,
                completed_at=_now(),
            )
            raise
        except Exception:
            current = self._operations[operation_id]
            self._operations[operation_id] = PlanExtractionView(
                id=operation_id,
                provider_id=queued.provider_id,
                status=PlanExtractionOperationStatus.PROVIDER_ERROR,
                submitted_at=queued.submitted_at,
                started_at=current.started_at or _now(),
                completed_at=_now(),
            )
        finally:
            if (
                research_import_id is not None
                and self._operations[operation_id].status != PlanExtractionOperationStatus.SUCCEEDED
            ):
                await asyncio.to_thread(self._research_imports.fail, operation_id)

    def _provider_view(self, binding: ConfiguredAIProviderBinding) -> AIProviderView:
        configured_at = self._configured_at
        secret_store = self._secret_store
        if configured_at is None or secret_store is None:
            raise RuntimeError("configured AI Web lifecycle is not started")
        config = binding.config
        status = secret_store.status(config.secret_ref)
        return AIProviderView(
            config=AIProviderConfiguration(
                provider_id=config.provider_id,
                display_name=config.display_name,
                provider_type=config.provider_type,
                base_url=config.base_url,
                model=config.model,
                secret_reference=SecretReferenceView(
                    key=config.secret_ref.key,
                ),
                timeout_seconds=config.timeout_seconds,
                max_retries=config.max_retries,
                max_input_chars=config.max_input_chars,
                max_output_tokens=config.max_output_tokens,
                temperature=config.temperature,
                prompt_version=config.prompt_version,
                allow_redirects=False,
                enabled=config.enabled,
            ),
            secret_status=SecretStatusView(
                configured=status.configured,
                source=status.source,
                masked_value=status.masked_value,
                generation=status.generation,
            ),
            revision=0,
            created_at=configured_at,
            updated_at=configured_at,
        )

    def _runtime_provider_view(
        self,
        binding: ConfiguredAIProviderBinding,
    ) -> ConfiguredAIProviderRuntimeView:
        secret_store = self._secret_store
        if secret_store is None:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
        config = binding.config
        return ConfiguredAIProviderRuntimeView(
            provider_id=config.provider_id,
            display_name=config.display_name,
            base_url=config.base_url,
            model=config.model,
            configured=secret_store.status(config.secret_ref).configured,
            enabled=config.enabled,
            max_input_chars=config.max_input_chars,
            max_output_tokens=config.max_output_tokens,
            revision=0,
        )

    def _require_binding(
        self,
        provider_id: UUID | None = None,
    ) -> ConfiguredAIProviderBinding:
        if self._client is None:
            raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
        binding = self._binding if provider_id is None else self._bindings.get(provider_id)
        if binding is None:
            error_code = (
                ApiErrorCode.SERVICE_UNAVAILABLE if provider_id is None else ApiErrorCode.NOT_FOUND
            )
            raise ApiError(error_code)
        return binding


def _default_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(30),
        trust_env=False,
    )


def _completed_extraction_view(
    *,
    result: PlanExtractionResult,
    submitted_at: datetime,
    started_at: datetime,
    completed_at: datetime,
    diagnostic_status: str | None = None,
) -> PlanExtractionView:
    status = PlanExtractionOperationStatus(result.status.value)
    if result.status is not PlanExtractionStatus.SUCCEEDED:
        return PlanExtractionView(
            id=result.request_id,
            provider_id=result.provider_id,
            status=status,
            submitted_at=submitted_at,
            started_at=started_at,
            completed_at=completed_at,
            validation_issues=result.validation_issues,
            diagnostic_status=diagnostic_status,
        )
    usage = None
    if result.usage is not None:
        usage = AIUsageView(
            prompt_tokens=result.usage.prompt_tokens,
            completion_tokens=result.usage.completion_tokens,
            total_tokens=result.usage.total_tokens,
        )
    from trade_plan_monitor.ai.plan_extraction import CurrentPlanExtractionResult

    if isinstance(result, CurrentPlanExtractionResult):
        from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json

        return PlanExtractionView(
            id=result.request_id,
            provider_id=result.provider_id,
            status=status,
            submitted_at=submitted_at,
            started_at=started_at,
            completed_at=completed_at,
            source_text_sha256=result.source_text_sha256,
            model=result.model,
            prompt_version=result.prompt_version,
            draft_plan_json=daily_draft_json(result.draft),
            daily_mapping=result.daily_mapping,
            assumptions=result.assumptions,
            warnings=result.warnings,
            validation_issues=result.validation_issues,
            usage=usage,
            diagnostic_status=diagnostic_status,
            source_coverage=_extraction_source_summary(result),
        )
    return PlanExtractionView(
        id=result.request_id,
        provider_id=result.provider_id,
        status=status,
        submitted_at=submitted_at,
        started_at=started_at,
        completed_at=completed_at,
        source_text_sha256=result.source_text_sha256,
        model=result.model,
        prompt_version=result.prompt_version,
        draft_plan_json=(
            dump_explicit_plan_draft_json(result.draft)
            if isinstance(result.draft, ExplicitPlanDraft)
            else dump_plan_json(result.draft)
        ),
        mapping=(None if result.mapping is None else PlanMappingView.from_domain(result.mapping)),
        evidence=result.evidence,
        assumptions=result.assumptions,
        warnings=result.warnings,
        unmapped_text=result.unmapped_text,
        validation_issues=result.validation_issues,
        usage=usage,
        diagnostic_status=diagnostic_status,
    )


def _extraction_source_summary(result) -> SourceCoverageSummaryView:
    """Project captured source evidence without inventing a saved review or preimage.

    The extractor owns the assessment. This display boundary can check its exact
    correspondence, but has no original source with which to manufacture a proof.
    """
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment, NormalizationTrace
    from trade_plan_monitor.domain.daily_hash import daily_hash
    from trade_plan_monitor.domain.daily_plan_validation import (
        daily_draft_content_sha256,
        daily_draft_sha256,
    )

    mapping = result.daily_mapping.model_dump(mode="json")
    content_hash = daily_draft_content_sha256(result.draft)
    mapping_hash = daily_hash("source-coverage-mapping-v1", mapping)
    assessment, trace, reason = None, None, "SOURCE_COVERAGE_REQUIRED"
    captured = result.coverage
    try:
        # A rejected policy normalization is still observed input. Show its
        # actual changes independently of whether coverage accepted its meaning.
        if result.normalization_trace is not None:
            trace = NormalizationTrace.model_validate_json(
                result.normalization_trace.model_dump_json())
            if (trace.source_hash, trace.after_hash) != (
                result.source_text_sha256, daily_hash("source-normalization-candidate-v1",
                                                      result.draft.model_dump(mode="json")),
            ):
                raise ValueError("captured normalization differs from candidate")
        if captured is not None:
            captured = CoverageAssessment.model_validate_json(captured.model_dump_json())
            if (captured.source_hash, captured.content_hash, captured.mapping_hash) != (
                result.source_text_sha256, content_hash, mapping_hash,
            ):
                raise ValueError("captured source evidence differs from candidate")
            if captured.normalization_hash is not None:
                if trace is None:
                    reason = "SOURCE_COVERAGE_REQUIRED"
                else:
                    if trace.evidence_hash != captured.normalization_hash:
                        raise ValueError("accepted normalization differs from captured input")
                    assessment = captured
            else:
                assessment = captured
    except (ValueError, TypeError, RecursionError):
        assessment, trace, reason = None, None, "SOURCE_COVERAGE_STALE"
    complete = assessment is not None and assessment.coverage_complete
    if assessment is not None:
        reason = None if complete else "SOURCE_COVERAGE_REQUIRED"
    counts = (0 if assessment is None else len(assessment.obligations),
              0 if assessment is None else len(assessment.issues),
              0 if trace is None else len(trace.changes))
    return SourceCoverageSummaryView(
        status="UNKNOWN" if assessment is None else assessment.status,
        authority_granted=False, coverage_complete=bool(complete), current_review_bound=False,
        can_confirm_review=False,
        review_state="UNCONFIRMED" if complete else "UNKNOWN" if assessment is None
        else "NEEDS_REVIEW", reason=reason,
        source_hash=result.source_text_sha256, candidate_plan_hash=daily_draft_sha256(result.draft),
        content_hash=content_hash, mapping_hash=None if assessment is None else mapping_hash,
        rules_version=None if assessment is None else assessment.rules_version,
        coverage_evidence_hash=None if assessment is None else assessment.evidence_hash,
        coverage_revision=None, coverage_bundle_hash=None,
        normalization_hash=None if assessment is None else assessment.normalization_hash,
        original_review_evidence_hash=daily_hash("daily-plan-review-evidence-v1", mapping),
        review_id=None, review_revision=0, coverage_review_receipt_hash=None,
        origin=None if assessment is None else assessment.origin,
        automatic_fidelity_verified=bool(assessment and assessment.automatic_fidelity_verified
                                        and trace is not None),
        obligation_count=counts[0], issue_count=counts[1], normalization_change_count=counts[2],
        total_rows=sum(counts))


def _extraction_request_hash(command: PlanExtractionCommand) -> str:
    payload = json.dumps(
        {
            "expectedRevision": command.expected_revision,
            "kind": OperationKind.PLAN_EXTRACTION.value,
            "providerId": str(command.provider_id),
            "sourceText": command.source_text,
            **({"researchImportId": str(command.research_import_id)}
               if command.research_import_id else {}),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _local_time(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(_SHANGHAI)


def _now() -> datetime:
    return datetime.now(_SHANGHAI)


__all__ = ["ConfiguredAIWebLifecycle"]
