"""Local chart reads over verified daily or unversioned completed minute history."""

from collections.abc import Callable
from datetime import date, datetime, time
from decimal import Decimal
from itertools import pairwise

from anyio import to_thread
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.market_data.aggregation import TA_FORMULA_VERSION, FiveMinuteBar
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.indicators import IndicatorPoint, calculate_ta_v1
from trade_plan_monitor.market_data.models import MinuteBar
from trade_plan_monitor.market_data.series_indicators import DAILY_FORMULA, daily_indicators
from trade_plan_monitor.market_data.series_store import SeriesStore, is_current
from trade_plan_monitor.market_data.sessions import (
    DEFAULT_DATA_GRACE,
    SHANGHAI,
    expected_minute_ends,
)
from trade_plan_monitor.market_data.verified_history import history_is_current
from trade_plan_monitor.state.repositories import (
    MarketHistoryLimitError,
    MarketHistoryRepository,
    MarketReferenceRepository,
)
from trade_plan_monitor.state.research_repository import canonical_json, content_hash

# Five-minute EMA/Wilder seeds must start at the first completed local bar.
_ORIGIN = datetime.min.replace(tzinfo=SHANGHAI)
_FORMULAS = {"DAILY": DAILY_FORMULA, "FIVE_MINUTES": TA_FORMULA_VERSION, "ONE_MINUTE": None}


class ChartHistoryError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _close(day: date) -> datetime:
    return datetime.combine(day, time(15), SHANGHAI)


def _gap(code: str, at: datetime | None = None) -> dict:
    return {"time": at.isoformat() if at else None, "code": code}


def _result(
    symbol: str,
    interval: str,
    *gaps: dict,
    items: list[dict] | None = None,
    as_of: datetime | None = None,
    basis_id: str | None = None,
    digest: str | None = None,
) -> dict:
    return {
        "symbol": symbol,
        "interval": interval,
        "asOf": as_of.isoformat() if as_of else None,
        "basisId": basis_id,
        "formulaVersion": _FORMULAS[interval],
        "seriesHash": digest,
        "items": items or [],
        "gaps": list(gaps),
    }


def _five_indicators(point: IndicatorPoint) -> dict:
    # ta-v1 already expresses every price-derived study in yuan.
    return {
        "MA20": point.ma20_yuan,
        "MA50": point.ma50_yuan,
        "MA200": point.ma200_yuan,
        "BOLL_LOWER": point.boll_lower_yuan,
        "BOLL_MIDDLE": point.boll_middle_yuan,
        "BOLL_UPPER": point.boll_upper_yuan,
        "MACD_DIF": point.macd_yuan,
        "MACD_DEA": point.macd_signal_yuan,
        "MACD_HIST": point.macd_histogram_yuan,
        "RSI14": point.rsi14,
        "ATR14": point.atr14_yuan,
    }


def _item(bar: CertifiedDailyBar | MinuteBar | FiveMinuteBar, studies: dict) -> dict:
    if isinstance(bar, CertifiedDailyBar):
        at = _close(bar.trade_date)
        prices = (bar.open, bar.high, bar.low, bar.close)
    else:
        at = bar.bar_end
        prices = (bar.open_fen, bar.high_fen, bar.low_fen, bar.close_fen)
    return {
        "time": at.isoformat(),
        **{
            name: format(Decimal(fen) / 100, "f")
            for name, fen in zip(
                ("openYuan", "highYuan", "lowYuan", "closeYuan"), prices, strict=True
            )
        },
        "volumeShares": bar.volume_shares,
        "indicators": {
            name: format(Decimal(str(value)), "f") if value is not None else None
            for name, value in studies.items()
            if name != "BOLL_BANDWIDTH"
        },
    }


def _minute_gaps(
    ends: list[datetime],
    start: datetime,
    step: int,
    *,
    open_days: frozenset[date] = frozenset(),
    until: datetime | None = None,
) -> list[dict]:
    """Mark each missing run inside sessions, never lunch, closed days or future minutes.

    Days with local bars keep the legacy bound at the last local bar. Days that the
    stored exchange calendar verifies as open are checked through ``until``, which
    is the request end clamped to completed buckets. Without calendar rows, no day
    without local bars is ever reported missing.
    """
    observed = set(ends)
    verified = open_days if until is not None else frozenset()
    gaps = []
    for day in sorted({end.date() for end in ends} | verified):
        last = until if day in verified else ends[-1]
        missing = False
        for at in expected_minute_ends(day, is_open=True)[step - 1 :: step]:
            if start <= at <= last:
                if at not in observed and not missing:
                    gaps.append(_gap("MISSING_BAR", at))
                missing = at not in observed
    return gaps


def _exchange(symbol: str) -> str | None:
    return {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}.get(symbol[-2:])


