"""Local, opt-in preparation and read-only access to immutable research evidence."""

from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from pydantic import ConfigDict, Field, JsonValue, model_validator
from sqlalchemy.exc import SQLAlchemyError

from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.research.job_store import RequestConflict
from trade_plan_monitor.research.jobs import ResearchService
from trade_plan_monitor.research.supplements import SupplementIn
from trade_plan_monitor.web.errors import ApiError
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
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN"]
    stage: Literal["QUEUED", "LOCAL", "FETCH", "EVIDENCE", "COMPLETE"]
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
