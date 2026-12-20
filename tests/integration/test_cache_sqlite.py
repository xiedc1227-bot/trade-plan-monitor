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


@pytest.mark.parametrize("cache_enabled", [False, True])
def test_tushare_news_reopens_for_only_one_second_and_history_survives(tmp_path, cache_enabled):
    from datetime import timedelta

    from test_research_snapshots import API, Runtime, client_for, submit, wait_job

    from trade_plan_monitor.config import ResearchConfiguration
    from trade_plan_monitor.state.database import create_session_factory, upgrade_database

    path = tmp_path / "tushare.sqlite"
    calls = []

    class Source(Runtime):
        cache_configuration = CacheConfiguration(enabled=cache_enabled)
        research_configuration = ResearchConfiguration(
            enabled=True,
            auto_fetch_company_data=True,
            tushare_supplements=("anns_d",),
            supplement_scope="test-v1",
        )

        def check_supplement(self, source):
            self.ensure_current()

        async def fetch_supplement(self, source, symbol, day):
            calls.append(source)
            return [
                {
                    "ts_code": symbol,
                    "ann_date": "20261030",
                    "title": "公司公告",
                    "rec_time": "2026-10-30 12:00:00",
                }
            ]

    def prepare(client, fetch=False):
        job = wait_job(client, submit(client, allowFetch=fetch))
        assert job["status"] == "SUCCEEDED", job
        return client.get(f"{API}/snapshots/{job['resultId']}").json()

    db = create_sqlite_engine(path)
    upgrade_database(db)
    runtime = Source(create_session_factory(db))
    with client_for(runtime) as client:
        original = prepare(client, True)
        assert original["newsStatus"] == "headline_only"
        ref = original["evidence"]["collection"]["supplementSources"][0]
        assert ref["fetchedAt"] == runtime.now().isoformat()
        assert ref["expiresAt"] == (runtime.now() + timedelta(seconds=900)).isoformat()
    db.dispose()
    assert calls == ["anns_d"]
    calls.clear()
    db = create_sqlite_engine(path)
    try:
        runtime = Source(create_session_factory(db))
        runtime.instant += timedelta(seconds=899)
        with client_for(runtime) as client:
            for _ in range(2):
                current = prepare(client)
                assert current["evidence"]["collection"]["supplementSources"] == [ref]
            assert client.app.state.cache_manager.stats(Namespace.NEWS).hit == int(cache_enabled)
            runtime.instant += timedelta(seconds=1)
            expired = prepare(client)
            assert expired["newsStatus"] == "not_configured"
            assert {"field": "anns_d", "code": "SUPPLEMENT_EXPIRED"} in expired["diagnostics"]
            assert client.get(f"{API}/snapshots/{original['snapshotId']}").json() == original
            assert not calls and runtime.calls == 0
            assert prepare(client, True)["newsStatus"] == "headline_only"
            assert calls == ["anns_d"]
    finally:
        db.dispose()


def _tushare_news_runtime(calls, cache_configuration):
    from test_research_snapshots import Runtime

    from trade_plan_monitor.config import ResearchConfiguration

    class Source(Runtime):
        research_configuration = ResearchConfiguration(
            enabled=True,
            auto_fetch_company_data=True,
            tushare_supplements=("anns_d",),
            supplement_scope="test-v1",
        )

        def check_supplement(self, source):
            self.ensure_current()

        async def fetch_supplement(self, source, symbol, day):
            calls.append(source)
            return [
                {
                    "ts_code": symbol,
                    "ann_date": "20261030",
                    "title": "公司公告",
                    "rec_time": "2026-10-30 12:00:00",
                }
            ]

    Source.cache_configuration = cache_configuration
    return Source


@pytest.mark.parametrize("cache_enabled", [False, True])
def test_shortened_news_ttl_after_restart_expires_locally_and_refetches_only_when_allowed(
    tmp_path, cache_enabled
):
    """F11: 900 s evidence, restart at 301 s with a 300 s lifetime."""
    from datetime import timedelta

    from test_research_snapshots import API, client_for, submit, wait_job

    from trade_plan_monitor.research.supplement_store import verify_sources
    from trade_plan_monitor.state.database import create_session_factory, upgrade_database

    path = tmp_path / "shortened.sqlite"
    calls = []

    def prepare(client, fetch=False):
        job = wait_job(client, submit(client, allowFetch=fetch))
        assert job["status"] == "SUCCEEDED", job
        return client.get(f"{API}/snapshots/{job['resultId']}").json()

    db = create_sqlite_engine(path)
    upgrade_database(db)
    Source = _tushare_news_runtime(calls, CacheConfiguration(enabled=cache_enabled))
    runtime = Source(create_session_factory(db))
    with client_for(runtime) as client:
        original = prepare(client, True)
        ref = original["evidence"]["collection"]["supplementSources"][0]
        assert ref["expiresAt"] == (runtime.now() + timedelta(seconds=900)).isoformat()
    db.dispose()
    assert calls == ["anns_d"]
    calls.clear()

    db = create_sqlite_engine(path)
    try:
        sessions = create_session_factory(db)
        Source = _tushare_news_runtime(
            calls, CacheConfiguration(enabled=cache_enabled, news_ttl_seconds=300)
        )
        runtime = Source(sessions)
        runtime.instant += timedelta(seconds=301)
        with client_for(runtime) as client:
            manager = client.app.state.cache_manager
            config = runtime.research_configuration
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, original, config, runtime, manager)
            expired = prepare(client)
            assert expired["newsStatus"] == "not_configured"
            assert {"field": "anns_d", "code": "SUPPLEMENT_EXPIRED"} in expired["diagnostics"]
            assert not expired["evidence"]["collection"].get("supplementSources")
            assert not calls and runtime.calls == 0
            # The original remains available for historical review only.
            assert client.get(f"{API}/snapshots/{original['snapshotId']}").json() == original
            refreshed = prepare(client, True)
            assert refreshed["newsStatus"] == "headline_only"
            assert calls == ["anns_d"]
            fresh = refreshed["evidence"]["collection"]["supplementSources"][0]
            assert fresh["fetchedAt"] == runtime.now().isoformat()
            assert fresh["expiresAt"] == (runtime.now() + timedelta(seconds=300)).isoformat()
            with sessions() as session:
                verify_sources(session, refreshed, config, runtime, manager)
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, original, config, runtime, manager)
    finally:
        db.dispose()