class ChartHistory:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        cache: CacheManager,
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self._sessions = sessions
        self._cache = cache
        self._store = SeriesStore(sessions, cache)
        self._clock = clock or (lambda: datetime.now(SHANGHAI))

    async def read(
        self,
        symbol: str,
        interval: str,
        start_at: datetime,
        end_at: datetime,
        *,
        series_hash: str | None = None,
    ) -> dict:
        if (
            interval not in _FORMULAS
            or start_at.utcoffset() is None
            or end_at.utcoffset() is None
            or start_at > end_at
        ):
            raise ChartHistoryError("CHART_INVALID_INPUT")
        start, end = start_at.astimezone(SHANGHAI), end_at.astimezone(SHANGHAI)
        if interval == "DAILY":
            try:
                return await self._daily(symbol, start, end, series_hash)
            except StaleReadError:
                if series_hash is not None:
                    raise ChartHistoryError("CHART_SERIES_NOT_FOUND") from None
                return _result(symbol, interval, _gap("SERIES_REFRESH_PENDING"))
        if series_hash is not None:
            raise ChartHistoryError("CHART_SNAPSHOT_INTERVAL")

        async def load() -> dict:
            return await to_thread.run_sync(self._minute, symbol, interval, start, end)

        # Neither minute table provides a transactional source revision. Bypass
        # L1 and singleflight even when the last timestamp and count are unchanged.
        key = CacheKey(Namespace.SERIES, symbol, interval=interval)
        try:
            return await self._cache.get_or_load(key, load)
        except MarketHistoryLimitError:
            raise ChartHistoryError("CHART_WINDOW_TOO_LARGE") from None
        except ValueError as exc:
            raise ChartHistoryError("CHART_INVALID_INPUT") from exc

    async def _daily(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
        series_hash: str | None,
    ) -> dict:
        if series_hash is None:
            revision = self._store.revision(symbol)
            history = await self._store.current(symbol)
            if history is None:
                code = "SERIES_REFRESH_PENDING" if revision else "NO_VERIFIED_DAILY"
                return _result(symbol, "DAILY", _gap(code))
        else:
            revision = None
            history = await self._store.pinned(symbol, series_hash)
            if history is None:
                raise ChartHistoryError("CHART_SERIES_NOT_FOUND")

        series = DailySeries.model_validate_json(canonical_json(history["series"]))
        digest = history["seriesHash"]
        if series.symbol != symbol or (series_hash is not None and digest != series_hash):
            raise ChartHistoryError("CHART_SERIES_NOT_FOUND")
        points = await daily_indicators(self._sessions, self._cache, series, revision, digest)
        items = [
            _item(bar, point)
            for bar, point in zip(series.bars, points, strict=True)
            if start <= _close(bar.trade_date) <= end
        ]
        gaps = [
            _gap("SUSPENDED", _close(day))
            for day in series.suspended_dates
            if start <= _close(day) <= end
        ]
        if not items and not gaps:
            gaps.append(_gap("NO_DATA_IN_RANGE"))
        if revision is not None:
            reference = min(end, datetime.now(SHANGHAI))
            if reference >= series.cutoff and not history_is_current(history, reference):
                gaps.append(_gap("STALE"))
            with self._sessions() as session:
                if not is_current(session, symbol, revision, digest):
                    raise StaleReadError("chart revision changed")
        return _result(
            symbol,
            "DAILY",
            *gaps,
            items=items,
            as_of=series.cutoff,
            basis_id=series.basis_id,
            digest=digest,
        )

    def _minute(self, symbol: str, interval: str, start: datetime, end: datetime) -> dict:
        five = interval == "FIVE_MINUTES"
        # Only buckets that ended (plus ingestion grace) before now can be missing.
        until = min(end, self._clock().astimezone(SHANGHAI) - DEFAULT_DATA_GRACE)
        exchange = _exchange(symbol)
        open_days: frozenset[date] = frozenset()
        with self._sessions() as session:
            if exchange is not None and start <= until:
                days = MarketReferenceRepository(session).list_trading_days(
                    exchange, start.date(), until.date()
                )
                open_days = frozenset(day.cal_date for day in days if day.is_open)
            repository = MarketHistoryRepository(session)
            if five:
                rows = repository.list_five_minute(
                    symbol,
                    start=_ORIGIN,
                    end=end,
                    formula_version=TA_FORMULA_VERSION,
                )
                bars = tuple(FiveMinuteBar.model_validate(row.model_dump()) for row in rows)
            else:
                bars = repository.list_minutes(symbol, start=start, end=end)
        if not bars:
            return _result(symbol, interval, _gap("NO_LOCAL_DATA"))
        if any(b.symbol != symbol for b in bars) or any(
            a.bar_end >= b.bar_end for a, b in pairwise(bars)
        ):
            raise ChartHistoryError("CHART_INVALID_INPUT")
        points = calculate_ta_v1(bars).points if five else None
        items, ends = [], []
        for index, bar in enumerate(bars):
            if start <= bar.bar_end <= end:
                ends.append(bar.bar_end)
                items.append(_item(bar, _five_indicators(points[index]) if points else {}))
        gaps = _minute_gaps(
            ends,
            start,
            5 if five else 1,
            open_days=open_days,
            until=until if start <= until else None,
        )
        if not items:
            gaps.append(_gap("NO_DATA_IN_RANGE"))
        if not five:
            gaps.append(_gap("INDICATORS_UNAVAILABLE"))
        return _result(
            symbol,
            interval,
            *gaps,
            items=items,
            as_of=bars[-1].bar_end,
            basis_id="RAW",
            digest=content_hash([bar.model_dump(mode="json") for bar in bars]),
        )
