"""V14. Exercise the cache boundary against real transactional bar corrections."""

import asyncio
import json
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

from trade_plan_monitor.cache import CacheManager, StaleReadError
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.state.repositories import MarketHistoryRepository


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
