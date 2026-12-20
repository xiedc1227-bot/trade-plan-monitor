"""M5-03. Isolate a live daily monitor from slow research and per-target failures."""

import asyncio
import json
import re
import time
from datetime import datetime, timedelta
from datetime import time as local_time
from decimal import Decimal
from threading import Event

import httpx
import pytest
from notification_fixture import Scenario
from research_proposal_fixture import configure, pending
from research_report_fixture import preview, submit_report
from sqlalchemy import func, select
from test_chart_series import read as chart
from test_research_import import Model, _client, _draft, _prepared_input, _wait
from test_research_snapshots import API, DAY, SYMBOL, snapshot, submit, wait_job
from test_research_snapshots import runtime as runtime
from tests.integration.test_current_plan_api import post
from tests.integration.test_daily_plan_chain import FRIDAY, SH, TUESDAY, Chain
from tests.integration.test_daily_simulation import inventory
from tests.integration.test_m10_buy_rehearsal import (
    _activate_synthetic_buy,
    _buy_alert,
    _shares,
    _signal,
)
from tests.integration.test_source_coverage_delivery import _admission, _alert_service

from trade_plan_monitor.config import ChartConfiguration, ResearchConfiguration
from trade_plan_monitor.notifications.transports import ACCEPTED
from trade_plan_monitor.runtime.daily_service import DailyRuntimeEvaluationService
from trade_plan_monitor.state.models import AlertEvent, PlanVersion
from trade_plan_monitor.state.research_models import ResearchImport
from trade_plan_monitor.state.research_repository import ResearchRepository
from trade_plan_monitor.state.runtime_liveness import RuntimeLivenessRepository


def _monitor(chain, client, notifications):
    # Use the same application, clock for the active plan and SQLite database for all workers.
    chain.client, chain.app = client, client.app
    chain.plans = chain.app.state.plan_operation_service
    chain.runtime = DailyRuntimeEvaluationService(
        chain.plans._unit_of_work, clock=lambda: chain.now
    )
    chain.app.state.runtime_lifecycle.reevaluate_daily = chain.runtime.reevaluate_version
    notifications.worker.gate._native = _admission(chain)
    _alert_service(chain)


def _wait_for_delivery(notifications, event_id):
    until = time.monotonic() + 10
    while time.monotonic() < until:
        deliveries = notifications.store.deliveries(event_id)
        result = {d.alias: d.status for d in deliveries}
        if result == {"desk": "UNKNOWN", "home": "SENT"}:
            assert all(d.attempts == 1 for d in deliveries)
            return
        time.sleep(0.01)
    pytest.fail(f"Unexpected delivery states {result}")


def _exercise_monitor(chain, notifications, heartbeat):
    # Both background requests are still outstanding while the monitor advances.
    with chain.plans._unit_of_work() as work:
        assert work.daily.session.get_bind().url == notifications.store.sessions.kw["bind"].url
    opening = inventory(chain)
    assert _shares(opening) == (200, 100, 100, 100, 100)
    chain.now = datetime.combine(FRIDAY, local_time(16), SH)
    heartbeat.touch(chain.now, expected_revision=0)
    series = chain.series(close=3970)
    assert not chain.evaluate(series=series, official=FRIDAY).event_ids
    assert _signal(chain)["state"] == "CONFIRMED"

    chain.now = notifications.now = datetime.combine(TUESDAY, local_time(10), SH)
    heartbeat.touch(chain.now, expected_revision=1)
    (event_id,) = chain.evaluate(series=series, price=3970).event_ids
    chain.client.portal.call(notifications.worker.wake)
    _wait_for_delivery(notifications, event_id)
    alert = _buy_alert(chain)
    assert alert["eventId"] == event_id and alert["currentActionable"]
    signal = _signal(chain)
    assert signal["state"] == "READY"
    assert inventory(chain) == opening
    command = {
        "planVersionId": alert["planVersionId"],
        "causeId": alert["causeId"],
        "expectedCauseRevision": signal["revision"],
        "expectedInventoryRevision": opening["revision"],
        "quantity": alert["quantity"],
        "actualPriceFen": 3965,
    }
    receipt = chain.post("simulated-trades", command, key="joint-whole-fill")
    assert receipt["quantity"] == 500 and _shares(receipt["inventory"]) == (700, 100, 600, 100, 100)
    assert _signal(chain)["state"] == "SIMULATED"
    assert not chain.evaluate(series=series, price=3970).event_ids
    assert heartbeat.load().revision == 2
    return command, receipt, event_id


