"""Bounded parsing and validation for untrusted AI plan output.

JSON is preflighted with Python's duplicate-key and non-finite hooks, then validated
through Pydantic's JSON-aware strict model path:
https://docs.python.org/3.14/library/json.html
https://docs.pydantic.dev/latest/concepts/json/
"""

from __future__ import annotations

import json
from collections.abc import Callable
from hashlib import sha256
from typing import TYPE_CHECKING, Final
from uuid import UUID

from pydantic import BaseModel, ValidationError

from trade_plan_monitor.ai.ai_treatment_guards import trade_touch_required
from trade_plan_monitor.ai.models import (
    DIAGNOSTIC_SCHEMA_FIELDS,
    AIProviderConfig,
    AIUsageSnapshot,
    ExtractionDiagnostic,
    PlanExtractionResult,
    PlanExtractionStatus,
)
from trade_plan_monitor.ai.official_close_wire import FullExitTargetMismatch
from trade_plan_monitor.ai.plan_extraction import (
    BuySuspensionPlanExtractionOutput,
    BuySuspensionPlanExtractionResult,
    CurrentPlanExtractionOutput,
)
from trade_plan_monitor.ai.prompts import (
    BUY_SUSPENSION_PROMPT_VERSION,
    PLAN_EXTRACTION_PROMPT_V14,
    PLAN_EXTRACTION_PROMPT_VERSION,
    build_plan_extraction_prompt,
)
from trade_plan_monitor.ai.provider import (
    AIProvider,
    AIProviderError,
    PlanExtractionRequest,
    RawAIResponse,
)
from trade_plan_monitor.ai.review import MappingValidationError, server_source_clauses
from trade_plan_monitor.domain.plan_validation import (
    ValidationIssue,
    ValidationSeverity,
)
from trade_plan_monitor.domain.unified_plan_models import DailyBuyLifecycle

if TYPE_CHECKING:
    from trade_plan_monitor.ai.source_close_plan import DeclaredPosition
    from trade_plan_monitor.backtest.preparation_models import PreparationSource
    from trade_plan_monitor.state.source_coverage_values import CoverageInputs

MAX_EXTRACTION_OUTPUT_BYTES: Final = 1_048_576
MAX_EXTRACTION_JSON_NODES: Final = 10_000
MAX_EXTRACTION_JSON_DEPTH: Final = 64


class _UntrustedOutputError(ValueError):
    """Internal closed category; never carry untrusted content across the boundary."""

    def __init__(self, category: str) -> None:
        self.category = category
        super().__init__(category)


class _ShareMismatch(ValueError):
    """User-visible comparisons; the diagnostic log only gets a fixed category."""

    def __init__(self, issues: tuple[ValidationIssue, ...]):
        self.issues = issues
        super().__init__("Share counts differ from source")


_POSITION_LABELS = {
    "max_qty": "持仓上限", "current_qty": "当前持仓",
    "core_qty": "核心仓", "tactical_qty": "机动仓",
}


def _check_source_shares(
    parsed: object, stated: DeclaredPosition, *, compact: bool,
) -> None:
    """Report all differences before lot-size and allocation constraints hide them."""
    if not isinstance(parsed, dict):
        return
    if compact:
        if parsed.get("format") != "official-close-v1":
            return
        reported = parsed
    else:
        draft = parsed.get("draft")
        if not isinstance(draft, dict) or not isinstance(position := draft.get("position"), dict):
            return
        limit = position.get("limit") if draft.get("schema_version") == 9 else position
        # The general wire has no separate current total. Never label a sum as model output.
        reported = {
            "max_qty": limit.get("max_qty") if isinstance(limit, dict) else None,
            "core_qty": position.get("core_target_qty"),
            "tactical_qty": position.get("tactical_target_qty"),
        }
    issues = []
    for field, expected in stated.quantities().items():
        actual = reported.get(field)
        # Malformed fields are handled by the existing strict schema. Never echo arbitrary text.
        if type(actual) is int and 0 <= actual <= 9_007_199_254_740_991 and actual != expected:
            issues.append(_blocking_error(
                "AI_POSITION_QTY_MISMATCH", "position." + field,
                f"{_POSITION_LABELS[field]}不一致。原文 {expected} 股，AI 提取 {actual} 股。",
            ))
    if issues:
        raise _ShareMismatch(tuple(issues))


