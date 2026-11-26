"""Evaluate only the source-bound X02 BUY volume leaf on fixed exchange sessions."""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Literal

from trade_plan_monitor.ai.source_x02_buy_offline import (
    X02BuyOfflineSourceEvidence,
    analyze_x02_buy_source_offline,
)
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.daily_data import DailySeries

_PRIOR_COUNT = 20
_OFFICIAL_CLOSE = time(15)


@dataclass(frozen=True, slots=True)
class X02VolumeObservation:
    trade_date: date
    bar_id: str
    volume_shares: int
    available_at: datetime


@dataclass(frozen=True, slots=True)
class X02BuyVolumeOfflineEvidence:
    """A local volume-leaf result with its exact observed inputs and no action authority."""

    source_sha256: str
    candidate_content_hash: str
    volume_path: str
    volume_span: tuple[int, int]
    offset_context_span: tuple[int, int]
    symbol: str
    cutoff: datetime
    provider: str
    basis_id: str
    target_session: date
    prior_sessions: tuple[date, ...]
    target_observation: X02VolumeObservation | None
    prior_observations: tuple[X02VolumeObservation, ...]
    prior_sum_shares: int | None
    missing_observation_sessions: tuple[date, ...]
    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]
    reason: Literal[
        "CURRENT_DAILY_VOLUME_UNVERIFIED", "PRIOR_SESSION_HISTORY_REQUIRED",
        "PRIOR_DAILY_VOLUME_UNVERIFIED",
    ] | None
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def evaluate_x02_buy_volume_offline(
    plan: UnifiedTradePlan, source_bytes: bytes, series: DailySeries, *, source_sha256: str,
) -> X02BuyVolumeOfflineEvidence:
    """Use the fixed calendar window and only observations certified in DailySeries.

    DailySeries excludes bars on suspended dates and has no separate certified
    volume field for those sessions. A missing observation remains missing.
    """
    proof = analyze_x02_buy_source_offline(plan, source_bytes, source_sha256=source_sha256)
    _, evidence = _evaluate_bound_x02_buy_volume(proof, series, symbol=plan.symbol)
    return evidence


def _evaluate_bound_x02_buy_volume(
    proof: X02BuyOfflineSourceEvidence, series: DailySeries, *, symbol: str,
) -> tuple[DailySeries, X02BuyVolumeOfflineEvidence]:
    if type(series) is not DailySeries:
        raise TypeError("X02 BUY volume analysis needs a certified DailySeries")
    data = DailySeries.model_validate(series.model_dump())
    if data.symbol != symbol:
        raise ValueError("certified DailySeries does not match the X02 plan security")

    cutoff = data.cutoff
    completed = tuple(
        day for day in data.session_dates
        if datetime.combine(day, _OFFICIAL_CLOSE, cutoff.tzinfo) <= cutoff
    )
    window = completed[-(_PRIOR_COUNT + 1):]
    # A validated DailySeries contains at least one completed bar in its calendar.
    target_session = window[-1]
    prior_sessions = window[:-1]
    session_set = set(window)
    observed = {
        bar.trade_date: X02VolumeObservation(
            trade_date=bar.trade_date, bar_id=bar.bar_id,
            volume_shares=bar.volume_shares, available_at=bar.available_at,
        )
        for bar in data.bars if bar.trade_date in session_set
    }
    current = observed.get(target_session)
    prior = tuple(observed[day] for day in prior_sessions if day in observed)
    prior_sum = (sum(item.volume_shares for item in prior)
                 if len(prior) == _PRIOR_COUNT else None)

    if current is None:
        outcome, reason = "MISSING_INPUT", "CURRENT_DAILY_VOLUME_UNVERIFIED"
    elif len(prior_sessions) != _PRIOR_COUNT:
        outcome, reason = "MISSING_INPUT", "PRIOR_SESSION_HISTORY_REQUIRED"
    elif prior_sum is None:
        outcome, reason = "MISSING_INPUT", "PRIOR_DAILY_VOLUME_UNVERIFIED"
    else:
        within_mean = _PRIOR_COUNT * current.volume_shares <= prior_sum
        outcome = "SATISFIED" if within_mean else "UNSATISFIED"
        reason = None

    return data, X02BuyVolumeOfflineEvidence(
        source_sha256=proof.source_sha256,
        candidate_content_hash=proof.candidate_content_hash,
        volume_path=proof.volume_path,
        volume_span=proof.volume_span,
        offset_context_span=proof.offset_context_span,
        symbol=data.symbol,
        cutoff=cutoff,
        provider=data.provider,
        basis_id=data.basis_id,
        target_session=target_session,
        prior_sessions=prior_sessions,
        target_observation=current,
        prior_observations=prior,
        prior_sum_shares=prior_sum,
        missing_observation_sessions=tuple(day for day in window if day not in observed),
        outcome=outcome,
        reason=reason,
    )
