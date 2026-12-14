"""Immutable values and allowlisted conditions for executable trade plans."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from trade_plan_monitor.domain.daily_plan_models import DailyTradePlan
from trade_plan_monitor.market_index.identity import (
    ReferenceMarketBinding,
    validate_reference_market_binding,
)
from trade_plan_monitor.market_index.models import ReturnWindow

PlanId = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    ),
]
AShareSymbol = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9]{6}\.(?:SH|SZ|BJ)$"),
]
PlanName = Annotated[str, StringConstraints(min_length=1, max_length=100)]
PositiveFen = Annotated[int, Field(strict=True, gt=0)]
BoardLotQuantity = Annotated[int, Field(strict=True, ge=0, multiple_of=100)]
PositiveBoardLotQuantity = Annotated[int, Field(strict=True, gt=0, multiple_of=100)]
PositiveVersion = Annotated[int, Field(strict=True, gt=0)]
StrictFlag = Annotated[bool, Field(strict=True)]
Market = Literal["SSE", "SZSE", "BSE"]
ConditionBars = Annotated[int, Field(strict=True, ge=1, le=500)]
ConditionHitCount = Annotated[int, Field(strict=True, ge=0, le=500)]
BoundedRatio = Annotated[
    Decimal,
    Field(gt=Decimal("0"), le=Decimal("10"), allow_inf_nan=False),
]
UnitRatio = Annotated[
    Decimal,
    Field(gt=Decimal("0"), le=Decimal("1"), allow_inf_nan=False),
]
PositiveIndicatorDelta = Annotated[
    Decimal,
    Field(gt=Decimal("0"), le=Decimal("100"), allow_inf_nan=False),
]
IndexSmaPeriod = Annotated[int, Field(strict=True, ge=2, le=250)]
IndexSmaLookback = Annotated[int, Field(strict=True, ge=1, le=60)]
IndexReturnWindowSize = Annotated[int, Field(strict=True, ge=1, le=250)]
PlanZone = Literal["LOW_BUY", "PRESSURE"]
PlanIndicator = Literal["EMA10", "MA20", "MA50", "MA200", "BOLL_MIDDLE"]
PressureLevel = Literal["PRESSURE_REFERENCE"]
RiskLevel = Literal["RISK_LINE"]
PositionBucket = Literal["CORE", "TACTICAL"]
_MAX_CONDITION_DEPTH = 4
_MAX_CONDITION_LEAVES = 50
_CANONICAL_RATIO_PATTERN = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?$")


def _canonical_threshold_ratio(value: object) -> Decimal:
    if type(value) not in {str, Decimal}:
        raise ValueError("threshold_ratio must be a canonical decimal string or Decimal")
    text = str(value)
    if _CANONICAL_RATIO_PATTERN.fullmatch(text) is None or text == "-0":
        raise ValueError("threshold_ratio must use canonical non-exponent decimal text")
    parsed = Decimal(text)
    if not parsed.is_finite():
        raise ValueError("threshold_ratio must be finite")
    return parsed


CanonicalThresholdRatio = Annotated[
    Decimal,
    BeforeValidator(_canonical_threshold_ratio),
    Field(strict=True, ge=Decimal("-1"), le=Decimal("10"), allow_inf_nan=False),
]


def _canonical_positive_ratio(value: object) -> Decimal:
    if type(value) not in {str, Decimal}:
        raise ValueError("minimum_ratio must be a canonical decimal string or Decimal")
    text = str(value)
    if _CANONICAL_RATIO_PATTERN.fullmatch(text) is None or text in {"-0", "0"}:
        raise ValueError("minimum_ratio must use positive canonical non-exponent decimal text")
    parsed = Decimal(text)
    if not parsed.is_finite():
        raise ValueError("minimum_ratio must be finite")
    return parsed


CanonicalPositiveRatio = Annotated[
    Decimal,
    BeforeValidator(_canonical_positive_ratio),
    Field(strict=True, gt=Decimal("0"), le=Decimal("10"), allow_inf_nan=False),
]


class _DomainValue(BaseModel):
    """Make all domain values closed and immutable at validation boundaries."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )


