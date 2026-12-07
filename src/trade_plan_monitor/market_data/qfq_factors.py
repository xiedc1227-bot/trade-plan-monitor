"""Resolve same-date Tushare factor conflicts using exchange-session continuity."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, DecimalException
from fractions import Fraction
from hashlib import sha256
from itertools import pairwise
from json import dumps
from typing import Any

from trade_plan_monitor.market_data.daily_data import DailyAdmissionError
from trade_plan_monitor.market_data.models import DailyBar

QFQ_FACTOR_CONTRACT = "QFQ_FACTOR_CONTINUITY_V1"
CONTINUITY_UNVERIFIED = "DAILY_QFQ_FACTOR_CONTINUITY_UNVERIFIED"
FEN_MISMATCH = "DAILY_QFQ_FACTOR_FEN_MISMATCH"
BASIS_UNVERIFIED = "PRICE_BASIS_UNVERIFIED"

# Use the same normalized digit bound as other Tushare stock evidence.
_MAX_FACTOR_DIGITS = 640
_PRICE_FIELDS = ("open", "high", "low", "close")


@dataclass(frozen=True, slots=True)
class QfqFactorBatch:
    symbol: str
    start: date
    end: date
    received_at: datetime
    rows: tuple[tuple[date, str], ...]


@dataclass(frozen=True, slots=True)
class QfqFactorResolution:
    factors: dict[date, Decimal]
    corporate_action_dates: tuple[date, ...]
    evidence: dict[str, Any]


class QfqFactorResolutionError(DailyAdmissionError):
    def __init__(self, code: str, evidence: dict[str, Any]):
        self.evidence = {**evidence, "blocker": code}
        super().__init__(code)


def _digest(value: object) -> str:
    encoded = dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode()).hexdigest()


def _factor(raw: str) -> Decimal:
    if not 1 <= len(raw) <= _MAX_FACTOR_DIGITS:
        raise ValueError("invalid adjustment factor length")
    value = Decimal(raw)
    if not value.is_finite() or value <= 0:
        raise ValueError("invalid adjustment factor")
    _, digits, exponent = value.as_tuple()
    if abs(exponent) > _MAX_FACTOR_DIGITS or len(digits) > _MAX_FACTOR_DIGITS:
        raise ValueError("invalid adjustment factor scale")
    expanded = format(value, "f")
    if len(expanded) > _MAX_FACTOR_DIGITS:
        raise ValueError("adjustment factor expansion is too long")
    return Decimal(expanded.rstrip("0").rstrip(".") if "." in expanded else expanded)


def _rounded_fen(raw_fen: int, ratio: Fraction) -> int:
    """Round a non-negative exact rational price to the nearest fen, ties up."""
    price = raw_fen * ratio
    return (2 * price.numerator + price.denominator) // (2 * price.denominator)


def _compare_bars(raw_bars, candidates, anchor_date):
    anchor_factors = candidates[anchor_date]
    min_anchor = Fraction(min(anchor_factors))
    max_anchor = Fraction(max(anchor_factors))
    comparisons = []
    first_difference = None
    for bar in raw_bars:
        if bar.trade_date == anchor_date:
            lower = upper = Fraction(1)
        else:
            day_factors = candidates[bar.trade_date]
            lower = Fraction(min(day_factors)) / max_anchor
            upper = Fraction(max(day_factors)) / min_anchor
        prices = {}
        day = bar.trade_date.isoformat()
        for field in _PRICE_FIELDS:
            raw_fen = getattr(bar, f"{field}_fen")
            minimum = _rounded_fen(raw_fen, lower)
            maximum = _rounded_fen(raw_fen, upper)
            prices[field] = [minimum, maximum]
            if first_difference is None and minimum != maximum:
                first_difference = {
                    "date": day, "field": field, "minimum_fen": minimum, "maximum_fen": maximum,
                }
        comparisons.append({"date": day, "prices": prices})
    return comparisons, first_difference


def resolve_qfq_factors(
    *,
    batch: QfqFactorBatch,
    raw_bars: tuple[DailyBar, ...],
    session_dates: tuple[date, ...],
    adjustment_as_of: date,
    cutoff: datetime,
) -> QfqFactorResolution:
    """Require both immediate-session continuity and factor-invariant fen prices."""
    bar_dates = tuple(bar.trade_date for bar in raw_bars)
    sessions = tuple(day for day in session_dates if day <= adjustment_as_of)
    raw_candidates: dict[date, list[str]] = defaultdict(list)
    for day, raw in sorted(batch.rows):
        raw_candidates[day].append(raw)
    evidence = {
        "contract": QFQ_FACTOR_CONTRACT,
        "provider": "Tushare",
        "symbol": batch.symbol,
        "source_start": str(batch.start),
        "source_end": str(batch.end),
        "source_received_at": batch.received_at.isoformat(),
        "source_sha256": _digest({str(day): values for day, values in raw_candidates.items()}),
        "source_duplicate_rows": {
            str(day): values for day, values in raw_candidates.items() if len(values) > 1
        },
        "cutoff": cutoff.isoformat(),
        "anchor_date": str(adjustment_as_of),
        "window_start": str(bar_dates[0]) if bar_dates else None,
        "window_end": str(bar_dates[-1]) if bar_dates else None,
        "window_sha256": _digest({
            "bars": [bar.model_dump_json() for bar in raw_bars],
            "sessions": [str(day) for day in sessions],
        }),
        "bar_count": len(raw_bars),
        "rounding": "HALF_UP_INTEGER_FEN",
        "conflicts": [],
        "comparisons": [],
        "first_difference": None,
        "corporate_action_dates": [],
        "corporate_action_boundaries": [],
        "blocker": None,
    }
    if (
        not raw_bars
        or bar_dates != tuple(sorted(set(bar_dates)))
        or sessions != tuple(sorted(set(sessions)))
        or not set(bar_dates) <= set(sessions)
        or not batch.start <= bar_dates[0] <= bar_dates[-1] <= adjustment_as_of
        or adjustment_as_of != batch.end
        or batch.received_at.utcoffset() is None
        or cutoff.utcoffset() is None
        or batch.received_at > cutoff
        or adjustment_as_of > cutoff.date()
        or any(bar.symbol != batch.symbol or not bar.is_official or bar.received_at > cutoff
               for bar in raw_bars)
    ):
        raise QfqFactorResolutionError(BASIS_UNVERIFIED, evidence)

    candidates = {}
    invalid = {}
    for day, values in raw_candidates.items():
        try:
            if not batch.start <= day <= batch.end:
                raise ValueError("factor date outside its source window")
            candidates[day] = tuple(sorted({_factor(value) for value in values}))
        except (ValueError, DecimalException):
            invalid[str(day)] = values
    required = set(bar_dates) | {adjustment_as_of}
    missing = required - raw_candidates.keys()
    if missing or invalid:
        evidence["missing_dates"] = [str(day) for day in sorted(missing)]
        evidence["invalid_candidates"] = invalid
        raise QfqFactorResolutionError(BASIS_UNVERIFIED, evidence)

    adjacent_sessions = {
        day: (sessions[index - 1:index] + sessions[index + 1:index + 2])
        for index, day in enumerate(sessions)
    }
    dated_window = {
        day for day in sessions
        if bar_dates[0] <= day and day in candidates
    }
    selected = {}
    conflicts = []
    for day in sorted(dated_window | required):
        available = candidates[day]
        if len(available) == 1:
            selected[day] = available[0]
            continue
        nearby = adjacent_sessions.get(day, ())
        sides = tuple(candidates.get(neighbor, ()) for neighbor in nearby)
        side_count = 1 if day == sessions[-1] else 2
        match = (
            sides[0][0]
            if len(sides) == side_count and all(len(side) == 1 for side in sides)
            and all(side == sides[0] for side in sides)
            and sides[0][0] in available
            else None
        )
        conflict = {
            "date": str(day),
            "candidates": raw_candidates[day],
            "normalized_candidates": [str(item) for item in available],
            "adjacent": {str(neighbor): [str(item) for item in factors]
                         for neighbor, factors in zip(nearby, sides, strict=True)},
            "continuity_match": None if match is None else str(match),
            "selected": None,
        }
        conflicts.append(conflict)
        if match is not None:
            selected[day] = match

    evidence["conflicts"] = conflicts
    if any(conflict["continuity_match"] is None for conflict in conflicts):
        raise QfqFactorResolutionError(CONTINUITY_UNVERIFIED, evidence)
    if conflicts:
        comparisons, difference = _compare_bars(raw_bars, candidates, adjustment_as_of)
        evidence["comparisons"] = comparisons
        evidence["first_difference"] = difference
        if difference is not None:
            raise QfqFactorResolutionError(FEN_MISMATCH, evidence)
        for conflict in conflicts:
            conflict["selected"] = conflict["continuity_match"]
    boundary_factors = {day: selected[day] for day in dated_window}
    first_bar = bar_dates[0]
    previous_session = next((day for day in adjacent_sessions[first_bar] if day < first_bar), None)
    previous_factors = candidates.get(previous_session, ())
    if len(previous_factors) == 1:
        # A change on the first admitted day is in the window.
        boundary_factors[previous_session] = previous_factors[0]
    shifts = tuple(
        (previous, day) for previous, day in pairwise(sorted(boundary_factors))
        if boundary_factors[previous] != boundary_factors[day]
    )
    actions = tuple(day for _, day in shifts)
    evidence["corporate_action_dates"] = [str(day) for day in actions]
    evidence["corporate_action_boundaries"] = [
        {"previous_date": str(previous), "previous_factor": str(boundary_factors[previous]),
         "date": str(day), "factor": str(selected[day])}
        for previous, day in shifts
    ]
    return QfqFactorResolution(selected, actions, evidence)
