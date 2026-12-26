"""Offline production composition. All inputs belong to the pytest fixture."""

import asyncio
import json
from decimal import Decimal
from functools import partial
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import test_production_certification_gate as gate
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_chart_series import CAPABILITIES, SYMBOL, URL, read

from trade_plan_monitor.market_data import tushare_client
from trade_plan_monitor.market_data.models import MinuteBar
from trade_plan_monitor.market_data.sessions import expected_minute_ends
from trade_plan_monitor.runtime.health import RuntimeServiceStatus
from trade_plan_monitor.runtime.request_control import TushareOperation
from trade_plan_monitor.runtime.service import _RetryWaitOutcome
from trade_plan_monitor.state import models
from trade_plan_monitor.state.repositories import MarketHistoryRepository
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.monitor_contract import VERSION_HEADER


def refused_calendar(monkeypatch, code, status):
    config = SimpleNamespace(
        api_url="https://example.invalid", connect_ip="192.0.2.88", timeout_seconds=1
    )
    pool = MagicMock()
    pool.request.return_value = SimpleNamespace(
        status=status, data=json.dumps({"code": code, "msg": "expired"}).encode()
    )
    factory = MagicMock()
    factory.return_value.__enter__.return_value = pool
    monkeypatch.setattr(tushare_client.urllib3, "HTTPSConnectionPool", factory)
    return tushare_client._DirectTushareQuery(config, "synthetic"), pool


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("status,code", [(200, 40101), (299, "40101")])
def test_calendar_refusal_leaves_only_local_history(tmp_path, monkeypatch, version, status, code):
    monkeypatch.setattr(
        gate,
        "create_monitor_composition",
        partial(
            gate.create_monitor_composition,
            monitor_contract_version=version,
        ),
    )
    live, sdk, _ = gate._composition(tmp_path, monkeypatch, active_plan=False)
    with (tmp_path / "config/app.yaml").open("a", encoding="utf-8") as fixture:
        fixture.write("cache:\n  enabled: true\ncharts:\n  enhanced_enabled: true\n")
    query, pool = refused_calendar(monkeypatch, code, status)
    monkeypatch.setattr(sdk, "trade_cal", lambda **kw: query("trade_cal", **kw))
    stamp = expected_minute_ends(sdk.clock.now().date(), is_open=True)[0]
    with live.research_sessions.begin() as session:
        MarketHistoryRepository(session).upsert_minutes(
            [
                MinuteBar(
                    symbol=SYMBOL,
                    bar_end=stamp,
                    open_fen=1001,
                    close_fen=1002,
                    high_fen=1010,
                    low_fen=998,
                    volume_shares=1234,
                    amount_yuan=Decimal("12345"),
                    received_at=stamp,
                )
            ]
        )

    # Exercise spurious wakes without advancing beyond the reserved retry time.
    waits = []

    async def early_wake(stop, delay):
        waits.append(delay)
        if len(waits) < 3:
            await asyncio.sleep(0)
            return _RetryWaitOutcome.TIMEOUT
        await stop.wait()
        return _RetryWaitOutcome.SHUTDOWN

    async def waiting():
        async with asyncio.timeout(5):
            while len(waits) < 3:
                await asyncio.sleep(0.01)

    runtime = live._runtime
    runtime._retry_wait = early_wake
    app = create_app(
        runtime_factory=lambda: live,
        read_service=live.read_service,
        monitor_contract_version=version,
    )
    headers = {VERSION_HEADER: "2"} if version == 2 else {}
    with TestClient(app, base_url=URL, headers=headers) as client:
        client.portal.call(waiting)
        assert len(waits) == 3 and min(waits) > 0
        assert live.cache_configuration.enabled
        assert client.get(CAPABILITIES).json() == {"enhancedEnabled": True, "canPrepare": False}
        for _ in range(3):
            health = client.get("/api/v1/health").raise_for_status()
            dashboard = client.get("/api/v1/dashboard").raise_for_status()
            chart = read(client, interval="ONE_MINUTE").raise_for_status()
            for response in (health, dashboard, chart):
                assert all(
                    s not in response.text
                    for s in (
                        "FAKE-SENSITIVE",
                        "offline-test-token",
                        "example.invalid",
                        "192.0.2.88",
                    )
                )
            if version == 1:
                assert VERSION_HEADER not in health.headers
                assert health.json()["status"] == "DEGRADED"
                assert health.json()["readOnly"] and health.json()["nextPollAt"] is None
                assert dashboard.json()["availability"] == "UNAVAILABLE"
            else:
                for response in (health, dashboard):
                    assert response.headers[VERSION_HEADER] == "2"
                    state = response.json()["runtimeStatus"]
                    assert (state["mode"], state["reasonCode"]) == ("BLOCKED", "PERMISSION_DENIED")
                assert dashboard.json()["counts"]["actionable"] == 0
            (candle,) = chart.json()["items"]
            assert candle["time"] == stamp.isoformat() and candle["closeYuan"] == "10.02"
        assert read(client, allowFetch="true").status_code == 422
        assert runtime.status is RuntimeServiceStatus.DEGRADED
        assert runtime.health().read_only and runtime.health().next_retry_at > sdk.clock.now()
        assert runtime._request_controller.is_permission_blocked(TushareOperation.TRADING_CALENDAR)
        assert not runtime._accepting_work and runtime._schedule_wait_task is None
        with live.research_sessions() as session:
            for table in (
                models.TradingCalendar,
                models.FiveMinuteBar,
                models.AlertEvent,
                ResearchJob,
                ResearchDocument,
            ):
                assert session.scalar(select(func.count()).select_from(table)) == 0
            assert session.scalar(select(func.count()).select_from(models.MinuteBar)) == 1
    assert not sdk.calls and pool.request.call_count == 1