class PlanMetadata(_DomainValue):
    """Optional report provenance that never controls plan activation."""

    report_at: AwareDatetime | None = None
    reference_price_fen: PositiveFen | None = None


class ManualActivation(_DomainValue):
    """Activation that ends only through an explicit user command."""

    mode: Literal["MANUAL"] = "MANUAL"


class TradingDayActivation(_DomainValue):
    """Activation for one specified trading day."""

    mode: Literal["TRADING_DAY"] = "TRADING_DAY"
    trading_day: date


class DateRangeActivation(_DomainValue):
    """Activation for an inclusive calendar range interpreted by the runtime."""

    mode: Literal["DATE_RANGE"] = "DATE_RANGE"
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_date_order(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("activation start date cannot be after end date")
        return self


ActivationPolicy = Annotated[
    ManualActivation | TradingDayActivation | DateRangeActivation,
    Field(discriminator="mode"),
]


def activation_is_eligible_on(activation: ActivationPolicy, market_date: date) -> bool:
    """Return whether an activation policy authorizes one market date."""

    from trade_plan_monitor.domain.daily_plan_models import (
        DailyDayActivation,
        DailyManualActivation,
        DailyRangeActivation,
    )
    from trade_plan_monitor.domain.unified_plan_models import UnifiedFromDayActivation

    if isinstance(activation, UnifiedFromDayActivation):
        return activation.trading_day <= market_date
    if isinstance(activation, DailyManualActivation | DailyDayActivation | DailyRangeActivation):
        if activation.mode == "MANUAL":
            return True
        if activation.mode == "TRADING_DAY":
            return activation.trading_day == market_date
        return activation.start_date <= market_date <= activation.end_date
    if not isinstance(activation, ManualActivation | TradingDayActivation | DateRangeActivation):
        raise TypeError("activation must be an ActivationPolicy")
    if isinstance(market_date, datetime) or not isinstance(market_date, date):
        raise TypeError("market_date must be a date")
    if isinstance(activation, ManualActivation):
        return True
    if isinstance(activation, TradingDayActivation):
        return market_date == activation.trading_day
    return activation.start_date <= market_date <= activation.end_date


class PriceZone(_DomainValue):
    """One price interval expressed entirely in integer fen."""

    low_fen: PositiveFen
    high_fen: PositiveFen
    include_low: StrictFlag = True
    include_high: StrictFlag = True

    @model_validator(mode="after")
    def validate_bound_order(self) -> Self:
        if self.low_fen > self.high_fen:
            raise ValueError("price zone lower bound cannot exceed upper bound")
        return self


class PriceLevels(_DomainValue):
    """Named plan levels required by the deterministic decision engine."""

    low_buy: PriceZone
    pressure: PriceZone
    risk_line_fen: PositiveFen
    pressure_reference_fen: PositiveFen


class PositionPolicy(_DomainValue):
    """Planned core and tactical quantities in A-share board lots."""

    lot_size: Literal[100] = 100
    max_qty: PositiveBoardLotQuantity
    core_target_qty: BoardLotQuantity = 0
    tactical_target_qty: BoardLotQuantity = 0


class PriceInZoneCondition(_DomainValue):
    """Require the completed price to be inside one named plan zone."""

    type: Literal["PRICE_IN_ZONE"] = "PRICE_IN_ZONE"
    zone: PlanZone


class NoNewLowForBarsCondition(_DomainValue):
    """Require no new episode low for a bounded number of completed bars."""

    type: Literal["NO_NEW_LOW_FOR_BARS"] = "NO_NEW_LOW_FOR_BARS"
    bars: ConditionBars


class NonDecreasingCloseCondition(_DomainValue):
    """Require the latest completed close not to decline."""

    type: Literal["NON_DECREASING_CLOSE"] = "NON_DECREASING_CLOSE"


class VolumeToPreviousLteCondition(_DomainValue):
    """Bound latest completed-bar volume relative to the previous bar."""

    type: Literal["VOLUME_TO_PREVIOUS_LTE"] = "VOLUME_TO_PREVIOUS_LTE"
    max_ratio: BoundedRatio


class VolumeToMedianLteCondition(_DomainValue):
    """Bound latest volume relative to a bounded rolling median window."""

    type: Literal["VOLUME_TO_MEDIAN_LTE"] = "VOLUME_TO_MEDIAN_LTE"
    max_ratio: BoundedRatio
    window_bars: ConditionBars


class VolumeToMedianGteCondition(_DomainValue):
    """Require latest volume to meet a bounded rolling-median multiple."""

    type: Literal["VOLUME_TO_MEDIAN_GTE"] = "VOLUME_TO_MEDIAN_GTE"
    minimum_ratio: BoundedRatio
    window_bars: ConditionBars


class MacdHistImprovementGteCondition(_DomainValue):
    """Require a positive minimum MACD histogram improvement."""

    type: Literal["MACD_HIST_IMPROVEMENT_GTE"] = "MACD_HIST_IMPROVEMENT_GTE"
    minimum_improvement: PositiveIndicatorDelta


class PriceReclaimsIndicatorCondition(_DomainValue):
    """Require price to reclaim one named allowlisted indicator."""

    type: Literal["PRICE_RECLAIMS_INDICATOR"] = "PRICE_RECLAIMS_INDICATOR"
    indicator: PlanIndicator


class UpperWickRatioGteCondition(_DomainValue):
    """Require an upper-wick ratio at or above a unit-interval threshold."""

    type: Literal["UPPER_WICK_RATIO_GTE"] = "UPPER_WICK_RATIO_GTE"
    minimum_ratio: UnitRatio


class RetreatFromSessionHighGteCondition(_DomainValue):
    """Require retreat from the session high by a bounded ratio."""

    type: Literal["RETREAT_FROM_SESSION_HIGH_GTE"] = "RETREAT_FROM_SESSION_HIGH_GTE"
    minimum_ratio: UnitRatio


class CloseInBarLowerHalfCondition(_DomainValue):
    """Require the completed close to be in the lower half of its bar."""

    type: Literal["CLOSE_IN_BAR_LOWER_HALF"] = "CLOSE_IN_BAR_LOWER_HALF"


class ConsecutiveClosesBelowLevelCondition(_DomainValue):
    """Require bounded consecutive closes below the pressure reference."""

    type: Literal["CONSECUTIVE_CLOSES_BELOW_LEVEL"] = "CONSECUTIVE_CLOSES_BELOW_LEVEL"
    level: PressureLevel
    bars: ConditionBars


class OfficialCloseBelowLevelCondition(_DomainValue):
    """Require the official daily close below the named risk level."""

    type: Literal["OFFICIAL_CLOSE_BELOW_LEVEL"] = "OFFICIAL_CLOSE_BELOW_LEVEL"
    level: RiskLevel


class NextTradingDayRecoveryCondition(_DomainValue):
    """Require next-trading-day recovery of the named risk level."""

    type: Literal["NEXT_TRADING_DAY_RECOVERY"] = "NEXT_TRADING_DAY_RECOVERY"
    level: RiskLevel


class PositionBucketAvailableCondition(_DomainValue):
    """Require capacity in one named planned position bucket."""

    type: Literal["POSITION_BUCKET_AVAILABLE"] = "POSITION_BUCKET_AVAILABLE"
    bucket: PositionBucket


class SellableQuantityGteCondition(_DomainValue):
    """Require a minimum sellable quantity in one explicit position bucket."""

    type: Literal["SELLABLE_QUANTITY_GTE"] = "SELLABLE_QUANTITY_GTE"
    bucket: PositionBucket
    quantity: PositiveBoardLotQuantity


class ManualEventRiskClearCondition(_DomainValue):
    """Require the user-controlled material event-risk flag to be clear."""

    type: Literal["MANUAL_EVENT_RISK_CLEAR"] = "MANUAL_EVENT_RISK_CLEAR"


class DistanceFromLimitDownGteCondition(_DomainValue):
    """Require a minimum unit-ratio distance from the daily limit-down price."""

    type: Literal["DISTANCE_FROM_LIMIT_DOWN_GTE"] = "DISTANCE_FROM_LIMIT_DOWN_GTE"
    minimum_ratio: UnitRatio


class LowerBandHitsLteCondition(_DomainValue):
    """Bound lower-Bollinger-band hits inside a bounded rolling window."""

    type: Literal["LOWER_BAND_HITS_LTE"] = "LOWER_BAND_HITS_LTE"
    max_hits: ConditionHitCount
    window_bars: ConditionBars

    @model_validator(mode="after")
    def validate_hit_window(self) -> Self:
        if self.max_hits > self.window_bars:
            raise ValueError("lower-band hit count cannot exceed its window")
        return self


class IndexCloseGteMaCondition(_DomainValue):
    """Require the completed reference-index close at or above one SMA."""

    type: Literal["INDEX_CLOSE_GTE_MA"] = "INDEX_CLOSE_GTE_MA"
    index_role: Literal["BOARD_REFERENCE"]
    period: IndexSmaPeriod


class IndexCloseLteMaCondition(_DomainValue):
    """Require the completed reference-index close at or below one SMA."""

    type: Literal["INDEX_CLOSE_LTE_MA"] = "INDEX_CLOSE_LTE_MA"
    index_role: Literal["BOARD_REFERENCE"]
    period: IndexSmaPeriod


class IndexMaNonDecreasingCondition(_DomainValue):
    """Require one reference-index SMA not to decline across a lookback."""

    type: Literal["INDEX_MA_NON_DECREASING"] = "INDEX_MA_NON_DECREASING"
    index_role: Literal["BOARD_REFERENCE"]
    period: IndexSmaPeriod
    lookback: IndexSmaLookback


class IndexMaNonIncreasingCondition(_DomainValue):
    """Require one reference-index SMA not to rise across a lookback."""

    type: Literal["INDEX_MA_NON_INCREASING"] = "INDEX_MA_NON_INCREASING"
    index_role: Literal["BOARD_REFERENCE"]
    period: IndexSmaPeriod
    lookback: IndexSmaLookback


class IndexReturnGteCondition(_DomainValue):
    """Require a reference-index return at or above an exact threshold."""

    type: Literal["INDEX_RETURN_GTE"] = "INDEX_RETURN_GTE"
    index_role: Literal["BOARD_REFERENCE"]
    window: ReturnWindow
    window_size: IndexReturnWindowSize
    threshold_ratio: CanonicalThresholdRatio


class IndexReturnLteCondition(_DomainValue):
    """Require a reference-index return at or below an exact threshold."""

    type: Literal["INDEX_RETURN_LTE"] = "INDEX_RETURN_LTE"
    index_role: Literal["BOARD_REFERENCE"]
    window: ReturnWindow
    window_size: IndexReturnWindowSize
    threshold_ratio: CanonicalThresholdRatio


class AllCondition(_DomainValue):
    """Require every child condition to be true."""

    type: Literal["ALL"] = "ALL"
    conditions: tuple[ConditionNode, ...] = Field(
        min_length=1,
        max_length=_MAX_CONDITION_LEAVES,
    )


class AnyCondition(_DomainValue):
    """Require at least one child condition to be true."""

    type: Literal["ANY"] = "ANY"
    conditions: tuple[ConditionNode, ...] = Field(
        min_length=1,
        max_length=_MAX_CONDITION_LEAVES,
    )


ConditionNode = Annotated[
    PriceInZoneCondition
    | NoNewLowForBarsCondition
    | NonDecreasingCloseCondition
    | VolumeToPreviousLteCondition
    | VolumeToMedianLteCondition
    | VolumeToMedianGteCondition
    | MacdHistImprovementGteCondition
    | PriceReclaimsIndicatorCondition
    | UpperWickRatioGteCondition
    | RetreatFromSessionHighGteCondition
    | CloseInBarLowerHalfCondition
    | ConsecutiveClosesBelowLevelCondition
    | OfficialCloseBelowLevelCondition
    | NextTradingDayRecoveryCondition
    | PositionBucketAvailableCondition
    | SellableQuantityGteCondition
    | ManualEventRiskClearCondition
    | DistanceFromLimitDownGteCondition
    | LowerBandHitsLteCondition
    | IndexCloseGteMaCondition
    | IndexCloseLteMaCondition
    | IndexMaNonDecreasingCondition
    | IndexMaNonIncreasingCondition
    | IndexReturnGteCondition
    | IndexReturnLteCondition
    | AllCondition
    | AnyCondition,
    Field(discriminator="type"),
]

AllCondition.model_rebuild()
AnyCondition.model_rebuild()


def _condition_tag_and_children(node: object) -> tuple[object, object]:
    if isinstance(node, Mapping):
        return node.get("type"), node.get("conditions")
    return getattr(node, "type", None), getattr(node, "conditions", None)


def _count_condition_leaves(root: object) -> int:
    """Count leaves while failing closed on unsafe raw or validated structure."""

    stack = [(root, 1)]
    seen_composites: set[int] = set()
    leaf_count = 0

    while stack:
        node, depth = stack.pop()
        if depth > _MAX_CONDITION_DEPTH:
            raise ValueError(f"condition nesting depth cannot exceed {_MAX_CONDITION_DEPTH}")

        tag, children = _condition_tag_and_children(node)
        if tag not in {"ALL", "ANY"}:
            leaf_count += 1
            if leaf_count > _MAX_CONDITION_LEAVES:
                raise ValueError(
                    f"condition leaf count cannot exceed {_MAX_CONDITION_LEAVES} per plan"
                )
            continue

        identity = id(node)
        if identity in seen_composites:
            raise ValueError("condition tree cannot contain repeated or cyclic composites")
        seen_composites.add(identity)

        if not isinstance(children, Sequence) or isinstance(children, (str, bytes)):
            continue
        if len(children) > _MAX_CONDITION_LEAVES:
            raise ValueError(
                f"logical condition cannot contain more than {_MAX_CONDITION_LEAVES} children"
            )
        stack.extend((child, depth + 1) for child in children)

    return leaf_count


def _contains_index_condition(root: object) -> bool:
    stack = [root]
    while stack:
        node = stack.pop()
        tag, children = _condition_tag_and_children(node)
        if isinstance(tag, str) and tag.startswith("INDEX_"):
            return True
        if (
            tag in {"ALL", "ANY"}
            and isinstance(children, Sequence)
            and not isinstance(
                children,
                (str, bytes),
            )
        ):
            stack.extend(children)
    return False


class _ConditionPolicy(_DomainValue):
    """Validate one policy condition tree before recursive model construction."""

    condition: ConditionNode

    @field_validator("condition", mode="before")
    @classmethod
    def validate_condition_structure(cls, value: object) -> object:
        _count_condition_leaves(value)
        return value


class EntryPolicy(_ConditionPolicy):
    """Typed condition tree that gates entry reminders."""


class ReductionPolicy(_ConditionPolicy):
    """Typed condition tree that gates pressure reduction reminders."""


class RiskPolicy(_ConditionPolicy):
    """Typed condition tree that gates close-risk reminders."""


class BlockerPolicy(_ConditionPolicy):
    """Typed condition tree that must clear before an action is eligible."""


class MonitoringPolicy(_DomainValue):
    """Allowlisted evidence timeframe and indicator formula contract."""

    timeframe_minutes: Literal[5] = 5
    indicator_formula_version: Literal["ta-v1"] = "ta-v1"


class ExplicitPositionPolicy(_DomainValue):
    """Actual-inventory limits for Schema v3 explicit rules."""

    inventory_scope: Literal["ALL_REGISTERED"] = "ALL_REGISTERED"
    lot_size: Literal[100] = 100
    max_qty: PositiveBoardLotQuantity


class CompletedCloseInRangeCondition(_DomainValue):
    """Match one completed five-minute close against an exact fen interval."""

    type: Literal["COMPLETED_CLOSE_IN_RANGE"] = "COMPLETED_CLOSE_IN_RANGE"
    low_fen: PositiveFen
    high_fen: PositiveFen
    include_low: StrictFlag
    include_high: StrictFlag

    @model_validator(mode="after")
    def validate_nonempty_interval(self) -> Self:
        if self.low_fen > self.high_fen:
            raise ValueError("price range lower bound cannot exceed upper bound")
        if self.low_fen == self.high_fen and not (self.include_low and self.include_high):
            raise ValueError("price range must contain at least one integer-fen price")
        return self


class VolumeToMeanGteCondition(_DomainValue):
    """Compare current volume with the exact preceding completed-bar mean."""

    type: Literal["VOLUME_TO_MEAN_GTE"] = "VOLUME_TO_MEAN_GTE"
    window_bars: ConditionBars
    minimum_ratio: CanonicalPositiveRatio
    history_scope: Literal["CONTIGUOUS_TRADING_BARS"]


class CompletedCloseBelowCondition(_DomainValue):
    """Match one completed five-minute close strictly below a fen threshold."""

    type: Literal["COMPLETED_CLOSE_BELOW"] = "COMPLETED_CLOSE_BELOW"
    price_fen: PositiveFen


class ExplicitAllCondition(_DomainValue):
    type: Literal["ALL"] = "ALL"
    conditions: tuple[ExplicitConditionNode, ...] = Field(
        min_length=1,
        max_length=_MAX_CONDITION_LEAVES,
    )


class ExplicitAnyCondition(_DomainValue):
    type: Literal["ANY"] = "ANY"
    conditions: tuple[ExplicitConditionNode, ...] = Field(
        min_length=1,
        max_length=_MAX_CONDITION_LEAVES,
    )


ExplicitConditionNode = Annotated[
    CompletedCloseInRangeCondition
    | VolumeToMeanGteCondition
    | CompletedCloseBelowCondition
    | ManualEventRiskClearCondition
    | ExplicitAllCondition
    | ExplicitAnyCondition,
    Field(discriminator="type"),
]

ExplicitAllCondition.model_rebuild()
ExplicitAnyCondition.model_rebuild()


class CompletedBarConfirmation(_DomainValue):
    kind: Literal["COMPLETED_BAR_CLOSE"] = "COMPLETED_BAR_CLOSE"
    timeframe_minutes: Literal[5] = 5


class ExplicitRepeatPolicy(_DomainValue):
    mode: Literal["ONCE_PER_ACTIVATION", "EACH_QUALIFYING_BAR"]


class ExplicitBuyAction(_DomainValue):
    type: Literal["BUY"] = "BUY"
    quantity: PositiveBoardLotQuantity


class ExplicitSellAction(_DomainValue):
    type: Literal["SELL"] = "SELL"
    quantity: PositiveBoardLotQuantity
    inventory_scope: Literal["ALL_REGISTERED"] = "ALL_REGISTERED"


class ExplicitRiskAlertAction(_DomainValue):
    type: Literal["RISK_ALERT"] = "RISK_ALERT"


ExplicitAction = Annotated[
    ExplicitBuyAction | ExplicitSellAction | ExplicitRiskAlertAction,
    Field(discriminator="type"),
]


class ExplicitRule(_DomainValue):
    rule_id: PlanId
    condition: ExplicitConditionNode
    action: ExplicitAction
    confirmation: CompletedBarConfirmation
    repeat_policy: ExplicitRepeatPolicy
    safety_conditions: ExplicitConditionNode | None

    @field_validator("condition", "safety_conditions", mode="before")
    @classmethod
    def validate_condition_structure(cls, value: object) -> object:
        if value is not None:
            _count_condition_leaves(value)
        return value

    @model_validator(mode="after")
    def validate_manual_risk_scope(self) -> Self:
        if _contains_condition_type(self.condition, "MANUAL_EVENT_RISK_CLEAR"):
            raise ValueError("MANUAL_EVENT_RISK_CLEAR is allowed only in safety_conditions")
        return self


class ExplicitConflictPolicy(_DomainValue):
    trade_conflict: Literal["BLOCK_BOTH"] = "BLOCK_BOTH"
    risk_conflict: Literal["RISK_ONLY", "RISK_WITH_SELL_BLOCK_BUY"]


def _contains_condition_type(root: object, expected_type: str) -> bool:
    stack = [root]
    while stack:
        node = stack.pop()
        tag, children = _condition_tag_and_children(node)
        if tag == expected_type:
            return True
        if tag in {"ALL", "ANY"} and isinstance(children, Sequence) and not isinstance(
            children, (str, bytes)
        ):
            stack.extend(children)
    return False


class ExplicitTradePlan(_DomainValue):
    """Complete executable Schema v3 plan; partial drafts use a separate review model."""

    schema_version: Literal[3] = 3
    execution_mode: Literal["EXPLICIT_RULES"] = "EXPLICIT_RULES"
    execution_version: Literal["explicit-rules-v1"] = "explicit-rules-v1"
    plan_id: PlanId
    version: PositiveVersion
    symbol: AShareSymbol
    name: PlanName
    market: Market
    metadata: PlanMetadata
    activation: ActivationPolicy
    position: ExplicitPositionPolicy
    monitoring: MonitoringPolicy
    rules: tuple[ExplicitRule, ...] = Field(min_length=1, max_length=3)
    conflict_policy: ExplicitConflictPolicy

    @model_validator(mode="before")
    @classmethod
    def validate_plan_condition_limits(cls, data: object) -> object:
        if not isinstance(data, Mapping):
            return data
        leaf_count = 0
        rules = data.get("rules")
        if isinstance(rules, Sequence) and not isinstance(rules, (str, bytes)):
            for rule in rules:
                if not isinstance(rule, Mapping):
                    continue
                for key in ("condition", "safety_conditions"):
                    root = rule.get(key)
                    if root is not None:
                        leaf_count += _count_condition_leaves(root)
        if leaf_count > _MAX_CONDITION_LEAVES:
            raise ValueError(
                f"condition leaf count cannot exceed {_MAX_CONDITION_LEAVES} per plan"
            )
        return data

    @model_validator(mode="after")
    def validate_rule_id_and_action_uniqueness(self) -> Self:
        rule_ids = [rule.rule_id for rule in self.rules]
        if len(rule_ids) != len(set(rule_ids)):
            raise ValueError("explicit rule_id values must be unique")
        action_types = [rule.action.type for rule in self.rules]
        if len(action_types) != len(set(action_types)):
            raise ValueError("explicit plans allow at most one rule per action type")
        return self


class TradePlan(_DomainValue):
    """One immutable, validated version of an executable trade plan."""

    schema_version: Literal[1, 2] = 1
    plan_id: PlanId
    version: PositiveVersion
    symbol: AShareSymbol
    name: PlanName
    market: Market
    metadata: PlanMetadata
    activation: ActivationPolicy
    position: PositionPolicy
    levels: PriceLevels
    entry: EntryPolicy
    reduction: ReductionPolicy
    risk: RiskPolicy
    blockers: BlockerPolicy
    monitoring: MonitoringPolicy
    reference_market: ReferenceMarketBinding | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )

    @model_validator(mode="before")
    @classmethod
    def validate_schema_version_boundaries(cls, data: object) -> object:
        if not isinstance(data, Mapping):
            return data
        schema_version = data.get("schema_version", 1)
        roots: list[object] = []
        for policy_name in ("entry", "reduction", "risk", "blockers"):
            policy = data.get(policy_name)
            if isinstance(policy, Mapping):
                roots.append(policy.get("condition"))
            else:
                roots.append(getattr(policy, "condition", None))
        if schema_version == 1:
            if "reference_market" in data:
                raise ValueError("Schema v1 forbids reference_market")
            if any(_contains_index_condition(root) for root in roots if root is not None):
                raise ValueError("Schema v1 forbids market-index conditions")
        elif schema_version == 2 and data.get("reference_market") is None:
            raise ValueError("Schema v2 requires reference_market")
        return data

    @model_validator(mode="before")
    @classmethod
    def validate_plan_condition_limits(cls, data: object) -> object:
        if not isinstance(data, Mapping):
            return data

        leaf_count = 0
        for policy_name in ("entry", "reduction", "risk", "blockers"):
            policy = data.get(policy_name)
            if isinstance(policy, Mapping):
                condition = policy.get("condition")
            else:
                condition = getattr(policy, "condition", None)
            if condition is None:
                continue
            leaf_count += _count_condition_leaves(condition)
            if leaf_count > _MAX_CONDITION_LEAVES:
                raise ValueError(
                    f"condition leaf count cannot exceed {_MAX_CONDITION_LEAVES} per plan"
                )
        return data

    @model_validator(mode="after")
    def validate_reference_market_identity(self) -> Self:
        if self.schema_version == 1:
            if self.reference_market is not None:  # pragma: no cover - before guard
                raise ValueError("Schema v1 forbids reference_market")
            return self
        if self.reference_market is None:  # pragma: no cover - before guard
            raise ValueError("Schema v2 requires reference_market")
        validate_reference_market_binding(self.symbol, self.reference_market)
        return self


