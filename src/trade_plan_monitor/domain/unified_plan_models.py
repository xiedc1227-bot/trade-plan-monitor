"""Current condition-driven plan contract; historical schemas retain their exact codecs."""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, Tag, field_serializer, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from trade_plan_monitor.domain.daily_plan_models import (
    Comparator,
    DailyActivation,
    DailyCandleRatio,
    DailyCloseSequence,
    DailyDayActivation,
    DailyIndependentEvent,
    DailyIndicatorCompare,
    DailyManualActivation,
    DailyMetadata,
    DailyPriceCompare,
    DailyPriceInRange,
    DailyRangeActivation,
    DailyRiskBranch,
    DailyTradePlan,
    DailyTradingRules,
    DailyValidity,
    DailyValue,
    DailyVolumeRatio,
    DailyZone,
    DynamicDailyReference,
    Fen,
    FixedDailyReference,
    Identifier,
    Number,
    Offset,
    PositiveQty,
    PositiveWholeQty,
    ReviewedDailyFact,
    Text,
    WholeQty,
    required_daily_observations,
)
from trade_plan_monitor.domain.daily_scope import require_technical_text
from trade_plan_monitor.domain.risk_scope import RiskHoldingScope, risk_identity
from trade_plan_monitor.market_data.models import ShanghaiDatetime
from trade_plan_monitor.market_index.identity import MarketIndexCode, resolve_board_reference


class MinuteCloseInRange(DailyValue):
    type: Literal["MINUTE_CLOSE_IN_RANGE"]
    timeframe_minutes: Literal[5]
    low_fen: Fen
    high_fen: Fen
    include_low: bool = Field(strict=True)
    include_high: bool = Field(strict=True)

    @model_validator(mode="after")
    def nonempty(self) -> Self:
        if self.low_fen + (not self.include_low) > self.high_fen - (not self.include_high):
            raise ValueError("range contains no integer-fen tick")
        return self


class MinuteCloseBelow(DailyValue):
    type: Literal["MINUTE_CLOSE_BELOW"]
    timeframe_minutes: Literal[5]
    price_fen: Fen


class BuySuspensionDefinition(DailyValue):
    """One plan-wide persistent BUY guard; recovery is reviewed replacement only."""

    condition: MinuteCloseBelow
    effective_from: ShanghaiDatetime

    @field_validator("effective_from")
    @classmethod
    def explicit_five_minute_start(cls, value):
        # Nullable draft definitions reuse the same boundary rule.
        if value is not None and (value.minute % 5 or value.second or value.microsecond):
            raise ValueError("buy suspension start must be an exact five-minute boundary")
        return value


class MinuteVolumeToMeanGte(DailyValue):
    type: Literal["MINUTE_VOLUME_TO_MEAN_GTE"]
    timeframe_minutes: Literal[5]
    window_bars: int = Field(strict=True, ge=1, le=500)
    minimum_ratio: Decimal = Field(gt=0, le=10, allow_inf_nan=False)
    history_scope: Literal["CONTIGUOUS_TRADING_BARS"]


class UnifiedAll(DailyValue):
    type: Literal["ALL"]
    conditions: tuple[UnifiedCondition, ...] = Field(min_length=1, max_length=50)


class UnifiedAny(DailyValue):
    type: Literal["ANY"]
    conditions: tuple[UnifiedCondition, ...] = Field(min_length=1, max_length=50)


class UnifiedFixedReference(FixedDailyReference):
    # A literal threshold is not an observation that needs a made-up quote date.
    as_of: date | None


class UnifiedPriceCompare(DailyPriceCompare):
    reference: Annotated[UnifiedFixedReference | DynamicDailyReference, Field(discriminator="mode")]


class DailyPriorClose(DailyValue):
    """A completed earlier session in a reviewed, explicitly bounded recovery window."""

    type: Literal["DAILY_PRIOR_CLOSE"]
    since_date: date
    price_fen: Fen
    comparator: Literal["GT", "GTE"]


