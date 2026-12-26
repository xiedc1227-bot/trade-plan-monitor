"""Bind confirmation to one non-secret model configuration and exact outbound JSON."""

from collections.abc import Iterable
from uuid import UUID

from trade_plan_monitor.ai.composition import ConfiguredAIProviderBinding
from trade_plan_monitor.ai.openai_compatible import completion_parameters, completion_url
from trade_plan_monitor.ai.prompts import PLAN_EXTRACTION_PROMPT_V14
from trade_plan_monitor.ai.provider import (
    AIProviderError,
    AIProviderErrorCode,
    AIProviderOperation,
    GenerationPreview,
    GenerationRequest,
    RawAIResponse,
)
from trade_plan_monitor.config import ResearchConfiguration
from trade_plan_monitor.research import cn_prompt
from trade_plan_monitor.state.research_repository import canonical_json, content_hash

_OPERATIONS = (
    AIProviderOperation.RESEARCH_REPORT,
    AIProviderOperation.PLAN_PROPOSAL,
    AIProviderOperation.EXTRACT_PLAN,
)


def _operation(name: str) -> AIProviderOperation:
    for op in _OPERATIONS:
        if name in (op.name, op.value):
            return op
    raise ValueError("unsupported research operation")


def model_binding_hash(
    binding: ConfiguredAIProviderBinding, operation: str = "RESEARCH_REPORT"
) -> str:
    """Do not include credentials, secret references or an extraction revision."""
    op = _operation(operation)
    config = binding.config
    if op is AIProviderOperation.RESEARCH_REPORT:
        prompt_version = cn_prompt.REPORT_PROMPT_VERSION
        schema_version = cn_prompt.REPORT_SCHEMA_VERSION
        system_hash = content_hash(cn_prompt._SYSTEM)
    elif op is AIProviderOperation.PLAN_PROPOSAL:
        from .candidates import TEMPLATE_HASH, TEMPLATE_VERSION
        from .proposal import PROPOSAL_SCHEMA_VERSION, PROPOSAL_SYSTEM

        prompt_version = TEMPLATE_VERSION
        schema_version = PROPOSAL_SCHEMA_VERSION
        system_hash = content_hash([PROPOSAL_SYSTEM, TEMPLATE_HASH])
    else:
        prompt_version = config.prompt_version
        schema_version = (
            ("official-close-v1", "schema5-ordinary-v1")
            if prompt_version == PLAN_EXTRACTION_PROMPT_V14
            else prompt_version
        )
        system_hash = None
    return content_hash(
        {
            "operation": op.name,
            "providerId": str(config.provider_id),
            "providerType": config.provider_type,
            "profile": binding.profile,
            "endpoint": completion_url(config),
            "parameters": completion_parameters(config, binding.profile, op),
            "maxInputChars": config.max_input_chars,
            "timeoutSeconds": config.timeout_seconds,
            "transportTimeoutSeconds": config.transport_timeout_seconds,
            "readTimeoutSeconds": config.read_timeout_seconds,
            "maxRetries": config.max_retries,
            "configuredPromptVersion": config.prompt_version,
            "promptVersion": prompt_version,
            "systemHash": system_hash,
            "schemaVersion": schema_version,
            "acceptAIClauseTreatments": binding.accept_ai_clause_treatments,
        }
    )


def is_available(binding: ConfiguredAIProviderBinding) -> bool:
    return binding.provider.configured(binding.config)


def capabilities(
    bindings: Iterable[ConfiguredAIProviderBinding], research: ResearchConfiguration
) -> list[dict]:
    """Manual extraction can remain available while proposal import is unavailable."""
    rows = []
    for binding in bindings:
        config = binding.config
        ready = is_available(binding)
        for op in _OPERATIONS:
            extraction = op is AIProviderOperation.EXTRACT_PLAN
            reasons = []
            if not ready:
                reasons.append("MODEL_UNAVAILABLE")
            if not research.enabled:
                reasons.append("RESEARCH_DISABLED")
            if op is not AIProviderOperation.RESEARCH_REPORT and not research.proposal_enabled:
                reasons.append("PROPOSAL_DISABLED")
            if extraction:
                if config.prompt_version != PLAN_EXTRACTION_PROMPT_V14:
                    reasons.append("EXTRACTION_V14_REQUIRED")
                if not binding.accept_ai_clause_treatments:
                    reasons.append("CLAUSE_TREATMENTS_DISABLED")
            rows.append(
                {
                    "operation": op.name,
                    "providerId": str(config.provider_id),
                    "model": config.model,
                    "available": ready if extraction else not reasons,
                    "modelBindingHash": model_binding_hash(binding, op.name),
                    "maxInputChars": config.max_input_chars,
                    "canImport": extraction and not reasons,
                    "reasonCodes": reasons,
                }
            )
    return rows


def freeze_request(
    binding: ConfiguredAIProviderBinding,
    system: str,
    evidence: str,
    operation: str = "RESEARCH_REPORT",
) -> dict:
    """Validate the exact outbound content without opening a model connection."""
    op = _operation(operation)
    body = completion_parameters(binding.config, binding.profile, op)
    body["messages"] = [
        {"role": "system", "content": system},
        {"role": "user", "content": evidence},
    ]
    request = GenerationPreview(config=binding.config, operation=op, body=body)
    return request.body


def preview_hash(binding_hash: str, body: dict, omissions: tuple[str, ...] = ()) -> str:
    return content_hash(
        {
            "modelBindingHash": binding_hash,
            "requestBody": body,
            "omissions": omissions,
        }
    )


async def generate(
    binding: ConfiguredAIProviderBinding,
    request_id: UUID,
    body: dict,
    operation: str = "RESEARCH_REPORT",
) -> RawAIResponse:
    """Dispatch the persisted preview only after the caller has verified its identity."""
    op = _operation(operation)
    try:
        request = GenerationRequest(
            request_id=request_id, config=binding.config, operation=op, body=body
        )
        if canonical_json(request.body) != canonical_json(body):
            raise ValueError("normalization changed the frozen request")
    except ValueError, TypeError:
        raise AIProviderError(AIProviderErrorCode.CONFIGURATION, op, attempts=0) from None
    return await binding.provider.generate(request)
