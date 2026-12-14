"""Scoped technical evidence and isolated whole-lot simulation operations."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import Field, JsonValue, field_validator, model_validator

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailyMapping,
    DailyReviewSnapshot,
    DailySourceExclusion,
    DailySupplement,
    daily_contract_bindings,
    daily_source_clauses,
    normalize_daily_exclusions,
    semantic_values,
)
from trade_plan_monitor.ai.source_coverage import build_current_daily_review
from trade_plan_monitor.decision.daily_risk import DailyRiskBirth, EntryRouteIndex
from trade_plan_monitor.domain.daily_plan_models import FactKind, Identifier
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.daily_scope import require_technical_text
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
from trade_plan_monitor.market_data.models import ShanghaiDatetime
from trade_plan_monitor.market_data.opening import OfficialSessionOpen
from trade_plan_monitor.state.daily_state_models import (
    DailyEvaluationState,
    DailyInventoryView,
    DailyObsoleteRisk,
    DailyOrdinaryEvaluation,
    DailyRiskAction,
    DailyRiskEvaluation,
    DailyRiskState,
    DailySignalState,
)
from trade_plan_monitor.state.source_coverage_values import BuySuspensionReplacementIntent
from trade_plan_monitor.web.routers.plans import (
    PlanDocument,
    PlanServiceDependency,
    PlanSymbolPath,
    Sha256Hex,
)
from trade_plan_monitor.web.schemas import ApiValue, MutationContextDependency

router = APIRouter(prefix="/api/v1", tags=["plans"])
Qty = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]
WholeQty = Annotated[int, Field(strict=True, ge=0, multiple_of=100, le=9_007_199_254_740_991)]
PositiveWholeQty = Annotated[
    int, Field(strict=True, gt=0, multiple_of=100, le=9_007_199_254_740_991)
]


class DailySupplementCommand(ApiValue):
    candidate_json: PlanDocument
    content_hash: Sha256Hex
    supplements: tuple[DailySupplement, ...] = Field(max_length=2000, strict=False)
    expected_revision: Qty
    source_text: str | None = Field(
        default=None, min_length=1, max_length=150_000, exclude_if=lambda value: value is None,
    )
    buy_suspension_replacement_intent: BuySuspensionReplacementIntent | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def explicit_operation(self):
        if not self.supplements and self.buy_suspension_replacement_intent is None:
            raise ValueError("register at least one supplement or an explicit replacement intent")
        return self


class DailyMutationReceipt(ApiValue):
    id: str
    revision: Qty
    recorded_at: ShanghaiDatetime


class PlanCalendarCommand(ApiValue):
    plan_version_id: UUID = Field(strict=False)
    content_hash: Sha256Hex


class PlanCalendarReceipt(ApiValue):
    plan_version_id: UUID
    symbol: str
    exchange: Literal["SSE", "SZSE", "BSE"]
    as_of: date
    previous_open: date
    first_open: date
    next_open: date
    source: Literal["CACHE", "PROVIDER"]

    @model_validator(mode="after")
    def ordered(self):
        if not self.previous_open < self.as_of <= self.first_open < self.next_open:
            raise ValueError("inconsistent trading sessions")
        return self


class DailyReviewPreviewCommand(ApiValue):
    candidate_json: PlanDocument
    source_text: str = Field(min_length=1, max_length=200_000)
    mapping: DailyMapping | None = None
    scope_selections: tuple[DailySourceExclusion, ...] = Field(
        default=(), max_length=512, strict=False
    )


class DailyReviewPreview(ApiValue):
    candidate_json: PlanDocument
    review: DailyReviewSnapshot
    supplement_revision: Qty
    buy_suspension_replacement_intent: BuySuspensionReplacementIntent | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class DailyEditorSchemaView(ApiValue):
    schema_version: Literal[5] = 5
    supported_schema_versions: tuple[int, ...] = (5, 6, 7, 8, 9, 10)
    buy_suspension_candidate_schema: dict | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    linked_candidate_schema: dict
    linked_policy_definitions: dict[str, str]
    capital_candidate_schema: dict
    pretrade_candidate_schema: dict
    exception_candidate_schema: dict
    exception_policy_definitions: dict[str, str]
    candidate_schema: dict
    operation_schemas: dict


@router.get("/plan-editor-schema", response_model=DailyEditorSchemaView)
async def editor_schema():
    from trade_plan_monitor.domain.market_linkage_definitions import (
        EXPANDED_EXCEPTION_POLICY,
        EXPANDED_LINKAGE_POLICY,
    )
    from trade_plan_monitor.domain.market_linkage_validation import (
        MarketExceptionPlanDraft,
        MarketLinkedPlanDraft,
    )
    from trade_plan_monitor.domain.p2_validation import P2PlanDraft
    from trade_plan_monitor.domain.p3_validation import P3PlanDraft
    from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft
    return DailyEditorSchemaView(
        buy_suspension_candidate_schema=BuySuspensionPlanDraft.model_json_schema(),
        capital_candidate_schema=P3PlanDraft.model_json_schema(),
        pretrade_candidate_schema=P2PlanDraft.model_json_schema(),
        candidate_schema=UnifiedPlanDraft.model_json_schema(),
        linked_candidate_schema=MarketLinkedPlanDraft.model_json_schema(),
        linked_policy_definitions=EXPANDED_LINKAGE_POLICY,
        exception_candidate_schema=MarketExceptionPlanDraft.model_json_schema(),
        exception_policy_definitions=EXPANDED_EXCEPTION_POLICY,
        operation_schemas={
            "FACT": DailyFactCommand.model_json_schema(by_alias=True),
            "POSITION": DailyPositionCommand.model_json_schema(by_alias=True),
            "SIMULATION": DailySimulationCommand.model_json_schema(by_alias=True),
            "REASSESSMENT": DailyRiskReassessmentCommand.model_json_schema(by_alias=True),
        },
    )


async def _preview(command: DailyReviewPreviewCommand, context: MutationContextDependency, service):
    del context
    draft = load_daily_draft_json(command.candidate_json)
    digest = daily_draft_content_sha256(draft)
    if command.mapping is None:
        clauses = daily_source_clauses(command.source_text)
        mapping = DailyMapping(
            mapping_version="daily-mapping-v1",
            candidate_content_hash=digest,
            clauses=clauses,
            bindings=daily_contract_bindings(draft),
            supplements=(),
        )
    else:
        values = semantic_values(draft)
        # Client-provided human authority is discarded; restore only server-registered evidence.
        mapping = command.mapping.model_copy(
            update={
                "candidate_content_hash": digest,
                "bindings": tuple(
                    b
                    for b in command.mapping.bindings
                    if b.origin != "HUMAN_SUPPLEMENT"
                    and b.path in values
                    and type(b.value) is type(values[b.path])
                    and b.value == values[b.path]
                ),
                "supplements": (),
                "clauses": normalize_daily_exclusions(command.mapping.clauses, command.source_text),
            }
        )
    registered = await service.read_daily_supplements(candidate_json=command.candidate_json)
    if registered["content_hash"] != digest:
        raise ValueError("registered supplements differ from the current candidate")
    supplements = tuple(DailySupplement.model_validate(s) for s in registered["supplements"])
    from trade_plan_monitor.state.source_coverage_authority import (
        validate_buy_suspension_replacement_intent,
        validate_source_bound_clarifications,
    )

    validate_source_bound_clarifications(draft, supplements, command.source_text)
    intent = registered.get("buy_suspension_replacement_intent")
    if intent is not None:
        from trade_plan_monitor.domain.daily_scope import scope_hash

        if intent["source_hash"] != scope_hash(command.source_text):
            intent = None
    if intent is not None:
        intent = BuySuspensionReplacementIntent.model_validate(intent)
        validate_buy_suspension_replacement_intent(draft, intent, command.source_text)
    registered_paths = {s.path for s in supplements}
    mapping = mapping.model_copy(
        update={
            "supplements": supplements,
            "bindings": (
                *(b for b in mapping.bindings if b.path not in registered_paths),
                *(
                    DailyFieldBinding(
                        path=s.path,
                        value=s.value,
                        origin="HUMAN_SUPPLEMENT",
                        unit="JSON",
                        clause_ids=(),
                        supplement_id=s.supplement_id,
                    )
                    for s in supplements
                ),
            ),
        }
    )
    if command.scope_selections:
        if any(s.origin != "HUMAN_SCOPE_SELECTION" for s in command.scope_selections):
            raise ValueError("scope selection must be an explicit human operation")
        treatments = {
            c.clause_id: c
            for c in daily_source_clauses(
                command.source_text,
                (
                    *[
                        s
                        for c in mapping.clauses
                        for s in c.exclusions
                        if s.origin == "HUMAN_SCOPE_SELECTION"
                    ],
                    *command.scope_selections,
                ),
            )
        }
        affected = {
            c.clause_id
            for c in mapping.clauses
            if any(c.start <= s.start < s.end <= c.end for s in command.scope_selections)
        }
        mapping = mapping.model_copy(
            update={
                "clauses": tuple(
                    treatments[c.clause_id] if c.clause_id in affected else c
                    for c in mapping.clauses
                )
            }
        )
    return DailyReviewPreview(
        candidate_json=daily_draft_json(draft),
        review=build_current_daily_review(draft, mapping, command.source_text),
        supplement_revision=registered["revision"],
        buy_suspension_replacement_intent=intent,
    )


@router.post("/plan-review-previews", response_model=DailyReviewPreview)
async def preview(
    command: DailyReviewPreviewCommand,
    context: MutationContextDependency,
    service: PlanServiceDependency,
):
    from trade_plan_monitor.web.errors import ApiError
    from trade_plan_monitor.web.schemas import ApiErrorCode

    try:
        return await _preview(command, context, service)
    except ValueError:
        raise ApiError(ApiErrorCode.VALIDATION_ERROR) from None


class DailyOfficialEvidence(ApiValue):
    issuer: str = Field(min_length=1, max_length=200)
    document_title: str = Field(min_length=1, max_length=500)
    document_url: str = Field(pattern=r"^https://[^\s]+$", max_length=2000)
    published_at: ShanghaiDatetime = Field(strict=False)
    verified_at: ShanghaiDatetime = Field(strict=False)
    applicable_assertion: str = Field(min_length=20, max_length=2000)


class DailyFactConditionSelection(ApiValue):
    owner_kind: Literal["ORDINARY_RULE", "ALERT_RULE", "RISK_BRANCH"]
    owner_id: Identifier
    condition_path: str = Field(min_length=1, max_length=512)


class DailyFactCommand(ApiValue):
    plan_version_id: UUID = Field(strict=False)
    content_hash: Sha256Hex
    fact_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$", max_length=128)
    kind: FactKind
    trade_date: date = Field(strict=False)
    signal_id: str | None = None
    evidence: str = Field(min_length=20, max_length=2000)
    satisfied: bool = Field(default=True, strict=True)
    official_evidence: DailyOfficialEvidence | None = None
    expected_revision: Qty
    # An absent internal default must not serialize or advertise a nullable wire field.
    condition_selection: DailyFactConditionSelection = Field(
        default_factory=lambda: None, exclude_if=lambda value: value is None)

    @field_validator("condition_selection", mode="before")
    @classmethod
    def supplied_selection(cls, value):
        if value is None:
            raise ValueError("an explicitly supplied condition selection cannot be null")
        return (value.model_dump(mode="python")
                if isinstance(value, DailyFactConditionSelection) else value)

    @model_validator(mode="after")
    def official_required(self):
        if not self.satisfied and self.kind in {
            "TRADABILITY",
            "FULL_SESSION_SUSPENSION",
            "INDEPENDENT_EVENT",
            "SIGNAL_INVALIDATION",
        }:
            raise ValueError("negative assertions apply only to technical condition facts")
        if self.kind not in {"TRADABILITY", "FULL_SESSION_SUSPENSION"}:
            require_technical_text(self.evidence)
            if self.official_evidence is not None:
                require_technical_text(self.official_evidence.applicable_assertion)
        if (
            self.kind in {"TRADABILITY", "FULL_SESSION_SUSPENSION"}
            and self.official_evidence is None
        ):
            raise ValueError("this fact requires manually verified official evidence")
        if self.kind in {"INDEPENDENT_EVENT", "SIGNAL_INVALIDATION"} and self.signal_id is None:
            raise ValueError("fact must name the prior signal")
        return self


class DailyPositionCommand(ApiValue):
    symbol: str = Field(pattern=r"^[0-9]{6}\.(SH|SZ|BJ)$")
    core_qty: WholeQty
    tactical_qty: WholeQty
    expected_revision: Qty

    @model_validator(mode="after")
    def bounded_total(self):
        if self.core_qty + self.tactical_qty > 9_007_199_254_740_991:
            raise ValueError("aggregate simulation inventory exceeds the transport quantity bound")
        return self


class DailySimulationCommand(ApiValue):
    plan_version_id: UUID = Field(strict=False)
    cause_id: str = Field(min_length=1, max_length=128)
    expected_cause_revision: Qty
    expected_inventory_revision: Qty
    quantity: PositiveWholeQty
    actual_price_fen: int | None = Field(default=None, strict=True, gt=0,
                                         exclude_if=lambda value: value is None)


class DailyRiskReassessmentCommand(ApiValue):
    symbol: str = Field(pattern=r"^[0-9]{6}\.(SH|SZ|BJ)$")
    risk_id: str
    plan_version_id: UUID = Field(strict=False)
    content_hash: Sha256Hex
    expected_revision: Qty
    removal_evidence: str = Field(min_length=20, max_length=2000)
    target_core_qty: WholeQty
    target_tactical_qty: WholeQty
    involves_core: bool = Field(strict=True)
    scope_evidence: str = Field(min_length=20, max_length=2000)


class DailyInventoryApiView(DailyInventoryView, ApiValue):
    pass


class DailySimulationReceipt(ApiValue):
    simulation_id: str
    side: Literal["BUY", "SELL"]
    quantity: PositiveWholeQty
    price_fen: Annotated[int, Field(strict=True, gt=0)]
    simulated_at: ShanghaiDatetime
    inventory_revision: Qty
    inventory: DailyInventoryApiView
    signal_id: str | None


class InventoryReviewView(ApiValue):
    paused: bool
    revision: Qty
    inventory_revision: Qty
    reason: str | None


class InventoryReviewCommand(ApiValue):
    plan_version_id: UUID = Field(strict=False)
    expected_revision: Qty
    expected_inventory_revision: Qty
    paused: bool
    reason: str = Field(min_length=1, max_length=300, pattern=r"\S")


class TradeReconciliationOption(ApiValue):
    action: Literal["REGISTER", "REVERSE"]
    cause_id: str
    cause_revision: Qty
    inventory_revision: Qty
    quantity: PositiveWholeQty
    side: Literal["BUY", "SELL"]
    execution_date: date
    simulation_id: str | None
    price_fen: int | None
    rule_id: str
    blocker: str | None


class TradeReconciliationCommand(ApiValue):
    plan_version_id: UUID = Field(strict=False)
    cause_id: str = Field(min_length=1, max_length=128)
    expected_cause_revision: Qty
    expected_inventory_revision: Qty
    quantity: PositiveWholeQty
    action: Literal["REGISTER", "REVERSE"]
    simulation_id: str | None = Field(default=None, min_length=1, max_length=128)
    actual_price_fen: int | None = Field(default=None, gt=0, le=9_007_199_254_740_991)
    executed_at: ShanghaiDatetime | None = Field(default=None, strict=False)
    reason: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def exact_intent(self):
        if not self.reason.strip():
            raise ValueError("a reconciliation reason is required")
        if self.action == "REGISTER":
            if self.simulation_id or self.actual_price_fen is None or self.executed_at is None:
                raise ValueError("a late fill requires the execution price and time")
        elif not self.simulation_id or self.actual_price_fen is not None or self.executed_at:
            raise ValueError("reverse the exact stored receipt without changing its terms")
        return self


class TradeReconciliationReceipt(ApiValue):
    action: Literal["REGISTER", "REVERSE"]
    simulation_id: str
    side: Literal["BUY", "SELL"]
    quantity: PositiveWholeQty
    price_fen: int
    executed_at: ShanghaiDatetime
    recorded_at: ShanghaiDatetime
    inventory: DailyInventoryApiView


class DailySignalApiView(DailySignalState, ApiValue):
    pass


class DailyRiskApiView(DailyRiskState, ApiValue):
    origin_evaluation_id: Identifier | None = Field(default=None, exclude=True)
    entry_signal_id: Identifier | None = Field(default=None, exclude=True)
    second_entry_signal_id: Identifier | None = Field(default=None, exclude=True)
    entry_route_index: EntryRouteIndex | None = Field(default=None, exclude=True)


class DailyRiskActionApiView(DailyRiskAction, ApiValue):
    pass


# A named alias avoids FastAPI registering this excluded field's models as orphans.
type _OrdinaryEvaluations = tuple[DailyOrdinaryEvaluation, ...] | None
type _RiskEvaluations = tuple[DailyRiskEvaluation, ...] | None
type _RiskBirths = tuple[DailyRiskBirth, ...] | None
type _SessionOpen = OfficialSessionOpen | None
type _QfqFactorEvidence = dict[str, JsonValue] | None


class DailyEvaluationApiView(DailyEvaluationState, ApiValue):
    # Complete ordinary evidence is retained internally for the readiness view.
    ordinary_evaluations: _OrdinaryEvaluations = Field(
        default=None, min_length=1, max_length=2, exclude=True)
    risk_evaluations: _RiskEvaluations = Field(
        default=None, min_length=1, max_length=64, exclude=True)
    risk_births: _RiskBirths = Field(default=None, min_length=1, max_length=64, exclude=True)
    session_open: _SessionOpen = Field(default=None, exclude=True)
    qfq_factor_evidence: _QfqFactorEvidence = Field(default=None, exclude=True)
    nominal_price_review_rules: tuple[Identifier, ...] = Field(
        default=(), max_length=2, exclude=True)
    inventory: DailyInventoryApiView
    signals: tuple[DailySignalApiView, ...]
    risks: tuple[DailyRiskApiView, ...]
    risk_action: DailyRiskActionApiView


class DailyObsoleteRiskApiView(DailyObsoleteRisk, ApiValue):
    pass


class DailyStateView(ApiValue):
    symbol: str
    evaluated_at: ShanghaiDatetime | None
    status: Literal["CURRENT", "AWAITING_EVALUATION", "INACTIVE", "UNSUPPORTED"]
    reason: str | None = None
    risks: tuple[DailyObsoleteRiskApiView, ...] = Field(default=(), max_length=2)
    snapshot: DailyEvaluationApiView | None


class DailyInventoryResource(ApiValue):
    symbol: str
    evaluated_at: ShanghaiDatetime
    status: Literal["CURRENT", "UNSUPPORTED"]
    reason: str | None = None
    snapshot: DailyInventoryApiView | None


@router.post("/plan-review-supplements", response_model=DailyMutationReceipt)
async def supplements(
    command: DailySupplementCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
):
    return await service.mutate_daily(operation="SUPPLEMENT", command=command, context=context)


@router.post("/plan-facts", response_model=DailyMutationReceipt)
async def facts(
    command: DailyFactCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(operation="FACT", command=command, context=context)
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        await runtime.reevaluate_daily(command.plan_version_id)
    return result


@router.post("/plan-calendar-preparations", response_model=PlanCalendarReceipt)
async def prepare_plan_calendar(
    command: PlanCalendarCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    return await service.prepare_plan_calendar(
        command=command, context=context, load=getattr(runtime, "load_plan_calendar", None),
    )


@router.post("/simulation-position-confirmations", response_model=DailyMutationReceipt)
async def positions(
    command: DailyPositionCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(operation="POSITION", command=command, context=context)
    await _reevaluate_symbol(request, service, command.symbol)
    return result


@router.get("/inventory-reviews/{plan_version_id}", response_model=InventoryReviewView)
async def inventory_review(plan_version_id: UUID, service: PlanServiceDependency):
    return await service.inventory_review(version_id=str(plan_version_id))


@router.post("/inventory-reviews", response_model=InventoryReviewView)
async def set_inventory_review(
    command: InventoryReviewCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(
        operation="INVENTORY_REVIEW", command=command, context=context,
    )
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        await runtime.reevaluate_daily(command.plan_version_id)
    return result


@router.get("/trade-reconciliations/{plan_version_id}",
            response_model=tuple[TradeReconciliationOption, ...])
async def reconciliation_choices(plan_version_id: UUID, service: PlanServiceDependency):
    return await service.reconciliation_choices(version_id=str(plan_version_id))


@router.post("/trade-reconciliations", response_model=TradeReconciliationReceipt)
async def reconcile_trade(
    command: TradeReconciliationCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(
        operation="RECONCILIATION", command=command, context=context,
    )
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        await runtime.reevaluate_daily(command.plan_version_id)
    return result


@router.post("/simulated-trades", response_model=DailySimulationReceipt)
async def simulations(
    command: DailySimulationCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(operation="SIMULATION", command=command, context=context)
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        await runtime.reevaluate_daily(command.plan_version_id)
    return result


async def _reevaluate_symbol(request, service, symbol):
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        active = await service.get_plan_activation_state(symbol=symbol)
        if active is not None and active.plan_version_id is not None:
            await runtime.reevaluate_daily(active.plan_version_id)


@router.post("/plan-risk-reassessments", response_model=DailyMutationReceipt)
async def reassessments(
    command: DailyRiskReassessmentCommand,
    service: PlanServiceDependency,
    context: MutationContextDependency,
    request: Request,
):
    result = await service.mutate_daily(operation="REASSESSMENT", command=command, context=context)
    runtime = getattr(request.app.state, "runtime_lifecycle", None)
    if runtime is not None and hasattr(runtime, "reevaluate_daily"):
        await runtime.reevaluate_daily(command.plan_version_id)
    return result


@router.get("/plan-runtime/{symbol}", response_model=DailyStateView)
async def runtime(symbol: PlanSymbolPath, service: PlanServiceDependency):
    return await service.read_daily(symbol=symbol, trade_date=None)


@router.get("/simulation-position-inventory", response_model=DailyInventoryResource)
async def inventory(
    service: PlanServiceDependency,
    symbol: Annotated[str, Query(pattern=r"^[0-9]{6}\.(SH|SZ|BJ)$")],
    as_of_trade_date: Annotated[date, Query(alias="asOfTradeDate")],
):
    return await service.read_daily(symbol=symbol, trade_date=as_of_trade_date)
