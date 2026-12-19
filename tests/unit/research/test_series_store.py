"""Current and pinned reads use the same real database and different authority checks."""

import asyncio
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from trade_plan_monitor.cache import CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.market_data.daily_data import admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.market_data.series_store import SeriesStore, is_current
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.research_models import MarketSeries

SYMBOL = "001234.SZ"
SH = ZoneInfo("Asia/Shanghai")
DAYS = tuple(date(2026, 11, day) for day in (2, 3, 4))


def sample(close=1000, middle_factor="1", *, symbol=SYMBOL):
    raw = tuple(
        DailyBar(
            symbol=symbol,
            trade_date=day,
            open_fen=1000,
            high_fen=1100,
            low_fen=950,
            close_fen=close if day == DAYS[1] else 1000,
            volume_shares=1000,
            amount_yuan=Decimal("10000"),
            is_official=True,
            received_at=datetime.combine(DAYS[-1], time(16), SH),
        )
        for day in DAYS
    )
    factors = {day: Decimal(middle_factor if day == DAYS[1] else "1") for day in DAYS}
    cutoff = datetime.combine(DAYS[-1], time(17), SH)
    series = admit_qfq_daily(
        raw_bars=raw,
        factors=factors,
        adjustment_as_of=DAYS[-1],
        quote_basis_factor=Decimal("1"),
        provider="Tushare",
        session_dates=DAYS,
        suspended_dates=(),
        cutoff=cutoff,
    )
    return {
        "symbol": symbol,
        "provider": "Tushare",
        "identity": None,
        "cutoff": cutoff.isoformat(),
        "calendarThrough": DAYS[-1].isoformat(),
        "adjustmentAsOf": DAYS[-1].isoformat(),
        "calendar": [
            TradingDay(
                exchange="SZSE" if symbol.endswith(".SZ") else "SSE",
                cal_date=day,
                is_open=True,
                previous_trade_date=day - timedelta(days=3 if i == 0 else 1),
            ).model_dump(mode="json")
            for i, day in enumerate(DAYS)
        ],
        "series": series.model_dump(mode="json"),
        "raw": [b.model_dump(mode="json") for b in raw],
        "factors": {str(day): str(value) for day, value in factors.items()},
        "quoteBasisFactor": "1",
        "sessionDates": [str(day) for day in DAYS],
        "suspendedDates": [],
    }


@pytest.fixture
def sessions(tmp_path):
    db = create_sqlite_engine(tmp_path / "series.sqlite")
    try:
        upgrade_database(db)
        yield create_session_factory(db)
    finally:
        db.dispose()


def test_rejects_stale_capture_and_keeps_history_pinned(sessions):
    async def scenario():
        cache = CacheManager(CacheConfiguration(enabled=True))
        store = SeriesStore(sessions, cache)
        assert store.revision(SYMBOL) == 0 and await store.current(SYMBOL) is None
        first = store.publish(SYMBOL, 0, sample())
        assert store.revision(SYMBOL) == 1
        assert (await store.current(SYMBOL))["seriesHash"] == first
        assert (await store.current(SYMBOL))["seriesHash"] == first
        assert cache.stats(Namespace.SERIES).hit == 1
        second = store.publish(SYMBOL, 1, sample(1040), expected_hash=first)
        assert cache.stats(Namespace.SERIES).entries == 0
        with pytest.raises(StaleReadError):
            store.publish(SYMBOL, 1, sample(1030))
        assert (await store.current(SYMBOL))["seriesHash"] == second
        assert (await store.pinned(SYMBOL, first))["seriesHash"] == first
        assert await store.pinned("600123.SH", first) is None
        with sessions() as session:
            assert is_current(session, SYMBOL, 2, second)
            assert not is_current(session, SYMBOL, 1, first)
            assert set(session.scalars(select(MarketSeries.series_hash))) == {first, second}
        await cache.aclose()

    asyncio.run(scenario())


def test_publication_rolls_back_on_failed_final_authority(sessions):
    store = SeriesStore(sessions)
    first = store.publish(SYMBOL, 0, sample())

    def rejected():
        raise RuntimeError("stopped")

    with pytest.raises(RuntimeError, match="stopped"):
        store.publish(SYMBOL, 1, sample(1010), guard=rejected, expected_hash=first)
    with sessions() as session:
        assert is_current(session, SYMBOL, 1, first)
        assert list(session.scalars(select(MarketSeries.series_hash))) == [first]


def test_no_cross_symbol_or_forged_series(sessions):
    store = SeriesStore(sessions)
    with pytest.raises(ValueError):
        store.publish("600123.SH", 0, sample())
    bad = sample()
    bad["factors"][str(DAYS[1])] = "3"
    with pytest.raises(ValueError):
        store.publish(SYMBOL, 0, bad)
    assert store.revision(SYMBOL) == 0
