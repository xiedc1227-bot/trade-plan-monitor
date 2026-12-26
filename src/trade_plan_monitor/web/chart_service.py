"""Read local market series without opening a research queue or provider connection."""

from datetime import datetime
from typing import Annotated, Literal

from anyio import to_thread
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheManager, StaleReadError
from trade_plan_monitor.market_data.chart_history import ChartHistory, ChartHistoryError
from trade_plan_monitor.research.job_store import SCHEMA, SnapshotJobs
from trade_plan_monitor.web.errors import ApiError
from trade_plan_monitor.web.schemas import ApiErrorCode, ApiValue, ErrorDetail

ChartInterval = Literal["DAILY", "FIVE_MINUTES", "ONE_MINUTE"]
ChartSymbol = Annotated[str, Field(pattern=r"^[0-9]{6}\.(SH|SZ)$")]
_Value = Annotated[str, Field(pattern=r"^-?[0-9]+(\.[0-9]+)?$")]


class ChartCapabilities(ApiValue):
    enhanced_enabled: bool
    can_prepare: bool


class ChartSeriesItem(ApiValue):
    time: str
    open_yuan: _Value
    high_yuan: _Value
    low_yuan: _Value
    close_yuan: _Value
    volume_shares: int = Field(ge=0, le=9_007_199_254_740_991)
    indicators: dict[str, _Value | None]


class ChartGap(ApiValue):
    time: str | None
    code: str


class ChartSeriesView(ApiValue):
    symbol: ChartSymbol
    interval: ChartInterval
    as_of: str | None
    basis_id: str | None
    formula_version: Literal["daily-ta-v2", "ta-v1"] | None
    series_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None
    items: list[ChartSeriesItem] = Field(max_length=10_000)
    gaps: list[ChartGap]


def chart_error(code: str) -> ApiError:
    category = {
        "CHART_SERIES_NOT_FOUND": ApiErrorCode.NOT_FOUND,
        "CHART_DISABLED": ApiErrorCode.SERVICE_UNAVAILABLE,
        "CHART_HISTORY_UNAVAILABLE": ApiErrorCode.SERVICE_UNAVAILABLE,
        "CHART_SOURCE_CHANGED": ApiErrorCode.CONFLICT,
    }.get(code, ApiErrorCode.VALIDATION_ERROR)
    message = (
        "More than 10000 bars including warm-up. Choose an earlier end time."
        if code == "CHART_WINDOW_TOO_LARGE"
        else "The requested chart cannot be displayed."
    )
    return ApiError(
        category, details=(ErrorDetail(location=("chart",), code=code, message=message),)
    )


class ChartService:
    """Resolve an optional immutable daily reference inside the application's database."""

    def __init__(self, sessions: sessionmaker[Session], cache: CacheManager):
        self._history = ChartHistory(sessions, cache)
        self._snapshots = SnapshotJobs(sessions)

    async def read(
        self,
        symbol: str,
        interval: ChartInterval,
        start_at: datetime,
        end_at: datetime,
        snapshot_id: str | None,
    ) -> ChartSeriesView:
        try:
            pinned = None
            if snapshot_id is not None:
                if interval != "DAILY":
                    raise chart_error("CHART_SNAPSHOT_INTERVAL")
                pinned = await to_thread.run_sync(self._snapshots.snapshot, snapshot_id)
                if not pinned or pinned["symbol"] != symbol:
                    raise chart_error("CHART_SERIES_NOT_FOUND")
                if pinned["schemaVersion"] != SCHEMA or not pinned["seriesHash"]:
                    raise chart_error("CHART_HISTORY_UNAVAILABLE")
            data = await self._history.read(
                symbol,
                interval,
                start_at,
                end_at,
                series_hash=pinned["seriesHash"] if pinned else None,
            )
            if data["symbol"] != symbol or data["interval"] != interval:
                raise chart_error("CHART_HISTORY_UNAVAILABLE")
            if pinned and any(
                data[k] != pinned[k] for k in ("seriesHash", "basisId", "formulaVersion")
            ):
                raise chart_error("CHART_HISTORY_UNAVAILABLE")
            return ChartSeriesView.model_validate(data)
        except ChartHistoryError as error:
            raise chart_error(error.code) from None
        except StaleReadError:
            raise chart_error("CHART_SOURCE_CHANGED") from None
        except SQLAlchemyError, ValueError, KeyError, TypeError:
            raise chart_error("CHART_HISTORY_UNAVAILABLE") from None