def test_one_monitor_while_fetch_model_and_one_target_fail_independently(
    runtime, tmp_path, monkeypatch, caplog
):
    chain = Chain(tmp_path)
    chain.now = datetime.combine(FRIDAY, local_time(10), SH)
    sessions = runtime.research_sessions
    heartbeat = RuntimeLivenessRepository(sessions)
    heartbeat.initialize_empty(chain.now)
    notifications = Scenario(sessions, monkeypatch)
    notifications.now = chain.now
    notifications.subscribe("desk")
    notifications.subscribe("home")
    messages = []

    async def send(destination, message):
        messages.append((destination.alias, message))
        if destination.alias == "desk":
            raise TimeoutError("private-target-detail")
        return ACCEPTED

    notifications.worker._send = send
    runtime.external_notifications = notifications.service
    runtime.chart_configuration = ChartConfiguration(enhanced_enabled=True)
    path = configure(runtime, tmp_path)
    runtime.research_configuration = runtime.research_configuration.model_copy(
        update={"max_concurrent_jobs": 2}
    )
    path.write_text(
        path.read_text("utf-8").replace(
            "proposal_enabled: true", "proposal_enabled: true\n  max_concurrent_jobs: 2"
        ),
        "utf-8",
    )
    model = Model()
    model_busy, fetch_busy, release = Event(), Event(), Event()
    stalled_requests = []

    async def stalled_model(request):
        if len(model.requests) < 3:
            return model(request)
        stalled_requests.append(request.content)
        model_busy.set()
        await asyncio.to_thread(release.wait, 30)
        raise httpx.ReadTimeout("private-model-detail")

    fetch = runtime.fetch

    async def stalled_fetch(symbol):
        fetch_busy.set()
        await asyncio.to_thread(release.wait, 30)
        return await fetch(symbol)

    with _client(runtime, path, stalled_model, clock=lambda: chain.now) as client:
        _monitor(chain, client, notifications)
        _activate_synthetic_buy(chain)
        initial = inventory(chain)
        plan = pending(client)
        command = _prepared_input(client, model, plan)
        extracted = _wait(client, post(client, "plan-extractions", command, 202))
        draft = _draft(client, command, extracted)
        report_path = f"{API}/reports/{plan['reportId']}"
        report = client.get(report_path).json()
        historical = report["snapshot"]
        fixed = chart(client, snapshotId=historical["snapshotId"]).json()
        assert inventory(chain) == initial and not messages
        try:
            timeout = submit_report(client, preview(client, historical))
            assert model_busy.wait(timeout=10)
            with sessions.begin() as session:
                ResearchRepository(session).correct_inputs(SYMBOL, factors={DAY: Decimal("2")})
            runtime.instant += timedelta(minutes=1)
            runtime.basis = Decimal("2")
            runtime.fetch = stalled_fetch
            refresh = submit(client, allowFetch=True)
            assert fetch_busy.wait(timeout=10)
            assert chart(client, snapshotId=historical["snapshotId"]).json() == fixed
            assert "SERIES_REFRESH_PENDING" in {g["code"] for g in chart(client).json()["gaps"]}
            post(client, "plan-drafts", draft, 409)
            command_trade, fill, event_id = _exercise_monitor(chain, notifications, heartbeat)
            assert all(
                client.get(f"{API}/jobs/{r['jobId']}").json()["status"] == "RUNNING"
                for r in (refresh, timeout)
            )
        finally:
            release.set()
        unknown = wait_job(client, timeout)
        assert unknown["status"] == "UNKNOWN" and unknown["errorCode"] == "MODEL_TIMEOUT"
        current = snapshot(client, wait_job(client, refresh))
        assert current["seriesHash"] != fixed["seriesHash"]
        assert chart(client).json()["seriesHash"] == current["seriesHash"]
        assert len(stalled_requests) == 1
        assert len(messages) == 2
        assert runtime.calls == 2

    # Rebuild all request workers and durable receipts over the same file.
    notifications.restart()
    notifications.worker._send = send
    runtime.external_notifications = notifications.service
    with _client(runtime, path, stalled_model, clock=lambda: chain.now) as client:
        _monitor(chain, client, notifications)
        assert wait_job(client, timeout) == unknown
        assert client.get(report_path).json() == report
        assert chart(client, snapshotId=historical["snapshotId"]).json() == fixed
        post(client, "plan-drafts", draft, 409)
        assert _buy_alert(chain)["eventId"] == event_id
        assert not _buy_alert(chain)["currentActionable"]
        assert chain.post("simulated-trades", command_trade, key="joint-whole-fill") == fill
        assert inventory(chain) == fill["inventory"]
        assert heartbeat.load().revision == 2
        client.portal.call(notifications.worker.schedule)
        _wait_for_delivery(notifications, event_id)
        with sessions() as session:
            assert session.scalar(select(func.count()).select_from(AlertEvent)) == 1
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 1
            assert session.get(ResearchImport, command["researchImportId"]).plan_version_id is None
    assert len(messages) == 2 and len(stalled_requests) == 1 and runtime.calls == 2
    visible = caplog.text + json.dumps(messages + model.requests) + stalled_requests[0].decode()
    assert not re.search(r"(?<![a-f0-9])7654321(?![a-f0-9])", visible)
    for private in (
        "private-target-detail",
        "private-model-detail",
        "fixture-secret-value",
        "costFen",
        "76543.21",
        "private-a",
        "private-c",
    ):
        assert private not in visible


def test_shutdown_preserves_manual_flow_without_dispatch(runtime, tmp_path, monkeypatch):
    path = configure(runtime, tmp_path)
    model = Model()
    scenario = Scenario(runtime.research_sessions, monkeypatch)
    scenario.subscribe()
    scenario.toggle(False)
    runtime.external_notifications = scenario.service
    runtime.research_configuration = ResearchConfiguration()
    runtime.chart_configuration = ChartConfiguration()
    path.write_text(path.read_text("utf-8").replace("enabled: true", "enabled: false"), "utf-8")
    with _client(runtime, path, model) as client:
        assert chart(client).status_code == 503
        submit(client, allowFetch=True, status=503)
        assert client.get(f"{API}/capabilities").json()["enabled"] is False
        assert client.get("/api/v1/plan-versions").json()["total"] == 0
        from tests.unit.test_official_close_extraction import SOURCE, candidate

        model.answer = candidate()
        manual = {
            "providerId": client.get("/api/v1/ai-runtime").json()["providerId"],
            "sourceText": SOURCE,
            "expectedRevision": 0,
        }
        result = _wait(client, post(client, "plan-extractions", manual, 202))
        saved = post(client, "plan-drafts", _draft(client, manual, result))
        assert saved["status"] == "DRAFT"
        assert not saved["canActivate"]
        assert client.get(f"/api/v1/plan-versions/{saved['id']}").status_code == 200
    assert runtime.calls == 0 and not scenario.calls and len(model.requests) == 1