async def extract_plan(
    *,
    request_id: UUID,
    source_text: str,
    config: AIProviderConfig,
    provider: AIProvider,
) -> PlanExtractionResult:
    """Extract one review-only draft without persistence or activation side effects."""

    suspension = config.prompt_version == BUY_SUSPENSION_PROMPT_VERSION
    if not suspension and config.prompt_version != PLAN_EXTRACTION_PROMPT_V14:
        config = config.model_copy(update={"prompt_version": PLAN_EXTRACTION_PROMPT_VERSION})
    prompt = build_plan_extraction_prompt(
        source_text,
        prompt_version=config.prompt_version,
    )
    if config.prompt_version == PLAN_EXTRACTION_PROMPT_V14:
        clauses = server_source_clauses(source_text)
        for index, clause in enumerate(clauses):
            following = clauses[index + 1].excerpt if index + 1 < len(clauses) else ""
            if trade_touch_required(clause.excerpt, following):
                return _failure_result(
                    request_id=request_id, config=config,
                    source_text_sha256=sha256(source_text.encode("utf-8")).hexdigest(),
                    status=PlanExtractionStatus.INVALID_OUTPUT,
                    issue_code="AI_TRADE_TOUCH_UNAVAILABLE",
                    issue_path=f"source.{clause.clause_id}[{clause.start}-{clause.end}]",
                    issue_message="Trade-level price data is unavailable for this condition.",
                    stage="request", reason="MAPPING", diagnostic_path="source_text",
                )
    result = await _extract_output(
        request_id=request_id,
        source_text=source_text,
        config=config,
        provider=provider,
        prompt=prompt,
        output_model=(BuySuspensionPlanExtractionOutput
                      if suspension else CurrentPlanExtractionOutput),
    )
    if isinstance(result, PlanExtractionResult):
        return result
    output, raw = result
    return _review_current_output(output, source_text, request_id, config, raw)


async def _extract_schema10_initial_capture(
    *,
    request_id: UUID,
    source: PreparationSource,
    config: AIProviderConfig,
    provider: AIProvider,
    retain_raw: Callable[[RawAIResponse], None],
) -> tuple[PlanExtractionResult, CoverageInputs | None]:
    """Capture one initial v13 derivation for later independent verification."""
    from trade_plan_monitor.ai.source_derivation import DerivationStage, SourceDerivationEvidence
    from trade_plan_monitor.backtest.preparation_models import PreparationSource
    from trade_plan_monitor.domain.daily_hash import canonical
    from trade_plan_monitor.state.source_coverage_values import CoverageInputs

    if config.prompt_version != BUY_SUSPENSION_PROMPT_VERSION or config.max_retries != 0:
        raise ValueError("Schema10 initial capture requires v13 and zero retries")
    if type(source) is not PreparationSource:
        raise TypeError("Schema10 initial capture requires a PreparationSource")
    if not callable(retain_raw):
        raise TypeError("Schema10 initial capture requires a raw response callback")
    source = PreparationSource.model_validate_json(source.model_dump_json())
    result = await _extract_output(
        request_id=request_id,
        source_text=source.text,
        config=config,
        provider=provider,
        prompt=build_plan_extraction_prompt(source.text, prompt_version=config.prompt_version),
        output_model=BuySuspensionPlanExtractionOutput,
        retain_raw=retain_raw,
    )
    if isinstance(result, PlanExtractionResult):
        return result, None

    output, raw = result
    if raw.attempts != 1:
        raise ValueError("Schema10 initial capture requires exactly one reported attempt")
    stage = DerivationStage.build(
        phase="SOURCE_NORMALIZED", output_json=canonical(output.model_dump(mode="json")),
    )
    reviewed = _review_current_output(output, source.text, request_id, config, raw)
    if (
        not isinstance(reviewed, BuySuspensionPlanExtractionResult)
        or reviewed.normalization_trace is None
    ):
        return reviewed, None

    derivation = SourceDerivationEvidence.build(
        kind="FULL_DRAFT", source_hash=source.source_hash, raw_json=raw.content,
        context_json=None, base_hash=None, stages=(stage,),
    )
    return reviewed, CoverageInputs.build(
        source_hash=source.source_hash, source_binding_hash=source.binding_hash,
        initial_coverage=reviewed.coverage, normalization=reviewed.normalization_trace,
        derivation=derivation,
    )


