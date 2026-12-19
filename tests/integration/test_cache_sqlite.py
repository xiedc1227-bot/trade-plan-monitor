"""Cache restart, SQLite authority and isolation from trading state."""

import asyncio
import socket
from functools import partial
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from tests.integration.cache_market_fixture import (
    MIDDLE,
    SYMBOL,
    capture,
    current,
    daily_bar,
    load_body,
    publish,
)
from tests.integration.cache_market_fixture import market_db as market_db
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_daily_plan_chain import ready_chain
from tests.integration.test_daily_simulation import inventory

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.state.database import create_sqlite_engine
from trade_plan_monitor.state.models import AlertEvent
from trade_plan_monitor.state.repositories import MarketHistoryRepository


def test_news_reopen_at_899_expires_at_900_without_refreshing_history(tmp_path):
    path = tmp_path / "news.sqlite"
    fetched = 1_800_000_000.0
    now = fetched
    key = CacheKey(Namespace.NEWS, SYMBOL, revision="item-1", source="fixture")
    historical = CacheKey(Namespace.DOCUMENT, "snapshot", revision="item-1")
    config = CacheConfiguration(enabled=True)

    async def scenario():
        nonlocal now
        db = create_sqlite_engine(path)
        manager = CacheManager(config, clock=lambda: now)

        async def load():
            with db.connect() as connection:
                return connection.exec_driver_sql("SELECT body FROM fixture_news").scalar_one()

        def timestamps():
            with db.connect() as connection:
                return connection.exec_driver_sql("SELECT fetched, expires FROM fixture_news").one()

        async def read():
            start, end = timestamps()
            return await manager.get_or_load(key, load, fetched_at=start, expires_at=end)

        try:
            with db.begin() as writer:
                writer.exec_driver_sql(
                    "CREATE TABLE fixture_news(fetched REAL, expires REAL, body TEXT)"
                )
                writer.exec_driver_sql(
                    "INSERT INTO fixture_news VALUES (?, ?, 'offline')",
                    (fetched, fetched + 900),
                )
            with patch.object(socket.socket, "connect", side_effect=AssertionError) as connect:
                assert await read() == "offline"
                now += 899
                await manager.aclose()
                db.dispose()
                db = create_sqlite_engine(path)
                manager = CacheManager(config, clock=lambda: now)
                assert await read() == "offline"
                now += 1
                with pytest.raises(StaleReadError):
                    await read()
                assert await manager.get_or_load(historical, load) == "offline"
                assert timestamps() == (fetched, fetched + 900)
                connect.assert_not_called()
        finally:
            await manager.aclose()
            db.dispose()

    asyncio.run(scenario())


def test_unpublished_snapshot_is_a_local_gap_without_negative_caching(market_db):
    key, body = capture(market_db)

    async def load_if_available():
        with market_db.connect() as connection:
            return connection.exec_driver_sql(
                "SELECT body FROM fixture_series WHERE digest=?", (key.series_hash,)
            ).scalar_one_or_none()

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        try:
            with patch.object(socket.socket, "connect", side_effect=AssertionError) as connect:
                assert await manager.get_or_load(key, load_if_available) is None
                assert manager.stats(Namespace.SERIES).entries == 0
                assert publish(market_db, key, body)
                assert await manager.get_or_load(key, load_if_available) == body
                connect.assert_not_called()
        finally:
            await manager.aclose()

    asyncio.run(scenario())


def test_current_reads_require_a_healthy_sqlite_head_even_on_warm_hits(market_db):
    key, body = capture(market_db)
    assert publish(market_db, key, body)

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        load = AsyncMock(side_effect=partial(load_body, market_db, key))
        verify = partial(current, market_db, key)
        try:
            assert await manager.get_or_load(key, load, verify=verify) == body
            with market_db.begin() as writer:
                writer.exec_driver_sql("DROP TABLE fixture_head")
            with pytest.raises(OperationalError, match="no such table"):
                await manager.get_or_load(key, load, verify=verify)
            assert load.await_count == 1
        finally:
            await manager.aclose()

    asyncio.run(scenario())


def test_unversioned_source_bypasses_l1_and_observes_committed_correction(market_db):
    key = CacheKey(Namespace.SERIES, SYMBOL, source="fixture", interval="DAILY")

    async def read_raw():
        with Session(market_db) as session:
            bars = MarketHistoryRepository(session).list_daily_bars(
                SYMBOL,
                start=MIDDLE,
                end=MIDDLE,
            )
            return bars[0].close_fen

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        try:
            assert await manager.get_or_load(key, read_raw) == 1020
            with Session(market_db) as writer, writer.begin():
                MarketHistoryRepository(writer).upsert_daily_bars(
                    [daily_bar(MIDDLE, close=1050, minute=1)]
                )
            assert await manager.get_or_load(key, read_raw) == 1050
        finally:
            await manager.aclose()

    asyncio.run(scenario())


def test_clear_and_bypass_preserve_simulation_inventory_and_alert_deduplication(chain):
    series, ready = ready_chain(chain)
    assert len(ready.event_ids) == 1
    before = inventory(chain)
    assert before["totalQty"] == 100

    def delivery_keys():
        with chain.plans._unit_of_work() as work:
            return work.daily.session.execute(
                select(AlertEvent.id, AlertEvent.dedup_key).order_by(AlertEvent.sequence)
            ).all()

    async def read_then_clear(enabled):
        manager = CacheManager(CacheConfiguration(enabled=enabled))
        try:
            key = CacheKey(Namespace.SERIES, chain.plan.symbol, revision="synthetic")
            assert await manager.get_or_load(key, AsyncMock(return_value=series)) == series
            manager.clear()
        finally:
            await manager.aclose()

    original = delivery_keys()
    assert original
    for enabled in (True, False):
        asyncio.run(read_then_clear(enabled))
        assert chain.evaluate(series=series, price=3970).event_ids == ()
        assert inventory(chain) == before
        assert delivery_keys() == original
