"""Evaluate the retained X09 BUY on one explicitly selected official session."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from pydantic import TypeAdapter, ValidationError
from pydantic_core import PydanticSerializationError

from trade_plan_monitor.ai.source_coverage import (
    _X09_PINNED_CANDIDATE_HASH,
    _X09_RELATIONSHIP,
    _X09_RSI,
    _X09_SESSION_OFFSETS_SPAN,
    analyze_schema11_source_offline,
)
from trade_plan_monitor.decision.daily_conditions import (
    Schema11DailyConditionEvidence,
    evaluate_schema11_daily_condition,
)
from trade_plan_monitor.domain.unified_plan_validation import Schema11PlanDraft
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.models import ShanghaiDatetime

_CUTOFF = TypeAdapter(ShanghaiDatetime)

type _InputIssue = Literal[
    "DAILY_SERIES_UNVERIFIED",
    "TARGET_DAILY_BAR_UNVERIFIED",
    "TARGET_PRICE_BASIS_UNVERIFIED",
    "DAILY_OBSERVATION_AFTER_CUTOFF",
]


@dataclass(frozen=True, slots=True)
class X09OfflineDailyBuyEvidence:
    """An isolated condition result with its source, candidate and target session."""

    source_sha256: str
    candidate_content_hash: str
    condition_path: str
    target_session: date
    cutoff: datetime
    condition_evidence: Schema11DailyConditionEvidence | None
    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]
    input_issue: _InputIssue | None
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _series_on_session(
    series: DailySeries | None, *, symbol: str, target_session: date, cutoff: datetime,
) -> tuple[DailySeries | None, _InputIssue | None]:
    if series is None:
        return None, "TARGET_DAILY_BAR_UNVERIFIED"
    if type(series) is not DailySeries:
        raise TypeError("X09 BUY analysis needs a certified DailySeries")
    try:
        data = DailySeries.model_validate(series.model_dump(warnings="error"))
    except (ValidationError, PydanticSerializationError):
        return None, "DAILY_SERIES_UNVERIFIED"

    if data.symbol != symbol:
        raise ValueError("certified DailySeries does not match the retained X09 security")
    # A coherent series can still end before a scheduled target session.
    if data.bars[-1].trade_date != target_session:
        return None, "TARGET_DAILY_BAR_UNVERIFIED"
    if data.adjustment_as_of != target_session:
        return None, "TARGET_PRICE_BASIS_UNVERIFIED"
    if any(bar.available_at > cutoff or bar.received_at > cutoff for bar in data.bars):
        return None, "DAILY_OBSERVATION_AFTER_CUTOFF"
    return data, None


def evaluate_x09_buy_on_session_offline(
    draft: Schema11PlanDraft,
    source_bytes: bytes,
    series: DailySeries | None,
    *,
    source_sha256: str,
    target_session: date,
    cutoff: datetime,
) -> X09OfflineDailyBuyEvidence:
    """Run the existing BUY tree only when its selected D is certified as of cutoff."""
    if type(target_session) is not date:
        raise TypeError("X09 BUY analysis requires an explicit exchange date")
    cutoff = _CUTOFF.validate_python(cutoff, strict=True)
    proof = analyze_schema11_source_offline(
        draft, source_bytes, source_sha256=source_sha256, relationship_span=_X09_RELATIONSHIP,
        rsi_span=_X09_RSI, session_offsets_span=_X09_SESSION_OFFSETS_SPAN,
    )
    if proof.candidate_content_hash != _X09_PINNED_CANDIDATE_HASH:
        raise ValueError(
            "offline source analysis needs the exact retained X09 candidate content hash"
        )
    plan = draft.to_offline_plan()
    if plan is None:
        raise ValueError("X09 BUY analysis needs a complete offline Schema11 candidate")
    data, issue = _series_on_session(
        series, symbol=plan.symbol, target_session=target_session, cutoff=cutoff,
    )
    evidence = None
    if data is not None:
        buy = next(rule for rule in plan.ordinary_rules if rule.side == "BUY")
        evidence = evaluate_schema11_daily_condition(buy.condition, data)
    return X09OfflineDailyBuyEvidence(
        proof.source_sha256, proof.candidate_content_hash, proof.condition_path, target_session,
        cutoff, evidence, "MISSING_INPUT" if evidence is None else evidence.outcome, issue,
    )
