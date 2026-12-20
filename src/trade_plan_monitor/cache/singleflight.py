"""Coalesce only identical local reads within one event loop."""

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass

from trade_plan_monitor.cache.keys import CacheKey, Namespace


@dataclass(slots=True, eq=False)
class Flight[T]:
    key: CacheKey
    task: asyncio.Task[T]
    waiters: int = 0
    stale: bool = False
    published: bool = False
    original_returned: bool = False

    def joinable(self) -> bool:
        """Bridge the gap between a successful load and publication by its first waiter."""
        if self.stale or self.published or self.task.cancelled():
            return False
        if not self.task.done():
            return True
        return self.task.exception() is None and self.task.result() is not None


class SingleFlight:
    """An invalidated read remains owned until its waiters leave but cannot be joined."""

    def __init__(self) -> None:
        self._active: set[Flight] = set()
        self._shared: dict[tuple, Flight] = {}

    @asynccontextmanager
    async def acquire[T](
        self,
        key: CacheKey,
        deadline: float | None,
        load: Callable[[], Coroutine[None, None, T]],
        *,
        share: bool,
    ) -> AsyncIterator[Flight[T]]:
        token = (asyncio.get_running_loop(), key, deadline)
        flight = self._shared.get(token) if share else None
        if flight is None or not flight.joinable():
            flight = Flight(key, asyncio.create_task(load()))
            self._active.add(flight)
            if share:
                self._shared[token] = flight
        flight.waiters += 1
        try:
            yield flight
        finally:
            flight.waiters -= 1
            if not flight.waiters:
                # Detach before awaiting cleanup. A retry must never join a dying task.
                if self._shared.get(token) is flight:
                    self._shared.pop(token)
                try:
                    if not flight.task.done():
                        flight.task.cancel()
                        await asyncio.gather(flight.task, return_exceptions=True)
                finally:
                    self._active.discard(flight)

    def invalidate(
        self, *, key: CacheKey | None = None, namespace: Namespace | None = None
    ) -> None:
        for flight in self._active:
            if key is not None and key != flight.key:
                continue
            if namespace is not None and namespace != flight.key.namespace:
                continue
            flight.stale = True

    async def close(self) -> None:
        tasks = [flight.task for flight in self._active]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._active.clear()
        self._shared.clear()
