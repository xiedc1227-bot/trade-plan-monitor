"""Bounded counters indexed solely by the fixed cache namespaces."""

from dataclasses import dataclass


@dataclass(slots=True)
class CacheStats:
    """Joined waits are misses. Bypass includes degraded reads after failed writes."""

    hit: int = 0
    miss: int = 0
    eviction: int = 0
    joined: int = 0
    load_error: int = 0
    bypass: int = 0
    entries: int = 0
    loads: int = 0
    load_seconds: float = 0.0