class DailyPullbackRoute(DailyValue):
    """Official pullback measured against a particular session's full-day volume."""

    type: Literal["DAILY_PULLBACK_ROUTE"]
    start_date: date
    volume_reference_date: date
    entry_low_max_fen: Fen
    close_floor_fen: Fen
    max_volume_ratio: Decimal = Field(gt=0, le=1, allow_inf_nan=False)
    min_lower_wick_ratio: Decimal = Field(gt=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def earlier_volume_reference(self) -> Self:
        if self.volume_reference_date >= self.start_date:
            raise ValueError("the fixed volume reference must precede entry monitoring")
        return self


class DailyBreakoutRetestRoute(DailyValue):
    """Official breakout, bounded retest and later renewed strength."""

    type: Literal["DAILY_BREAKOUT_RETEST_ROUTE"]
    start_date: date
    breakout_close_fen: Fen
    breakout_volume_window: int = Field(strict=True, ge=1, le=499)
    min_breakout_volume_ratio: Decimal = Field(ge=1, le=10, allow_inf_nan=False)
    retest_sessions: int = Field(strict=True, ge=2, le=60)
    retest_low_max_fen: Fen
    retest_close_floor_fen: Fen
    max_retest_volume_ratio: Decimal = Field(gt=0, le=1, allow_inf_nan=False)
    confirmation_close_floor_fen: Fen


DAILY_ENTRY_ROUTE_TYPES = frozenset(("DAILY_PULLBACK_ROUTE", "DAILY_BREAKOUT_RETEST_ROUTE"))


UnifiedCondition = Annotated[
    UnifiedPriceCompare
    | DailyPriceInRange
    | DailyVolumeRatio
    | DailyCandleRatio
    | DailyIndicatorCompare
    | DailyCloseSequence
    | DailyPriorClose
    | DailyPullbackRoute
    | DailyBreakoutRetestRoute
    | ReviewedDailyFact
    | MinuteCloseInRange
    | MinuteCloseBelow
    | MinuteVolumeToMeanGte
    | UnifiedAll
    | UnifiedAny,
    Field(discriminator="type"),
]
UnifiedAll.model_rebuild()
UnifiedAny.model_rebuild()


def condition_leaves(condition):
    if isinstance(condition, UnifiedAll | UnifiedAny | Schema11All | Schema11Any):
        return tuple(leaf for child in condition.conditions for leaf in condition_leaves(child))
    return (condition,)


def prior_macd_histogram(leaf, warmup):
    """The reviewed Schema10 current/previous histogram comparison uses one EMA seed."""
    if not isinstance(leaf, DailyIndicatorCompare) or warmup != 500:
        return False
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    ref = leaf.reference
    return (
        leaf.indicator == "MACD_HIST" and leaf.offset == 0 and leaf.comparator == "LT"
        and isinstance(ref, DynamicDailyReference) and ref.indicator == leaf.indicator
        and ref.offset == 1 and ref.formula_version == leaf.formula_version
        and ref.parameters == leaf.parameters == PARAMETERS["MACD_HIST"]
    )


def plan_condition_leaves(plan):
    roots = [branch.condition for branch in plan.risk_branches if branch.condition is not None]
    roots.extend(rule.condition for rule in plan.alert_rules)
    for rule in plan.ordinary_rules:
        roots.append(rule.condition)
        if isinstance(rule.independent_signal, UnifiedResetPolicy):
            roots.append(rule.independent_signal.reset_condition)
    return (leaf for root in roots for leaf in condition_leaves(root))


def first_tactical_quantity(capacity: int) -> int:
    """Split a tactical allowance on whole lots; check remaining capacity separately."""
    return max(100, capacity // 200 * 100)


def capped_pullback(plan):
    """The fixed-price Schema 5 profile never permits an uncapped second entry."""
    if (getattr(plan, "schema_version", None) != 5
            or getattr(getattr(plan, "activation", None), "mode", None) != "FROM_TRADING_DAY"):
        return False
    rules = getattr(plan, "ordinary_rules", ())
    buys = [rule for rule in rules if rule.side == "BUY"]
    if not buys or rules[0] is not buys[0]:
        return False
    first = buys[0]
    core, tactical = plan.position.core_target_qty, plan.position.tactical_target_qty
    if not plan.position.max_qty or core is None or tactical is None:
        return False
    capacity = plan.position.max_qty - core
    tranche = first_tactical_quantity(capacity)
    if tactical != (tranche if first.rule_id == "A2" else 0):
        return False
    for index, rule in enumerate(buys):
        cap = getattr(rule, "execution_open_max_fen", None)
        if (not cap or cap != first.execution_open_max_fen
                or rule.quantity != (tranche if rule.rule_id == "A1" else capacity - tranche)
                or not rule.quantity or capacity < 100
                or rule.condition != first.condition or rule.zone is not None
                or rule.execution_window != "NEXT_EXCHANGE_SESSION_ONLY"
                or not isinstance(rule.confirmation, OfficialDailyConfirmation)
                or not isinstance(rule.condition, UnifiedAll)
                or len(rule.condition.conditions) != 3):
            return False
        if index == 0:
            if (not isinstance(rule.independent_signal, OncePerRule)
                    or rule.rule_id not in {"A1", "A2"}):
                return False
        elif (first.rule_id != "A1" or rule.rule_id != "A2"
              or not isinstance(rule.independent_signal, AfterRuleCompleted)
              or rule.independent_signal.prior_rule_id != first.rule_id):
            return False
        for leaf, (field, op) in zip(rule.condition.conditions,
                                    (("low", "LTE"), ("close", "GTE"), ("close", "LTE")),
                                    strict=True):
            if (not isinstance(leaf, UnifiedPriceCompare) or leaf.field != field
                    or leaf.comparator != op or leaf.offset != 0
                    or not isinstance(leaf.reference, UnifiedFixedReference)
                    or leaf.reference.unit != "FEN"
                    or leaf.reference.value != cap):
                return False
    return all(rule.side == "BUY" or rule.execution_open_max_fen is None for rule in rules)


def carried_second_entry(plan):
    """A capped half-position A2 continues an earlier version's completed A1.

    Its ONCE_PER_RULE occurrence never proves that first fill by itself.
    """
    if not capped_pullback(plan):
        return None
    first = plan.ordinary_rules[0]
    return first if first.rule_id == "A2" else None


def check_daily_entry_routes(plan):
    for risk in plan.risk_branches:
        if (risk.kind == "ORDINARY_TECHNICAL" and getattr(risk, "execution_window", None)
                and (plan.schema_version != 5 or risk.rule_id != "ORDINARY_EXIT"
                     or getattr(plan.activation, "mode", None) != "FROM_TRADING_DAY"
                     or risk.suspension_confirmation_policy != "RESTART_ADJACENT_PAIR"
                     or risk.target_core_qty != plan.position.core_target_qty)):
            raise ValueError("timed tactical exits must retain the reviewed Schema 5 core")
    routes = tuple(leaf for leaf in plan_condition_leaves(plan)
                   if isinstance(leaf, DailyPullbackRoute | DailyBreakoutRetestRoute))
    capped_rules = tuple(index for index, rule in enumerate(plan.ordinary_rules)
                         if getattr(rule, "execution_open_max_fen", None) is not None)
    if capped_rules and not routes and capped_pullback(plan):
        return
    if capped_rules and (
        not routes or capped_rules != (0,)
        or plan.ordinary_rules[0].execution_window != "NEXT_EXCHANGE_SESSION_ONLY"
    ):
        raise ValueError("execution opening ceiling requires the first daily A1 route pair")
    if not routes:
        return
    first = plan.ordinary_rules[0] if plan.ordinary_rules else None
    if (plan.schema_version not in {5, 6, 7, 8, 9} or first is None or first.side != "BUY"
            or getattr(first.confirmation, "kind", None) != "OFFICIAL_DAILY_CLOSE"
            or first.zone is not None
            or not isinstance(first.independent_signal, OncePerRule)
            or not isinstance(first.condition, UnifiedAny) or first.condition.conditions != routes
            or tuple(type(route) for route in routes) != (
                DailyPullbackRoute, DailyBreakoutRetestRoute)
            or routes[0].start_date != routes[1].start_date):
        raise ValueError("the first one-shot daily BUY requires both ordered A1 routes")


def daily_history_limit(plan):
    if plan.schema_version == 10 and plan.monitoring is not None and any(
        prior_macd_histogram(leaf, plan.monitoring.macd_min_observations)
        for leaf in plan_condition_leaves(plan)
    ):
        return 501
    return 500


class OfficialDailyConfirmation(DailyValue):
    kind: Literal["OFFICIAL_DAILY_CLOSE"]


class CompletedMinuteConfirmation(DailyValue):
    kind: Literal["COMPLETED_BAR_CLOSE"]
    timeframe_minutes: Literal[5]


UnifiedConfirmation = Annotated[
    OfficialDailyConfirmation | CompletedMinuteConfirmation, Field(discriminator="kind")
]


class UnifiedResetPolicy(DailyValue):
    mode: Literal["LATER_CLOSE_RESET_THEN_CONFIRM"]
    reset_condition: UnifiedCondition


class OncePerRule(DailyValue):
    mode: Literal["ONCE_PER_RULE"]


class AfterRuleCompleted(DailyValue):
    mode: Literal["AFTER_RULE_COMPLETED"]
    prior_rule_id: Identifier


UnifiedIndependentSignal = Annotated[
    DailyIndependentEvent | UnifiedResetPolicy | OncePerRule | AfterRuleCompleted,
    Field(discriminator="mode"),
]


class UnifiedMonitoring(DailyValue):
    indicator_formula_version: Literal["daily-ta-v2"]
    price_basis: Literal["QFQ"]
    source_requirement: Literal["ONE_VERIFIED_PROVIDER"]
    comparability_requirement: Literal["CURRENT_QUOTE_BASIS"]
    macd_min_observations: int = Field(strict=True, ge=1, le=500)


class PlanActiveValidity(DailyValue):
    """Ordinary rule authority follows explicit plan activation."""

    mode: Literal["PLAN_ACTIVE"]


# A plain union keeps historical DailyValidity's omitted DATE_RANGE mode valid.
UnifiedValidity = PlanActiveValidity | DailyValidity


class DailyConfirmationIndexGate(DailyValue):
    """Reference-index confirmation on the signal's official close, with optional relative lag."""

    mode: Literal["EXCLUDE_WEAK_BROKEN"]
    index_code: MarketIndexCode
    max_lag_bps: int | None = Field(default=None, strict=True, ge=0,
                                   exclude_if=lambda value: value is None)


def configured_confirmation_index_gates(plan):
    return {
        ordinal: gate
        for ordinal, rule in enumerate(getattr(plan, "ordinary_rules", ()))
        if (gate := getattr(rule, "confirmation_index_gate", None)) is not None
    }


def check_confirmation_index_gates(plan):
    gates = configured_confirmation_index_gates(plan)
    if not gates:
        return
    if plan.schema_version != 5 or plan.monitoring is None:
        raise ValueError("confirmation index gate needs a monitored fixed-quantity Schema 5 plan")
    index_code = resolve_board_reference(plan.symbol).index_code
    for ordinal, gate in gates.items():
        rule = plan.ordinary_rules[ordinal]
        if (rule.side != "BUY" or rule.bucket != "TACTICAL"
                or not isinstance(rule.confirmation, OfficialDailyConfirmation)
                or rule.execution_window != "NEXT_EXCHANGE_SESSION_ONLY"):
            raise ValueError("confirmation index gate requires a next-session daily tactical BUY")
        if gate.index_code != index_code:
            raise ValueError("confirmation index gate differs from the stock board")


class UnifiedRule(DailyValue):
    status: Literal["ENABLED"]
    side: Literal["BUY", "SELL"]
    rule_id: Identifier
    quantity: PositiveWholeQty
    bucket: Literal["TACTICAL"]
    condition: UnifiedCondition
    confirmation: UnifiedConfirmation
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY", "CURRENT_SESSION"]
    zone: Literal["LOW_BUY", "PRESSURE"] | None
    validity: UnifiedValidity
    invalidation: Literal["RISK_OR_REVIEWED_INVALIDATION"]
    independent_signal: UnifiedIndependentSignal
    execution_open_max_fen: Fen | None = Field(default=None, exclude_if=lambda value: value is None)
    confirmation_index_gate: DailyConfirmationIndexGate | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def temporal_contract(self) -> Self:
        daily = self.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
        if daily != (self.execution_window == "NEXT_EXCHANGE_SESSION_ONLY"):
            raise ValueError("confirmation and execution window disagree")
        if self.zone is not None and self.zone != ("LOW_BUY" if self.side == "BUY" else "PRESSURE"):
            raise ValueError("side and optional price zone disagree")
        return self


def _one_minute(value):
    if type(value) is not int or value != 1:
        raise ValueError("one completed minute required")
    return value


OneMinute = Annotated[Literal[1], BeforeValidator(_one_minute)]


class MinutePriceThreshold(DailyValue):
    """A single completed source minute. This type is deliberately alert-only."""

    type: Literal["MINUTE_PRICE_THRESHOLD"]
    timeframe_minutes: OneMinute
    field: Literal["CLOSE", "HIGH", "LOW"]
    operator: Literal["GTE", "LTE"]
    price_fen: Fen


class OneMinuteConfirmation(DailyValue):
    kind: Literal["COMPLETED_BAR_CLOSE"]
    timeframe_minutes: OneMinute


AlertCondition = UnifiedCondition | Annotated[MinutePriceThreshold, Tag("minute-observation")]
AlertConfirmation = UnifiedConfirmation | Annotated[
    OneMinuteConfirmation, Tag("minute-observation")
]


class UnifiedAlertRule(DailyValue):
    """Source-defined reminder authority, without simulated liquidation authority."""

    kind: Literal["RISK_ALERT"]
    rule_id: Identifier
    condition: AlertCondition
    confirmation: AlertConfirmation

    @model_validator(mode="after")
    def alert_period(self) -> Self:
        if isinstance(self.condition, MinutePriceThreshold) != isinstance(
            self.confirmation, OneMinuteConfirmation
        ):
            raise ValueError("a minute price observation requires the exact one-minute close")
        return self


class UnifiedExecutionPolicy(DailyValue):
    same_signal: Literal["ONE_PLANNED_QUANTITY"]
    risk_priority: Literal["SEVERE_THEN_ORDINARY"]
    ordinary_conflict: Literal["BLOCK_BOTH"]


class UnifiedPositionPolicy(DailyValue):
    """Maximum position is required; source-defined allocation remains optional policy."""

    max_qty: PositiveWholeQty
    core_target_qty: WholeQty | None = None
    tactical_target_qty: WholeQty | None = None
    allocation_provenance: Literal["EXISTING_CONFIRMED", "PROPOSED"] | None = None
    allocation_evidence: Text | None = None

    @model_validator(mode="after")
    def bounded_allocation(self) -> Self:
        targets = (self.core_target_qty, self.tactical_target_qty)
        if sum(target for target in targets if target is not None) > self.max_qty:
            raise ValueError("source-defined allocation exceeds max_qty")
        return self


class UnifiedRiskBranch(DailyRiskBranch):
    condition: UnifiedCondition | None
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY"] | None = Field(
        default=None, exclude_if=lambda v: v is None)
    rule_id: Identifier | None = Field(default=None, exclude_if=lambda v: v is None)
    holding_scope: RiskHoldingScope | None = Field(default=None, exclude_if=lambda v: v is None)
    risk_line_fen: Fen | None = Field(default=None, exclude_if=lambda v: v is None)
    risk_comparison: Literal["LT", "LTE"] | None = Field(
        default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def explicit_severe_condition(self) -> Self:
        if (self.execution_window is not None and self.kind != "SEVERE_TECHNICAL"
                and not (self.kind == "ORDINARY_TECHNICAL" and self.risk_line_fen
                         and self.risk_comparison == "LT" and not self.involves_core
                         and self.target_tactical_qty == 0)):
            raise ValueError("only severe risk or an explicit tactical stop may have a window")
        if (self.kind == "SEVERE_TECHNICAL") != (self.condition is not None):
            raise ValueError("severe risk requires its explicit reviewed condition")
        if (self.risk_line_fen is None) != (self.risk_comparison is None):
            raise ValueError("branch risk price and comparator must be supplied together")
        if self.risk_line_fen is not None and self.kind != "ORDINARY_TECHNICAL":
            raise ValueError("only ordinary technical risk uses a price line")
        return self


class FilledRouteStop(DailyValue):
    """Strict close-below prices in the order of the entry rule's two ANY children."""

    entry_rule_id: Identifier
    lines_fen: tuple[Fen, ...] = Field(min_length=2, max_length=2)
    either_after_rule_id: Identifier | None = Field(default=None, exclude_if=lambda v: v is None)

    def line_for(self, entry_route_index: int, *, second_held: bool) -> int:
        if type(entry_route_index) is not int or entry_route_index not in (0, 1):
            raise ValueError("filled route index must identify one of the two entry children")
        if second_held and self.either_after_rule_id is not None:
            return max(self.lines_fen)
        return self.lines_fen[entry_route_index]


class FilledRouteRiskBranch(UnifiedRiskBranch):
    """One official close liquidates tactical holdings under the recorded entry route."""

    rule_id: Identifier
    kind: Literal["ORDINARY_TECHNICAL"]
    evidence_mode: Literal["ONE_OFFICIAL_CLOSE"]
    condition: None
    execution_window: SkipJsonSchema[None] = Field(default=None, exclude=True)
    suspension_confirmation_policy: None = None
    holding_scope: None = Field(default=None, exclude_if=lambda v: v is None)
    risk_line_fen: None = Field(default=None, exclude_if=lambda v: v is None)
    risk_comparison: None = Field(default=None, exclude_if=lambda v: v is None)
    route_stop: FilledRouteStop

    @model_validator(mode="after")
    def branch_contract(self) -> Self:
        require_technical_text(self.scope_evidence)
        if self.priority != 3 or self.involves_core or self.target_tactical_qty != 0:
            raise ValueError("ordinary route stop must close only tactical inventory")
        return self

    def check_entry_rules(self, plan) -> None:
        stop = self.route_stop
        rules = plan.ordinary_rules
        first = rules[0] if rules else None
        if (first is None or first.rule_id != stop.entry_rule_id or first.side != "BUY"
                or first.confirmation.kind != "OFFICIAL_DAILY_CLOSE"
                or not isinstance(first.independent_signal, OncePerRule)
                or not isinstance(first.condition, UnifiedAny)
                or len(first.condition.conditions) != 2):
            raise ValueError("route stop requires the two alternatives of its daily one-shot BUY")
        if (self.rule_id in {r.rule_id for r in (*rules, *plan.alert_rules)}
                or self.target_core_qty != plan.position.core_target_qty
                or sum(b.kind == self.kind for b in plan.risk_branches) != 1):
            raise ValueError(
                "route stop needs a distinct ID, a protected CORE target and one ordinary stop"
            )
        if stop.either_after_rule_id is not None and not any(
            rule.rule_id == stop.either_after_rule_id and rule.side == "BUY"
            and isinstance(rule.independent_signal, AfterRuleCompleted)
            and rule.independent_signal.prior_rule_id == first.rule_id for rule in rules
        ):
            raise ValueError("either-line permission requires the exact dependent BUY tranche")


def risk_with_filled_route(legacy_model):
    """Preserve legacy validation paths while selecting the optional route contract."""
    def select(value):
        if not isinstance(value, dict):
            return value
        model = FilledRouteRiskBranch if "route_stop" in value else legacy_model
        return model.model_validate(value)

    routed = Annotated[FilledRouteRiskBranch, Tag("filled-route-stop")]
    return Annotated[legacy_model | routed, BeforeValidator(select)]


class UnifiedLevels(DailyValue):
    """Observation zones and a liquidation line are independently optional."""

    low_buy: DailyZone | None
    pressure: DailyZone | None
    risk_line_fen: Fen | None
    risk_comparison: Literal["LT", "LTE"] | None


class DailyBuyLifecycle(DailyValue):
    """Same-version BUY policy for the two alternative official-close entry paths."""

    entry_rule_id: Identifier
    entry_paths: Literal["RESTORE_OTHER_ON_EXPIRY"]
    after_risk_exit: Literal["LOCK_PLAN_VERSION"]


def check_buy_lifecycle(plan):
    lifecycle = getattr(plan, "buy_lifecycle", None)
    if lifecycle is None:
        return
    first = plan.ordinary_rules[0] if plan.ordinary_rules else None
    if (
        plan.schema_version != 5 or plan.monitoring is None
        or first is None or first.rule_id != lifecycle.entry_rule_id
        or first.status != "ENABLED" or first.quantity is None or first.bucket != "TACTICAL"
        or first.execution_window != "NEXT_EXCHANGE_SESSION_ONLY"
        or not isinstance(first.condition, UnifiedAny)
        or not all(isinstance(route, DailyPullbackRoute | DailyBreakoutRetestRoute)
                   for route in first.condition.conditions)
    ):
        raise ValueError("BUY lifecycle needs the first native Schema 5 daily entry route pair")
    for branch in plan.risk_branches:
        if (
            isinstance(branch, FilledRouteRiskBranch)
            and branch.route_stop.entry_rule_id == first.rule_id
        ):
            branch.check_entry_rules(plan)
            return
    raise ValueError("BUY lifecycle needs the entry rule's filled-route stop")


class UnifiedFromDayActivation(DailyValue):
    """An inclusive start date with no automatic end to monitoring."""

    mode: Literal["FROM_TRADING_DAY"]
    trading_day: date


UnifiedActivation = Annotated[
    DailyManualActivation | DailyDayActivation | DailyRangeActivation | UnifiedFromDayActivation,
    Field(discriminator="mode"),
]


class UnifiedTradePlan(DailyTradePlan):
    schema_version: Literal[5] = 5
    execution_mode: Literal["CONDITION_PLAN"] = "CONDITION_PLAN"
    execution_version: Literal["condition-plan-v1"] = "condition-plan-v1"
    plan_id: Identifier
    version: PositiveQty
    symbol: str = Field(pattern=r"^[0-9]{6}\.(?:SH|SZ|BJ)$")
    name: str = Field(min_length=1, max_length=100)
    market: Literal["SSE", "SZSE", "BSE"]
    metadata: DailyMetadata
    activation: UnifiedActivation
    levels: UnifiedLevels | None
    position: UnifiedPositionPolicy
    trading_rules: DailyTradingRules
    monitoring: UnifiedMonitoring | None
    ordinary_rules: tuple[UnifiedRule, ...] = Field(max_length=2)
    alert_rules: tuple[UnifiedAlertRule, ...] = Field(default=(), max_length=10)
    risk_branches: tuple[risk_with_filled_route(UnifiedRiskBranch), ...] = Field(max_length=64)
    execution_policy: UnifiedExecutionPolicy
    buy_lifecycle: DailyBuyLifecycle | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="before")
    @classmethod
    def bounded_conditions(cls, data):
        count = 0

        def walk(value, depth=1):
            nonlocal count
            if isinstance(value, dict):
                if value.get("type") in {"ALL", "ANY"}:
                    if depth >= 4:
                        raise ValueError("condition depth exceeds four")
                    for child in value.get("conditions", ()):
                        walk(child, depth + 1)
                elif "type" in value:
                    count += 1
                else:
                    for child in value.values():
                        walk(child)
            elif isinstance(value, (tuple, list)):
                for child in value:
                    walk(child, depth)
            if count > 50:
                raise ValueError("condition leaves exceed fifty")

        walk(data)
        return data

    @model_validator(mode="after")
    def semantic_contract(self) -> Self:
        if self.market != {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}[self.symbol[-2:]]:
            raise ValueError("symbol/market mismatch")
        if not self.ordinary_rules and not self.risk_branches and not self.alert_rules:
            raise ValueError("plan requires an explicit condition or risk branch")
        if len({r.side for r in self.ordinary_rules}) != len(self.ordinary_rules):
            first, second = self.ordinary_rules
            if not (
                isinstance(first.independent_signal, OncePerRule)
                and isinstance(second.independent_signal, AfterRuleCompleted)
                and second.independent_signal.prior_rule_id == first.rule_id
            ):
                raise ValueError("duplicate ordinary side requires an explicit ordered tranche")
        identified_rules = (*self.ordinary_rules, *self.alert_rules)
        if len({r.rule_id for r in identified_rules}) != len(identified_rules):
            raise ValueError("duplicate rule identity")
        if len({risk_identity(r) for r in self.risk_branches}) != len(self.risk_branches):
            raise ValueError("duplicate risk branch")
        needs_risk_level = any(r.kind == "ORDINARY_TECHNICAL" and r.risk_line_fen is None
            and not isinstance(r, FilledRouteRiskBranch) for r in self.risk_branches)
        if self.levels is None and (any(r.zone for r in self.ordinary_rules) or needs_risk_level):
            raise ValueError("referenced price zones/risk line require explicit levels")
        for rule in self.ordinary_rules:
            if isinstance(rule.independent_signal, AfterRuleCompleted):
                predecessors = [
                    r
                    for r in self.ordinary_rules
                    if r.rule_id == rule.independent_signal.prior_rule_id
                ]
                if (
                    len(predecessors) != 1
                    or predecessors[0] is rule
                    or not isinstance(predecessors[0].independent_signal, OncePerRule)
                ):
                    raise ValueError("tranche predecessor must be a distinct once-only rule")
            if rule.zone and getattr(self.levels, rule.zone.lower()) is None:
                raise ValueError("an executable rule cannot reference an inactive observation zone")
        if needs_risk_level and (
            self.levels.risk_line_fen is None or self.levels.risk_comparison is None
        ):
            raise ValueError("ordinary liquidation requires an explicit downside risk line")
        for branch in self.risk_branches:
            if isinstance(branch, FilledRouteRiskBranch):
                branch.check_entry_rules(self)
            if (
                not branch.involves_core
                and self.position.core_target_qty is not None
                and branch.target_core_qty != self.position.core_target_qty
            ):
                raise ValueError("protected CORE target must be retained")
        check_daily_entry_routes(self)
        check_confirmation_index_gates(self)
        check_buy_lifecycle(self)
        for leaf in plan_condition_leaves(self):
            if not leaf.type.startswith("DAILY_"):
                continue
            if self.monitoring is None:
                raise ValueError("daily conditions require reviewed data settings")
            warmup = self.monitoring.macd_min_observations
            limit = 501 if self.schema_version == 10 and prior_macd_histogram(leaf, warmup) else 500
            # RSI14 needs 15 observations, including the current close.
            needed = (leaf.offset + 15 if isinstance(leaf, Schema11IndicatorCompare)
                      else required_daily_observations(leaf, warmup))
            if needed > limit:
                raise ValueError("daily condition history exceeds 500 observations")
        return self


PressureNoChase = Literal["TRADED_PRICE_TOUCH_UNTIL_CLOSE"]


class OfficialCloseRuleRevocation(DailyValue):
    """One strict official close that permanently withdraws its owning BUY rule."""

    trade_date: date
    price_fen: Fen


class RevocationRecovery(DailyValue):
    """The exact predecessor version and its durable withdrawal of the old rule."""

    predecessor_plan_version_id: Identifier
    revocation_record_id: Identifier


class Schema10OrdinaryRule(UnifiedRule):
    pressure_no_chase: PressureNoChase | None = Field(default=None, exclude_if=lambda v: v is None)
    official_close_revocation: OfficialCloseRuleRevocation | None = Field(
        default=None, exclude_if=lambda value: value is None)
    revocation_recovery: RevocationRecovery | None = Field(
        default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def pressure_restriction_owner(self) -> Self:
        if self.pressure_no_chase is not None and self.side != "BUY":
            raise ValueError("pressure no-chase requires a BUY rule")
        if self.side != "BUY" and (
            self.official_close_revocation is not None or self.revocation_recovery is not None
        ):
            raise ValueError("official close revocation and recovery require a BUY rule")
        return self


class BuySuspensionTradePlan(UnifiedTradePlan):
    """Schema10 ordinary rules and persistent BUY protection."""

    schema_version: Literal[10] = 10
    execution_version: Literal["condition-plan-v6"] = "condition-plan-v6"
    ordinary_rules: tuple[Schema10OrdinaryRule, ...] = Field(max_length=2)
    risk_branches: tuple[UnifiedRiskBranch, ...] = Field(max_length=64)
    buy_suspension: BuySuspensionDefinition | None = None

    @model_validator(mode="after")
    def pressure_restriction_range(self) -> Self:
        if (any(rule.pressure_no_chase is not None for rule in self.ordinary_rules)
                and (self.levels is None or self.levels.pressure is None)):
            raise ValueError("pressure no-chase requires a pressure range")
        return self


class Schema11FixedIndicatorReference(DailyValue):
    """An undated source literal, separate from every legacy FIXED reference."""

    mode: Literal["FIXED"]
    value: Number
    unit: Literal["INDICATOR"]
    as_of: None
    source: Text

    @field_validator("value", mode="before")
    @classmethod
    def canonical_decimal_string(cls, value):
        if (not isinstance(value, str) or value == "-0"
                or re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?", value) is None):
            raise ValueError("fixed indicator threshold needs a canonical finite decimal string")
        return value

    @field_serializer("value")
    def decimal_string(self, value):
        return format(value, "f")

    @field_validator("source", mode="before")
    @classmethod
    def exact_source_text(cls, value):
        if not isinstance(value, str) or not value or value != value.strip():
            raise ValueError("fixed indicator threshold needs exact source text")
        return value


class Schema11IndicatorCompare(DailyValue):
    type: Literal["DAILY_INDICATOR_COMPARE"]
    indicator: Literal["RSI14"]
    formula_version: Literal["daily-ta-v2"]
    parameters: dict[str, Annotated[int, Field(strict=True)]]
    offset: Offset
    comparator: Comparator
    reference: Schema11FixedIndicatorReference

    @model_validator(mode="after")
    def rsi_parameters(self) -> Self:
        from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

        if self.parameters != PARAMETERS[self.indicator]:
            raise ValueError("indicator parameters must match the registered RSI14 formula")
        return self


class Schema11All(DailyValue):
    type: Literal["ALL"]
    conditions: tuple[Schema11Condition, ...] = Field(min_length=1, max_length=50)


class Schema11Any(DailyValue):
    type: Literal["ANY"]
    conditions: tuple[Schema11Condition, ...] = Field(min_length=1, max_length=50)


Schema11Condition = Annotated[
    UnifiedPriceCompare
    | DailyPriceInRange
    | DailyVolumeRatio
    | DailyCandleRatio
    | Schema11IndicatorCompare
    | DailyCloseSequence
    | DailyPriorClose
    | ReviewedDailyFact
    | MinuteCloseInRange
    | MinuteCloseBelow
    | MinuteVolumeToMeanGte
    | Schema11All
    | Schema11Any,
    Field(discriminator="type"),
]
Schema11All.model_rebuild()
Schema11Any.model_rebuild()


class Schema11OrdinaryRule(DailyValue):
    status: Literal["ENABLED"]
    side: Literal["BUY", "SELL"]
    rule_id: Identifier
    quantity: PositiveWholeQty
    bucket: Literal["TACTICAL"]
    condition: Schema11Condition
    confirmation: UnifiedConfirmation
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY", "CURRENT_SESSION"]
    zone: Literal["LOW_BUY", "PRESSURE"] | None
    validity: UnifiedValidity
    invalidation: Literal["RISK_OR_REVIEWED_INVALIDATION"]
    independent_signal: UnifiedIndependentSignal

    @model_validator(mode="after")
    def temporal_contract(self) -> Self:
        return UnifiedRule.temporal_contract(self)


class Schema11PlanVersion(DailyValue):
    schema_version: Literal[11]
    execution_version: Literal["condition-plan-v7"]
    execution_mode: Literal["CONDITION_PLAN"] = "CONDITION_PLAN"

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError("schema version must be an integer")
        return value

    @model_validator(mode="before")
    @classmethod
    def bounded_conditions(cls, data):
        return UnifiedTradePlan.bounded_conditions(data)


class Schema11TradePlan(Schema11PlanVersion):
    """Native offline plan shape, outside the legacy executable plan union."""

    plan_id: Identifier
    version: PositiveQty
    symbol: str = Field(pattern=r"^[0-9]{6}\.(?:SH|SZ|BJ)$")
    name: str = Field(min_length=1, max_length=100)
    market: Literal["SSE", "SZSE", "BSE"]
    metadata: DailyMetadata
    activation: DailyActivation
    levels: UnifiedLevels | None
    position: UnifiedPositionPolicy
    trading_rules: DailyTradingRules
    monitoring: UnifiedMonitoring | None
    ordinary_rules: tuple[Schema11OrdinaryRule, ...] = Field(max_length=2)
    alert_rules: tuple[UnifiedAlertRule, ...] = Field(default=(), max_length=10)
    risk_branches: tuple[UnifiedRiskBranch, ...] = Field(max_length=64)
    execution_policy: UnifiedExecutionPolicy

    @model_validator(mode="after")
    def semantic_contract(self) -> Self:
        return UnifiedTradePlan.semantic_contract(self)
