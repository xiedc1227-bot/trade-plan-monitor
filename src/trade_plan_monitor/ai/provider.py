"""Stable provider contracts for bounded, untrusted AI responses."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Protocol, Self, runtime_checkable
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from trade_plan_monitor.ai.models import AIProviderConfig, GenerationBody

ProviderModelName = Annotated[str, StringConstraints(min_length=1, max_length=200)]
FinishReason = Annotated[str, StringConstraints(min_length=1, max_length=64)]
PromptText = Annotated[str, StringConstraints(min_length=1, max_length=200_000)]
RawContent = Annotated[str, StringConstraints(min_length=1, max_length=1_048_576)]


class _ProviderValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AIProviderOperation(StrEnum):
    """Stable, non-sensitive operation names exposed by provider failures."""

    TEST_CONNECTION = "test_connection"
    EXTRACT_PLAN = "extract_plan"
    RESEARCH_REPORT = "research_report"
    PLAN_PROPOSAL = "plan_proposal"


class AIProviderErrorCode(StrEnum):
    """Closed error categories that never contain provider response text."""

    AUTHENTICATION = "AUTHENTICATION"
    RATE_LIMITED = "RATE_LIMITED"
    TRANSIENT = "TRANSIENT"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    RESPONSE_TOO_LARGE = "RESPONSE_TOO_LARGE"
    UNSAFE_REDIRECT = "UNSAFE_REDIRECT"
    CONFIGURATION = "CONFIGURATION"
    REJECTED = "REJECTED"


class AIProviderTimeoutKind(StrEnum):
    """Closed timeout phases safe to expose without provider exception text."""

    CONNECT = "CONNECT"
    READ = "READ"
    WRITE = "WRITE"
    POOL = "POOL"
    OVERALL_DEADLINE = "OVERALL_DEADLINE"
    UNKNOWN = "UNKNOWN"


class AIProviderTransientKind(StrEnum):
    """Closed transient categories that never retain exception or response text."""

    HTTP_408 = "HTTP_408"
    HTTP_5XX = "HTTP_5XX"
    DNS = "DNS"
    TLS = "TLS"
    CONNECT = "CONNECT"
    PROXY = "PROXY"
    PROTOCOL = "PROTOCOL"
    READ = "READ"
    WRITE = "WRITE"
    CLOSE = "CLOSE"
    DECODING = "DECODING"
    NETWORK = "NETWORK"
    UNKNOWN = "UNKNOWN"


class AIProviderError(RuntimeError):
    """Sanitized provider failure suitable for ordinary application boundaries."""

    def __init__(
        self,
        code: AIProviderErrorCode,
        operation: AIProviderOperation,
        *,
        attempts: int,
        transient_kind: AIProviderTransientKind | None = None,
        timeout_kind: AIProviderTimeoutKind | None = None,
        timeout_elapsed_ms: int | None = None,
    ) -> None:
        if not 0 <= attempts <= 3:
            raise ValueError("attempts must be between 0 and 3")
        if timeout_kind is not None and not isinstance(timeout_kind, AIProviderTimeoutKind):
            raise TypeError("timeout_kind must be an AIProviderTimeoutKind")
        if transient_kind is not None and not isinstance(transient_kind, AIProviderTransientKind):
            raise TypeError("transient_kind must be an AIProviderTransientKind")
        if timeout_elapsed_ms is not None and (
            isinstance(timeout_elapsed_ms, bool)
            or not isinstance(timeout_elapsed_ms, int)
            or timeout_elapsed_ms < 0
        ):
            raise ValueError("timeout_elapsed_ms must be a non-negative integer")
        if code is not AIProviderErrorCode.TIMEOUT and (
            timeout_kind is not None or timeout_elapsed_ms is not None
        ):
            raise ValueError("timeout metadata requires a TIMEOUT error")
        if (timeout_kind is None) != (timeout_elapsed_ms is None):
            raise ValueError("timeout metadata must include both kind and elapsed milliseconds")
        if code is AIProviderErrorCode.TRANSIENT and transient_kind is None:
            transient_kind = AIProviderTransientKind.UNKNOWN
        if code is not AIProviderErrorCode.TRANSIENT and transient_kind is not None:
            raise ValueError("transient_kind requires a TRANSIENT error")
        self.code = code
        self.operation = operation
        self.attempts = attempts
        self.transient_kind = transient_kind
        self.timeout_kind = timeout_kind
        self.timeout_elapsed_ms = timeout_elapsed_ms
        super().__init__(f"AI provider {operation.value} failed ({code.value})")


class AIUsage(_ProviderValue):
    """Optional token counts reported by an untrusted provider response."""

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class PlanExtractionRequest(_ProviderValue):
    """Complete bounded prompt ready for transport by an ``AIProvider``."""

    request_id: UUID
    config: AIProviderConfig
    prompt: PromptText

    @field_validator("prompt")
    @classmethod
    def reject_blank_prompt(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("prompt must not be blank")
        return value

    @model_validator(mode="after")
    def enforce_configured_input_limit(self) -> Self:
        if len(self.prompt) > self.config.max_input_chars:
            raise ValueError("prompt exceeds config max_input_chars")
        return self


class GenerationPreview(_ProviderValue):
    """Validate a market analysis or proposal body before confirmation."""

    model_config = ConfigDict(hide_input_in_errors=True)

    config: AIProviderConfig
    operation: Literal[AIProviderOperation.RESEARCH_REPORT, AIProviderOperation.PLAN_PROPOSAL]
    body: GenerationBody = Field(repr=False)

    @model_validator(mode="after")
    def validate_messages(self) -> Self:
        messages = self.body["messages"]
        if [m["role"] for m in messages] != ["system", "user"] or any(
            not m["content"].strip() for m in messages
        ):
            raise ValueError("expected separate non-empty system and evidence messages")
        if sum(len(m["content"]) for m in messages) > self.config.max_input_chars:
            raise ValueError("request exceeds config max_input_chars")
        return self


class GenerationRequest(GenerationPreview):
    """Only an explicitly submitted command carries a dispatch identifier."""

    request_id: UUID


class ProviderTestResult(_ProviderValue):
    """Successful connection receipt with no response content or credential data."""

    provider_id: UUID
    model: ProviderModelName
    connected: Literal[True]
    attempts: int = Field(ge=1, le=3)


class RawAIResponse(_ProviderValue):
    """Validated transport envelope containing still-untrusted model text."""

    request_id: UUID
    provider_id: UUID
    model: ProviderModelName
    content: RawContent
    finish_reason: FinishReason
    usage: AIUsage | None
    attempts: int = Field(ge=1, le=3)


@runtime_checkable
class AIProvider(Protocol):
    """Internal asynchronous provider boundary used by plan drafting."""

    async def test_connection(self, config: AIProviderConfig) -> ProviderTestResult: ...

    async def extract_plan(self, request: PlanExtractionRequest) -> RawAIResponse: ...


@runtime_checkable
class GenerationProvider(AIProvider, Protocol):
    """Optional extension. Extraction-only providers remain supported."""

    async def generate(self, request: GenerationRequest) -> RawAIResponse: ...


__all__ = [
    "AIProvider",
    "AIProviderError",
    "AIProviderErrorCode",
    "AIProviderOperation",
    "AIProviderTransientKind",
    "AIProviderTimeoutKind",
    "AIUsage",
    "GenerationPreview",
    "GenerationProvider",
    "GenerationRequest",
    "PlanExtractionRequest",
    "ProviderTestResult",
    "RawAIResponse",
]
