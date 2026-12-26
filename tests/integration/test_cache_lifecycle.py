"""Cache ownership is scoped to a single application lifespan."""

import asyncio
from dataclasses import asdict

import pytest
from fastapi.testclient import TestClient

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace
from trade_plan_monitor.cache.memory import MemoryStore
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.web.app import create_app


class _Runtime:
    async def start(self):
        return "READY"

    async def stop(self):
        pass


def test_application_owns_one_manager_and_defaults_to_bypass() -> None:
    one = create_app(runtime_factory=_Runtime)
    two = create_app(runtime_factory=_Runtime, cache_configuration=CacheConfiguration(enabled=True))
    with TestClient(one), TestClient(two):
        disabled = one.state.cache_manager
        enabled = two.state.cache_manager
        assert disabled is not enabled
        assert not disabled.enabled
        assert enabled.enabled
    assert not hasattr(two.state, "cache_manager")
    assert not enabled.enabled
    with TestClient(two):
        assert two.state.cache_manager is not enabled


def test_production_uses_the_startup_configuration(tmp_path, monkeypatch) -> None:
    from test_production_certification_gate import _composition

    composition, _, _ = _composition(tmp_path, monkeypatch, active_plan=False)
    path = tmp_path / "config/app.yaml"
    with path.open("a", encoding="utf-8") as stream:
        stream.write("\ncache:\n  enabled: true\n")
    app = create_app(runtime_factory=lambda: composition)
    with TestClient(app):
        assert app.state.cache_manager.enabled
    assert not hasattr(app.state, "cache_manager")


@pytest.mark.parametrize("enabled", [True, False])
def test_shutdown_drains_pending_work_and_rejects_late_reads(enabled) -> None:
    async def scenario():
        app = create_app(
            runtime_factory=_Runtime,
            cache_configuration=CacheConfiguration(enabled=enabled),
        )
        started, stopped = asyncio.Event(), asyncio.Event()
        key = CacheKey(Namespace.DOCUMENT, "local", revision=1)

        async def load():
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async with app.router.lifespan_context(app):
            manager = app.state.cache_manager
            reader = asyncio.create_task(manager.get_or_load(key, load))
            await started.wait()
        assert stopped.is_set()
        with pytest.raises(asyncio.CancelledError):
            await reader
        with pytest.raises(RuntimeError, match="closed"):
            await manager.get_or_load(key, load)
        assert manager.stats(key.namespace).entries == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("method", ["read", "write"])
def test_memory_failure_falls_back_to_local_read(method, monkeypatch, caplog, tmp_path) -> None:
    import sqlite3

    def fail(*args):
        raise RuntimeError("private-payload")

    async def scenario():
        manager = CacheManager(CacheConfiguration(enabled=True))
        key = CacheKey(Namespace.DOCUMENT, "private-key", revision=1)
        with sqlite3.connect(tmp_path / "read.db") as db:
            db.execute("CREATE TABLE docs (content TEXT)")
            db.execute("INSERT INTO docs VALUES ('private-payload')")

            async def load():
                return db.execute("SELECT content FROM docs").fetchone()[0]

            monkeypatch.setattr(MemoryStore, method, fail)
            assert await manager.get_or_load(key, load) == "private-payload"
        db.close()
        metrics = manager.stats(key.namespace)
        assert metrics.bypass == 1
        assert metrics.loads == 1
        assert metrics.load_seconds >= 0
        assert metrics.entries == 0
        assert "private" not in str(asdict(metrics)) + caplog.text
        await manager.aclose()

    asyncio.run(scenario())
