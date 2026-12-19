"""Offline A-share boundary for the pinned QuantDinger research port."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .cn_prompt import build_cn_prompt
from .qd.professional_report.contracts import DataQualitySummary, EvidenceSnapshotV1
from .qd.professional_report.llm_contract import validate_llm_analysis
from .qd.professional_report.quality import apply_quality_gate, assess_snapshot_quality
from .qd.professional_report.snapshot import TechnicalObservation, build_evidence_snapshot
from .qd.research.intelligence import build_research_intelligence

__all__ = [
    "PreparedResearch",
    "TechnicalObservation",
    "build_cn_prompt",
    "prepare_research",
    "validate_research_analysis",
]


@dataclass(frozen=True, slots=True)
class PreparedResearch:
    """Keep one evidence/quality pair and expose defensive copies of nested values."""

    _snapshot: EvidenceSnapshotV1
    _quality: DataQualitySummary
    workflow_id: str
    readiness_posture: str
    missing_required_capabilities: tuple[str, ...]
    missing_optional_capabilities: tuple[str, ...]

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
    research: PreparedResearch, response: Mapping[str, Any]
) -> dict[str, Any]:
    """Return both the model's original view and the deterministic evidence-gated view."""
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
        known_evidence_ids=research.evidence_ids,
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
