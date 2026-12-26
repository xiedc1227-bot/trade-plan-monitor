"""Local, opt-in preparation and read-only access to immutable research evidence."""

from typing import Annotated, Literal, Self
from uuid import UUID

from anyio import to_thread
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import ConfigDict, Field, JsonValue, model_validator
from sqlalchemy.exc import SQLAlchemyError

from trade_plan_monitor.cache import StaleReadError
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.research.job_store import RequestConflict
from trade_plan_monitor.research.jobs import ResearchService
from trade_plan_monitor.research.plan_inputs import PlanInputCommand
from trade_plan_monitor.research.proposal_store import UnsupportedSelection
from trade_plan_monitor.research.report import ReportError
from trade_plan_monitor.research.report_store import ConfirmationRequired
from trade_plan_monitor.research.supplements import SupplementIn
from trade_plan_monitor.web.errors import ApiError
from trade_plan_monitor.web.research_lifecycle import ReportLifecycle
from trade_plan_monitor.web.schemas import (
    ApiErrorCode,
    ApiValue,
    ErrorDetail,
    MutationContextDependency,
)

router = APIRouter(prefix="/api/v1/research", tags=["research"])
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Symbol = Annotated[str, Field(pattern=r"^[0-9]{6}\.(SH|SZ)$")]


class ResearchSnapshotCommand(ApiValue):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)

    symbol: _Symbol
    allow_fetch: bool = False
    supplement: SupplementIn | None = None

    @model_validator(mode="after")
    def check_identity(self) -> Self:
        if self.supplement:
            self.supplement.require_symbol(self.symbol)
        return self


class ResearchReceipt(ApiValue):
    job_id: str
    status: Literal["QUEUED"] = "QUEUED"


class ResearchJobView(ApiValue):
    job_id: str
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN", "RECONFIRM_REQUIRED"]
    stage: Literal["QUEUED", "LOCAL", "FETCH", "EVIDENCE", "COMPLETE", "MODEL"]
    result_id: str | None
    error_code: str | None
    warnings: list[str]


class ResearchSnapshotView(ApiValue):
    snapshot_id: str
    snapshot_hash: _Digest
    schema_version: Literal["research-snapshot-v1"]
    symbol: _Symbol
    as_of: str
    trade_date: str
    retrieved_at: str
    source_revision: int = Field(ge=1)
    series_hash: _Digest
    basis_id: str
    formula_version: Literal["daily-ta-v2"]
    evidence: dict[str, JsonValue]
    quality: dict[str, JsonValue]
    identity: dict[str, str]
    gaps: list[str]
    levels: list[dict[str, JsonValue]]
    ranges: list[dict[str, JsonValue]]
    diagnostics: list[dict[str, str]]
    indicators: dict[str, str | None]
    financials: list[dict[str, JsonValue]]
    news_status: str
    readiness_posture: str


def _service(request: Request) -> ResearchService:
    service = getattr(request.app.state, "research_service", None)
    if service is None:
        raise ApiError(
            ApiErrorCode.SERVICE_UNAVAILABLE,
            details=(
                ErrorDetail(
                    location=("research",),
                    code="RESEARCH_DISABLED",
                    message="Research preparation is unavailable.",
                ),
            ),
        )
    return service


Service = Annotated[ResearchService, Depends(_service)]


@router.post("/snapshots", status_code=202)
async def prepare_research_snapshot(
    command: ResearchSnapshotCommand,
    context: MutationContextDependency,
    service: Service,
    response: Response,
) -> ResearchReceipt:
    payload = command.model_dump(mode="json", by_alias=True)
    # Unconfigured news and an explicit search with zero matches have distinct meanings.
    if command.supplement is not None and "news" not in command.supplement.model_fields_set:
        payload["supplement"].pop("news")
    try:
        job_id = await service.submit(
            context.idempotency_key,
            context.request_id,
            payload,
        )
    except RequestConflict:
        raise ApiError(ApiErrorCode.CONFLICT) from None
    except ResearchMarketError as error:
        raise ApiError(
            ApiErrorCode.FORBIDDEN,
            details=(
                ErrorDetail(
                    location=("research",),
                    code=error.code,
                    message="Operation is disabled.",
                ),
            ),
        ) from None
    except SQLAlchemyError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None
    response.headers["Location"] = f"/api/v1/research/jobs/{job_id}"
    return ResearchReceipt(job_id=job_id)


