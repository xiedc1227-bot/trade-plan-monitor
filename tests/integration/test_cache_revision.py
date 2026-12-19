"""V14. Exercise the cache boundary against real transactional bar corrections."""

import asyncio
import json
import subprocess
import sys
from datetime import timedelta
from decimal import Decimal
from functools import partial
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session
from tests.integration.cache_market_fixture import (
    MIDDLE,
    capture,
    current,
    daily_bar,
    load_body,
    publish,
)
from tests.integration.cache_market_fixture import market_db as market_db
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_daily_plan_chain import official_proof
from tests.unit.research.test_series_store import DAYS, SYMBOL, sample
from tests.unit.research.test_series_store import sessions as sessions

from trade_plan_monitor.cache import CacheManager, StaleReadError
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.market_data.series_store import SeriesStore
from trade_plan_monitor.market_data.verified_history import rebuild_verified_history
from trade_plan_monitor.state.repositories import MarketHistoryRepository, MarketReferenceRepository
from trade_plan_monitor.state.research_repository import ResearchRepository


def _correct_middle(session: Session) -> None:
    MarketHistoryRepository(session).upsert_daily_bars([daily_bar(MIDDLE, close=1070, minute=1)])
    session.execute(text("UPDATE fixture_head SET source=source+1, dirty=1"))


def test_middle_correction_and_dirty_head_share_commit_but_pinned_prices_stay_fixed(market_db):
    original, before = capture(market_db)
    assert publish(market_db, original, before)

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        loader = AsyncMock(side_effect=partial(load_body, market_db, original))
        verify = partial(current, market_db, original)

        async def read():
            return await manager.get_or_load(original, loader, verify=verify)

        try:
            assert await read() == before
            with Session(market_db) as writer:
                _correct_middle(writer)
                # A different SQLite connection must still see the committed version.
                assert await read() == before
                writer.rollback()
            assert await read() == before
            assert loader.await_count == 1
            assert capture(market_db) == (original, before)

            with Session(market_db) as writer, writer.begin():
                _correct_middle(writer)
            # A warm L1 hit cannot override a committed but as-yet unpublished revision.
            with pytest.raises(StaleReadError):
                await read()
            assert loader.await_count == 1
            manager.invalidate(original)
            corrected, after = capture(market_db)
            assert corrected.revision == 2 and corrected.basis_id == original.basis_id
            assert not current(market_db, corrected)
            assert publish(market_db, corrected, after)
            body = await manager.get_or_load(
                corrected,
                partial(load_body, market_db, corrected),
                verify=partial(current, market_db, corrected),
            )
            new = json.loads(body)["bars"]
            old = json.loads(await manager.get_or_load(original, loader))["bars"]
            assert old == json.loads(before)["bars"]
            assert len(old) == len(new) == 200
            assert old[-1] == new[-1]
            assert old[100]["close_fen"] == 1020
            assert new[100]["close_fen"] == 1070
        finally:
            await manager.aclose()

    asyncio.run(scenario())


def test_actual_ledger_corrections_preserve_pinned_history_and_reject_late_rebuild(sessions):
    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        store = SeriesStore(sessions, manager)
        old = store.publish(SYMBOL, 0, sample())
        assert (await store.current(SYMBOL))["seriesHash"] == old
        corrected = DailyBar.model_validate_json(json.dumps(sample(1030)["raw"][1]))
        with sessions() as writer:
            MarketHistoryRepository(writer).upsert_daily_bars([corrected])
            assert (await store.current(SYMBOL))["seriesHash"] == old
            writer.rollback()
        assert store.revision(SYMBOL) == 1
        with sessions.begin() as writer:
            MarketHistoryRepository(writer).upsert_daily_bars([corrected])
        assert await store.current(SYMBOL) is None
        assert store.revision(SYMBOL) == 2
        late = rebuild_verified_history(store.pending(SYMBOL))
        assert late["raw"][1]["close_fen"] == 1030
        with sessions.begin() as writer:
            MarketHistoryRepository(writer).upsert_daily_bars([corrected])
        assert store.revision(SYMBOL) == 2
        with sessions.begin() as writer:
            ResearchRepository(writer).correct_inputs(SYMBOL, factors={DAYS[1]: Decimal("2")})
        assert store.revision(SYMBOL) == 3 and await store.current(SYMBOL) is None
        with pytest.raises(StaleReadError):
            store.publish(SYMBOL, 2, late)
        latest = rebuild_verified_history(store.pending(SYMBOL))
        new = store.publish(SYMBOL, 3, latest)
        with pytest.raises(StaleReadError):
            # A second worker that observed the same dirty revision must not
            # reinterpret its late result as a new, authorized refresh.
            store.publish(SYMBOL, 3, late)
        assert old != new and store.revision(SYMBOL) == 3
        assert store.pending(SYMBOL) is None
        now = (await store.current(SYMBOL))["series"]
        before = (await store.pinned(SYMBOL, old))["series"]
        assert now["basis_id"] == before["basis_id"]
        assert len(now["bars"]) == len(before["bars"]) == 3
        assert now["bars"][-1]["trade_date"] == before["bars"][-1]["trade_date"]
        assert Decimal(before["bars"][1]["close"]) == 1000
        assert Decimal(now["bars"][1]["close"]) == 2060
        await manager.aclose()

    asyncio.run(scenario())


