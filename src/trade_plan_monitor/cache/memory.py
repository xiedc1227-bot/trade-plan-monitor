"""Bounded per-namespace storage. The manager serializes access on its event loop."""

from collections.abc import Callable
from copy import deepcopy

from cachetools import LRUCache, TTLCache

from trade_plan_monitor.cache.keys import CacheKey


class MemoryStore:
    def __init__(self, capacity: int, ttl: int | None, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._entries = (
            LRUCache(maxsize=capacity)
            if ttl is None
            else TTLCache(maxsize=capacity, ttl=ttl, timer=clock)
        )

    def read(self, key: CacheKey, deadline: float | None) -> object | None:
        return deepcopy(self._entries.get((key, deadline)))

    def write(self, key: CacheKey, value: object, deadline: float | None) -> bool:
        """Return whether this write displaced a live entry due to capacity."""
        index = (key, deadline)
        if len(self._entries) == self._entries.maxsize:
            self._expire()
        evicted = len(self._entries) == self._entries.maxsize and index not in self._entries
        self._entries[index] = deepcopy(value)
        return evicted

    def discard(self, key: CacheKey) -> None:
        for index in list(self._entries):
            if index[0] == key:
                self._entries.pop(index, None)

    def _expire(self) -> None:
        # A persisted deadline can be earlier than TTLCache's insertion-based bound.
        now = self._clock()
        # Iterating values would touch every entry, destroying the LRU order.
        for index in list(self._entries):
            deadline = index[1]
            if deadline is not None and now >= deadline:
                self._entries.pop(index, None)

    def count(self) -> int:
        self._expire()
        return len(self._entries)