@router.get("/jobs/{jobId}")
async def get_research_job(
    job_id: Annotated[UUID, Path(alias="jobId")],
    service: Service,
) -> ResearchJobView:
    try:
        data = await service.job(str(job_id))
    except SQLAlchemyError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None
    if data is None:
        raise ApiError(ApiErrorCode.NOT_FOUND)
    return ResearchJobView.model_validate(data)


@router.get("/snapshots/{snapshotId}")
async def get_research_snapshot(
    snapshot_id: Annotated[UUID, Path(alias="snapshotId")],
    service: Service,
) -> ResearchSnapshotView:
    try:
        data = await service.snapshot(str(snapshot_id))
    except SQLAlchemyError, ValueError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None
    if data is None:
        raise ApiError(ApiErrorCode.NOT_FOUND)
    return ResearchSnapshotView.model_validate(data)


_Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]


class ResearchModelCapability(ApiValue):
    operation: Literal["RESEARCH_REPORT", "PLAN_PROPOSAL", "EXTRACT_PLAN"]
    provider_id: _Identifier
    model: str
    available: bool
    model_binding_hash: _Digest
    max_input_chars: int
    can_import: bool
    reason_codes: list[str]


class ResearchCapabilities(ApiValue):
    enabled: bool
    operations: list[ResearchModelCapability]
    # Older servers omitted this flag; clients treat its absence as "import allowed".
    allow_supplement_import: bool = True


class _BoundCommand(ApiValue):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)
    provider_id: _Identifier
    model_binding_hash: _Digest


class ResearchPreviewCommand(_BoundCommand):
    snapshot_id: _Identifier
    snapshot_hash: _Digest


class ResearchReportCommand(_BoundCommand):
    preview_id: _Identifier
    preview_hash: _Digest


class ResearchReportPreview(ResearchPreviewCommand):
    preview_id: _Identifier
    preview_hash: _Digest
    symbol: _Symbol
    request_body: dict[str, JsonValue]
    omissions: list[str]


class ResearchReportSummary(ApiValue):
    report_id: _Identifier
    report_hash: _Digest
    symbol: _Symbol
    snapshot_id: _Identifier
    series_hash: _Digest
    trade_date: str
    created_at: str
    provider_id: _Identifier
    model: str
    decision: Literal["BUY", "HOLD", "SELL"]
    status: Literal["SUCCEEDED"]


class ResearchReportPage(ApiValue):
    items: list[ResearchReportSummary]
    next_cursor: _Identifier | None


class ResearchAnalysis(ApiValue):
    technical: str
    fundamental: str
    sentiment: str


class ResearchClaim(ApiValue):
    kind: str
    text: str
    evidence_refs: list[str]


class ResearchReport(ResearchReportSummary):
    preview_id: _Identifier
    preview_hash: _Digest
    model_binding_hash: _Digest
    as_of: str
    snapshot: ResearchSnapshotView
    raw_decision: Literal["BUY", "HOLD", "SELL"]
    raw_confidence: float
    confidence: float
    gate_reasons: list[str]
    warnings: list[str]
    summary: str
    analysis: ResearchAnalysis
    risks: list[str]
    evidence_claims: list[ResearchClaim]
    directional_allowed: bool


def _reports(request: Request) -> ReportLifecycle:
    service = getattr(request.app.state, "report_service", None)
    if service is None:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE)
    return service


Reports = Annotated[ReportLifecycle, Depends(_reports)]


def _report_error(code: str, category: ApiErrorCode = ApiErrorCode.CONFLICT) -> ApiError:
    return ApiError(
        category,
        details=(
            ErrorDetail(
                location=("research",),
                code=code,
                message="The report request could not be completed.",
            ),
        ),
    )


@router.get("/capabilities")
async def get_research_capabilities(request: Request) -> ResearchCapabilities:
    service = getattr(request.app.state, "report_service", None)
    if service is None:
        return ResearchCapabilities(enabled=False, operations=[], allow_supplement_import=False)
    return ResearchCapabilities.model_validate(await to_thread.run_sync(service.capabilities))


