"""Offline A-share boundary for the pinned QuantDinger research port."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic.alias_generators import to_snake

from .cn_prompt import build_cn_prompt
from .qd.professional_report.contracts import DataQualitySummary, EvidenceSnapshotV1
from .qd.professional_report.llm_contract import validate_llm_analysis
from .qd.professional_report.quality import (
    apply_quality_gate,
    assess_snapshot_quality,
    effective_quality,
)
from .qd.professional_report.snapshot import TechnicalObservation, build_evidence_snapshot
from .qd.research.intelligence import build_research_intelligence

__all__ = [
    "FrozenResearch",
    "PreparedResearch",
    "TechnicalObservation",
    "build_cn_prompt",
    "prepare_research",
    "restore_research",
    "validate_research_analysis",
]


@dataclass(frozen=True, slots=True)
class FrozenResearch:
    """Keep one evidence/quality pair and expose defensive copies of nested values."""

    _snapshot: EvidenceSnapshotV1
    _quality: DataQualitySummary

    @property
    def snapshot(self) -> EvidenceSnapshotV1:
        return self._snapshot.model_copy(deep=True)

    @property
    def quality(self) -> DataQualitySummary:
        return self._quality.model_copy(deep=True)

    @property
    def evidence_ids(self) -> frozenset[str]:
        return frozenset(
            item.evidence_id
            for item in self._snapshot.observations
            if item.evidence_id not in self._quality.invalid_evidence_ids
        )


@dataclass(frozen=True, slots=True)
class PreparedResearch(FrozenResearch):
    workflow_id: str
    readiness_posture: str
    missing_required_capabilities: tuple[str, ...]
    missing_optional_capabilities: tuple[str, ...]


def _snake(value: Any) -> Any:
    """Reverse the M1 document's camel-case projection, including nested observations."""
    if isinstance(value, dict):
        return {to_snake(k): _snake(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_snake(item) for item in value]
    return value


def restore_research(document: Mapping[str, Any]) -> FrozenResearch:
    """Read the persisted M1 pair without collecting, re-scoring or allocating new IDs."""
    data = _snake(document["evidence"])
    # M1 stores the authoritative ID only in the outer document.
    snapshot = EvidenceSnapshotV1.model_validate({**data, "snapshot_id": document["snapshotId"]})
    quality = DataQualitySummary.model_validate(_snake(document["quality"]))
    if (
        document["schemaVersion"] != "research-snapshot-v1"
        or "snapshot_id" in data
        or snapshot.instrument.symbol != document["symbol"]
        or snapshot.instrument.canonical_symbol != document["symbol"]
        or snapshot.timeframe != "1D"
        or snapshot.collection["basis_id"] != document["basisId"]
        or snapshot.collection["formula_version"] != document["formulaVersion"]
        or snapshot.as_of != datetime.fromisoformat(document["asOf"])
        or snapshot.as_of.date().isoformat() != document["tradeDate"]
        or snapshot.retrieved_at != datetime.fromisoformat(document["retrievedAt"])
        or quality.evaluated_at != snapshot.retrieved_at
        or quality.required_metrics != snapshot.required_metrics
        or any(item.as_of > snapshot.as_of for item in snapshot.observations)
    ):
        raise ValueError("inconsistent research snapshot")
    # Older documents may allow direction despite missing metrics; narrow only this view.
    return FrozenResearch(snapshot, effective_quality(snapshot, quality))


def prepare_research(
    payload: Mapping[str, Any],
    *,
    technical: tuple[TechnicalObservation, ...] = (),
    news_status: str = "not_checked",
    conflicting_metrics: frozenset[str] = frozenset(),
) -> PreparedResearch:
    """Share admitted observations between quality scoring and capability checks."""
    snapshot = build_evidence_snapshot(
        payload,
        technical=technical,
        news_status=news_status,
        conflicting_metrics=conflicting_metrics,
    )
    quality = assess_snapshot_quality(snapshot)
    observations = [item.model_dump(mode="json") for item in snapshot.observations]
    company = next((o.value for o in snapshot.observations if o.metric == "company.name"), None)
    capabilities = {
        "market": snapshot.instrument.market,
        "kline": [o.value for o in snapshot.observations if o.metric == "ohlcv.latest_bar"],
        "company": {"name": company} if company else {},
        "fundamental": {
            o.metric: o.value
            for o in snapshot.observations
            if o.category == "fundamental" and o.metric != "company.name"
        },
        "news": [o.value for o in snapshot.observations if o.category == "news"],
    }
    intelligence = build_research_intelligence(
        capabilities, quality=quality.model_dump(), evidence=observations
    )
    return PreparedResearch(
        snapshot,
        quality,
        intelligence["workflow_id"],
        intelligence["readiness_posture"],
        tuple(intelligence["missing_required_capabilities"]),
        tuple(intelligence["missing_optional_capabilities"]),
    )


def validate_research_analysis(
    research: FrozenResearch,
    response: Mapping[str, Any],
    *,
    evidence_ids: frozenset[str] | None = None,
) -> dict[str, Any]:
    """Return both the model's original view and the deterministic evidence-gated view."""
    allowed = research.evidence_ids
    if evidence_ids is not None:
        allowed = allowed.intersection(evidence_ids)
    result = validate_llm_analysis(
        response,
        fallback={
            "summary": "模型回应格式无效",
            "analysis": {},
            "risks": [],
            "decision": "HOLD",
            "confidence": 0,
            "evidence_claims": [],
        },
        known_evidence_ids=allowed,
    )
    decision, confidence, reasons = apply_quality_gate(
        result["decision"], result["confidence"], research.quality
    )
    contract = result["_llm_contract"]
    if (
        not contract["valid"]
        or "unsupported_thesis" in contract["warnings"]
        or not any(claim["kind"] == "thesis" for claim in result["evidence_claims"])
    ):
        decision = "HOLD"
        confidence = min(confidence, 35)
        reasons.append("missing_supported_thesis")
    result["raw_decision"] = result["decision"]
    result["raw_confidence"] = result["confidence"]
    result.update(decision=decision, confidence=confidence, gate_reasons=reasons)
    return result
