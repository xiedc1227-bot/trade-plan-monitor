"""Lifetime bounds for local cache entries. Times are UTC epoch seconds."""

from math import isfinite

from trade_plan_monitor.cache.keys import Namespace
from trade_plan_monitor.config import CacheConfiguration


def ttl_seconds(config: CacheConfiguration, namespace: Namespace) -> int | None:
    return {
        Namespace.NEWS: config.news_ttl_seconds,
        Namespace.COMPANY: config.company_ttl_seconds,
        Namespace.FINANCIAL: config.financial_ttl_seconds,
    }.get(namespace)


def expires_on(
    config: CacheConfiguration,
    namespace: Namespace,
    fetched_at: float | None,
    expires_at: float | None,
) -> float | None:
    """Constrain TTL by the persisted deadline even after a process restart."""
    ttl = ttl_seconds(config, namespace)
    if ttl is None and fetched_at is None and expires_at is None:
        return None
    if (
        fetched_at is None
        or expires_at is None
        or not isfinite(fetched_at)
        or not isfinite(expires_at)
        or expires_at <= fetched_at
    ):
        raise ValueError("valid original collection and expiry times required")
    return min(fetched_at + ttl, expires_at) if ttl is not None else expires_at
