"""Native offline carrier for the X05 single-floor quantity policy."""

from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from trade_plan_monitor.domain.daily_plan_models import (
    DailyActivation,
    DailyMetadata,
    DailyTradingRules,
    DailyValue,
    Identifier,
    PositiveQty,
)
from trade_plan_monitor.domain.market_exception_models import MarketExceptionRule
from trade_plan_monitor.domain.market_linkage_models import MarketLinkedTradePlan
from trade_plan_monitor.domain.p2_policy_models import (
    DerivedQuantityPolicy,
    EconomicsPreview,
    TierSizing,
)
from trade_plan_monitor.domain.unified_plan_models import (
    OncePerRule,
    UnifiedExecutionPolicy,
    UnifiedLevels,
    UnifiedMonitoring,
    UnifiedPositionPolicy,
    UnifiedTradePlan,
)
from trade_plan_monitor.market_index.identity import ReferenceMarketBinding


class SingleFloorPretradePolicy(DailyValue):
    policy_version: Literal["pretrade-policy-v2"]
    sizing: TierSizing
    economics: EconomicsPreview
    level_evidence: tuple[()]

    @field_validator("economics")
    @classmethod
    def preview_only(cls, value):
        if value.mode != "PREVIEW_ONLY":
            raise ValueError("X05 single-floor sizing requires preview-only economics")
        return value


class SingleFloorRule(MarketExceptionRule):
    independent_signal: OncePerRule
    quantity_policy: DerivedQuantityPolicy
    pretrade_policy: SingleFloorPretradePolicy

    @model_validator(mode="after")
    def disabled_exceptions(self) -> Self:
        routes = self.market_policy.exception_routes
        if (routes.weak_minimum, routes.broken_strong) != ("DISABLED", "DISABLED"):
            raise ValueError("X05 single-floor sizing requires both exceptions to be disabled")
        return self


class Schema12OfflinePlan(DailyValue):
    """Complete offline plan data with no executable conversion."""

    schema_version: Literal[12]
    execution_version: Literal["condition-plan-v8"]
    execution_mode: Literal["CONDITION_PLAN"]
    plan_id: Identifier
    version: PositiveQty
    symbol: str = Field(pattern=r"^[0-9]{6}\.(?:SH|SZ|BJ)$")
    name: str = Field(min_length=1, max_length=100)
    market: Literal["SSE", "SZSE", "BSE"]
    metadata: DailyMetadata
    activation: DailyActivation
    levels: UnifiedLevels
    position: UnifiedPositionPolicy
    trading_rules: DailyTradingRules
    monitoring: UnifiedMonitoring
    ordinary_rules: tuple[SingleFloorRule]
    alert_rules: tuple[()]
    risk_branches: tuple[()]
    execution_policy: UnifiedExecutionPolicy
    reference_market: ReferenceMarketBinding

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError("schema version must be an integer")
        return value

    @model_validator(mode="before")
    @classmethod
    def bounded_conditions(cls, data):
        return MarketLinkedTradePlan.bounded_expansion(data)

    @model_validator(mode="after")
    def semantic_contract(self) -> Self:
        UnifiedTradePlan.semantic_contract(self)
        return MarketLinkedTradePlan.linked_contract(self)
