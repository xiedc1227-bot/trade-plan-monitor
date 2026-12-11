"""Finite daily condition trees with exact operands and three-valued evidence."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import TypeAdapter

from trade_plan_monitor.domain.daily_plan_models import (
    DailyAll,
    DailyAny,
    DailyCandleRatio,
    DailyCloseSequence,
    DailyCondition,
    DailyIndicatorCompare,
    DailyPriceCompare,
    DailyPriceInRange,
    DailyValue,
    DailyVolumeRatio,
    DynamicDailyReference,
    FixedDailyReference,
    ReviewedDailyFact,
)
from trade_plan_monitor.domain.unified_plan_models import (
    Schema11All,
    Schema11Any,
    Schema11Condition,
    Schema11FixedIndicatorReference,
    Schema11IndicatorCompare,
    Schema11TradePlan,
    UnifiedPriceCompare,
    condition_leaves,
)
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2


class DailyConditionEvidence(DailyValue):
    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]
    condition: DailyCondition
    bar_ids: tuple[str, ...] = ()
    session_dates: tuple[date, ...] = ()
    basis_id: str | None = None
    operands: tuple[str, ...] = ()
    fact_ids: tuple[str, ...] = ()
    reason: str | None = None
    children: tuple[DailyConditionEvidence, ...] = ()


def compare(left: Decimal, op: str, right: Decimal) -> bool:
    return {
        "LT": left < right,
        "LTE": left <= right,
        "EQ": left == right,
        "GTE": left >= right,
        "GT": left > right,
    }[op]


def _ma20_session_indices(condition, series, session_dates):
    """Resolve the required calendar dates to existing certified bar indices."""
    if not session_dates or series.bars[-1].trade_date != session_dates[-1]:
        return None
    count = condition.sessions if isinstance(condition, DailyCloseSequence) else 1
    end = len(session_dates) - 1 - condition.offset
    start = end + 1 - count
    lag = condition.reference.offset
    if start < lag:
        return None
    calendar_window = session_dates[start - lag:]
    if calendar_window != tuple(day for day in series.session_dates
                                if calendar_window[0] <= day <= calendar_window[-1]):
        return None
    dates = session_dates[start:end + 1]
    references = session_dates[start - lag:end + 1 - lag]
    indices = {bar.trade_date: i for i, bar in enumerate(series.bars)}
    if not set(dates + references) <= indices.keys():
        return None
    return {
        indices[day]: indices[reference]
        for day, reference in zip(dates, references, strict=True)
    }


def evaluate_daily_condition(
    condition: DailyCondition,
    series: DailySeries | None,
    *,
    facts: tuple[dict, ...] = (),
    signal_id: str | None = None,
    macd_min_observations: int = 500,
    evidence_model=DailyConditionEvidence,
    history_limit: Literal[500, 501] = 500,
    ma20_sessions: tuple[date, ...] | None = None,
) -> DailyConditionEvidence:
    """Evaluate a legacy daily condition, with its existing customizable evidence shape."""
    return _evaluate_daily_condition(
        condition, series, facts=facts, signal_id=signal_id,
        macd_min_observations=macd_min_observations, evidence_model=evidence_model,
        history_limit=history_limit, schema11=False, ma20_sessions=ma20_sessions,
    )


def _evaluate_daily_condition(
    condition,
    series: DailySeries | None,
    *,
    facts,
    signal_id,
    macd_min_observations,
    evidence_model,
    history_limit,
    schema11,
    ma20_sessions=None,
):
    """Evaluate all children; missing branches remain visible even on a decisive root."""
    if not schema11 and (
        isinstance(condition, _SCHEMA11_ONLY_NODES)
        or isinstance(getattr(condition, "reference", None), Schema11FixedIndicatorReference)
    ):
        raise TypeError("Schema11 conditions require the explicit offline evaluator")
    groups = _SCHEMA11_GROUPS if schema11 else (DailyAll, DailyAny)
    if isinstance(condition, groups):
        all_group = isinstance(condition, DailyAll | Schema11All)
        children = tuple(
            _evaluate_daily_condition(
                c,
                series,
                facts=facts,
                signal_id=signal_id,
                macd_min_observations=macd_min_observations,
                evidence_model=evidence_model,
                history_limit=500,
                schema11=schema11,
                ma20_sessions=ma20_sessions,
            )
            for c in condition.conditions
        )
        statuses = {c.outcome for c in children}
        decisive, otherwise = (
            ("UNSATISFIED", "SATISFIED")
            if all_group
            else ("SATISFIED", "UNSATISFIED")
        )
        outcome = (
            decisive
            if decisive in statuses
            else "MISSING_INPUT"
            if "MISSING_INPUT" in statuses
            else otherwise
        )
        return evidence_model(
            outcome=outcome, condition=condition.model_dump(mode="json"), children=children,
        )
    raw = condition.model_dump(mode="json")
    if series is not None and len(series.bars) > history_limit:
        series = series.model_copy(update={"bars": series.bars[-history_limit:]})
    base = {"condition": raw, "basis_id": None if series is None else series.basis_id}

    def missing(reason):
        return evidence_model(outcome="MISSING_INPUT", reason=reason, **base)

    if series is None:
        return missing("PRICE_BASIS_UNVERIFIED")
    if isinstance(condition, ReviewedDailyFact):
        matching = [
            f
            for f in facts
            if "reviewed_fact_target" not in f
            and f.get("kind") == condition.fact_kind
            and f.get("verified") is True
            and (
                (
                    condition.validity_scope == "TRADE_DATE"
                    and f.get("trade_date") == str(series.bars[-1].trade_date)
                )
                or (
                    condition.validity_scope == "SIGNAL"
                    and signal_id is not None
                    and f.get("signal_id") == signal_id
                )
            )
        ]
        if not matching:
            return missing("REVIEWED_FACT_REQUIRED")
        return evidence_model(
            outcome="SATISFIED",
            fact_ids=tuple(f["id"] for f in matching),
            bar_ids=(series.bars[-1].bar_id,),
            **base,
        )
    offset = condition.offset
    if offset >= len(series.bars):
        return missing("DAILY_HISTORY_MISSING")
    index = len(series.bars) - 1 - offset
    ma20_references = None
    if (ma20_sessions is not None
            and isinstance(condition, DailyCloseSequence | DailyIndicatorCompare)
            and isinstance(condition.reference, DynamicDailyReference)
            and condition.reference.indicator == "MA20"
            and (isinstance(condition, DailyCloseSequence) or condition.indicator == "MA20")):
        ma20_references = _ma20_session_indices(condition, series, ma20_sessions)
        if ma20_references is None:
            return missing("MA20_EXCHANGE_SESSION_UNVERIFIED")
        index = next(reversed(ma20_references))
    bar = series.bars[index]
    used = [bar]
    indicators = None

    def indicator(name, parameters, point_index):
        nonlocal indicators
        if point_index < 0 or parameters != PARAMETERS[name]:
            return None
        if name.startswith("MACD") and point_index + 1 < macd_min_observations:
            return None
        if indicators is None:
            indicators = calculate_daily_ta_v2(series)
        return indicators[point_index][name]

    def reference(ref, at_index):
        if isinstance(ref, FixedDailyReference) or (
            schema11 and isinstance(ref, Schema11FixedIndicatorReference)
        ):
            return ref.value
        if isinstance(ref, DynamicDailyReference):
            point_index = (at_index - ref.offset if ma20_references is None
                           else ma20_references[at_index])
            value = indicator(ref.indicator, ref.parameters, point_index)
            if point_index >= 0:
                used.append(series.bars[point_index])
            return value
        return None

    operands = []
    if isinstance(condition, DailyPriceInRange):
        left = getattr(bar, condition.field)
        operands = [left, condition.range.low_fen, condition.range.high_fen]
        satisfied = condition.range.contains(left)
    elif isinstance(condition, DailyPriceCompare | DailyIndicatorCompare) or (
        schema11 and isinstance(condition, Schema11IndicatorCompare)
    ):
        left = (
            getattr(bar, condition.field)
            if isinstance(condition, DailyPriceCompare)
            else indicator(condition.indicator, condition.parameters, index)
        )
        right = reference(condition.reference, index)
        if (
            isinstance(condition, DailyPriceCompare)
            and isinstance(condition.reference, DynamicDailyReference)
            and right is not None
        ):
            if condition.reference.indicator in {"RSI14", "BOLL_BANDWIDTH"}:
                return missing("REFERENCE_UNIT_MISMATCH")
            right *= 100
        if isinstance(condition.reference, FixedDailyReference) or (
            schema11 and isinstance(condition.reference, Schema11FixedIndicatorReference)
        ):
            expected = "FEN" if isinstance(condition, DailyPriceCompare) else "INDICATOR"
            if condition.reference.unit != expected:
                return missing("REFERENCE_UNIT_MISMATCH")
        if left is None or right is None:
            return missing("INDICATOR_HISTORY_OR_PARAMETERS_UNVERIFIED")
        operands = [left, right]
        satisfied = compare(left, condition.comparator, right)
    elif isinstance(condition, DailyVolumeRatio):
        prior = series.bars[max(0, index - condition.window) : index]
        if len(prior) != condition.window:
            return missing("DAILY_HISTORY_MISSING")
        used.extend(prior)
        denominator = sum(Decimal(b.volume_shares) for b in prior) / len(prior)
        if denominator == 0:
            return missing("ZERO_VOLUME_BASELINE")
        ratio = Decimal(bar.volume_shares) / denominator
        operands = [bar.volume_shares, denominator, ratio, condition.ratio]
        satisfied = compare(ratio, condition.comparator, condition.ratio)
    elif isinstance(condition, DailyCandleRatio):
        denominator = bar.high - bar.low
        if not denominator:
            return missing("ZERO_CANDLE_RANGE")
        numerator = {
            "LOWER_WICK": min(bar.open, bar.close) - bar.low,
            "UPPER_WICK": bar.high - max(bar.open, bar.close),
            "BODY": abs(bar.close - bar.open),
        }[condition.component]
        ratio = numerator / denominator
        operands = [numerator, denominator, ratio, condition.ratio]
        satisfied = compare(ratio, condition.comparator, condition.ratio)
    elif isinstance(condition, DailyCloseSequence):
        window_indices = (range(max(0, index - condition.sessions + 1), index + 1)
                          if ma20_references is None else tuple(ma20_references))
        window = tuple(series.bars[point] for point in window_indices)
        if len(window) != condition.sessions:
            return missing("DAILY_HISTORY_MISSING")
        used.extend(window)
        operands = [b.close for b in window]
        if condition.mode == "PAIRWISE_NONDECREASING":
            satisfied = all(
                a.close <= b.close for a, b in zip(window[:-1], window[1:], strict=True)
            )
        else:
            refs = [reference(condition.reference, point) for point in window_indices]
            if any(r is None for r in refs):
                return missing("INDICATOR_HISTORY_OR_PARAMETERS_UNVERIFIED")
            if isinstance(condition.reference, DynamicDailyReference):
                refs = [r * 100 for r in refs]
            satisfied = all(
                compare(b.close, condition.comparator, r) for b, r in zip(window, refs, strict=True)
            )
            operands.extend(refs)
    else:
        return missing("UNSUPPORTED_DAILY_CONDITION")
    unique = {b.bar_id: b for b in used}
    return evidence_model(
        outcome="SATISFIED" if satisfied else "UNSATISFIED",
        operands=tuple(str(v) for v in operands),
        bar_ids=tuple(unique),
        session_dates=tuple(b.trade_date for b in unique.values()),
        **base,
    )


class Schema11DailyConditionEvidence(DailyValue):
    """Offline evidence with its own condition tree, outside legacy evidence types."""

    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]
    condition: Schema11Condition
    bar_ids: tuple[str, ...] = ()
    session_dates: tuple[date, ...] = ()
    basis_id: str | None = None
    operands: tuple[str, ...] = ()
    fact_ids: tuple[str, ...] = ()
    reason: str | None = None
    children: tuple[Schema11DailyConditionEvidence, ...] = ()


_SCHEMA11_GROUPS = (Schema11All, Schema11Any)
_SCHEMA11_DAILY_LEAVES = (UnifiedPriceCompare, DailyVolumeRatio, Schema11IndicatorCompare)
_SCHEMA11_ONLY_NODES = (*_SCHEMA11_GROUPS, Schema11IndicatorCompare)


def evaluate_schema11_daily_condition(
    condition: Schema11Condition,
    series: DailySeries | None,
) -> Schema11DailyConditionEvidence:
    """Evaluate a bounded Schema11 daily tree explicitly, without runtime authority."""
    if not isinstance(condition, (*_SCHEMA11_GROUPS, *_SCHEMA11_DAILY_LEAVES)):
        raise TypeError("expected a typed Schema11 daily condition")
    raw = condition.model_dump(mode="json")
    Schema11TradePlan.bounded_conditions(raw)
    condition = TypeAdapter(Schema11Condition).validate_python(raw)
    if any(not isinstance(leaf, _SCHEMA11_DAILY_LEAVES) for leaf in condition_leaves(condition)):
        raise ValueError("condition is outside the Schema11 offline daily scope")
    if series is not None:
        if not isinstance(series, DailySeries):
            raise TypeError("expected a certified daily series")
        series = DailySeries.model_validate(series.model_dump())
    return _evaluate_daily_condition(
        condition, series, facts=(), signal_id=None, macd_min_observations=500,
        evidence_model=Schema11DailyConditionEvidence, history_limit=500, schema11=True,
    )