@pytest.mark.parametrize("cache_enabled", [False, True])
def test_lengthened_news_ttl_never_extends_the_saved_deadline(tmp_path, cache_enabled):
    from datetime import timedelta

    from test_research_snapshots import API, client_for, submit, wait_job

    from trade_plan_monitor.research.supplement_store import verify_sources
    from trade_plan_monitor.state.database import create_session_factory, upgrade_database

    path = tmp_path / "lengthened.sqlite"
    calls = []

    def prepare(client, fetch=False):
        job = wait_job(client, submit(client, allowFetch=fetch))
        assert job["status"] == "SUCCEEDED", job
        return client.get(f"{API}/snapshots/{job['resultId']}").json()

    db = create_sqlite_engine(path)
    upgrade_database(db)
    Source = _tushare_news_runtime(
        calls, CacheConfiguration(enabled=cache_enabled, news_ttl_seconds=300)
    )
    runtime = Source(create_session_factory(db))
    with client_for(runtime) as client:
        original = prepare(client, True)
        ref = original["evidence"]["collection"]["supplementSources"][0]
        assert ref["expiresAt"] == (runtime.now() + timedelta(seconds=300)).isoformat()
    db.dispose()
    calls.clear()

    db = create_sqlite_engine(path)
    try:
        sessions = create_session_factory(db)
        Source = _tushare_news_runtime(calls, CacheConfiguration(enabled=cache_enabled))
        runtime = Source(sessions)
        runtime.instant += timedelta(seconds=299)
        with client_for(runtime) as client:
            manager = client.app.state.cache_manager
            config = runtime.research_configuration
            current = prepare(client)
            assert current["evidence"]["collection"]["supplementSources"] == [ref]
            with sessions() as session:
                verify_sources(session, original, config, runtime, manager)
            runtime.instant += timedelta(seconds=1)
            expired = prepare(client)
            assert {"field": "anns_d", "code": "SUPPLEMENT_EXPIRED"} in expired["diagnostics"]
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, original, config, runtime, manager)
            assert not calls
    finally:
        db.dispose()


@pytest.mark.parametrize("endpoint", ["namechange", "daily_basic"])
def test_tushare_expiry_permissions_and_late_publication(tmp_path, endpoint):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from trade_plan_monitor.config import ResearchConfiguration
    from trade_plan_monitor.research.supplement_store import SupplementStore, verify_sources
    from trade_plan_monitor.state.database import create_session_factory, upgrade_database

    path = tmp_path / "supplements.sqlite"
    db = create_sqlite_engine(path)
    upgrade_database(db)
    sessions = create_session_factory(db)
    now = datetime(2026, 11, 2, 16, tzinfo=ZoneInfo("Asia/Shanghai"))
    day = now.date()
    calls = []
    config = ResearchConfiguration(
        enabled=True,
        auto_fetch_company_data=True,
        tushare_supplements=(endpoint,),
        supplement_scope="one",
    )

    class Source:
        def now(self):
            return now

        def check_supplement(self, name):
            assert name == endpoint

        async def fetch_supplement(self, name, symbol, day):
            return [
                {
                    "ts_code": symbol,
                    "trade_date": "20261030",
                    "total_mv": 1000,
                    "pe": 12,
                    "pb": 2,
                    "name": "示例公司",
                    "start_date": "20180101",
                    "end_date": None,
                    "ann_date": "20171228",
                }
            ]

    access = Source()

    async def mark():
        calls.append(endpoint)

    async def run():
        nonlocal now
        manager = CacheManager(CacheConfiguration(enabled=True), clock=lambda: now.timestamp())
        store = SupplementStore(sessions, config, manager)
        try:
            first = await store.collect(SYMBOL, day, access, mark)
            second = await store.collect(SYMBOL, day, access, mark)
            snap = {
                "symbol": SYMBOL,
                "tradeDate": day.isoformat(),
                "evidence": {"collection": {"supplementSources": first.refs}},
            }
            with sessions.begin() as session:
                first.publish(session, snap, config, access)
            with pytest.raises(StaleReadError), sessions.begin() as session:
                second.publish(session, snap, config, access)
            now += timedelta(seconds=86399)
            assert (await store.collect(SYMBOL, day, access)).refs == first.refs
            other = config.model_copy(update={"supplement_scope": "two"})
            assert not (
                await SupplementStore(sessions, other, manager).collect(SYMBOL, day, access)
            ).refs
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, snap, other, access)
            now += timedelta(seconds=1)
            assert not (await store.collect(SYMBOL, day, access)).samples
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, snap, config, access)
            assert len(calls) == 2
            current = await store.collect(SYMBOL, day, access, mark)
            assert current.refs != first.refs
            snap2 = {**snap, "evidence": {"collection": {"supplementSources": current.refs}}}
            with sessions.begin() as session:
                current.publish(session, snap2, config, access)
            with sessions() as session, pytest.raises(StaleReadError):
                verify_sources(session, snap, config, access)
        finally:
            await manager.aclose()

    try:
        asyncio.run(run())
    finally:
        db.dispose()