async def _extract_output[OutputT: BaseModel](
    *,
    request_id: UUID,
    source_text: str,
    config: AIProviderConfig,
    provider: AIProvider,
    prompt: str,
    output_model: type[OutputT],
    retain_raw: Callable[[RawAIResponse], None] | None = None,
) -> tuple[OutputT, RawAIResponse] | PlanExtractionResult:
    """Shared transport, envelope and bounded parsing boundary for private adapters."""

    source_text_bytes: bytes | None = None
    try:
        source_text_bytes = source_text.encode("utf-8")
    except UnicodeEncodeError:
        pass
    if source_text_bytes is None:
        raise ValueError("source_text must be valid UTF-8")
    source_text_sha256 = sha256(source_text_bytes).hexdigest()
    try:
        request = PlanExtractionRequest(
            request_id=request_id,
            config=config,
            prompt=prompt,
        )
    except ValidationError:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_INPUT_TOO_LARGE",
            issue_path="source_text",
            issue_message="The source text and extraction schema exceed the input limit.",
            stage="request",
            reason="INPUT_LIMIT",
        )

    try:
        raw = await provider.extract_plan(request)
    except AIProviderError as error:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.PROVIDER_ERROR,
            issue_code="AI_PROVIDER_ERROR",
            issue_path="provider",
            issue_message="AI provider extraction failed.",
            stage="provider",
            reason="PROVIDER_ERROR",
            provider_error_code=error.code.value,
            transient_kind=(
                error.transient_kind.value if error.transient_kind is not None else None
            ),
            attempts=error.attempts,
            timeout_kind=(error.timeout_kind.value if error.timeout_kind is not None else None),
            timeout_elapsed_ms=error.timeout_elapsed_ms,
        )

    if retain_raw is not None:
        retain_raw(raw)

    if raw.request_id != request_id or raw.provider_id != config.provider_id:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="response",
            reason="ENVELOPE_MISMATCH",
        )

    if raw.finish_reason != "stop":
        truncated = raw.finish_reason == "length"
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_TRUNCATED" if truncated else "AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message=(
                "AI output was truncated before completion; no draft was created."
                if truncated
                else "AI output did not satisfy the extraction contract."
            ),
            raw=raw,
            stage="response",
            reason="FINISH_REASON",
        )

    try:
        from trade_plan_monitor.ai.source_a1_daily import (
            daily_entry_declarations,
            execution_open_declaration,
        )
        from trade_plan_monitor.ai.source_buy_lifecycle import (
            buy_lifecycle_declarations,
            declared_buy_lifecycle,
        )
        from trade_plan_monitor.ai.source_confirmation_index import (
            confirmation_index_declarations,
            declared_confirmation_index_gates,
        )
        from trade_plan_monitor.ai.source_route_stop import route_stop_declarations

        current_v14 = config.prompt_version == PLAN_EXTRACTION_PROMPT_V14
        daily_entry = current_v14 and bool(daily_entry_declarations(source_text))
        open_ceiling = execution_open_declaration(source_text) if daily_entry else None
        route_stop = current_v14 and bool(route_stop_declarations(source_text))
        try:
            index_gates = declared_confirmation_index_gates(
                confirmation_index_declarations(source_text),
            ) if current_v14 else {}
            buy_lifecycle = declared_buy_lifecycle(
                buy_lifecycle_declarations(source_text),
            ) if current_v14 else None
        except ValueError:
            raise _UntrustedOutputError("SCHEMA") from None
        if buy_lifecycle is not None and not (daily_entry and route_stop):
            raise _UntrustedOutputError("SCHEMA")
        output = _parse_untrusted_output(
            raw.content, prompt_version=config.prompt_version, output_model=output_model,
            source_text=source_text,
            route_stop=route_stop,
            daily_entry=daily_entry,
            execution_open_max_fen=None if open_ceiling is None else open_ceiling.value,
            confirmation_index_gates=index_gates,
            buy_lifecycle=buy_lifecycle,
        )
    except _ShareMismatch as error:
        first = error.issues[0]
        return _failure_result(
            request_id=request_id, config=config, source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT, issue_path=first.path,
            issue_code=first.code, issue_message=first.message, additional_issues=error.issues[1:],
            raw=raw, stage="mapping", reason="MAPPING", diagnostic_path="draft",
        )
    except FullExitTargetMismatch as error:
        return _failure_result(
            request_id=request_id, config=config, source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT, issue_path=error.path,
            issue_code="AI_FULL_EXIT_TARGET_MISMATCH",
            issue_message="Selling all holdings requires both retained targets to be zero.",
            raw=raw, stage="mapping", reason="MAPPING", diagnostic_path="draft",
        )
    except _UntrustedOutputError as error:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="json",
            reason=error.category,
        )
    except json.JSONDecodeError:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="json",
            reason="JSON_SYNTAX",
        )
    except ValidationError as error:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="schema",
            reason="SCHEMA",
            diagnostic_path=_safe_schema_path(error),
            schema_error_type=_safe_schema_error_type(error),
        )
    except UnicodeError:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="json",
            reason="JSON_ENCODING",
        )
    except RecursionError:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="json",
            reason="JSON_RECURSION",
        )
    except ValueError:
        return _failure_result(
            request_id=request_id,
            config=config,
            source_text_sha256=source_text_sha256,
            status=PlanExtractionStatus.INVALID_OUTPUT,
            issue_code="AI_OUTPUT_INVALID",
            issue_path="draft",
            issue_message="AI output did not satisfy the extraction contract.",
            raw=raw,
            stage="json",
            reason="JSON_OTHER",
        )

    return output, raw


