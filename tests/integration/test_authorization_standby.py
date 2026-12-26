"""Expired feed authorization must leave a readable, non-actionable monitor."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import test_completed_close_restart as closes
from test_completed_close_restart import SYMBOL, activate, assert_cached, assert_current
from test_research_snapshots import submit, wait_job
from test_research_supplement_access import _production

from trade_plan_monitor.market_data.tushare_client import _DefaultTushareQuery
from trade_plan_monitor.runtime.health import RuntimeServiceStatus
from trade_plan_monitor.runtime.request_control import RequestControlError, TushareOperation
from trade_plan_monitor.runtime.service import _RetryWaitOutcome
from trade_plan_monitor.web import monitor_composition

chain = closes.chain


def deny_feed(monkeypatch, sdk, code, operation="trade_cal"):
    query = _DefaultTushareQuery(
        SimpleNamespace(api_url="https://example.invalid", timeout_seconds=1), "offline"
    )
    response = SimpleNamespace(status_code=200, text=f'{{"code":{code},"msg":"expired"}}',
                               close=lambda: None)
    transport = Mock(return_value=response)
    monkeypatch.setattr("requests.post", transport)
    monkeypatch.setattr(sdk, operation, lambda **kwargs: query(operation, **kwargs))
    return transport


def test_expired_calendar_blocks_cold_research_before_any_supplement(tmp_path, monkeypatch):
    """P6 starts without an active plan, cached calendar or research snapshot."""
    client, live, sdk = _production(tmp_path, monkeypatch)
    transport = deny_feed(monkeypatch, sdk, 40101)
    sdk.calls.clear()
    with client:
        status = client.get("/api/v1/health").raise_for_status().json()["runtimeStatus"]
        assert (status["mode"], status["reasonCode"]) == ("BLOCKED", "PERMISSION_DENIED")
        assert live._runtime.health().read_only
        job = wait_job(client, submit(client, allowFetch=True))
        assert job["status"] == "FAILED"
        assert job["errorCode"] == "TRADING_CALENDAR_BLOCKED_PERMISSION"
        assert not job.get("resultId")
        transport.assert_called_once()
        assert not sdk.calls


def test_expired_authorization_keeps_history_without_recovery_or_delivery(chain, monkeypatch):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        generation = assert_current(chain)
        before = chain.ledger()
    with monkeypatch.context() as offline:
        deny_feed(offline, chain.sdk, 40101)
        dispatch = AsyncMock()
        offline.setattr(monitor_composition.NotificationDispatcher, "dispatch_pending", dispatch)
        with chain.restart():
            runtime = chain.composition._runtime
            assert runtime.status is RuntimeServiceStatus.DEGRADED
            assert runtime.health().read_only
            assert runtime.health().next_retry_at > chain.now
            assert runtime._request_controller.is_permission_blocked(
                TushareOperation.TRADING_CALENDAR
            )
            for route in ("health", "dashboard"):
                status = chain.get(route)["runtimeStatus"]
                assert status["lifecycle"] == "RUNNING"
                assert (status["mode"], status["reasonCode"]) == ("BLOCKED", "PERMISSION_DENIED")
            assert_cached(chain, generation)
            assert chain.get(f"plan-activation-states/{SYMBOL}")["active"]
            assert chain.get(f"plan-versions/{chain.version['id']}")["id"] == chain.version["id"]
            inventory = chain.get(
                f"simulation-position-inventory?symbol={SYMBOL}&asOfTradeDate=2026-12-18"
            )
            assert inventory["snapshot"]["totalQty"] == 600
            assert not chain.sdk.calls
            state = runtime._run_deadline.__self__
            reassess = AsyncMock()
            offline.setattr(type(state._pipeline.daily_evaluations), "reevaluate_version", reassess)
            chain.client.portal.call(chain.composition.reevaluate_daily, chain.version["id"])
            reassess.assert_not_awaited()
            dispatch.assert_not_awaited()
            assert chain.ledger() == before


@pytest.mark.parametrize("operation", ["daily", "adj_factor"])
def test_daily_authorization_failure_is_visible_and_cannot_promote_cache(
    chain, monkeypatch, operation,
):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        generation = assert_current(chain)
        before = chain.ledger()
    deny_feed(monkeypatch, chain.sdk, 40101, operation)
    with chain.restart():
        assert_cached(chain, generation)
        for route in ("health", "dashboard"):
            status = chain.get(route)["runtimeStatus"]
            daily, = (s for s in status["scopes"] if s["scopeKey"] == "provider:stock:daily")
            assert (daily["status"], daily["reasonCode"]) == ("BLOCKED", "PERMISSION_DENIED")
            assert daily["nextRetryAt"]
        assert chain.ledger() == before


def test_restart_honors_permission_cooldown_until_authorized_revalidation(chain, monkeypatch):
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        before = chain.ledger()
    with monkeypatch.context() as offline:
        deny_feed(offline, chain.sdk, 40101)
        with chain.restart():
            due = chain.composition._runtime.health().next_retry_at
            assert due > chain.now
    # A process restart alone must not bypass the persisted reservation.
    client = chain.restart()
    runtime = chain.composition._runtime
    waits = []

    async def advance(stop, delay):
        waits.append(chain.now)
        if chain.now < due:
            assert not chain.sdk.calls
        assert len(waits) <= 30 and 0 < delay <= 30
        chain.now += timedelta(seconds=delay)
        await runtime._liveness_owner.heartbeat()
        return _RetryWaitOutcome.TIMEOUT

    async def settled():
        async with asyncio.timeout(8):
            while runtime.status is RuntimeServiceStatus.DEGRADED:
                await asyncio.sleep(0.01)

    runtime._retry_wait = advance
    with client:
        client.portal.call(settled)
        assert waits and chain.now >= due
        assert runtime.status is RuntimeServiceStatus.RUNNING
        assert not runtime.health().read_only
        assert chain.get("health")["runtimeStatus"]["reasonCode"] != "PERMISSION_DENIED"
        assert_current(chain)
        assert chain.ledger() == before


def test_unknown_provider_failure_is_not_downgraded(chain, monkeypatch):
    deny_feed(monkeypatch, chain.sdk, 49999)
    with pytest.raises(RequestControlError) as failure, chain.client:
        pytest.fail("unclassified provider failure must still reject startup")
    assert failure.value.code.value == "ERROR"