ExecutableTradePlan = TradePlan | ExplicitTradePlan | DailyTradePlan


__all__ = [
    "AShareSymbol",
    "ActivationPolicy",
    "AllCondition",
    "AnyCondition",
    "BlockerPolicy",
    "BoardLotQuantity",
    "CloseInBarLowerHalfCondition",
    "CompletedBarConfirmation",
    "CompletedCloseBelowCondition",
    "CompletedCloseInRangeCondition",
    "ConditionNode",
    "ConsecutiveClosesBelowLevelCondition",
    "DateRangeActivation",
    "DistanceFromLimitDownGteCondition",
    "EntryPolicy",
    "ExecutableTradePlan",
    "ExplicitAction",
    "ExplicitAllCondition",
    "ExplicitAnyCondition",
    "ExplicitBuyAction",
    "ExplicitConditionNode",
    "ExplicitConflictPolicy",
    "ExplicitPositionPolicy",
    "ExplicitRepeatPolicy",
    "ExplicitRiskAlertAction",
    "ExplicitRule",
    "ExplicitSellAction",
    "ExplicitTradePlan",
    "IndexCloseGteMaCondition",
    "IndexCloseLteMaCondition",
    "IndexMaNonDecreasingCondition",
    "IndexMaNonIncreasingCondition",
    "IndexReturnGteCondition",
    "IndexReturnLteCondition",
    "LowerBandHitsLteCondition",
    "MacdHistImprovementGteCondition",
    "ManualActivation",
    "ManualEventRiskClearCondition",
    "Market",
    "MonitoringPolicy",
    "NextTradingDayRecoveryCondition",
    "NoNewLowForBarsCondition",
    "NonDecreasingCloseCondition",
    "OfficialCloseBelowLevelCondition",
    "PlanMetadata",
    "PositionBucketAvailableCondition",
    "PositionPolicy",
    "PositiveFen",
    "PriceInZoneCondition",
    "PriceLevels",
    "PriceReclaimsIndicatorCondition",
    "PriceZone",
    "ReductionPolicy",
    "RetreatFromSessionHighGteCondition",
    "RiskPolicy",
    "SellableQuantityGteCondition",
    "TradePlan",
    "TradingDayActivation",
    "UpperWickRatioGteCondition",
    "VolumeToMedianGteCondition",
    "VolumeToMedianLteCondition",
    "VolumeToMeanGteCondition",
    "VolumeToPreviousLteCondition",
]
