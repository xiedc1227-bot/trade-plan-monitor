"""Offline observation distinguishes bounded read races from unavailable evidence."""

from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from test_persistent_monitor_read_service import _NOW, _setup
from tests.browser.read_diagnostics import observe_read_failures

from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority
from trade_plan_monitor.state.database import create_session_factory
from trade_plan_monitor.web import errors
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService


@pytest.mark.parametrize("path", ["health", "dashboard"])
def test_early_503_has_single_correlated_record_without_query_or_headers(path, caplog):
    service = RuntimeStatusReadService(None, lambda: None, clock=lambda: _NOW)
    app = create_app(monitor_contract_version=2, read_service=service)
    app.state.monitor_read_service = None
    client = TestClient(app)
    try:
        response = client.get(f"/api/v1/{path}?hint=private-value", headers={
            "X-Monitor-Contract-Version": "2", "X-Request-ID": "private-id",
        })
        assert response.status_code == 503
        messages = [record.getMessage() for record in caplog.records
                    if record.getMessage().startswith("monitor_read_failed ")]
        assert len(messages) == 1
        assert f"source={path} request_id={response.headers['X-Request-ID']} " in messages[0]
        assert "stage=http_dispatch reason=HTTP_503" in messages[0]
        assert "private" not in messages[0]
    finally:
        client.close()


@pytest.mark.parametrize("failure", ["race", "storage", "unavailable", "healthy"])
def test_observation_preserves_real_read_outcome_and_request_identity(
    tmp_path, failure, monkeypatch, caplog,
):
    engine, _, _, health = _setup(tmp_path)
    calls = []

    def authority():
        calls.append(len(calls))
        if failure == "unavailable":
            return None
        return RuntimeReadAuthority(
            token=len(calls) if failure == "race" else "stable",
            lifecycle="STOPPED", progress=None, health=health, owner_absent=True,
        )

    def storage_failure():
        raise OperationalError("SELECT fixture", {}, RuntimeError("offline storage failure"))

    service = RuntimeStatusReadService(
        storage_failure if failure == "storage" else create_session_factory(engine),
        authority, clock=lambda: _NOW,
    )
    monkeypatch.setattr(errors, "uuid4", lambda: UUID("00000000-0000-4000-8000-000000000001"))
    statements = []
    event.listen(
        engine, "before_cursor_execute", lambda _c, _cu, sql, _p, _ctx, _m: statements.append(sql),
    )
    baseline_client = TestClient(create_app(monitor_contract_version=2, read_service=service))
    try:
        baseline = baseline_client.get(
            "/api/v1/dashboard", headers={"X-Monitor-Contract-Version": "2"},
        )
        baseline_statements = statements.copy()
    finally:
        baseline_client.close()
    statements.clear()
    calls.clear()
    app = create_app(monitor_contract_version=2, read_service=service)
    observe_read_failures(app, service)
    client = TestClient(app)
    try:
        response = client.get("/api/v1/dashboard", headers={"X-Monitor-Contract-Version": "2"})
        assert response.status_code == baseline.status_code
        assert response.content == baseline.content
        assert response.headers == baseline.headers
        assert statements == baseline_statements
        diagnostics = client.get("/_test/read-diagnostics").json()
        messages = [r.getMessage() for r in caplog.records
                    if r.getMessage().startswith("monitor_read_failed ")]
        if failure == "healthy":
            assert not messages
            assert response.status_code == 200
            assert diagnostics == []
            return
        assert response.status_code == 503
        assert len(messages) == 2
        expected = {"race": "AUTHORITY_CHANGED", "storage": "STORAGE",
                    "unavailable": "AUTHORITY_UNAVAILABLE"}[failure]
        for message in messages:
            assert f"reason={expected} " in message and "source=dashboard " in message
            assert f"request_id={response.headers['X-Request-ID']}" in message
            assert "SELECT" not in message and "offline storage failure" not in message
            assert "elapsed_ms=" in message and "stage_ms=" in message
        assert response.headers["X-Monitor-Contract-Version"] == "2"
        assert response.json() == {"error": {
            "code": "SERVICE_UNAVAILABLE", "message": "Service unavailable", "details": [],
            "requestId": response.headers["X-Request-ID"],
        }}
        assert len(diagnostics) == 1
        diagnostic = diagnostics[0]
        assert diagnostic["requestId"] == response.headers["X-Request-ID"]
        assert diagnostic["path"] == "/api/v1/dashboard"
        assert diagnostic["method"] == "GET"
        assert diagnostic["monitorContractVersion"] == "2"
        if failure == "race":
            assert len(calls) == 4  # The real reader still performs exactly two assemblies.
            assert diagnostic["cause"] == "BOUNDED_AUTHORITY_RACE"
            assert diagnostic["causeType"] == "RuntimeAuthorityChangedError"
            assert diagnostic["causeMessage"] == "Runtime authority changed during projection"
        else:
            assert diagnostic["cause"] == "OTHER_READ_FAILURE"
            assert diagnostic["causeType"] == (
                "OperationalError" if failure == "storage" else "ProjectionError"
            )
    finally:
        client.close()
        engine.dispose()
