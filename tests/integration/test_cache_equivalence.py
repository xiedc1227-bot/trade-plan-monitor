"""V15. Run with pytest -s to retain timings and counters alongside CI evidence."""

import asyncio
import json
import socket
import tracemalloc
from hashlib import sha256
from time import perf_counter_ns
from unittest.mock import patch

from tests.integration.cache_market_fixture import capture, current, load_body, publish
from tests.integration.cache_market_fixture import market_db as market_db

from trade_plan_monitor.cache import CacheManager
from trade_plan_monitor.config import CacheConfiguration


async def _measure(engine, key, *, enabled):
    checks = loads = 0

    def verify():
        nonlocal checks
        checks += 1
        return current(engine, key)

    async def loader():
        nonlocal loads
        loads += 1
        return await load_body(engine, key)

    elapsed = []
    hashes = set()
    manager = CacheManager(CacheConfiguration(enabled=enabled))
    try:
        with patch.object(socket.socket, "connect", side_effect=AssertionError) as connect:
            traced = tracemalloc.is_tracing()
            if not traced:
                tracemalloc.start()
            try:
                baseline = tracemalloc.get_traced_memory()[0]
                tracemalloc.reset_peak()
                for _ in range(20):
                    start = perf_counter_ns()
                    body = await manager.get_or_load(key, loader, verify=verify)
                    elapsed.append((perf_counter_ns() - start) / 1_000_000)
                    hashes.add(sha256(body).hexdigest())
                peak = tracemalloc.get_traced_memory()[1] - baseline
            finally:
                if not traced:
                    tracemalloc.stop()
    finally:
        await manager.aclose()

    assert hashes == {key.series_hash}
    assert checks == 40
    assert loads == (1 if enabled else 20)
    assert connect.call_count == 0
    return {
        "enabled": enabled,
        "reads": len(elapsed),
        "payload_loads": loads,
        "revision_checks": checks,
        "external_calls": connect.call_count,
        "output_sha256": hashes.pop(),
        "cold_ms": round(elapsed[0], 4),
        "p95_ms": round(sorted(elapsed)[18], 4),  # nearest rank, 19th of 20
        "peak_traced_bytes": peak,
    }


def test_same_verified_sqlite_body_reduces_twenty_loads_to_one(market_db):
    key, body = capture(market_db)
    assert publish(market_db, key, body)
    measurements = [
        asyncio.run(_measure(market_db, key, enabled=enabled)) for enabled in (False, True)
    ]
    print(json.dumps({"payload_bytes": len(body), "measurements": measurements}))
