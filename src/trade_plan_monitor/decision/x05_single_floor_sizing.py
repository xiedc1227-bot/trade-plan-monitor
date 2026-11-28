"""Offline X05 quantity and capacity calculation over admitted operands."""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from math import gcd
from typing import Literal

from trade_plan_monitor.decision.market_regime import Regime
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.p2_policy_models import MAX_SAFE
from trade_plan_monitor.domain.x05_single_floor_plan import Schema12OfflinePlan
from trade_plan_monitor.market_index.canonical import canonical_decimal


@dataclass(frozen=True, slots=True)
class SingleFloorSizingResult:
    blocker: str | None
    confirmation_group: Literal["S0", "S1"] | None = None
    tier_index: int | None = None
    upper_bound: Fraction | None = None
    candidate_quantity: int | None = None
    authority_granted: Literal[False] = field(default=False, init=False)


def _finite_operand(value: Decimal | None) -> bool:
    if not isinstance(value, Decimal):
        return False
    try:
        canonical_decimal(value)
    except ValueError:
        return False
    return True


def calculate_x05_single_floor(
    plan: Schema12OfflinePlan,
    *,
    atr_fen: Decimal | None,
    close_fen: Decimal | None,
    quote_comparable: bool,
    regime: Regime,
    minimum: int | None,
    increment: int | None,
    total_qty: int | None,
) -> SingleFloorSizingResult:
    """Use same-session QFQ operands and official grid values supplied by the caller."""
    if type(plan) is not Schema12OfflinePlan:
        raise TypeError("single-floor sizing requires an exact offline Schema12 plan")
    if regime == "BROKEN":
        return SingleFloorSizingResult("MARKET_BROKEN")
    if regime not in {"NORMAL_TRANSITION", "WEAK"}:
        return SingleFloorSizingResult("MARKET_INPUT_UNKNOWN")
    if (quote_comparable is not True or not _finite_operand(atr_fen)
            or not _finite_operand(close_fen) or atr_fen < 0 or close_fen <= 0):
        return SingleFloorSizingResult("VOLATILITY_INPUT_UNKNOWN")
    if any(type(value) is not int or not 0 < value <= MAX_SAFE for value in (minimum, increment)):
        return SingleFloorSizingResult("MARKET_RULES_UNKNOWN")

    rule, = plan.ordinary_rules
    sizing = rule.pretrade_policy.sizing
    normal = regime == "NORMAL_TRANSITION"
    group = "S0" if normal else "S1"
    factor = rule.quantity_policy.normal_factor if normal else rule.quantity_policy.weak_factor
    ratio = Fraction(atr_fen) / Fraction(close_fen)
    tier_index, tier = next((i, tier) for i, tier in enumerate(sizing.tiers)
                            if Fraction(tier.lower) <= ratio
                            and (tier.upper is None or ratio < Fraction(tier.upper)))
    bound = sizing.base_qty * Fraction(tier.multiplier) * Fraction(factor)
    # Legal quantities are integers, so floor(bound) preserves exactly the same candidates.
    candidate = legal_quantity_floor(bound.numerator // bound.denominator,
                                     minimum=minimum, increment=increment)
    if candidate is None:
        blocker = ("MARKET_QUANTITY_INCOMPATIBLE" if minimum % gcd(100, increment)
                   else "MARKET_QUANTITY_BELOW_MINIMUM")
    elif type(total_qty) is not int or not 0 <= total_qty <= MAX_SAFE:
        blocker = "POSITION_UNKNOWN"
    elif candidate > plan.position.max_qty - total_qty:
        blocker = "MAX_QUANTITY_CAPACITY"
    else:
        blocker = None
    return SingleFloorSizingResult(blocker, group, tier_index, bound, candidate)