def _review_current_output(output, source_text, request_id, config, raw):
    source_text_sha256 = sha256(source_text.encode("utf-8")).hexdigest()
    from trade_plan_monitor.ai.plan_extraction import (
        CurrentPlanExtractionOutput,
        CurrentPlanExtractionResult,
    )

    if isinstance(output, CurrentPlanExtractionOutput):
        try:
            snapshot = output.review(
                source_text,
                normalize_v14_core_scope=config.prompt_version == PLAN_EXTRACTION_PROMPT_V14,
            )
        except (TypeError, ValueError, RecursionError) as error:
            return _failure_result(
                request_id=request_id,
                config=config,
                source_text_sha256=source_text_sha256,
                status=PlanExtractionStatus.INVALID_OUTPUT,
                issue_code="AI_FIELD_EVIDENCE_INVALID",
                issue_path="mapping",
                issue_message="Plan source mapping is invalid.",
                raw=raw,
                stage="mapping",
                reason="MAPPING",
                diagnostic_path=error.path
                if isinstance(error, MappingValidationError)
                else "mapping",
            )
        from trade_plan_monitor.ai.source_coverage import assess_source_coverage
        from trade_plan_monitor.ai.source_normalization import capture_normalization

        trace = None
        if output._source_preimage_json is not None:
            try:
                trace = capture_normalization(json.loads(output._source_preimage_json),
                    output.draft.model_dump(mode="json"), source_text)
            except (ValueError, TypeError, RecursionError):
                pass  # Missing complete evidence remains an explicit coverage blocker.
        coverage = assess_source_coverage(output.draft, snapshot.mapping, source_text,
            normalization=trace, origin="AI_NEW")
        validation_issues = tuple(
            _blocking_warning(i.code, i.path, i.reason) for i in snapshot.issues
        )
        known = {(i.code, i.path, i.message) for i in validation_issues}
        validation_issues += tuple(_blocking_warning(i.code, i.path, i.message)
            for i in coverage.issues if (i.code, i.path, i.message) not in known)
        result_model = (BuySuspensionPlanExtractionResult
                        if isinstance(output, BuySuspensionPlanExtractionOutput)
                        else CurrentPlanExtractionResult)
        return result_model(
            request_id=request_id,
            provider_id=raw.provider_id,
            model=config.model,
            prompt_version=config.prompt_version,
            source_text_sha256=source_text_sha256,
            draft=output.draft,
            daily_mapping=snapshot.mapping,
            assumptions=output.assumptions,
            warnings=output.warnings,
            validation_issues=validation_issues,
            coverage=coverage,
            normalization_trace=trace,
            usage=_usage_snapshot(raw),
            diagnostic=_diagnostic(
                stage="completed", reason="NONE", raw=raw, configured_model=config.model
            ),
            status=PlanExtractionStatus.SUCCEEDED,
        )


