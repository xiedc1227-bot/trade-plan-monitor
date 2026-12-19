"""Production-composition acceptance with the offline Tushare SDK only."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_research_market_access import research_composition
from test_research_snapshots import URL, snapshot, submit, wait_job

from trade_plan_monitor.runtime.request_control import TushareOperation
from trade_plan_monitor.state.research_models import MarketSeries, ResearchDocument
from trade_plan_monitor.web.app import create_app


def test_unsubscribed_symbol_first_authorized_fetch_and_repeated_local_preparation(
    tmp_path,
    monkeypatch,
):
    runtime, sdk, _ = research_composition(tmp_path, monkeypatch)
    with TestClient(create_app(runtime_factory=lambda: runtime), base_url=URL) as client:
        state = runtime._runtime._liveness_owner
        assert not client.portal.call(state.load_active_symbols)
        with runtime.research_sessions() as session:
            assert not session.scalar(select(func.count()).select_from(MarketSeries))
        sdk.calls.clear()
        gap = wait_job(client, submit(client, allowFetch=False))
        assert gap["errorCode"] == "RESEARCH_HISTORY_MISSING"
        assert sdk.calls == []

        first_job = wait_job(client, submit(client, allowFetch=True))
        first = snapshot(client, first_job)
        assert [op for op, _ in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
        assert first["tradeDate"] == "2026-09-07"
        assert first["asOf"] == "2026-09-07T15:00:00+08:00"
        assert "identity.name" in first["gaps"]
        sdk.calls.clear()
        second = snapshot(client, wait_job(client, submit(client, allowFetch=True)))
        assert second["seriesHash"] == first["seriesHash"]
        assert second["snapshotId"] != first["snapshotId"]
        assert snapshot(client, first_job) == first
        assert not client.portal.call(state.load_active_symbols)
        assert sdk.calls == []


def test_provider_permission_block_precedes_scheduling_an_sdk_call(tmp_path, monkeypatch):
    runtime, sdk, _ = research_composition(tmp_path, monkeypatch)
    with TestClient(create_app(runtime_factory=lambda: runtime), base_url=URL) as client:
        state = runtime._runtime._liveness_owner
        state._request_controller._blocked_operations.add(TushareOperation.DAILY_BARS)
        sdk.calls.clear()
        job = wait_job(client, submit(client, allowFetch=True))
        assert job["status"] == "FAILED" and job["errorCode"] == "DAILY_BARS_BLOCKED_PERMISSION"
        assert sdk.calls == []
        with runtime.research_sessions() as session:
            assert not session.scalar(select(func.count()).select_from(ResearchDocument))
