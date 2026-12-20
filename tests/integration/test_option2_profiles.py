"""M5-02. Read and write the same SQLite resources through both HTTP profiles."""

from contextlib import contextmanager
from datetime import datetime

import pytest
from notification_fixture import Scenario
from research_proposal_fixture import configure, pending
from sqlalchemy import func, select
from test_chart_series import read as chart
from test_notification_targets import TARGETS, settings, write
from test_persistent_monitor_read_service import _setup
from test_research_import import Model, _client, _draft, _prepared_input, _wait
from test_research_position_revision import _inventory
from test_research_snapshots import API, SYMBOL, Runtime
from tests.integration.test_current_plan_api import post

from trade_plan_monitor.config import ChartConfiguration
from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority
from trade_plan_monitor.state.database import create_session_factory
from trade_plan_monitor.state.models import ActivePlan, PlanVersion
from trade_plan_monitor.state.research_models import ResearchImport
from trade_plan_monitor.web.monitor_contract import VERSION_HEADER
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService


@pytest.fixture
def profiles(tmp_path, monkeypatch):
    """Recreate the web lifecycles and monitor projection around one migrated file."""
    engine, _, legacy, health = _setup(tmp_path)
    try:
        runtime = Runtime(create_session_factory(engine))
        runtime.chart_configuration = ChartConfiguration(enhanced_enabled=True)
        path = configure(runtime, tmp_path)
        model = Model()
        notifications = Scenario(runtime.research_sessions, monkeypatch)
        authority = RuntimeReadAuthority(
            token="absent", lifecycle="STOPPED", progress=None, health=health, owner_absent=True
        )

        @contextmanager
        def open_profile(version):
            notifications.restart()
            runtime.external_notifications = notifications.service
            runtime.read_service = (
                legacy
                if version == 1
                else RuntimeStatusReadService(
                    runtime.research_sessions, lambda: authority, clock=runtime.now
                )
            )
            with _client(runtime, path, model, version=version) as client:
                try:
                    yield client
                finally:
                    client.portal.call(runtime.read_service.stop)

        yield open_profile, runtime, model, notifications
    finally:
        engine.dispose()


def _monitor(client, version, *, draft=False):
    """Prove these are independent v1/v2 projections, even though URLs are shared."""
    response = client.get("/api/v1/dashboard")
    assert response.status_code == 200, response.text
    dashboard = response.json()
    if version == 1:
        assert VERSION_HEADER not in response.headers
        assert dashboard["availability"] == "UNAVAILABLE"
        assert dashboard["reason"] == ("NO_ACTIVE_PLANS" if draft else "EMPTY_DATABASE")
    else:
        assert response.headers[VERSION_HEADER] == "2"
        assert dashboard["monitorContractVersion"] == 2
        assert dashboard["symbols"] == [] and dashboard["counts"]["actionable"] == 0
        mismatch = client.get("/api/v1/dashboard", headers={VERSION_HEADER: "1"})
        assert mismatch.status_code == 409 and "MONITOR_CONTRACT_MISMATCH" in mismatch.text


def _history(client, report_id, proposal_id):
    def resource(path):
        response = client.get(f"{API}/{path}")
        assert response.status_code == 200, response.text
        return response.json()

    report = resource(f"reports/{report_id}")
    snapshot = resource("snapshots/" + report["snapshotId"])
    proposal = resource(f"proposals/{proposal_id}")
    bars = chart(client, snapshotId=report["snapshotId"])
    assert bars.status_code == 200, bars.text
    series = bars.json()
    assert series["items"] and report["snapshot"] == snapshot
    assert series["seriesHash"] == report["seriesHash"] == proposal["seriesHash"]
    assert proposal["reportId"] == report_id
    return report, proposal, series


def _extraction(client, receipt):
    # A running process uses operation timing. A restart reads the durable job timing.
    result = _wait(client, receipt)
    started = datetime.fromisoformat(result.pop("startedAt"))
    assert started <= datetime.fromisoformat(result.pop("completedAt"))
    return result


@pytest.mark.parametrize("writer,reader", [(1, 2), (2, 1)], ids=["v1-to-v2", "v2-to-v1"])
def test_shared_research_draft_and_notification_target(profiles, writer, reader):
    open_profile, runtime, model, notifications = profiles
    with open_profile(writer) as client:
        _monitor(client, writer)
        opening = _inventory(client)
        body = settings(client)
        target = write(client, TARGETS, body, key="create-target")
        plan = pending(client)
        command = _prepared_input(client, model, plan)
        with runtime.research_sessions() as session:
            proposal_id = session.get(ResearchImport, command["researchImportId"]).proposal_id
        history = _history(client, plan["reportId"], proposal_id)
        assert command["sourceText"] == history[1]["sectionA"]
        receipt = post(client, "plan-extractions", command, 202, key="extract")
        result = _extraction(client, receipt)
        assert result["promptVersion"] == "plan-extract-v14"
        assert len(model.requests) == 3

    with open_profile(reader) as client:
        _monitor(client, reader)
        assert _history(client, plan["reportId"], proposal_id) == history
        assert client.get(TARGETS).json()["items"] == [target]
        assert write(client, TARGETS, body, key="create-target") == target
        changes = {**body, "expectedRevision": target["revision"], "symbols": [SYMBOL]}
        route = TARGETS + "/" + target["targetId"]
        edited = write(client, route, changes, method="PUT")
        assert edited["revision"] == target["revision"] + 1
        assert post(client, "plan-extractions", command, 202, key="extract") == receipt
        recovered = _extraction(client, receipt)
        assert recovered == result
        payload = _draft(client, command, recovered)
        saved = post(client, "plan-drafts", payload, key="save-draft")
        assert saved["status"] == "DRAFT" and not saved["canActivate"]
        _monitor(client, reader, draft=True)

    with open_profile(writer) as client:
        _monitor(client, writer, draft=True)
        assert client.get(TARGETS).json()["items"] == [edited]
        write(client, route, changes, method="PUT", status=409)
        assert post(client, "plan-drafts", payload, key="save-draft") == saved
        assert client.get("/api/v1/plan-versions/" + saved["id"]).json()["id"] == saved["id"]
        assert _inventory(client) == opening
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 1
            assert session.scalar(select(func.count()).select_from(ActivePlan)) == 0
            assert (
                session.get(ResearchImport, command["researchImportId"]).plan_version_id
                == saved["id"]
            )
    assert len(model.requests) == 3 and runtime.calls == 1 and not notifications.calls
