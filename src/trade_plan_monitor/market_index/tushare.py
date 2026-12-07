"""Certified, fail-closed Tushare board-index provider.

Tushare documents ``idx_mins`` as the historical index-minute endpoint,
``rt_idx_min_daily`` as the current-day index-minute endpoint, and
``index_daily`` as the official daily endpoint:
https://tushare.pro/document/2?doc_id=419
https://tushare.pro/document/2?doc_id=420
https://tushare.pro/document/1?doc_id=95
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, DecimalException
from enum import StrEnum
from types import MappingProxyType
from typing import Final
from zoneinfo import ZoneInfo

import pandas as pd

from trade_plan_monitor.market_data.sdk_call_boundary import resolve_permission_endpoint
from trade_plan_monitor.market_data.sessions import DEFAULT_DATA_GRACE
from trade_plan_monitor.market_data.tushare import (
    TushareErrorCode,
    TushareMarketDataProvider,
    TushareProviderError,
)
from trade_plan_monitor.market_index.confirmation import (
    CONFIRMATION_INDEX_DAILY_LIMIT,
    build_daily_confirmation_snapshot,
)
from trade_plan_monitor.market_index.identity import MarketIndexCode
from trade_plan_monitor.market_index.models import (
    MarketIndexBar,
    MarketIndexInterval,
    MarketIndexIssueCode,
    MarketIndexSnapshot,
    MarketIndexSourceKind,
    _validate_decimal_expansion,
)
from trade_plan_monitor.market_index.provider import MarketIndexProviderBatch
from trade_plan_monitor.runtime.request_control import (
    RequestControlError,
    RequestControlErrorCode,
    RequestNotStartedError,
    RequestPriority,
    TushareOperation,
    TushareRequestController,
)

_PROFILE_ID: Final = "tushare-board-index-live-v1"
_LOGGER = logging.getLogger(__name__)
_SHANGHAI: Final = ZoneInfo("Asia/Shanghai")
_INDEX_MINUTE_ENDPOINT: Final = "idx_mins"
_INDEX_REALTIME_MINUTE_ENDPOINT: Final = "rt_idx_min_daily"
_INDEX_DAILY_ENDPOINT: Final = "index_daily"
_INDEX_MINUTE_FIELDS: Final = "ts_code,trade_time,open,close,high,low,vol,amount"
_INDEX_REALTIME_MINUTE_FIELDS: Final = "ts_code,freq,time,open,close,high,low,vol,amount"
_INDEX_DAILY_FIELDS: Final = "ts_code,trade_date,open,high,low,close,vol,amount"
LIVE_TUSHARE_INDEX_CODES: Final = (
    MarketIndexCode.SSE_COMPOSITE,
    MarketIndexCode.SHENZHEN_COMPONENT,
    MarketIndexCode.SHENZHEN_A_SHARE,
    MarketIndexCode.CHINEXT,
    MarketIndexCode.STAR_50,
)
_INDEX_MINUTE_COLUMNS: Final = (
    "ts_code",
    "trade_time",
    "open",
    "close",
    "high",
    "low",
    "vol",
    "amount",
)
_MAX_REQUESTED_BARS: Final = 8_000


class TushareMarketIndexCapabilityStatus(StrEnum):
    """Index-only certification state; it is not a stock-provider capability."""

    UNVERIFIED = "UNVERIFIED"
    DEFERRED = "DEFERRED"
    READY = "READY"
    BLOCKED_PERMISSION = "BLOCKED_PERMISSION"
    RATE_LIMITED = "RATE_LIMITED"
    ERROR = "ERROR"


class TushareMarketIndexSourceTimeLabel(StrEnum):
    """Index-only raw timestamp interpretation established by index evidence."""

    UNVERIFIED = "UNVERIFIED"
    START = "START"
    END = "END"


@dataclass(frozen=True, slots=True)
class TushareMarketIndexProfile:
    """Independent board-index profile with no guessed endpoint or time label."""

    profile_id: str
    capabilities: Mapping[MarketIndexCode, TushareMarketIndexCapabilityStatus]
    source_time_label: TushareMarketIndexSourceTimeLabel
    five_minute_endpoint: str | None
    realtime_five_minute_endpoint: str | None
    official_daily_endpoint: str | None

    def __post_init__(self) -> None:
        if self.profile_id != _PROFILE_ID:
            raise ValueError("unsupported Tushare market-index profile")
        capabilities = dict(self.capabilities)
        if set(capabilities) != set(MarketIndexCode):
            raise ValueError("market-index profile must classify every approved index")
        if any(
            not isinstance(index_code, MarketIndexCode)
            or not isinstance(status, TushareMarketIndexCapabilityStatus)
            for index_code, status in capabilities.items()
        ):
            raise TypeError("market-index capabilities use dedicated enum values")
        if capabilities[MarketIndexCode.BSE_50] is TushareMarketIndexCapabilityStatus.READY:
            raise ValueError("BSE 50 live index is deferred")
        unverified = self.source_time_label is TushareMarketIndexSourceTimeLabel.UNVERIFIED
        if unverified:
            if (
                self.five_minute_endpoint is not None
                or self.realtime_five_minute_endpoint is not None
                or self.official_daily_endpoint is not None
                or any(
                    status is not TushareMarketIndexCapabilityStatus.UNVERIFIED
                    for status in capabilities.values()
                )
            ):
                raise ValueError("unverified market-index profile cannot enable endpoints")
        elif (
            self.five_minute_endpoint != _INDEX_MINUTE_ENDPOINT
            or self.realtime_five_minute_endpoint != _INDEX_REALTIME_MINUTE_ENDPOINT
            or self.official_daily_endpoint != _INDEX_DAILY_ENDPOINT
            or {
                code
                for code, status in capabilities.items()
                if status is TushareMarketIndexCapabilityStatus.UNVERIFIED
            }
            - {MarketIndexCode.SHENZHEN_A_SHARE}
            or TushareMarketIndexCapabilityStatus.READY not in capabilities.values()
        ):
            raise ValueError("market-index profile requires independent live certification")
        object.__setattr__(self, "capabilities", MappingProxyType(capabilities))


def unverified_tushare_market_index_profile() -> TushareMarketIndexProfile:
    """Return the only truthful profile before an authorized index observation."""

    return TushareMarketIndexProfile(
        profile_id=_PROFILE_ID,
        capabilities={
            index_code: TushareMarketIndexCapabilityStatus.UNVERIFIED
            for index_code in MarketIndexCode
        },
        source_time_label=TushareMarketIndexSourceTimeLabel.UNVERIFIED,
        five_minute_endpoint=None,
        realtime_five_minute_endpoint=None,
        official_daily_endpoint=None,
    )


def certified_tushare_market_index_profile(
    *,
    capabilities: Mapping[MarketIndexCode, TushareMarketIndexCapabilityStatus],
    source_time_label: TushareMarketIndexSourceTimeLabel,
) -> TushareMarketIndexProfile:
    """Build the strict profile shape accepted only after index-specific evidence."""

    normalized_capabilities = {
        index_code: capabilities.get(
            index_code,
            TushareMarketIndexCapabilityStatus.UNVERIFIED,
        )
        for index_code in MarketIndexCode
    }
    return TushareMarketIndexProfile(
        profile_id=_PROFILE_ID,
        capabilities=normalized_capabilities,
        source_time_label=source_time_label,
        five_minute_endpoint=_INDEX_MINUTE_ENDPOINT,
        realtime_five_minute_endpoint=_INDEX_REALTIME_MINUTE_ENDPOINT,
        official_daily_endpoint=_INDEX_DAILY_ENDPOINT,
    )


class TushareMarketIndexProviderError(RuntimeError):
    """Stable index-provider failure without SDK response or credential context."""

    def __init__(
        self,
        *,
        stage: str = "CERTIFICATION",
        reason: RequestControlErrorCode | None = None,
        next_retry_at: datetime | None = None,
        request_started: bool | None = None,
    ) -> None:
        self.code = MarketIndexIssueCode.PROVIDER_UNAVAILABLE.value
        self.stage = stage
        self.reason = reason
        self.retryable = reason in {
            RequestControlErrorCode.TRANSIENT,
            RequestControlErrorCode.TIMEOUT,
        }
        self.next_retry_at = next_retry_at
        self.request_started = reason is not None if request_started is None else request_started
        super().__init__("Tushare market-index provider unavailable")


class TushareMarketIndexProvider:
    """Independent live surface that cannot call an uncertified index endpoint."""

    def __init__(
        self,
        *,
        profile: TushareMarketIndexProfile,
        client: object | None = None,
        request_controller: TushareRequestController | object | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(profile, TushareMarketIndexProfile):
            raise TypeError("profile must be a TushareMarketIndexProfile")
        self._profile = profile
        self._client = client
        self._request_controller = request_controller
        self._now = now
        controller_capacity = getattr(request_controller, "max_concurrency", 1)
        if type(controller_capacity) is not int or not 1 <= controller_capacity <= 2:
            controller_capacity = 1
        self._batch_slots = asyncio.Semaphore(controller_capacity)
        self._historical_minute_cache: dict[
            tuple[MarketIndexCode, date], pd.DataFrame
        ] = {}
        self._intraday_daily_cache: dict[
            tuple[MarketIndexCode, date], pd.DataFrame
        ] = {}

    @property
    def profile(self) -> TushareMarketIndexProfile:
        return self._profile

    def historical_minutes_cached(self, index_code: MarketIndexCode, trade_date: date) -> bool:
        """Whether this index can proceed without a new historical minute request."""
        return (index_code, trade_date) in self._historical_minute_cache

    async def acquire_confirmation_snapshot(
        self, *, index_code: MarketIndexCode, decision_cutoff: datetime,
    ) -> MarketIndexSnapshot:
        """Fetch official confirmation history without requiring either minute endpoint."""
        if (
            not isinstance(index_code, MarketIndexCode)
            or self._profile.capabilities[index_code]
            is not TushareMarketIndexCapabilityStatus.READY
            or self._client is None or self._request_controller is None or self._now is None
            or decision_cutoff.utcoffset() != timedelta(hours=8)
            or decision_cutoff.time() != time(15)
            or decision_cutoff > self._observed_at()
        ):
            raise TushareMarketIndexProviderError(stage="OFFICIAL_DAILY")
        try:
            async with self._batch_slots:
                frame, _ = await self._official_daily(
                    index_code=index_code, cutoff=decision_cutoff,
                    work_key=f"confirmation-index:{index_code.value}:{decision_cutoff:%Y%m%d}",
                )
                if not isinstance(frame, pd.DataFrame):
                    raise ValueError("index daily response is not tabular")
                observed = self._observed_at()
                revision = self._content_revision(pd.DataFrame(), frame)
                bars = self._daily_bars(
                    frame, index_code=index_code, decision_cutoff=decision_cutoff,
                    observed_at=observed, revision=revision,
                    required_bar_count=CONFIRMATION_INDEX_DAILY_LIMIT,
                )
            return build_daily_confirmation_snapshot(
                index_code=index_code, decision_cutoff=decision_cutoff,
                bars=bars, content_revision=revision,
                observed_at=observed, observed_no_later_than=observed,
            )
        except RequestControlError as error:
            raise TushareMarketIndexProviderError(
                stage="OFFICIAL_DAILY", reason=error.code, next_retry_at=error.next_retry_at,
                request_started=error.attempts > 0,
            ) from None
        except (ValueError, TypeError):
            raise TushareMarketIndexProviderError(stage="OFFICIAL_DAILY") from None

    async def acquire_index_data(
        self,
        *,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
        five_minute_bar_count: int,
        official_daily_bar_count: int,
    ) -> MarketIndexProviderBatch:
        if not isinstance(index_code, MarketIndexCode):
            raise TypeError("index_code must be a MarketIndexCode")
        if not isinstance(decision_cutoff, datetime) or decision_cutoff.tzinfo is None:
            raise TypeError("decision_cutoff must be timezone-aware")
        if decision_cutoff.utcoffset() != timedelta(hours=8):
            raise ValueError("decision_cutoff must use Asia/Shanghai")
        for name, value in (
            ("five_minute_bar_count", five_minute_bar_count),
            ("official_daily_bar_count", official_daily_bar_count),
        ):
            if type(value) is not int or not 1 <= value <= _MAX_REQUESTED_BARS:
                raise ValueError(f"{name} must be between 1 and {_MAX_REQUESTED_BARS}")
        if (
            self._profile.capabilities[index_code] is not TushareMarketIndexCapabilityStatus.READY
            or self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.UNVERIFIED
            or self._client is None
            or self._request_controller is None
            or self._now is None
        ):
            raise TushareMarketIndexProviderError from None

        async with self._batch_slots:
            return await self._acquire_certified_index_data(
                index_code=index_code,
                decision_cutoff=decision_cutoff,
                five_minute_bar_count=five_minute_bar_count,
                official_daily_bar_count=official_daily_bar_count,
            )

    async def _acquire_certified_index_data(
        self,
        *,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
        five_minute_bar_count: int,
        official_daily_bar_count: int,
    ) -> MarketIndexProviderBatch:
        """Keep one index batch within the controller's physical request capacity."""

        cutoff = decision_cutoff.astimezone(_SHANGHAI)
        work_prefix = f"index:{index_code.value}:{cutoff.strftime('%Y%m%dT%H%M')}"
        stage = "HISTORICAL_MINUTES"
        try:
            historical_minute_frame, cache_historical_minutes = await self._historical_minutes(
                index_code=index_code,
                cutoff=cutoff,
                work_key=f"{work_prefix}:minutes",
            )
            stage = "REALTIME_MINUTES"
            realtime_minute_frame = await self._request_controller.execute(
                TushareOperation.INDEX_REALTIME_MINUTES,
                lambda: self._fetch_realtime_index_minutes(index_code),
                work_key=f"{work_prefix}:realtime-minutes",
                priority=RequestPriority.MARKET_DEADLINE,
            )
            stage = "OFFICIAL_DAILY"
            daily_frame, cache_intraday_daily = await self._official_daily(
                index_code=index_code,
                cutoff=cutoff,
                work_key=f"{work_prefix}:daily",
            )
            stage = "PROCESSING"
            if (
                not isinstance(historical_minute_frame, pd.DataFrame)
                or not isinstance(realtime_minute_frame, pd.DataFrame)
                or not isinstance(daily_frame, pd.DataFrame)
            ):
                raise ValueError("index provider returned a non-tabular response")
            minute_frame = self._combined_minute_frame(
                historical_minute_frame,
                realtime_minute_frame,
            )
            observed_at = self._observed_at()
            revision = self._content_revision(minute_frame, daily_frame)
            minute_bars = self._retain_current_day_minutes(
                self._minute_bars(
                    minute_frame,
                    index_code=index_code,
                    decision_cutoff=cutoff,
                    observed_at=observed_at,
                    revision=revision,
                ),
                decision_cutoff=cutoff,
                minimum_count=five_minute_bar_count,
            )
            daily_bars = self._daily_bars(
                daily_frame,
                index_code=index_code,
                decision_cutoff=cutoff,
                observed_at=observed_at,
                revision=revision,
                required_bar_count=official_daily_bar_count,
            )
            batch = MarketIndexProviderBatch(
                index_code=index_code,
                five_minute_bars=minute_bars,
                official_daily_bars=daily_bars,
                content_revision=revision,
                observed_at=observed_at,
            )
            cache_key = index_code, cutoff.date()
            if cache_historical_minutes:
                self._replace_index_cache_entry(
                    self._historical_minute_cache,
                    cache_key=cache_key,
                    frame=historical_minute_frame,
                )
            if cache_intraday_daily:
                self._replace_index_cache_entry(
                    self._intraday_daily_cache,
                    cache_key=cache_key,
                    frame=daily_frame,
                )
            return batch
        except RequestControlError as error:
            _LOGGER.warning(
                "Market-index acquisition failed: index=%s stage=%s code=%s",
                index_code.value,
                stage,
                error.code.value,
            )
            raise TushareMarketIndexProviderError(
                stage=stage,
                reason=error.code,
                next_retry_at=error.next_retry_at,
                request_started=error.attempts > 0,
            ) from None
        except Exception:
            _LOGGER.warning(
                "Market-index acquisition failed: index=%s stage=%s code=ERROR",
                index_code.value,
                stage,
            )
            raise TushareMarketIndexProviderError(stage=stage) from None

    async def _historical_minutes(
        self,
        *,
        index_code: MarketIndexCode,
        cutoff: datetime,
        work_key: str,
    ) -> tuple[object, bool]:
        cache_key = index_code, cutoff.date()
        cached = self._historical_minute_cache.get(cache_key)
        if cached is not None:
            return cached.copy(deep=True), False
        frame = await self._request_controller.execute(
            TushareOperation.INDEX_HISTORICAL_MINUTES,
            lambda: self._fetch_index_minutes(index_code, cutoff),
            work_key=work_key,
            priority=RequestPriority.MARKET_DEADLINE,
        )
        return frame, isinstance(frame, pd.DataFrame)

    async def _official_daily(
        self,
        *,
        index_code: MarketIndexCode,
        cutoff: datetime,
        work_key: str,
    ) -> tuple[object, bool]:
        cache_key = index_code, cutoff.date()
        intraday = cutoff.timetz().replace(tzinfo=None) < time(15)
        cached = self._intraday_daily_cache.get(cache_key) if intraday else None
        if cached is not None:
            return cached.copy(deep=True), False
        frame = await self._request_controller.execute(
            TushareOperation.INDEX_DAILY,
            lambda: self._fetch_index_daily(index_code, cutoff),
            work_key=work_key,
            priority=RequestPriority.MARKET_DEADLINE,
        )
        return frame, intraday and isinstance(frame, pd.DataFrame)

    @staticmethod
    def _replace_index_cache_entry(
        cache: dict[tuple[MarketIndexCode, date], pd.DataFrame],
        *,
        cache_key: tuple[MarketIndexCode, date],
        frame: pd.DataFrame,
    ) -> None:
        index_code, _trade_date = cache_key
        for previous in tuple(cache):
            if previous[0] is index_code and previous != cache_key:
                del cache[previous]
        cache[cache_key] = frame.copy(deep=True)

    def _fetch_index_minutes(
        self,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
    ) -> object:
        return self._call_index_sdk(
            _INDEX_MINUTE_ENDPOINT,
            ts_code=index_code.value,
            freq="5min",
            start_date=(decision_cutoff - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S"),
            end_date=decision_cutoff.strftime("%Y-%m-%d %H:%M:%S"),
            fields=_INDEX_MINUTE_FIELDS,
        )

    def probe_historical_minutes_permission(
        self, index_code: MarketIndexCode, anchor: date,
        *, _physical_start: Callable[[], None] | None = None,
    ) -> None:
        """Validate one complete closed-session `idx_mins` response without caching it."""

        if (
            not isinstance(index_code, MarketIndexCode)
            or type(anchor) is not date
            or self._profile.capabilities[index_code]
            is not TushareMarketIndexCapabilityStatus.READY
            or self._profile.source_time_label
            is TushareMarketIndexSourceTimeLabel.UNVERIFIED
            or self._client is None
            or self._now is None
        ):
            raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, "idx_mins")
        frame = self._call_index_sdk(
            _INDEX_MINUTE_ENDPOINT,
            _physical_start=_physical_start,
            ts_code=index_code.value,
            freq="5min",
            start_date=f"{anchor:%Y-%m-%d} 09:30:00",
            end_date=f"{anchor:%Y-%m-%d} 15:00:00",
            fields=_INDEX_MINUTE_FIELDS,
        )
        required = set(_INDEX_MINUTE_COLUMNS)
        try:
            if not isinstance(frame, pd.DataFrame) or len(frame) not in (48, 49):
                raise ValueError("incomplete historical index response")
            self._require_columns(frame, required)
            if set(frame.columns) != required:
                raise ValueError("unexpected historical index columns")
            expected_ends = tuple(
                datetime.combine(anchor, time(hour, minute)) + timedelta(minutes=5 * offset)
                for hour, minute in ((9, 35), (13, 5))
                for offset in range(24)
            )
            source_offset = (
                timedelta(minutes=5)
                if self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.START
                else timedelta(0)
            )
            expected_sources = {bar_end - source_offset for bar_end in expected_ends}
            extra_source = datetime.combine(anchor, time(9, 30))
            allow_extra = (
                len(frame) == 49
                and self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.END
            )
            seen: set[datetime] = set()
            extra_seen = False
            observed_at = self._observed_at()
            for row in frame.to_dict(orient="records"):
                raw_time = row["trade_time"]
                if type(raw_time) is not str or row["ts_code"] != index_code.value:
                    raise ValueError("historical index identity is invalid")
                source_at = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S")
                if source_at.strftime("%Y-%m-%d %H:%M:%S") != raw_time:
                    raise ValueError("historical index time is invalid")
                if source_at == extra_source and allow_extra and not extra_seen:
                    extra_seen = True
                    points = tuple(
                        self._positive_decimal(row[column])
                        for column in ("open", "high", "low", "close")
                    )
                    opening, high, low, closing = points
                    if high < max(opening, closing) or low > min(opening, closing):
                        raise ValueError("historical index extra row OHLC is invalid")
                    volume = self._nonnegative_decimal(row["vol"])
                    amount = self._nonnegative_decimal(row["amount"])
                    for value in (*points, volume, amount):
                        _validate_decimal_expansion(value)
                    continue
                elif source_at in expected_sources and source_at not in seen:
                    seen.add(source_at)
                else:
                    raise ValueError("historical index time is invalid")
                self._bar(
                    row,
                    index_code=index_code,
                    interval=MarketIndexInterval.FIVE_MINUTE,
                    bar_at=(source_at + source_offset).replace(tzinfo=_SHANGHAI),
                    observed_at=observed_at,
                    source_kind=MarketIndexSourceKind.PROVISIONAL,
                    revision=1,
                    daily_units=False,
                )
            if seen != expected_sources:
                raise ValueError("historical index coverage is incomplete")
            if allow_extra and not extra_seen:
                raise ValueError("unrecognized historical index extra row")
        except Exception:
            raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, "idx_mins") from None

    def probe_official_daily_permission(
        self, index_code: MarketIndexCode, anchor: date,
        *, _physical_start: Callable[[], None] | None = None,
    ) -> None:
        """Prove one certified official daily row without touching index caches."""

        if (
            not isinstance(index_code, MarketIndexCode)
            or type(anchor) is not date
            or self._profile.capabilities[index_code]
            is not TushareMarketIndexCapabilityStatus.READY
            or self._client is None
            or self._now is None
        ):
            raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, _INDEX_DAILY_ENDPOINT)
        frame = self._call_index_sdk(
            _INDEX_DAILY_ENDPOINT,
            _physical_start=_physical_start,
            ts_code=index_code.value,
            start_date=anchor.strftime("%Y%m%d"),
            end_date=anchor.strftime("%Y%m%d"),
            fields=_INDEX_DAILY_FIELDS,
        )
        try:
            required = set(_INDEX_DAILY_FIELDS.split(","))
            if not isinstance(frame, pd.DataFrame) or len(frame) != 1:
                raise ValueError("official index daily response must contain one row")
            self._require_columns(frame, required)
            if len(Counter(frame.columns)) != len(frame.columns):
                raise ValueError("official index daily schema is invalid")
            row = frame.iloc[0].to_dict()
            if row["ts_code"] != index_code.value or row["trade_date"] != anchor.strftime(
                "%Y%m%d"
            ):
                raise ValueError("official index daily identity is invalid")
            self._bar(
                row,
                index_code=index_code,
                interval=MarketIndexInterval.OFFICIAL_DAILY,
                bar_at=datetime.combine(anchor, time(15, 0), _SHANGHAI),
                observed_at=self._observed_at(),
                source_kind=MarketIndexSourceKind.OFFICIAL,
                revision=1,
                daily_units=True,
            )
        except Exception:
            raise TushareProviderError(
                TushareErrorCode.INVALID_RESPONSE, _INDEX_DAILY_ENDPOINT,
            ) from None

    def _fetch_realtime_index_minutes(self, index_code: MarketIndexCode) -> object:
        return self._call_index_sdk(
            _INDEX_REALTIME_MINUTE_ENDPOINT,
            ts_code=index_code.value,
            freq="5MIN",
            fields=_INDEX_REALTIME_MINUTE_FIELDS,
        )

    def probe_realtime_minutes_permission(
        self, index_code: MarketIndexCode, trade_date: date,
        physical_start: Callable[[], datetime],
    ) -> None:
        """Validate one current-day response without updating index caches or business state."""

        endpoint = _INDEX_REALTIME_MINUTE_ENDPOINT
        if (
            not isinstance(index_code, MarketIndexCode)
            or type(trade_date) is not date
            or not callable(physical_start)
            or self._profile.capabilities[index_code]
            is not TushareMarketIndexCapabilityStatus.READY
            or self._profile.source_time_label
            is TushareMarketIndexSourceTimeLabel.UNVERIFIED
            or self._client is None
        ):
            raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, endpoint)
        physical_started_at: datetime

        def capture_start() -> None:
            nonlocal physical_started_at
            physical_started_at = physical_start()
            if (
                not isinstance(physical_started_at, datetime)
                or physical_started_at.tzinfo is None
                or physical_started_at.utcoffset() != timedelta(hours=8)
                or physical_started_at.date() != trade_date
            ):
                raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, endpoint)

        frame = self._call_index_sdk(
            endpoint,
            _physical_start=capture_start,
            ts_code=index_code.value,
            freq="5MIN",
            fields=_INDEX_REALTIME_MINUTE_FIELDS,
        )
        try:
            if not isinstance(frame, pd.DataFrame) or not 1 <= len(frame) <= 49:
                raise ValueError("realtime index response row count is invalid")
            counts = Counter(frame.columns)
            if len(frame.columns) != len(counts):
                raise ValueError("realtime index response has duplicate columns")
            identity_columns = tuple(
                column for column in ("ts_code", "code")
                if counts[column] == 1
            )
            if len(identity_columns) != 1:
                raise ValueError("realtime index identity schema is invalid")
            identity_column = identity_columns[0]
            required = {
                identity_column, "time", "open", "close", "high", "low", "vol", "amount",
            }
            self._require_columns(frame, required)
            frequency_count = counts["freq"]
            if frequency_count not in (0, 1) or set(frame.columns) != (
                required | ({"freq"} if frequency_count else set())
            ):
                raise ValueError("realtime index response schema is invalid")
            session_ends = tuple(
                datetime.combine(trade_date, time(hour, minute))
                + timedelta(minutes=5 * offset)
                for hour, minute in ((9, 35), (13, 5))
                for offset in range(24)
            )
            completed_ends = tuple(
                bar_end for bar_end in session_ends
                if bar_end.replace(tzinfo=_SHANGHAI) + DEFAULT_DATA_GRACE
                <= physical_started_at
            )
            if not completed_ends:
                raise ValueError("no completed current-day index minute")
            offset = (
                timedelta(minutes=5)
                if self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.START
                else timedelta(0)
            )
            expected_sources = {bar_end - offset for bar_end in completed_ends}
            opening_snapshot = datetime.combine(trade_date, time(9, 30))
            seen: set[datetime] = set()
            extra_seen = False
            for row in frame.to_dict(orient="records"):
                if row[identity_column] != index_code.value:
                    raise ValueError("realtime index identity is invalid")
                if frequency_count and row["freq"] != "5MIN":
                    raise ValueError("realtime index frequency is invalid")
                raw_time = row["time"]
                if type(raw_time) is not str:
                    raise ValueError("realtime index time is invalid")
                source_at = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S")
                if source_at.strftime("%Y-%m-%d %H:%M:%S") != raw_time:
                    raise ValueError("realtime index time is invalid")
                extra = (
                    self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.END
                    and source_at == opening_snapshot
                    and not extra_seen
                )
                if extra:
                    extra_seen = True
                elif source_at in expected_sources and source_at not in seen:
                    seen.add(source_at)
                else:
                    raise ValueError("realtime index time is invalid")
                points = tuple(
                    self._positive_decimal(row[column])
                    for column in ("open", "high", "low", "close")
                )
                opening, high, low, closing = points
                if high < max(opening, closing) or low > min(opening, closing):
                    raise ValueError("realtime index OHLC is invalid")
                volume = self._nonnegative_decimal(row["vol"])
                amount = self._nonnegative_decimal(row["amount"])
                for value in (*points, volume, amount):
                    _validate_decimal_expansion(value)
            if not seen:
                raise ValueError("realtime index response has no completed five-minute bar")
        except Exception:
            raise TushareProviderError(TushareErrorCode.INVALID_RESPONSE, endpoint) from None

    @staticmethod
    def _combined_minute_frame(
        historical: pd.DataFrame,
        realtime: pd.DataFrame,
    ) -> pd.DataFrame:
        TushareMarketIndexProvider._require_columns(
            historical,
            {"ts_code", "trade_time", "open", "high", "low", "close", "vol", "amount"},
        )
        symbol_column = "ts_code" if "ts_code" in realtime.columns else "code"
        TushareMarketIndexProvider._require_columns(
            realtime,
            {symbol_column, "time", "open", "high", "low", "close", "vol", "amount"},
        )
        frequency_count = Counter(realtime.columns)["freq"]
        if frequency_count not in (0, 1) or (
            frequency_count == 1 and not realtime["freq"].astype(str).eq("5MIN").all()
        ):
            raise ValueError("realtime index-minute frequency is invalid")
        historical = historical[list(_INDEX_MINUTE_COLUMNS)]
        current = realtime.rename(columns={symbol_column: "ts_code", "time": "trade_time"})[
            list(_INDEX_MINUTE_COLUMNS)
        ]
        current_identities = pd.MultiIndex.from_frame(current[["ts_code", "trade_time"]])
        historical_identities = pd.MultiIndex.from_frame(
            historical[["ts_code", "trade_time"]]
        )
        historical = historical.loc[~historical_identities.isin(current_identities)]
        return pd.concat(
            [historical, current],
            ignore_index=True,
        )

    def _fetch_index_daily(
        self,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
    ) -> object:
        return self._call_index_sdk(
            _INDEX_DAILY_ENDPOINT,
            ts_code=index_code.value,
            start_date=(decision_cutoff.date() - timedelta(days=400)).strftime("%Y%m%d"),
            end_date=decision_cutoff.date().strftime("%Y%m%d"),
            fields=_INDEX_DAILY_FIELDS,
        )

    def _call_index_sdk(
        self, endpoint: str, *, _physical_start: Callable[[], None] | None = None,
        **kwargs: object,
    ) -> object:
        """Classify one physical SDK failure without retaining its raw context."""

        call = None
        if _physical_start is not None:
            call = resolve_permission_endpoint(self._client, endpoint)
            _physical_start()
        provider_error: TushareProviderError | None = None
        try:
            if call is None:
                call = getattr(self._client, endpoint)
            frame = call(**kwargs)
        except RequestNotStartedError:
            raise
        except Exception as error:
            provider_error = TushareMarketDataProvider._safe_provider_error(endpoint, error)
        if provider_error is not None:
            raise provider_error
        return frame

    def _observed_at(self) -> datetime:
        if self._now is None:  # pragma: no cover - constructor gate
            raise ValueError("index provider clock is unavailable")
        value = self._now()
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("index provider clock must be timezone-aware")
        canonical = value.astimezone(_SHANGHAI)
        if value.utcoffset() != canonical.utcoffset():
            raise ValueError("index provider clock must use Asia/Shanghai")
        return canonical

    def _minute_bars(
        self,
        frame: pd.DataFrame,
        *,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
        observed_at: datetime,
        revision: int,
    ) -> tuple[MarketIndexBar, ...]:
        self._require_columns(
            frame,
            {"ts_code", "trade_time", "open", "high", "low", "close", "vol", "amount"},
        )
        candidates: dict[datetime, MarketIndexBar] = {}
        for row in frame.to_dict(orient="records"):
            try:
                if row["ts_code"] != index_code.value:
                    continue
                source_at = self._source_datetime(row["trade_time"])
                bar_at = (
                    source_at + timedelta(minutes=5)
                    if self._profile.source_time_label is TushareMarketIndexSourceTimeLabel.START
                    else source_at
                )
                local_time = bar_at.timetz().replace(tzinfo=None)
                valid_session_time = time(9, 35) <= local_time <= time(11, 30) or time(
                    13, 5
                ) <= local_time <= time(15, 0)
                if bar_at.minute % 5 or not valid_session_time or bar_at > decision_cutoff:
                    continue
                bar = self._bar(
                    row,
                    index_code=index_code,
                    interval=MarketIndexInterval.FIVE_MINUTE,
                    bar_at=bar_at,
                    observed_at=observed_at,
                    source_kind=MarketIndexSourceKind.PROVISIONAL,
                    revision=revision,
                    daily_units=False,
                )
            except DecimalException, KeyError, TypeError, ValueError:
                continue
            if bar_at in candidates:
                raise ValueError("duplicate index-minute identity")
            candidates[bar_at] = bar
        return tuple(candidates[key] for key in sorted(candidates))

    @staticmethod
    def _retain_current_day_minutes(
        bars: tuple[MarketIndexBar, ...],
        *,
        decision_cutoff: datetime,
        minimum_count: int,
    ) -> tuple[MarketIndexBar, ...]:
        current_day = tuple(
            bar for bar in bars if bar.bar_at.date() == decision_cutoff.date()
        )
        previous_count = max(0, minimum_count - len(current_day))
        if previous_count == 0:
            return current_day
        previous = tuple(
            bar for bar in bars if bar.bar_at.date() < decision_cutoff.date()
        )
        return previous[-previous_count:] + current_day

    def _daily_bars(
        self,
        frame: pd.DataFrame,
        *,
        index_code: MarketIndexCode,
        decision_cutoff: datetime,
        observed_at: datetime,
        revision: int,
        required_bar_count: int,
    ) -> tuple[MarketIndexBar, ...]:
        self._require_columns(
            frame,
            {"ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"},
        )
        latest_official_date = decision_cutoff.date()
        if decision_cutoff.timetz().replace(tzinfo=None) < time(15, 0):
            latest_official_date -= timedelta(days=1)
        # The endpoint may return years of irrelevant conflicting history. Establish
        # the requested latest date identities before validating their price payloads;
        # a corrupt required date cannot be silently replaced with an older one.
        rows_by_date: dict[date, list[dict[str, object]]] = {}
        for row in frame.to_dict(orient="records"):
            if row["ts_code"] != index_code.value:
                continue
            try:
                trade_date = datetime.strptime(str(row["trade_date"]), "%Y%m%d").date()
            except ValueError:
                continue
            if trade_date <= latest_official_date:
                rows_by_date.setdefault(trade_date, []).append(row)
        required_dates = sorted(rows_by_date)[-required_bar_count:]
        candidates: dict[datetime, MarketIndexBar] = {}
        for row in (row for day in required_dates for row in rows_by_date[day]):
            try:
                if row["ts_code"] != index_code.value:
                    continue
                trade_date = datetime.strptime(str(row["trade_date"]), "%Y%m%d").date()
                if trade_date > latest_official_date:
                    continue
                bar_at = datetime.combine(trade_date, time(15, 0), _SHANGHAI)
                bar = self._bar(
                    row,
                    index_code=index_code,
                    interval=MarketIndexInterval.OFFICIAL_DAILY,
                    bar_at=bar_at,
                    observed_at=observed_at,
                    source_kind=MarketIndexSourceKind.OFFICIAL,
                    revision=revision,
                    daily_units=True,
                )
            except DecimalException, KeyError, TypeError, ValueError:
                continue
            if bar_at in candidates and candidates[bar_at] != bar:
                raise ValueError("duplicate index-daily identity")
            candidates[bar_at] = bar
        if len(candidates) != len(required_dates):
            raise ValueError("required index-daily history is invalid")
        return tuple(candidates[key] for key in sorted(candidates))

    @staticmethod
    def _bar(
        row: Mapping[str, object],
        *,
        index_code: MarketIndexCode,
        interval: MarketIndexInterval,
        bar_at: datetime,
        observed_at: datetime,
        source_kind: MarketIndexSourceKind,
        revision: int,
        daily_units: bool,
    ) -> MarketIndexBar:
        scale_volume = Decimal(100) if daily_units else Decimal(1)
        scale_amount = Decimal(1_000) if daily_units else Decimal(1)
        return MarketIndexBar(
            index_code=index_code,
            interval=interval,
            bar_at=bar_at,
            open_points=TushareMarketIndexProvider._positive_decimal(row["open"]),
            high_points=TushareMarketIndexProvider._positive_decimal(row["high"]),
            low_points=TushareMarketIndexProvider._positive_decimal(row["low"]),
            close_points=TushareMarketIndexProvider._positive_decimal(row["close"]),
            volume=TushareMarketIndexProvider._nonnegative_decimal(row["vol"]) * scale_volume,
            amount=TushareMarketIndexProvider._nonnegative_decimal(row["amount"]) * scale_amount,
            observed_at=observed_at,
            source_kind=source_kind,
            provider_revision=revision,
        )

    @staticmethod
    def _source_datetime(value: object) -> datetime:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        else:
            raise TypeError("index minute timestamp is invalid")
        return (
            parsed.replace(tzinfo=_SHANGHAI)
            if parsed.tzinfo is None
            else parsed.astimezone(_SHANGHAI)
        )

    @staticmethod
    def _positive_decimal(value: object) -> Decimal:
        converted = TushareMarketIndexProvider._nonnegative_decimal(value)
        if converted <= 0:
            raise ValueError("index point value must be positive")
        return converted

    @staticmethod
    def _nonnegative_decimal(value: object) -> Decimal:
        if isinstance(value, bool):
            raise TypeError("index numeric value cannot be bool")
        converted = Decimal(str(value))
        if not converted.is_finite() or converted < 0:
            raise ValueError("index numeric value must be finite and non-negative")
        return converted

    @staticmethod
    def _require_columns(frame: pd.DataFrame, required: set[str]) -> None:
        counts = Counter(frame.columns)
        if any(counts[column] != 1 for column in required):
            raise ValueError("index response schema is invalid")

    @staticmethod
    def _content_revision(minute_frame: pd.DataFrame, daily_frame: pd.DataFrame) -> int:
        payload = json.dumps(
            {
                "daily": daily_frame.to_dict(orient="records"),
                "minutes": minute_frame.to_dict(orient="records"),
            },
            default=str,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        revision = int.from_bytes(hashlib.sha256(payload).digest()[:4], "big") & 0x7FFFFFFF
        return revision or 1


__all__ = [
    "LIVE_TUSHARE_INDEX_CODES",
    "TushareMarketIndexCapabilityStatus",
    "TushareMarketIndexProfile",
    "TushareMarketIndexProvider",
    "TushareMarketIndexProviderError",
    "TushareMarketIndexSourceTimeLabel",
    "certified_tushare_market_index_profile",
    "unverified_tushare_market_index_profile",
]
