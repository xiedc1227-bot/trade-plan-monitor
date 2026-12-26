"""Incomplete current candidates use the same trusted source-review workflow."""

from typing import Literal

from pydantic import Field, ValidationError, model_validator

from trade_plan_monitor.domain.daily_plan_models import (
    DailyActivation,
    DailyMetadata,
    DailyTradingRules,
    DailyValue,
    Fen,
    Identifier,
    PositiveQty,
    PositiveWholeQty,
)
from trade_plan_monitor.domain.daily_plan_validation import (
    DailyDraftLevels,
    DailyDraftRisk,
    DailyDraftZone,
    DailyPlanDraft,
)
from trade_plan_monitor.domain.risk_scope import RiskHoldingScope
from trade_plan_monitor.domain.unified_plan_models import (
    AlertCondition,
    AlertConfirmation,
    BuySuspensionDefinition,
    BuySuspensionTradePlan,
    DailyBuyLifecycle,
    DailyConfirmationIndexGate,
    MinuteCloseBelow,
    OfficialCloseRuleRevocation,
    PressureNoChase,
    RevocationRecovery,
    Schema11Condition,
    Schema11PlanVersion,
    Schema11TradePlan,
    UnifiedActivation,
    UnifiedCondition,
    UnifiedConfirmation,
    UnifiedExecutionPolicy,
    UnifiedIndependentSignal,
    UnifiedMonitoring,
    UnifiedPositionPolicy,
    UnifiedTradePlan,
    UnifiedValidity,
    check_buy_lifecycle,
    check_confirmation_index_gates,
    check_daily_entry_routes,
    risk_with_filled_route,
)
from trade_plan_monitor.market_data.models import ShanghaiDatetime


