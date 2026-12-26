# Modified for trade-plan-monitor from QuantDinger. See qd/PROVENANCE.json and LICENSE.
"""Versioned contracts for evidence-backed professional analysis reports.

The models in this module deliberately reject unknown fields.  They form the
stable boundary between data adapters, deterministic scoring and report
rendering; source-specific payloads should be normalised before reaching here.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

Market = Literal["CNStock"]
ConclusionStrength = Literal["none", "low", "medium", "high"]


class _ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class InstrumentIdentity(_ContractModel):
    """Canonical identity shared by all providers for one instrument."""

    market: Market
    symbol: str = Field(min_length=1)
    canonical_symbol: str = Field(min_length=1)
    name: str | None = None
    asset_type: str | None = None
    exchange: str | None = None
    venue: str | None = None
    product_type: str | None = None
    base_currency: str | None = None
    quote_currency: str = Field(min_length=1)
    timezone: str = Field(min_length=1)
    identity_verified: bool | None = None
    identifiers: dict[str, str] = Field(default_factory=dict)

    @field_validator("symbol", "canonical_symbol", "exchange", "base_currency", "quote_currency")
    @classmethod
    def normalise_market_codes(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class EvidenceObservation(_ContractModel):
    """One atomic, attributable observation used by scoring or a claim."""

    evidence_id: str = Field(min_length=1)
    category: str = "other"
    metric: str = Field(min_length=1)
    value: Any = None
    source: str = Field(min_length=1)
    as_of: AwareDatetime
    retrieved_at: AwareDatetime
    unit: str | None = None
    currency: str | None = None
    period: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    source_url: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    required: bool = Field(default=False, validation_alias=AliasChoices("required", "is_required"))
    freshness_limit_seconds: int = Field(default=86_400, gt=0)

    @property
    def is_required(self) -> bool:
        """Compatibility spelling used by early quality-policy callers."""
        return self.required

    @field_validator("currency")
    @classmethod
    def normalise_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("quality_flags")
    @classmethod
    def unique_quality_flags(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(flag.strip().lower() for flag in value if flag.strip()))

    @model_validator(mode="after")
    def validate_timestamps(self) -> EvidenceObservation:
        if self.retrieved_at < self.as_of:
            raise ValueError("retrieved_at must be greater than or equal to as_of")
        return self


class EvidenceSnapshotV1(_ContractModel):
    """Immutable evidence set captured for one report run."""

    schema_version: Literal["evidence_snapshot_v1", "1.0"] = Field(
        default="evidence_snapshot_v1",
        validation_alias=AliasChoices("schema_version", "version"),
    )
    snapshot_id: str = Field(min_length=1)
    instrument: InstrumentIdentity
    as_of: AwareDatetime
    retrieved_at: AwareDatetime
    timeframe: str | None = None
    observations: list[EvidenceObservation] = Field(default_factory=list)
    required_metrics: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    collection: dict[str, Any] = Field(default_factory=dict)

    @field_validator("required_metrics", "quality_flags")
    @classmethod
    def unique_strings(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(item.strip() for item in value if item.strip()))

    @model_validator(mode="after")
    def validate_snapshot(self) -> EvidenceSnapshotV1:
        if self.retrieved_at < self.as_of:
            raise ValueError("retrieved_at must be greater than or equal to as_of")

        evidence_ids = [item.evidence_id for item in self.observations]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence_id must be unique within a snapshot")

        if any(item.retrieved_at > self.retrieved_at for item in self.observations):
            raise ValueError("observation retrieved_at cannot be later than snapshot retrieved_at")
        return self


class DataQualitySummary(_ContractModel):
    """Deterministic quality result consumed by the conclusion gate."""

    schema_version: Literal["1.0"] = "1.0"
    evaluated_at: AwareDatetime
    coverage_ratio: float = Field(ge=0, le=1)
    freshness_ratio: float = Field(ge=0, le=1)
    conflict_ratio: float = Field(ge=0, le=1)
    quality_score: float = Field(ge=0, le=1)
    overall_score: float | None = Field(default=None, ge=0, le=100)
    required_metrics: list[str] = Field(default_factory=list)
    covered_metrics: list[str] = Field(default_factory=list)
    missing_metrics: list[str] = Field(default_factory=list)
    stale_evidence_ids: list[str] = Field(default_factory=list)
    conflicting_metrics: list[str] = Field(default_factory=list)
    invalid_evidence_ids: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    max_conclusion_strength: ConclusionStrength
    directional_conclusion_allowed: bool
    core_quality_score: float | None = Field(default=None, ge=0, le=100)
    news_status: str = "not_checked"

    @model_validator(mode="after")
    def validate_gate_consistency(self) -> DataQualitySummary:
        if self.max_conclusion_strength == "none" and self.directional_conclusion_allowed:
            raise ValueError(
                "directional conclusions cannot be allowed when maximum strength is none"
            )
        if set(self.covered_metrics) & set(self.missing_metrics):
            raise ValueError("a metric cannot be both covered and missing")
        return self