def _parse_untrusted_output[OutputT: BaseModel](
    content: str,
    *,
    prompt_version: str,
    source_text: str | None = None,
    output_model: type[OutputT] = CurrentPlanExtractionOutput,
    route_stop: bool = False,
    daily_entry: bool = False,
    execution_open_max_fen: int | None = None,
    confirmation_index_gates=None,
    buy_lifecycle: DailyBuyLifecycle | None = None,
) -> OutputT:
    if len(content.encode("utf-8")) > MAX_EXTRACTION_OUTPUT_BYTES:
        raise _UntrustedOutputError("JSON_BUDGET")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise _UntrustedOutputError("JSON_DUPLICATE_KEY")
            result[key] = value
        return result

    def reject_non_finite(value: str) -> None:
        raise _UntrustedOutputError("JSON_NON_FINITE")

    parsed = json.loads(
        content,
        object_pairs_hook=reject_duplicates,
        parse_constant=reject_non_finite,
    )
    _enforce_json_budget(parsed)
    close_proof = None
    ordinary_source = False
    if (source_text is not None and prompt_version == PLAN_EXTRACTION_PROMPT_V14
            and output_model is CurrentPlanExtractionOutput):
        from trade_plan_monitor.ai.source_close_plan import close_plan_proof, declared_position
        from trade_plan_monitor.ai.source_ordinary_plan import (
            declares_ordinary_plan,
            ordinary_plan_id,
        )

        ordinary_source = declares_ordinary_plan(source_text)
        if ordinary_source and isinstance(parsed, dict) and isinstance(parsed.get("draft"), dict):
            parsed["draft"]["plan_id"] = ordinary_plan_id(source_text)
        close_proof = close_plan_proof(source_text)
        stated = close_proof.position if close_proof else declared_position(source_text)
        if stated is not None:
            _check_source_shares(parsed, stated, compact=close_proof is not None)
        if close_proof is not None:
            from trade_plan_monitor.ai.official_close_wire import expand_close_answer

            try:
                parsed = expand_close_answer(content, source_text, close_proof)
            except (ValidationError, FullExitTargetMismatch):
                raise
            except ValueError:
                raise _UntrustedOutputError("SCHEMA") from None
            _enforce_json_budget(parsed)
    normalized = json.dumps(
        parsed,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    output = output_model.model_validate_json(normalized)
    target = getattr(output, "root", output)
    draft = getattr(target, "draft", None)
    if ordinary_source:
        from trade_plan_monitor.ai.source_ordinary_plan import matches_ordinary_plan

        if not matches_ordinary_plan(draft, source_text) or draft.version != 1:
            raise _UntrustedOutputError("SCHEMA")
    elif close_proof is None and (
        getattr(getattr(draft, "activation", None), "mode", None) == "FROM_TRADING_DAY"
        or any(getattr(branch, "execution_window", None) is not None
               for branch in getattr(draft, "risk_branches", ()))
    ):
        raise _UntrustedOutputError("SCHEMA")
    if (not route_stop or prompt_version != PLAN_EXTRACTION_PROMPT_V14) and any(
        getattr(branch, "route_stop", None) is not None
        for branch in getattr(draft, "risk_branches", ())
    ):
        raise _UntrustedOutputError("SCHEMA")
    ordinary = getattr(draft, "ordinary_rules", ())
    opening_ceiling = getattr(ordinary[0], "execution_open_max_fen", None) if ordinary else None
    allowed_ceiling = (execution_open_max_fen
                       if daily_entry and prompt_version == PLAN_EXTRACTION_PROMPT_V14 else None)
    if not ordinary_source and opening_ceiling != allowed_ceiling:
        raise _UntrustedOutputError("SCHEMA")
    from trade_plan_monitor.domain.unified_plan_models import configured_confirmation_index_gates

    allowed_index_gates = (confirmation_index_gates or {}
                           if prompt_version == PLAN_EXTRACTION_PROMPT_V14 else {})
    if configured_confirmation_index_gates(draft) != allowed_index_gates:
        raise _UntrustedOutputError("SCHEMA")
    allowed_lifecycle = buy_lifecycle if prompt_version == PLAN_EXTRACTION_PROMPT_V14 else None
    if getattr(draft, "buy_lifecycle", None) != allowed_lifecycle:
        raise _UntrustedOutputError("SCHEMA")
    if not daily_entry or prompt_version != PLAN_EXTRACTION_PROMPT_V14:
        from trade_plan_monitor.domain.unified_plan_models import (
            DAILY_ENTRY_ROUTE_TYPES,
            plan_condition_leaves,
        )
        from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

        if isinstance(draft, UnifiedPlanDraft) and any(
            getattr(leaf, "type", None) in DAILY_ENTRY_ROUTE_TYPES
            for leaf in plan_condition_leaves(draft)
        ):
            raise _UntrustedOutputError("SCHEMA")
    if hasattr(target, "_source_preimage_json") and isinstance(parsed, dict):
        original_draft = parsed.get("draft")
        if isinstance(original_draft, dict):
            from trade_plan_monitor.domain.daily_hash import canonical

            target._source_preimage_json = canonical(original_draft)
    return output


def _enforce_json_budget(value: object) -> None:
    stack: list[tuple[object, int]] = [(value, 1)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if nodes > MAX_EXTRACTION_JSON_NODES:
            raise _UntrustedOutputError("JSON_BUDGET")
        if depth > MAX_EXTRACTION_JSON_DEPTH:
            raise _UntrustedOutputError("JSON_BUDGET")
        if isinstance(item, dict):
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)


def _usage_snapshot(raw: RawAIResponse) -> AIUsageSnapshot | None:
    if raw.usage is None:
        return None
    return AIUsageSnapshot(
        prompt_tokens=raw.usage.prompt_tokens,
        completion_tokens=raw.usage.completion_tokens,
        total_tokens=raw.usage.total_tokens,
    )


def _blocking_error(code: str, path: str, message: str) -> ValidationIssue:
    return ValidationIssue(
        code=code,
        path=path,
        severity=ValidationSeverity.ERROR,
        message=message,
        activation_blocking=True,
    )


def _blocking_warning(code: str, path: str, message: str) -> ValidationIssue:
    return ValidationIssue(
        code=code,
        path=path,
        severity=ValidationSeverity.WARNING,
        message=message,
        activation_blocking=True,
    )


def _failure_result(
    *,
    request_id: UUID,
    config: AIProviderConfig,
    source_text_sha256: str,
    status: PlanExtractionStatus,
    issue_code: str,
    issue_path: str,
    issue_message: str,
    additional_issues: tuple[ValidationIssue, ...] = (),
    raw: RawAIResponse | None = None,
    stage: str,
    reason: str,
    provider_error_code: str | None = None,
    transient_kind: str | None = None,
    attempts: int | None = None,
    timeout_kind: str | None = None,
    timeout_elapsed_ms: int | None = None,
    diagnostic_path: str = "unknown",
    schema_error_type: str | None = None,
) -> PlanExtractionResult:
    return PlanExtractionResult(
        request_id=request_id,
        provider_id=config.provider_id,
        model=config.model,
        prompt_version=config.prompt_version,
        source_text_sha256=source_text_sha256,
        draft=None,
        validation_issues=(
            _blocking_error(issue_code, issue_path, issue_message), *additional_issues,
        ),
        usage=_usage_snapshot(raw) if raw is not None else None,
        diagnostic=_diagnostic(
            stage=stage,
            reason=reason,
            path=diagnostic_path,
            provider_error_code=provider_error_code,
            transient_kind=transient_kind,
            schema_error_type=schema_error_type,
            attempts=attempts,
            timeout_kind=timeout_kind,
            timeout_elapsed_ms=timeout_elapsed_ms,
            raw=raw,
            configured_model=config.model,
        ),
        status=status,
    )


_SAFE_PATHS: Final = frozenset(
    {
        "source_text",
        "provider",
        "draft",
        "mapping",
        "mapping_version",
        "source_clauses",
        "field_bindings",
        "evidence",
        "assumptions",
        "warnings",
        "unmapped_text",
    }
)
_SAFE_SCHEMA_ERROR_TYPES: Final = frozenset(
    {
        "missing",
        "extra_forbidden",
        "literal_error",
        "enum",
        "string_pattern_mismatch",
        "string_too_short",
        "string_too_long",
        "int_type",
        "int_parsing",
        "greater_than",
        "greater_than_equal",
        "less_than",
        "less_than_equal",
        "bool_type",
        "model_type",
        "union_tag_invalid",
        "value_error",
        "assertion_error",
        "json_invalid",
        "field_binding_clause_ids_not_unique",
        "field_binding_source_reference_invalid",
        "field_binding_user_supplement_reference_invalid",
        "field_binding_contract_reference_invalid",
        "field_binding_contract_path_forbidden",
        "field_binding_structure_value_invalid",
    }
)


_SAFE_SCHEMA_FIELDS: Final = DIAGNOSTIC_SCHEMA_FIELDS
_SAFE_SCHEMA_VARIANTS: Final = frozenset({"BUY", "SELL", "RISK"})


def _safe_path(value: str) -> str:
    head = value.split(".", 1)[0].split("[", 1)[0]
    return head if head in _SAFE_PATHS else "unknown"


def _safe_schema_path(error: ValidationError) -> str:
    locations = error.errors(include_input=False, include_context=False, include_url=False)
    if not locations or not locations[0]["loc"]:
        return "unknown"
    path = ""
    for segment in locations[0]["loc"][:12]:
        if isinstance(segment, str):
            if segment in _SAFE_SCHEMA_VARIANTS:
                candidate = path + (".variant" if path else "variant")
                if len(candidate) > 160:
                    break
                path = candidate
                continue
            if segment not in _SAFE_SCHEMA_FIELDS:
                candidate = path + (".unknown" if path else "unknown")
                if len(candidate) <= 160:
                    path = candidate
                break
            candidate = path + (f".{segment}" if path else segment)
        elif isinstance(segment, int) and 0 <= segment <= 255:
            candidate = path + f"[{segment}]"
        else:
            candidate = path + (".unknown" if path else "unknown")
            if len(candidate) <= 160:
                path = candidate
            break
        if len(candidate) > 160:
            break
        path = candidate
    return path or "unknown"


def _safe_schema_error_type(error: ValidationError) -> str:
    errors = error.errors(include_input=False, include_context=False, include_url=False)
    if not errors:
        return "other"
    kind = errors[0]["type"]
    return kind if kind in _SAFE_SCHEMA_ERROR_TYPES else "other"


def _diagnostic(
    *,
    stage: str,
    reason: str,
    path: str = "unknown",
    provider_error_code: str | None = None,
    transient_kind: str | None = None,
    schema_error_type: str | None = None,
    attempts: int | None = None,
    timeout_kind: str | None = None,
    timeout_elapsed_ms: int | None = None,
    raw: RawAIResponse | None = None,
    configured_model: str,
) -> ExtractionDiagnostic:
    finish_reason = "unknown"
    if raw is not None:
        finish_reason = (
            raw.finish_reason
            if raw.finish_reason in {"stop", "length", "content_filter", "tool_calls"}
            else "other"
        )
    return ExtractionDiagnostic(
        stage=stage,
        reason=reason,
        path=path,
        provider_error_code=provider_error_code,
        transient_kind=transient_kind,
        schema_error_type=schema_error_type,
        timeout_kind=timeout_kind,
        timeout_elapsed_ms=timeout_elapsed_ms,
        finish_reason=finish_reason,
        model_matches_configured=(raw.model == configured_model if raw is not None else None),
        attempts=raw.attempts if raw is not None else attempts,
    )


__all__ = [
    "MAX_EXTRACTION_JSON_DEPTH",
    "MAX_EXTRACTION_JSON_NODES",
    "MAX_EXTRACTION_OUTPUT_BYTES",
    "extract_plan",
]