@router.post("/report-previews")
async def preview_research_report(
    command: ResearchPreviewCommand,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
) -> ResearchReportPreview:
    try:
        body = await reports.preview(
            context.idempotency_key, context.request_id, command.model_dump(by_alias=True)
        )
        return ResearchReportPreview.model_validate(
            {
                name: body[name]
                for name in (
                    "previewId",
                    "previewHash",
                    "providerId",
                    "modelBindingHash",
                    "snapshotId",
                    "snapshotHash",
                    "symbol",
                    "requestBody",
                    "omissions",
                )
            }
        )
    except ReportError as error:
        raise _report_error(error.code, ApiErrorCode.VALIDATION_ERROR) from None
    except RequestConflict:
        raise _report_error("RESEARCH_REQUEST_CONFLICT") from None
    except ConfirmationRequired, StaleReadError, ResearchMarketError:
        raise _report_error("RESEARCH_INPUT_CHANGED") from None
    except SQLAlchemyError, ValueError, KeyError, TypeError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None


@router.post("/reports", status_code=202)
async def submit_research_report(
    command: ResearchReportCommand,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
    response: Response,
) -> ResearchReceipt:
    try:
        identifier = await reports.enqueue(
            context.idempotency_key, context.request_id, command.model_dump(by_alias=True)
        )
    except RequestConflict:
        raise _report_error("RESEARCH_REQUEST_CONFLICT") from None
    except ConfirmationRequired, StaleReadError, ResearchMarketError:
        raise _report_error("RESEARCH_INPUT_CHANGED") from None
    except SQLAlchemyError, ValueError, KeyError, TypeError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None
    service.wake()
    response.headers["Location"] = f"/api/v1/research/jobs/{identifier}"
    return ResearchReceipt(job_id=identifier)


@router.get("/reports")
async def list_research_reports(
    reports: Reports,
    symbol: Annotated[_Symbol, Query()],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[_Identifier | None, Query()] = None,
) -> ResearchReportPage:
    try:
        return ResearchReportPage.model_validate(await reports.history(symbol, limit, cursor))
    except ValueError:
        raise _report_error("RESEARCH_HISTORY_INVALID", ApiErrorCode.VALIDATION_ERROR) from None
    except SQLAlchemyError, KeyError, TypeError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None


@router.get("/reports/{reportId}")
async def get_research_report(
    report_id: Annotated[UUID, Path(alias="reportId")],
    reports: Reports,
) -> ResearchReport:
    try:
        data = await reports.report(str(report_id))
        if data is None:
            raise ApiError(ApiErrorCode.NOT_FOUND)
        return ResearchReport.model_validate(data)
    except SQLAlchemyError, ValueError, KeyError, TypeError, StaleReadError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None


class ResearchSelection(ApiValue):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)
    candidate_id: str = Field(min_length=1, max_length=128)
    level_id: str = Field(min_length=1, max_length=128)
    evidence_refs: list[str] = Field(min_length=2, max_length=10)
    price_fen: int = Field(gt=0, le=99_999_999_999)
    purpose: Literal["SEVERE_EXIT", "REMINDER", "A1", "A2", "REDUCE", "ORDINARY_EXIT"]


class ResearchConfirmation(ApiValue):
    model_config = ConfigDict(validate_by_name=False, validate_by_alias=True)
    input_hash: _Digest
    model_binding_hash: _Digest
    selected_candidates: list[ResearchSelection] = Field(min_length=1, max_length=11)
    excluded_candidate_ids: list[str] = Field(max_length=11)


class ResearchProposalCommand(_BoundCommand):
    input_id: _Identifier
    input_hash: _Digest
    preview_hash: _Digest


class ResearchImportCommand(_BoundCommand):
    proposal_hash: _Digest


class ResearchPlanInput(ApiValue):
    input_id: _Identifier
    input_hash: _Digest
    status: Literal["PENDING", "CONFIRMED"]
    report_id: _Identifier
    report_hash: _Digest
    provider_id: _Identifier
    model_binding_hash: _Digest
    template_version: Literal["cn-daily-plan-v1"]
    template_hash: _Digest
    symbol: _Symbol
    trade_date: str
    position: dict[str, JsonValue]
    candidates: list[dict[str, JsonValue]]
    selected_candidates: list[ResearchSelection] | None = None
    excluded_candidate_ids: list[str] | None = None
    request_body: dict[str, JsonValue] | None = None
    preview_hash: _Digest | None = None


