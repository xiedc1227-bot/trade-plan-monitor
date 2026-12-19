# Modified for trade-plan-monitor from QuantDinger. See qd/PROVENANCE.json and LICENSE.
"""Strict schema boundary for the explanatory LLM response."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .narrative import normalize_report_text, validate_evidence_claims


class AnalysisSections(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technical: str = ""
    fundamental: str = ""
    sentiment: str = ""


class NarrativeClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["thesis", "risk", "catalyst", "counter_argument"] = "thesis"
    text: str = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)


class FastAnalysisNarrative(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["BUY", "SELL", "HOLD"]
    confidence: int = Field(ge=0, le=100, strict=True)
    summary: str = Field(min_length=1)
    analysis: AnalysisSections
    risks: list[str]
    evidence_claims: list[NarrativeClaim]

    @field_validator("decision", mode="before")
    @classmethod
    def normalise_decision(cls, value: Any) -> str:
        return str(value).upper()


_ALLOWED_FIELDS = set(FastAnalysisNarrative.model_fields)


def validate_llm_analysis(
    payload: Mapping[str, Any] | None,
    fallback: Mapping[str, Any],
    *,
    known_evidence_ids: frozenset[str],
) -> dict[str, Any]:
    """Validate/coerce the model payload and expose every repair made.

    Unknown top-level fields are removed before strict model validation but
    recorded.  If validation still fails, the deterministic fallback is used;
    a malformed model response never masquerades as a successful analysis.
    """
    source = dict(payload or {})
    warnings = [f"unknown_llm_field:{key}" for key in source if key not in _ALLOWED_FIELDS]
    clean = {key: value for key, value in source.items() if key in _ALLOWED_FIELDS}
    try:
        model = FastAnalysisNarrative.model_validate(clean)
        valid = True
    except ValidationError as exc:
        warnings.extend(
            "invalid_llm_field:" + ".".join(str(part) for part in error.get("loc") or ())
            for error in exc.errors()
        )
        fallback_clean = {
            key: value for key, value in dict(fallback).items() if key in _ALLOWED_FIELDS
        }
        model = FastAnalysisNarrative.model_validate(fallback_clean)
        valid = False

    result = model.model_dump(mode="json")
    known = [{"evidence_id": ref} for ref in known_evidence_ids]
    filtered_claims = []
    for index, claim in enumerate(result["evidence_claims"]):
        errors = validate_evidence_claims([claim], known)
        if errors:
            warnings.append(f"claim_{index}_dropped_without_valid_evidence")
            if claim["kind"] == "thesis":
                warnings.append("unsupported_thesis")
            continue
        filtered_claims.append(claim)
    result["evidence_claims"] = filtered_claims
    result["_llm_contract"] = {
        "valid": valid,
        "schema_version": "fast_analysis_narrative_v1",
        "warnings": sorted(set(warnings)),
    }
    return normalize_report_text(result)


__all__ = ["FastAnalysisNarrative", "validate_llm_analysis"]
