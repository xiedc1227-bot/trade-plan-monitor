"""Evaluate the exact X02 BUY graph on one certified series at one cutoff."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from trade_plan_monitor.ai.source_x02_buy_offline import analyze_x02_buy_source_offline
from trade_plan_monitor.ai.source_x02_buy_volume_offline import (
    X02BuyVolumeOfflineEvidence,
    _evaluate_bound_x02_buy_volume,
)
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.daily_plan_models import DailyPriceInRange
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.unified_plan_models import (
    UnifiedAny,
    UnifiedPriceCompare,
    UnifiedTradePlan,
)
from trade_plan_monitor.market_data.daily_data import DailySeries

type X02Outcome = Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]


@dataclass(frozen=True, slots=True)
class X02BuyPriceLeafEvidence:
    """The source-bound projection of one native price leaf's evidence."""

    path: str
    source_span: tuple[int, int]
    outcome: X02Outcome
    bar_ids: tuple[str, ...] = ()
    session_dates: tuple[date, ...] = ()
    operands: tuple[str, ...] = ()
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class X02BuyConditionOfflineEvidence:
    """An isolated condition result with source and data evidence and no action authority."""

    source_sha256: str
    candidate_content_hash: str
    rule_path: str
    target_session: date
    cutoff: datetime
    price: X02BuyPriceLeafEvidence
    ma: X02BuyPriceLeafEvidence
    volume: X02BuyVolumeOfflineEvidence
    alternatives_outcome: X02Outcome
    outcome: X02Outcome
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _price_leaf(condition, data, *, path, source_span):
    if data is None:
        return X02BuyPriceLeafEvidence(
            path=path, source_span=source_span, outcome="MISSING_INPUT",
            reason="CURRENT_DAILY_BAR_UNVERIFIED",
        )
    native = evaluate_unified_condition(condition, data)
    return X02BuyPriceLeafEvidence(
        path=path, source_span=source_span, outcome=native.outcome,
        bar_ids=native.bar_ids, session_dates=native.session_dates,
        operands=native.operands, reason=native.reason,
    )


def evaluate_x02_buy_condition_offline(
    plan: UnifiedTradePlan, source_bytes: bytes, series: DailySeries, *, source_sha256: str,
) -> X02BuyConditionOfflineEvidence:
    """Evaluate X02's price range AND (same-day MA20 OR fixed prior-volume mean)."""
    if type(plan) is not UnifiedTradePlan:
        raise TypeError("X02 BUY analysis requires a native executable Schema5 plan")
    candidate = load_plan_json(dump_plan_json(plan))
    proof = analyze_x02_buy_source_offline(candidate, source_bytes, source_sha256=source_sha256)
    data, volume = _evaluate_bound_x02_buy_volume(proof, series, symbol=candidate.symbol)

    rule = next(rule for rule in candidate.ordinary_rules if rule.side == "BUY")
    children = rule.condition.conditions
    price_condition = next(child for child in children if isinstance(child, DailyPriceInRange))
    alternatives = next(child for child in children if isinstance(child, UnifiedAny))
    ma_condition = next(child for child in alternatives.conditions
                        if isinstance(child, UnifiedPriceCompare))
    # The shared volume check selects D from the completed calendar, even when its bar is absent.
    daily_data = data if data.bars[-1].trade_date == volume.target_session else None
    price = _price_leaf(price_condition, daily_data, path=proof.range_path,
                        source_span=proof.range_span)
    ma = _price_leaf(ma_condition, daily_data, path=proof.ma_path, source_span=proof.ma_span)

    branch_outcomes = {ma.outcome, volume.outcome}
    if "SATISFIED" in branch_outcomes:
        alternative_outcome = "SATISFIED"
    elif "MISSING_INPUT" in branch_outcomes:
        alternative_outcome = "MISSING_INPUT"
    else:
        alternative_outcome = "UNSATISFIED"

    root_outcomes = {price.outcome, alternative_outcome}
    if "UNSATISFIED" in root_outcomes:
        outcome = "UNSATISFIED"
    elif "MISSING_INPUT" in root_outcomes:
        outcome = "MISSING_INPUT"
    else:
        outcome = "SATISFIED"

    return X02BuyConditionOfflineEvidence(
        source_sha256=proof.source_sha256,
        candidate_content_hash=proof.candidate_content_hash,
        rule_path=proof.rule_path,
        target_session=volume.target_session,
        cutoff=volume.cutoff,
        price=price,
        ma=ma,
        volume=volume,
        alternatives_outcome=alternative_outcome,
        outcome=outcome,
    )
