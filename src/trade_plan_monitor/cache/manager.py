"""Per-application read-through cache. Domain repositories remain authoritative."""

import asyncio
from collections.abc import Awaitable, Callable
from copy import deepcopy
from dataclasses import replace
from time import perf_counter, time

from trade_plan_monitor.cache.keys import CacheKey, Namespace
from trade_plan_monitor.cache.memory import MemoryStore
from trade_plan_monitor.cache.metrics import CacheStats
from trade_plan_monitor.cache.policies import expires_on, ttl_seconds
from trade_plan_monitor.cache.singleflight import SingleFlight
from trade_plan_monitor.config import CacheConfiguration


class StaleReadError(RuntimeError):
    """The requested revision is no longer current or its source data expired."""


class CacheManager:
    """Use on the owning event loop. Only local reads and pure computations belong here.

    Pass verify for current data. It must check the authoritative revision, permissions
    and clean publication state. Omit it only for an already validated pinned snapshot.
    None represents a gap and is never cached. Propagate repository exceptions unchanged.
    """

    def __init__(self, config: CacheConfiguration, *, clock: Callable[[], float] = time) -> None:
        self._config = config
        self._clock = clock
        self._stores: dict[Namespace, MemoryStore] = {}
        self._flights = SingleFlight()
        self._stats = {namespace: CacheStats() for namespace in Namespace}
        self._closed = False

    @property
    def enabled(self) -> bool:
        return self._config.enabled and not self._closed

    def supplement_ttl(self, namespace: Namespace) -> int:
        """Bound durable sample lifetime even when the optional memory cache is off."""
        ttl = ttl_seconds(self._config, namespace)
        if ttl is None:
            raise ValueError("expected a supplement namespace")
        return min(ttl, 900 if namespace == Namespace.NEWS else 86_400)

    def stats(self, namespace: Namespace) -> CacheStats:
        store = self._stores.get(namespace)
        try:
            size = store.count() if store else 0
        except Exception:
            self._stores.pop(namespace, None)
            size = 0
        return replace(self._stats[namespace], entries=size)

    def invalidate(self, key: CacheKey) -> None:
        self._flights.invalidate(key=key)
        store = self._stores.get(key.namespace)
        if store is not None:
            try:
                store.discard(key)
            except Exception:
                self._stores.pop(key.namespace, None)

    def clear(self, namespace: Namespace | None = None) -> None:
        self._flights.invalidate(namespace=namespace)
        if namespace is None:
            self._stores.clear()
        else:
            self._stores.pop(namespace, None)

    async def aclose(self) -> None:
        self._closed = True
        await self._flights.close()
        self._stores.clear()

    def _check(
        self,
        verify: Callable[[], bool] | None,
        fetched_at: float | None,
        deadline: float | None,
    ) -> None:
        if self._closed:
            raise RuntimeError("cache is closed")
        if verify is not None and verify() is not True:
            raise StaleReadError("revision unavailable")
        if deadline is not None and (
            fetched_at is None or not fetched_at <= self._clock() < deadline
        ):
            raise StaleReadError("source data outside its validity window")

    async def _load[T](self, loader: Callable[[], Awaitable[T]], stats: CacheStats) -> T:
        start = perf_counter()
        stats.loads += 1
        try:
            return await loader()
        except Exception:
            stats.load_error += 1
            raise
        finally:
            stats.load_seconds += perf_counter() - start

    async def get_or_load[T](
        self,
        key: CacheKey,
        loader: Callable[[], Awaitable[T]],
        *,
        verify: Callable[[], bool] | None = None,
        fetched_at: float | None = None,
        expires_at: float | None = None,
    ) -> T:
        ns = key.namespace
        stats = self._stats[ns]
        deadline = expires_on(self._config, ns, fetched_at, expires_at)
        self._check(verify, fetched_at, deadline)
        store = None
        if self.enabled and key.revision is not None:
            try:
                if ns not in self._stores:
                    self._stores[ns] = MemoryStore(
                        self._config.max_entries_per_namespace,
                        ttl_seconds(self._config, ns),
                        self._clock,
                    )
                store = self._stores[ns]
                cached = store.read(key, deadline)
            except Exception:
                # Discard a damaged index. Never mask a repository or verifier failure.
                self._stores.pop(ns, None)
                store = None
            else:
                if cached is not None:
                    self._check(verify, fetched_at, deadline)
                    stats.hit += 1
                    return cached
        if store is None:
            stats.bypass += 1
        else:
            stats.miss += 1
        async with self._flights.acquire(
            key, deadline, lambda: self._load(loader, stats), share=store is not None
        ) as flight:
            if flight.waiters > 1:
                stats.joined += 1
            value = await asyncio.shield(flight.task)
            if flight.stale:
                raise StaleReadError("read invalidated during load")
            self._check(verify, fetched_at, deadline)
            if store is None or value is None:
                return value
            if not flight.published:
                flight.published = True
                try:
                    stats.eviction += store.write(key, value, deadline)
                except Exception:
                    self._stores.pop(ns, None)
                    stats.bypass += 1
            try:
                return deepcopy(value)
            except Exception:
                # An uncopyable result can be handed to at most one reader.
                if not flight.original_returned:
                    flight.original_returned = True
                    return value
            stats.bypass += 1
            async with self._flights.acquire(
                key, deadline, lambda: self._load(loader, stats), share=False
            ) as fallback:
                value = await fallback.task
                self._check(verify, fetched_at, deadline)
                if fallback.stale:
                    raise StaleReadError("read invalidated during fallback")
                return value
