import asyncio

import pytest

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration


def test_future_news_and_failed_metric_collection(monkeypatch) -> None:
    from trade_plan_monitor.cache.memory import MemoryStore

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True), clock=lambda: 1000)
        key = CacheKey(Namespace.NEWS, "item", revision=1)

        async def load():
            return "news"

        with pytest.raises(StaleReadError):
            await manager.get_or_load(key, load, fetched_at=2000, expires_at=2900)
        await manager.get_or_load(key, load, fetched_at=999, expires_at=1899)

        def broken(self):
            raise RuntimeError("untrusted cache error")

        monkeypatch.setattr(MemoryStore, "count", broken)
        assert manager.stats(Namespace.NEWS).entries == 0
        await manager.aclose()

    asyncio.run(scenario())


def test_capacity_defensive_copies_and_namespace_invalidation() -> None:
    async def scenario() -> None:
        manager = CacheManager(CacheConfiguration(enabled=True, max_entries_per_namespace=2))
        calls = []
        a, b, c = (CacheKey(Namespace.SERIES, name, revision=0) for name in "ABC")
        doc = CacheKey(Namespace.DOCUMENT, "A", revision="fixed")
        source = {"series": [0]}

        async def read(key):
            async def load():
                calls.append(key)
                return source

            return await manager.get_or_load(key, load)

        first = await read(a)
        first["series"].append(99)
        source["series"].append(100)
        await read(b)
        result = await read(a)
        assert result == {"series": [0]}
        result["series"].clear()
        await read(c)
        assert (await read(a))["series"] == [0]
        await read(b)
        assert calls == [a, b, c, b]
        assert manager.stats(Namespace.SERIES).eviction == 2
        await read(doc)
        manager.clear(Namespace.SERIES)
        await read(doc)
        await read(b)
        manager.invalidate(doc)
        await read(doc)
        assert calls[-3:] == [doc, b, doc]
        manager.clear()
        assert manager.stats(Namespace.SERIES).entries == 0
        assert manager.stats(Namespace.DOCUMENT).entries == 0
        await manager.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("namespace", "ttl"),
    [(Namespace.NEWS, 900), (Namespace.COMPANY, 86400), (Namespace.FINANCIAL, 86400)],
)
@pytest.mark.parametrize("enabled", [True, False])
def test_absolute_deadline_is_enforced_even_in_bypass(namespace, ttl, enabled) -> None:
    async def scenario() -> None:
        now = 1_000_000
        manager = CacheManager(CacheConfiguration(enabled=enabled), clock=lambda: now)
        key = CacheKey(namespace, "fixture", revision=1)
        calls = 0

        async def load():
            nonlocal calls
            calls += 1
            return "data"

        times = dict(fetched_at=now - ttl + 2, expires_at=now + 10)
        assert await manager.get_or_load(key, load, **times) == "data"
        now += 1
        assert await manager.get_or_load(key, load, **times) == "data"
        now += 1
        with pytest.raises(StaleReadError):
            await manager.get_or_load(key, load, **times)
        assert calls == (1 if enabled else 2)
        assert manager.stats(namespace).entries == 0
        await manager.aclose()

    asyncio.run(scenario())


def test_expiry_during_load_and_failed_authority_prevent_reuse() -> None:
    async def scenario() -> None:
        now = 10
        manager = CacheManager(CacheConfiguration(enabled=True), clock=lambda: now)
        key = CacheKey(Namespace.NEWS, "fixture", revision=1)

        async def load():
            nonlocal now
            now += 1
            return "expired"

        with pytest.raises(StaleReadError):
            await manager.get_or_load(key, load, fetched_at=0, expires_at=11)
        with pytest.raises(StaleReadError):
            await manager.get_or_load(key, load, verify=lambda: False, fetched_at=0, expires_at=20)
        assert now == 11
        assert manager.stats(Namespace.NEWS).entries == 0
        await manager.aclose()

    asyncio.run(scenario())