class UnifiedDraftRule(DailyValue):
    status: Literal["ENABLED"] | None
    side: Literal["BUY", "SELL"]
    rule_id: Identifier | None
    quantity: PositiveWholeQty | None
    bucket: Literal["TACTICAL"] | None
    condition: UnifiedCondition | None
    confirmation: UnifiedConfirmation | None
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY", "CURRENT_SESSION"] | None
    zone: Literal["LOW_BUY", "PRESSURE"] | None
    validity: UnifiedValidity | None
    invalidation: Literal["RISK_OR_REVIEWED_INVALIDATION"] | None
    independent_signal: UnifiedIndependentSignal | None
    execution_open_max_fen: Fen | None = Field(default=None, exclude_if=lambda value: value is None)
    confirmation_index_gate: DailyConfirmationIndexGate | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class UnifiedDraftRisk(DailyDraftRisk):
    condition: UnifiedCondition | None
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY"] | None = Field(
        default=None, exclude_if=lambda v: v is None)
    rule_id: Identifier | None = Field(default=None, exclude_if=lambda v: v is None)
    holding_scope: RiskHoldingScope | None = Field(default=None, exclude_if=lambda v: v is None)
    risk_line_fen: int | None = Field(default=None, strict=True, gt=0,
                                      exclude_if=lambda v: v is None)
    risk_comparison: Literal["LT", "LTE"] | None = Field(
        default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def severe_window(self):
        if (self.execution_window is not None and self.kind != "SEVERE_TECHNICAL"
                and not (self.kind == "ORDINARY_TECHNICAL" and self.risk_line_fen
                         and self.risk_comparison == "LT" and self.involves_core is False
                         and self.target_tactical_qty == 0)):
            raise ValueError("only severe risk or an explicit tactical stop may have a window")
        return self


class UnifiedDraftAlertRule(DailyValue):
    kind: Literal["RISK_ALERT"] | None
    rule_id: Identifier | None
    condition: AlertCondition | None
    confirmation: AlertConfirmation | None


class UnifiedDraftPosition(UnifiedPositionPolicy):
    max_qty: PositiveWholeQty | None

    def bounded_allocation(self):
        if self.max_qty is not None:
            return super().bounded_allocation()
        return self


class UnifiedDraftLevels(DailyDraftLevels):
    low_buy: DailyDraftZone | None
    pressure: DailyDraftZone | None


class UnifiedPlanDraft(DailyPlanDraft):
    schema_version: Literal[5] = 5
    execution_mode: Literal["CONDITION_PLAN"] = "CONDITION_PLAN"
    execution_version: Literal["condition-plan-v1"] = "condition-plan-v1"
    activation: UnifiedActivation | None
    levels: UnifiedDraftLevels | None
    position: UnifiedDraftPosition
    monitoring: UnifiedMonitoring | None
    ordinary_rules: tuple[UnifiedDraftRule, ...] = Field(max_length=2)
    alert_rules: tuple[UnifiedDraftAlertRule, ...] = Field(default=(), max_length=10)
    risk_branches: tuple[risk_with_filled_route(UnifiedDraftRisk), ...] = Field(max_length=64)
    execution_policy: UnifiedExecutionPolicy | None
    buy_lifecycle: DailyBuyLifecycle | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def daily_entry_owner(self):
        check_daily_entry_routes(self)
        check_confirmation_index_gates(self)
        check_buy_lifecycle(self)
        return self

    def executable_payload(self):
        return self.model_dump(mode="json")

    def to_executable(self) -> UnifiedTradePlan | None:
        try:
            return UnifiedTradePlan.model_validate(self.executable_payload())
        except ValidationError:
            return None

    @classmethod
    def from_executable(cls, plan):
        if cls is UnifiedPlanDraft and plan.schema_version == 10:
            return BuySuspensionPlanDraft.from_executable(plan)
        if cls is UnifiedPlanDraft and plan.schema_version == 9:
            from trade_plan_monitor.domain.market_linkage_validation import P3PlanDraft
            return P3PlanDraft.from_executable(plan)
        if cls is UnifiedPlanDraft and plan.schema_version == 8:
            from trade_plan_monitor.domain.market_linkage_validation import P2PlanDraft
            return P2PlanDraft.from_executable(plan)
        if cls is UnifiedPlanDraft and plan.schema_version == 7:
            from trade_plan_monitor.domain.market_linkage_validation import MarketExceptionPlanDraft
            return MarketExceptionPlanDraft.from_executable(plan)
        if cls is UnifiedPlanDraft and plan.schema_version == 6:
            from trade_plan_monitor.domain.market_linkage_validation import MarketLinkedPlanDraft
            return MarketLinkedPlanDraft.from_executable(plan)
        return cls.model_validate(plan.model_dump(mode="json"))


class BuySuspensionDraftDefinition(BuySuspensionDefinition):
    """Preserve unresolved guard inputs without granting executable authority."""

    condition: MinuteCloseBelow | None
    effective_from: ShanghaiDatetime | None


class Schema10DraftRule(UnifiedDraftRule):
    pressure_no_chase: PressureNoChase | None = Field(default=None, exclude_if=lambda v: v is None)
    official_close_revocation: OfficialCloseRuleRevocation | None = Field(
        default=None, exclude_if=lambda value: value is None)
    revocation_recovery: RevocationRecovery | None = Field(
        default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def revocation_owner(self):
        if (self.official_close_revocation is not None or self.revocation_recovery is not None
                ) and (self.side != "BUY" or self.rule_id is None):
            raise ValueError("official close revocation and recovery require an exact BUY rule")
        return self


class BuySuspensionPlanDraft(UnifiedPlanDraft):
    schema_version: Literal[10] = 10
    execution_version: Literal["condition-plan-v6"] = "condition-plan-v6"
    ordinary_rules: tuple[Schema10DraftRule, ...] = Field(max_length=2)
    risk_branches: tuple[UnifiedDraftRisk, ...] = Field(max_length=64)
    buy_suspension: BuySuspensionDraftDefinition | None = None

    def to_executable(self) -> BuySuspensionTradePlan | None:
        try:
            return BuySuspensionTradePlan.model_validate(self.executable_payload())
        except ValidationError:
            return None


def unified_plan_issues(draft):
    try:
        if draft.schema_version == 10:
            BuySuspensionTradePlan.model_validate(draft.executable_payload())
        elif draft.schema_version == 7:
            from trade_plan_monitor.domain.market_exception_models import MarketExceptionTradePlan
            MarketExceptionTradePlan.model_validate(draft.executable_payload())
        elif draft.schema_version == 6:
            from trade_plan_monitor.domain.market_linkage_models import MarketLinkedTradePlan
            MarketLinkedTradePlan.model_validate(draft.executable_payload())
        else:
            UnifiedTradePlan.model_validate(draft.executable_payload())
        return ()
    except ValidationError as error:
        errors = []
        for item in error.errors(include_url=False, include_context=False, include_input=True):
            location = list(item["loc"])
            if (len(location) == 2 and location[0] == "risk_branches"
                    and "ordinary risk needs an explicit suspension policy" in item["msg"]):
                location.append("suspension_confirmation_policy")
                item = {**item, "input": None}
            if "validity" in location and "ordinary_rules" in location:
                index = location.index("validity")
                branch = location[index + 1] if len(location) > index + 1 else None
                if branch in {"PlanActiveValidity", "function-after[order(), DailyValidity]"}:
                    validity = draft.ordinary_rules[location[1]].validity
                    persistent = validity is not None and validity.mode == "PLAN_ACTIVE"
                    if (branch == "PlanActiveValidity") != persistent:
                        continue
                    location.pop(index + 1)
            errors.append({**item, "loc": location})
        return tuple(
            {
                "path": ".".join(str(x) for x in e["loc"]) or "plan",
                "code": "PLAN_PARAMETER_REQUIRED"
                if e["input"] is None
                else "PLAN_PARAMETER_INVALID",
                "reason": "Supply the reviewed parameter and its source or human evidence.",
            }
            for e in errors
        )


class Schema11DraftRule(DailyValue):
    status: Literal["ENABLED"] | None
    side: Literal["BUY", "SELL"]
    rule_id: Identifier | None
    quantity: PositiveWholeQty | None
    bucket: Literal["TACTICAL"] | None
    condition: Schema11Condition | None
    confirmation: UnifiedConfirmation | None
    execution_window: Literal["NEXT_EXCHANGE_SESSION_ONLY", "CURRENT_SESSION"] | None
    zone: Literal["LOW_BUY", "PRESSURE"] | None
    validity: UnifiedValidity | None
    invalidation: Literal["RISK_OR_REVIEWED_INVALIDATION"] | None
    independent_signal: UnifiedIndependentSignal | None


class Schema11PlanDraft(Schema11PlanVersion):
    """Offline candidate; the legacy to_executable and review interfaces do not apply."""

    plan_id: Identifier
    version: PositiveQty
    symbol: str = Field(pattern=r"^[0-9]{6}\.(?:SH|SZ|BJ)$")
    name: str = Field(min_length=1, max_length=100)
    market: Literal["SSE", "SZSE", "BSE"]
    metadata: DailyMetadata
    activation: DailyActivation | None
    levels: UnifiedDraftLevels | None
    position: UnifiedDraftPosition
    trading_rules: DailyTradingRules = Field(default_factory=DailyTradingRules)
    monitoring: UnifiedMonitoring | None
    ordinary_rules: tuple[Schema11DraftRule, ...] = Field(max_length=2)
    alert_rules: tuple[UnifiedDraftAlertRule, ...] = Field(default=(), max_length=10)
    risk_branches: tuple[UnifiedDraftRisk, ...] = Field(max_length=64)
    execution_policy: UnifiedExecutionPolicy | None

    def to_offline_plan(self) -> Schema11TradePlan | None:
        try:
            return Schema11TradePlan.model_validate(self.model_dump(mode="json"))
        except ValidationError:
            return None
