import asyncio

import pytest

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration

KEY = CacheKey(Namespace.SERIES, "local-only", revision=7)


def test_uncopyable_value_is_loaded_independently_and_never_cached() -> None:
    class LocalOnly:
        def __deepcopy__(self, memo):
            raise TypeError

    async def scenario():
        cache = manager()

        async def load():
            return LocalOnly()

        left, right = await asyncio.gather(*(cache.get_or_load(KEY, load) for _ in range(2)))
        assert left is not right
        assert cache.stats(KEY.namespace).loads == 2
        assert cache.stats(KEY.namespace).entries == 0
        await cache.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("enabled", [False, True])
def test_disabled_or_unverified_loads_never_join(enabled) -> None:
    async def scenario():
        cache = CacheManager(CacheConfiguration(enabled=enabled))
        key = CacheKey(KEY.namespace, KEY.identity, revision=None if enabled else 7)

        async def load():
            return {"local": []}

        await asyncio.gather(*(cache.get_or_load(key, load) for _ in range(3)))
        stats = cache.stats(KEY.namespace)
        assert stats.loads == stats.bypass == 3
        assert stats.joined == stats.entries == 0
        await cache.aclose()

    asyncio.run(scenario())


def test_last_waiter_cancels_and_new_caller_can_load_during_cleanup() -> None:
    async def scenario():
        cache = manager()
        entered, cleaning, finish = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def slow():
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await finish.wait()

        async def fresh():
            return "new"

        original = asyncio.create_task(cache.get_or_load(KEY, slow))
        await entered.wait()
        original.cancel()
        await cleaning.wait()
        replacement = asyncio.create_task(cache.get_or_load(KEY, fresh))
        await asyncio.sleep(0)
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await original
        assert await replacement == "new"
        await cache.aclose()

    asyncio.run(scenario())


def test_join_completed_load_before_first_waiter_can_publish() -> None:
    async def scenario():
        cache = manager()
        returning = asyncio.Event()

        async def load():
            # Wake the late reader just ahead of the first waiter's shield callback.
            returning.set()
            return {"nested": []}

        first = asyncio.create_task(cache.get_or_load(KEY, load))
        await returning.wait()
        assert cache.stats(KEY.namespace).entries == 0
        second = await cache.get_or_load(KEY, load)
        original = await first
        assert second == original and second is not original
        assert cache.stats(KEY.namespace).joined == 1
        assert cache.stats(KEY.namespace).loads == 1
        await cache.aclose()

    asyncio.run(scenario())


def test_immediate_retry_never_rejoins_a_failed_attempt() -> None:
    async def scenario():
        cache = manager()
        calls = 0

        async def loader():
            nonlocal calls
            calls += 1
            if calls == 1:
                raise TimeoutError
            return "ok"

        async def retry():
            with pytest.raises(TimeoutError):
                await cache.get_or_load(KEY, loader)
            return await cache.get_or_load(KEY, loader)

        assert await asyncio.gather(retry(), retry()) == ["ok", "ok"]
        assert calls == 2
        await cache.aclose()

    asyncio.run(scenario())


def test_write_failure_cannot_share_mutable_results(monkeypatch) -> None:
    from trade_plan_monitor.cache.memory import MemoryStore

    def broken(*args):
        raise RuntimeError

    monkeypatch.setattr(MemoryStore, "write", broken)

    async def scenario():
        cache = manager()

        async def loader():
            return {"values": []}

        left, right = await asyncio.gather(*(cache.get_or_load(KEY, loader) for _ in range(2)))
        left["values"].append(1)
        assert right == {"values": []}
        await cache.aclose()

    asyncio.run(scenario())


def manager() -> CacheManager:
    return CacheManager(CacheConfiguration(enabled=True))


def test_same_version_shares_one_load_and_waiters_have_independent_copies() -> None:
    async def scenario():
        cache = manager()
        release = asyncio.Event()
        entered = asyncio.Event()
        calls = 0

        async def load():
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()
            return {"nested": []}

        readers = [asyncio.create_task(cache.get_or_load(KEY, load)) for _ in range(10)]
        await entered.wait()
        readers[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await readers[0]
        release.set()
        results = await asyncio.gather(*readers[1:])
        assert calls == 1
        results[0]["nested"].append("modified")
        assert all(row == {"nested": []} for row in results[1:])
        assert await cache.get_or_load(KEY, load) == {"nested": []}
        assert cache.stats(KEY.namespace).joined == 9
        await cache.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("clear", ["key", "namespace", "all"])
def test_invalidated_flight_cannot_replace_newer_data(clear) -> None:
    async def scenario():
        cache = manager()
        release = asyncio.Event()
        entered = asyncio.Event()

        async def slow():
            entered.set()
            await release.wait()
            return "stale"

        async def fresh():
            return "fresh"

        task = asyncio.create_task(cache.get_or_load(KEY, slow))
        await entered.wait()
        cache.clear(Namespace.NEWS)
        if clear == "key":
            cache.invalidate(KEY)
        else:
            cache.clear(KEY.namespace if clear == "namespace" else None)
        assert await asyncio.wait_for(cache.get_or_load(KEY, fresh), 2) == "fresh"
        release.set()
        with pytest.raises(StaleReadError):
            await task
        assert await cache.get_or_load(KEY, slow) == "fresh"
        await cache.aclose()

    asyncio.run(scenario())


def test_revisions_are_independent_and_each_waiter_rechecks_its_own_authority() -> None:
    async def scenario():
        cache = manager()
        started = asyncio.Event()
        release = asyncio.Event()
        allowed = True

        async def slow():
            started.set()
            await release.wait()
            return 7

        async def fast():
            return 8

        one = asyncio.create_task(cache.get_or_load(KEY, slow, verify=lambda: allowed))
        two = asyncio.create_task(cache.get_or_load(KEY, slow, verify=lambda: True))
        await started.wait()
        allowed = False
        other = CacheKey(KEY.namespace, KEY.identity, revision=8)
        assert await asyncio.wait_for(cache.get_or_load(other, fast), 2) == 8
        release.set()
        with pytest.raises(StaleReadError):
            await one
        assert await two == 7
        assert cache.stats(KEY.namespace).loads == 2
        await cache.aclose()

    asyncio.run(scenario())


def test_failed_cancelled_and_missing_loads_allow_retry() -> None:
    async def scenario():
        cache = manager()

        async def broken():
            raise TimeoutError

        async def cancelled():
            raise asyncio.CancelledError

        async def gap():
            return None

        async def success():
            return 0

        failed = await asyncio.gather(
            *(cache.get_or_load(KEY, broken) for _ in range(3)), return_exceptions=True
        )
        assert all(isinstance(error, TimeoutError) for error in failed)
        assert cache.stats(KEY.namespace).load_error == 1
        with pytest.raises(asyncio.CancelledError):
            await cache.get_or_load(KEY, cancelled)
        assert await cache.get_or_load(KEY, gap) is None
        assert await cache.get_or_load(KEY, success) == 0
        assert await cache.get_or_load(KEY, broken) == 0
        await cache.aclose()

    asyncio.run(scenario())