class ResearchProposal(ResearchProposalCommand):
    proposal_id: _Identifier
    proposal_hash: _Digest
    report_id: _Identifier
    report_hash: _Digest
    symbol: _Symbol
    trade_date: str
    series_hash: _Digest
    as_of: str
    created_at: str
    model: str
    template_version: Literal["cn-daily-plan-v1"]
    template_hash: _Digest
    choices: dict[str, JsonValue]
    required_input_chars: int = Field(ge=0)
    section_a: str
    section_b: str
    rules: list[dict[str, JsonValue]]
    issues: list[str]
    warnings: list[str]
    importable: bool
    reason_codes: list[str]


class ResearchImportSource(ApiValue):
    import_id: _Identifier
    source_text: str
    source_hash: _Digest


async def _proposal_call(operation, *args):
    try:
        return await to_thread.run_sync(operation, *args)
    except RequestConflict:
        code, category = "RESEARCH_REQUEST_CONFLICT", ApiErrorCode.CONFLICT
    except ConfirmationRequired, StaleReadError, ResearchMarketError:
        code, category = "RESEARCH_INPUT_CHANGED", ApiErrorCode.CONFLICT
    except UnsupportedSelection:
        code, category = "RESEARCH_SELECTION_INVALID", ApiErrorCode.VALIDATION_ERROR
    except SQLAlchemyError, ValueError, KeyError, TypeError:
        code, category = "RESEARCH_DATA_UNAVAILABLE", ApiErrorCode.SERVICE_UNAVAILABLE
    raise ApiError(
        category,
        details=(
            ErrorDetail(
                location=("research",),
                code=code,
                message="The proposal request could not be completed.",
            ),
        ),
    )


def _input_view(row: dict) -> ResearchPlanInput:
    return ResearchPlanInput.model_validate(
        {
            field.alias: row[field.alias]
            for field in ResearchPlanInput.model_fields.values()
            if field.alias in row
        }
    )


@router.post("/plan-inputs", response_model_exclude_unset=True)
async def prepare_research_plan_input(
    command: PlanInputCommand,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
) -> ResearchPlanInput:
    row = await _proposal_call(
        reports.proposals.prepare,
        context.idempotency_key,
        context.request_id,
        command.model_dump(mode="json", by_alias=True),
    )
    return _input_view(row)


@router.post("/plan-inputs/{inputId}/confirm", response_model_exclude_unset=True)
async def confirm_research_plan_input(
    input_id: Annotated[UUID, Path(alias="inputId")],
    command: ResearchConfirmation,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
) -> ResearchPlanInput:
    row = await _proposal_call(
        reports.proposals.confirm,
        context.idempotency_key,
        context.request_id,
        {"inputId": str(input_id), **command.model_dump(by_alias=True)},
    )
    return _input_view(row)


@router.post("/proposals", status_code=202)
async def submit_research_proposal(
    command: ResearchProposalCommand,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
    response: Response,
) -> ResearchReceipt:
    identifier = await _proposal_call(
        reports.proposals.enqueue,
        context.idempotency_key,
        context.request_id,
        command.model_dump(by_alias=True),
    )
    service.wake()
    response.headers["Location"] = f"/api/v1/research/jobs/{identifier}"
    return ResearchReceipt(job_id=identifier)


@router.get("/proposals/{proposalId}")
async def get_research_proposal(
    proposal_id: Annotated[UUID, Path(alias="proposalId")], reports: Reports
) -> ResearchProposal:
    try:
        body = await reports.proposal(str(proposal_id))
        if body is None:
            raise ApiError(ApiErrorCode.NOT_FOUND)
        return ResearchProposal.model_validate(body)
    except SQLAlchemyError, ValueError, KeyError, TypeError, StaleReadError:
        raise _report_error("RESEARCH_DATA_UNAVAILABLE", ApiErrorCode.SERVICE_UNAVAILABLE) from None


@router.post("/proposals/{proposalId}/prepare-import")
async def prepare_research_import(
    proposal_id: Annotated[UUID, Path(alias="proposalId")],
    command: ResearchImportCommand,
    context: MutationContextDependency,
    reports: Reports,
    service: Service,
) -> ResearchImportSource:
    body = await _proposal_call(
        reports.imports.prepare,
        context.idempotency_key,
        context.request_id,
        {"proposalId": str(proposal_id), **command.model_dump(by_alias=True)},
    )
    return ResearchImportSource.model_validate(body)