def test_calendar_and_suspension_changes_invalidate_only_affected_daily_series(sessions):
    store = SeriesStore(sessions)
    store.publish(SYMBOL, 0, sample())
    day = TradingDay.model_validate_json(json.dumps(sample()["calendar"][1]))
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days(
            [day.model_copy(update={"exchange": "SSE"})]
        )
    assert store.revision(SYMBOL) == 1
    with sessions.begin() as writer:
        ResearchRepository(writer).correct_inputs(SYMBOL, suspended_dates=(DAYS[1],))
    assert store.revision(SYMBOL) == 2
    suspended = rebuild_verified_history(store.pending(SYMBOL))
    assert len(suspended["raw"]) == 2
    store.publish(SYMBOL, 2, suspended)
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days(
            [
                day.model_copy(update={"is_open": False}),
                day.model_copy(update={"cal_date": day.cal_date + timedelta(days=1)}),
            ]
        )
        ResearchRepository(writer).correct_inputs(SYMBOL, suspended_dates=())
    assert store.revision(SYMBOL) == 4 and asyncio.run(store.current(SYMBOL)) is None
    rebuilt = rebuild_verified_history(store.pending(SYMBOL))
    assert str(DAYS[1]) not in rebuilt["sessionDates"]
    store.publish(SYMBOL, 4, rebuilt)
    assert asyncio.run(store.current(SYMBOL))["suspendedDates"] == []


def test_official_suspension_command_requires_fresh_proof_for_that_symbol_only(chain):
    chain.now = chain.now.replace(month=11, day=4, hour=18)
    symbol = chain.plan.symbol
    store = SeriesStore(chain.plans._require_session_factory())
    first = store.publish(symbol, 0, sample(symbol=symbol))
    other = store.publish(SYMBOL, 0, sample())
    command = {
        "planVersionId": chain.version["id"],
        "contentHash": chain.version["contentHash"],
        "factId": "verified-suspension",
        "kind": "FULL_SESSION_SUSPENSION",
        "tradeDate": str(DAYS[1]),
        "expectedRevision": 0,
        "evidence": "Verified synthetic full-day suspension for the selected symbol",
        "officialEvidence": official_proof(chain),
    }
    chain.post("daily-plan-facts", command)
    assert store.revision(symbol) == 2
    assert asyncio.run(store.current(symbol)) is None and store.pending(symbol) is None
    assert asyncio.run(store.pinned(symbol, first))["suspendedDates"] == []
    assert asyncio.run(store.current(SYMBOL))["seriesHash"] == other
    # Re-verify via the same normalized contract as a new explicitly authorized fetch.
    payload = sample(symbol=symbol)
    payload["raw"].pop(1)
    payload["suspendedDates"] = [str(DAYS[1])]
    store.publish(symbol, 2, rebuild_verified_history(payload))
    assert asyncio.run(store.current(symbol))["suspendedDates"] == [str(DAYS[1])]
    chain.post("daily-plan-facts", {**command, "expectedRevision": 1})
    assert store.revision(symbol) == 2
    assert asyncio.run(store.current(symbol)) is not None


def test_process_exit_after_publish_flush_leaves_dirty_head_recoverable(sessions):
    store = SeriesStore(sessions)
    original = store.publish(SYMBOL, 0, sample())
    with sessions.begin() as writer:
        ResearchRepository(writer).correct_inputs(SYMBOL, factors={DAYS[1]: Decimal("2")})
    engine = sessions.kw["bind"]
    engine.dispose()
    child = """
import os, sys
from trade_plan_monitor.market_data.series_store import SeriesStore
from trade_plan_monitor.market_data.verified_history import rebuild_verified_history
from trade_plan_monitor.state.database import create_session_factory, create_sqlite_engine
store = SeriesStore(create_session_factory(create_sqlite_engine(sys.argv[1])))
symbol = sys.argv[2]
body = rebuild_verified_history(store.pending(symbol))
store.publish(symbol, 2, body, guard=lambda: os._exit(79))
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", child, engine.url.database, SYMBOL],
        timeout=30,
        check=False,
    )
    assert result.returncode == 79
    assert store.revision(SYMBOL) == 2
    assert asyncio.run(store.current(SYMBOL)) is None
    assert asyncio.run(store.pinned(SYMBOL, original))["seriesHash"] == original
    fresh = store.publish(SYMBOL, 2, rebuild_verified_history(store.pending(SYMBOL)))
    assert fresh != original and asyncio.run(store.current(SYMBOL))["seriesHash"] == fresh


def test_late_payload_and_late_rebuild_cannot_publish_over_factor_correction(market_db):
    first, before = capture(market_db)
    assert publish(market_db, first, before)

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        loaded = asyncio.Event()
        release = asyncio.Event()

        async def delayed():
            value = await load_body(market_db, first)
            loaded.set()
            await release.wait()
            return value

        pending = asyncio.create_task(
            manager.get_or_load(
                first,
                delayed,
                verify=partial(current, market_db, first),
            )
        )
        try:
            await asyncio.wait_for(loaded.wait(), timeout=5)
            with Session(market_db) as writer, writer.begin():
                _correct_middle(writer)
            second, late = capture(market_db)
            with market_db.begin() as writer:
                writer.exec_driver_sql(
                    "UPDATE fixture_head SET source=source+1, dirty=1, factor=110"
                )
            latest, after = capture(market_db)
            assert latest.revision == 3
            assert json.loads(late)["bars"] == json.loads(after)["bars"]
            assert second.series_hash != latest.series_hash
            assert publish(market_db, latest, after)
            assert not publish(market_db, second, late)

            # No explicit invalidation. The final authority check must reject late data.
            release.set()
            with pytest.raises(StaleReadError):
                await pending
            assert (
                await manager.get_or_load(
                    latest,
                    partial(load_body, market_db, latest),
                    verify=partial(current, market_db, latest),
                )
                == after
            )
            with market_db.connect() as connection:
                assert (
                    connection.exec_driver_sql("SELECT count(*) FROM fixture_series").scalar_one()
                    == 2
                )
        finally:
            release.set()
            await manager.aclose()

    asyncio.run(scenario())
