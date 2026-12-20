"""Exercise both installed API profiles with real SQLite and recorded sends."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from notification_fixture import case as case
from sqlalchemy import func, select
from test_research_snapshots import URL

from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.notifications.transports import ACCEPTED, TransportResult
from trade_plan_monitor.state.models import (
    AlertEvent,
    DeliveryAttempt,
    PlanActivationState,
    RequestIdempotency,
)
from trade_plan_monitor.web.app import create_app

TARGETS = "/api/v1/notification-targets"
HISTORY = "/api/v1/notification-deliveries"


@contextmanager
def local(case, version=1):
    class Runtime:
        external_notifications = case.service

        async def start(self):
            pass

        async def stop(self):
            pass

    async def manual():
        # Deterministic ticks. Other tests use the real loop.
        pass

    case.monkeypatch.setattr(case.worker, "start", manual)
    app = create_app(
        runtime_factory=Runtime,
        cache_configuration=CacheConfiguration(enabled=True),
        read_service=SimpleNamespace(monitor_contract_version=2),
        monitor_contract_version=version,
    )
    with TestClient(app, base_url=URL) as client:
        yield client


def write(client, url, body, *, key=None, status=200, method="POST"):
    response = client.request(
        method, url, json=body, headers={"Idempotency-Key": key or uuid4().hex}
    )
    assert response.status_code == status, response.text
    return response.json()


def settings(client):
    page = client.get(TARGETS)
    assert page.status_code == 200, page.text
    destination = next(d for d in page.json()["destinations"] if d["alias"] == "desk")
    return {**destination, "enabled": True, "categories": ["RISK", "TRADE"], "symbols": []}


def confirm(view):
    return {
        "expectedRevision": view["revision"],
        "destinationId": view["destinationId"],
        "destinationRevision": view["destinationRevision"],
        "confirmed": True,
    }


@pytest.mark.parametrize("version", [1, 2])
def test_create_update_single_explicit_test_and_redaction(case, version, caplog):
    with local(case, version) as client:
        body = settings(client)
        assert client.post(TARGETS, json=body).status_code == 422
        target = write(client, TARGETS, body, key="create")
        assert write(client, TARGETS, body, key="create") == target
        write(client, TARGETS, {**body, "enabled": False}, key="create", status=409)
        assert client.get(TARGETS).json()["items"] == [target] and not case.calls
        route = TARGETS + "/" + target["targetId"]
        test = route + "/test"
        consent = confirm(target)
        write(client, test, {**consent, "confirmed": False}, status=422)
        write(client, test, {**consent, "destinationRevision": 2}, status=409)
        assert not case.calls
        with ThreadPoolExecutor(2) as pool:
            results = list(
                pool.map(lambda _: write(client, test, consent, key="explicit"), range(2))
            )
        assert any(r["status"] == "SENT" for r in results)
        assert write(client, test, consent, key="explicit")["status"] == "SENT"
        assert len(case.calls) == 1 and case.calls[0][0] == "desk"
        assert "合成消息" in case.calls[0][2]
        update = {**body, "expectedRevision": target["revision"], "symbols": ["600000.SH"]}
        edited = write(client, route, update, key="edit", method="PUT")
        assert edited["revision"] == target["revision"] + 1
        assert write(client, route, update, key="edit", method="PUT") == edited
        write(client, route, update, method="PUT", status=409)
        write(client, test, consent, status=409)
        assert len(case.calls) == 1
        with case.store.sessions() as session:
            assert session.scalar(select(func.count()).select_from(AlertEvent)) == 0
            assert session.scalar(select(func.count()).select_from(DeliveryAttempt)) == 0
            receipts = str(session.scalars(select(RequestIdempotency.response_json)).all())
        public = caplog.text + client.get(TARGETS).text + receipts
        assert "private-a" not in public and "alerts.example.org" not in public
        assert "notifications/desk" not in public


@pytest.mark.parametrize(
    "fields",
    [
        {"alias": "https://unsafe.example"},
        {"symbols": ["000001.SZ", "000001.SZ"]},
        {"categories": []},
        {"categories": ["TRADE", "TRADE"]},
        {"categories": ["BUY"]},
        {"endpoint": "https://unsafe.example/private"},
        {"channel": "UNKNOWN"},
        {"enabled": "true"},
        {"credentialRef": "notifications/unverified"},
    ],
)
def test_reject_raw_or_ambiguous_commands(case, fields):
    with local(case) as client:
        error = write(client, TARGETS, {**settings(client), **fields}, status=422)
        assert "unsafe.example" not in str(error)
        assert not case.calls and not case.store.targets()


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("status", ["UNKNOWN", "FAILED"])
def test_manual_retry_bound_to_one_original_target_and_admission(case, version, status):
    item = case.enqueue()
    case.result = TransportResult(status, "TIMEOUT" if status == "UNKNOWN" else "AUTH_FAILED")
    asyncio.run(case.worker.dispatch(item))
    with local(case, version) as client:
        path = HISTORY + "?eventId=" + item.event_id
        [view] = client.get(path).json()["items"]
        assert view["canRetry"] and view["status"] == status
        assert view["retryBlockReason"] is None
        assert view["attempts"][0]["number"] == 1
        assert view["attempts"][0]["status"] == status
        retry = HISTORY + "/" + view["deliveryId"] + "/retry"
        cmd = confirm(view)
        write(client, retry, {**cmd, "expectedRevision": 0}, status=409)
        write(client, retry, {**cmd, "confirmed": False}, status=422)
        case.allowed = False
        write(client, retry, cmd, status=409)
        case.allowed = True
        case.toggle(False)
        write(client, retry, cmd, status=503)
        case.toggle(True)
        client.app.state.cache_manager.clear()
        result = write(client, retry, cmd, key="manual")
        assert result["status"] == "PENDING"
        assert write(client, retry, cmd, key="manual") == result
        assert len(case.calls) == 1
        case.result = ACCEPTED
        [pending] = case.store.due(case.now)
        asyncio.run(case.worker.dispatch(pending))
        client.app.state.cache_manager.clear()
        assert write(client, retry, cmd, key="manual") == result
        write(client, retry, cmd, status=409)
        [updated] = client.get(path).json()["items"]
        assert updated["status"] == "SENT" and not updated["canRetry"]
        assert updated["retryBlockReason"] is None
        assert [a["status"] for a in updated["attempts"]] == [status, "SENT"]
        assert len(case.calls) == 2
        assert case.store.event(item.event_id).acknowledged_at is None


def _invalidate(case, item, reason):
    if reason == "EXPIRED":
        case.now += timedelta(minutes=5)
        return
    event = case.store.event(item.event_id)
    with case.store.sessions.begin() as session:
        if reason == "ACKNOWLEDGED":
            session.get(AlertEvent, item.event_id).acknowledged_at = case.now.isoformat()
        else:
            session.add(
                PlanActivationState(
                    symbol=event.symbol,
                    plan_version_id=None,
                    revision=event.activation_revision + 1,
                    changed_at=case.now.isoformat(),
                )
            )


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("reason", ["EXPIRED", "ACKNOWLEDGED", "REVOKED"])
def test_invalidated_event_reports_retry_block_without_rewriting_receipt(case, version, reason):
    # F18: the read model must agree with the write side's terminal invalidations.
    item = case.enqueue()
    case.result = TransportResult("UNKNOWN", "TIMEOUT")
    asyncio.run(case.worker.dispatch(item))
    with local(case, version) as client:
        path = HISTORY + "?eventId=" + item.event_id
        [before] = client.get(path).json()["items"]
        assert before["canRetry"] and before["retryBlockReason"] is None
        _invalidate(case, item, reason)
        client.app.state.cache_manager.clear()
        [view] = client.get(path).json()["items"]
        assert not view["canRetry"] and view["retryBlockReason"] == reason
        assert (view["status"], view["reasonCode"]) == ("UNKNOWN", "TIMEOUT")
        assert view["attempts"] == before["attempts"] and view["revision"] == before["revision"]
        retry = HISTORY + "/" + view["deliveryId"] + "/retry"
        # The write side still decides on its own, from a stale but well-formed view.
        write(client, retry, confirm(before), status=409)
        client.app.state.cache_manager.clear()
        [again] = client.get(path).json()["items"]
        assert again == view
        assert len(case.calls) == 1
        row = case.store.delivery(item.delivery_id)
        assert (row.status, row.reason, row.attempts) == ("UNKNOWN", "TIMEOUT", 1)


def test_retry_block_reports_configuration_without_event_invalidation(case):
    item = case.enqueue()
    case.result = TransportResult("FAILED", "AUTH_FAILED")
    asyncio.run(case.worker.dispatch(item))
    with local(case) as client:
        path = HISTORY + "?eventId=" + item.event_id
        case.toggle(False)
        client.app.state.cache_manager.clear()
        [view] = client.get(path).json()["items"]
        assert not view["canRetry"] and view["retryBlockReason"] == "EXTERNAL_DISABLED"
        assert (view["status"], view["reasonCode"]) == ("FAILED", "AUTH_FAILED")
        case.toggle(True)
        _invalidate(case, item, "EXPIRED")
        case.toggle(False)
        client.app.state.cache_manager.clear()
        # A terminal event invalidation outranks a reversible configuration block.
        [expired] = client.get(path).json()["items"]
        assert expired["retryBlockReason"] == "EXPIRED"


def _unknown_history(case, client):
    item = case.enqueue()
    case.result = TransportResult("UNKNOWN", "TIMEOUT")
    asyncio.run(case.worker.dispatch(item))
    path = HISTORY + "?eventId=" + item.event_id

    def read():
        client.app.state.cache_manager.clear()
        [view] = client.get(path).json()["items"]
        return view

    return item, read


def _untouched(case, item, before):
    row = case.store.delivery(item.delivery_id)
    assert (row.status, row.reason, row.attempts) == ("UNKNOWN", "TIMEOUT", 1)
    assert row.revision == before["revision"]
    assert len(case.calls) == 1


@pytest.mark.parametrize("version", [1, 2])
def test_native_denial_blocks_retry_view_until_permission_returns(case, version):
    # F18: the list must not offer a retry that the POST rejects for lack of native permission.
    seen = []
    with local(case, version) as client:
        item, read = _unknown_history(case, client)
        before = read()
        assert before["canRetry"] and before["retryBlockReason"] is None
        native = case.service.gate._native

        def observed(event, now):
            seen.append((str(event.event_id), now))
            return native(event, now)

        case.monkeypatch.setattr(case.service.gate, "_native", observed)
        case.allowed = False
        view = read()
        assert not view["canRetry"] and view["retryBlockReason"] == "ADMISSION_DENIED"
        assert (view["status"], view["reasonCode"]) == ("UNKNOWN", "TIMEOUT")
        assert view["attempts"] == before["attempts"]
        assert seen == [(item.event_id, case.now)]
        retry = HISTORY + "/" + view["deliveryId"] + "/retry"
        # The write side still decides on its own.
        write(client, retry, confirm(before), status=409)
        assert read() == view
        _untouched(case, item, before)
        case.allowed = None
        assert read()["retryBlockReason"] == "ADMISSION_DENIED"

        def broken(event, now):
            raise RuntimeError("source unreadable")

        case.monkeypatch.setattr(case.service.gate, "_native", broken)
        unavailable = read()
        assert not unavailable["canRetry"]
        assert unavailable["retryBlockReason"] == "ADMISSION_UNAVAILABLE"
        _untouched(case, item, before)
        case.monkeypatch.setattr(case.service.gate, "_native", observed)
        case.allowed = True
        restored = read()
        assert restored == before
        result = write(client, retry, confirm(restored), key="restored")
        assert result["status"] == "PENDING" and len(case.calls) == 1


def test_terminal_and_configuration_reasons_outrank_native_permission(case):
    with local(case) as client:
        item, read = _unknown_history(case, client)
        seen = []
        native = case.service.gate._native
        case.monkeypatch.setattr(
            case.service.gate, "_native", lambda e, n: seen.append(e) or native(e, n)
        )
        case.allowed = False
        case.toggle(False)
        assert read()["retryBlockReason"] == "EXTERNAL_DISABLED"
        case.toggle(True)
        case.now += timedelta(minutes=5)
        assert read()["retryBlockReason"] == "EXPIRED"
        # Neither path needed the native authority to explain the block.
        assert seen == []


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize(
    ("outage", "reason"), [("absent", "GENERATION_UNAVAILABLE"), ("stopping", "STOPPING")]
)
def test_unavailable_generation_blocks_retry_view(case, version, outage, reason):
    with local(case, version) as client:
        item, read = _unknown_history(case, client)
        before = read()
        assert before["canRetry"] and before["retryBlockReason"] is None
        retry = HISTORY + "/" + before["deliveryId"] + "/retry"
        generation = case.generation
        if outage == "absent":
            case.generation = None
        else:
            case.service.gate.stopping = True
        view = read()
        assert not view["canRetry"] and view["retryBlockReason"] == reason
        assert (view["status"], view["reasonCode"]) == ("UNKNOWN", "TIMEOUT")
        write(client, retry, confirm(before), status=503)
        assert read() == view
        _untouched(case, item, before)
        case.generation = generation
        case.service.gate.stopping = False
        assert read() == before
        # A generation that changes between the page's owner read and the native read.
        native = case.service.gate._native

        def switch(event, now):
            case.generation = uuid4()
            return native(event, now)

        case.monkeypatch.setattr(case.service.gate, "_native", switch)
        switched = read()
        assert not switched["canRetry"]
        assert switched["retryBlockReason"] == "GENERATION_CHANGED"
        _untouched(case, item, before)


def test_disabled_and_rebound_user_actions_never_redirect(case):
    item = case.enqueue()
    case.result = TransportResult("UNKNOWN", "TIMEOUT")
    asyncio.run(case.worker.dispatch(item))
    with local(case) as client:
        [target] = client.get(TARGETS).json()["items"]
        [delivery] = client.get(HISTORY + "?eventId=" + item.event_id).json()["items"]
        test = TARGETS + "/" + target["targetId"] + "/test"
        retry = HISTORY + "/" + item.delivery_id + "/retry"
        case.toggle(False)
        write(client, test, confirm(target), status=503)
        write(client, retry, confirm(delivery), status=503)
        case.toggle(True)
        case.point("desk", "private-b")
        for _ in range(2):
            write(client, test, confirm(target), status=409)
            write(client, retry, confirm(delivery), status=409)
            case.worker.prepare()
        assert len(case.calls) == 1 and "private-a" in case.calls[0][1]
        assert case.store.delivery(item.delivery_id).status == "UNKNOWN"


def test_test_rechecks_alias_after_durable_confirmation(case, monkeypatch):
    with local(case) as client:
        target = write(client, TARGETS, settings(client))
        claim = case.service._test_claim

        def changed(*args):
            replay = claim(*args)
            case.point("desk", "private-b")
            return replay

        monkeypatch.setattr(case.service, "_test_claim", changed)
        test = TARGETS + "/" + target["targetId"] + "/test"
        write(client, test, confirm(target), key="test", status=409)
        write(client, test, confirm(target), key="test", status=409)
        assert not case.calls


def test_disable_after_credentials_removed(case, monkeypatch):
    with local(case) as client:
        body = settings(client)
        target = write(client, TARGETS, body)
        route = TARGETS + "/" + target["targetId"]
        monkeypatch.delenv("TPM_NOTIFICATION_DESK")
        write(client, route + "/test", confirm(target), status=409)
        update = {**body, "expectedRevision": target["revision"], "enabled": False}
        disabled = write(client, route, update, method="PUT")
        assert not disabled["enabled"] and not disabled["available"] and not case.calls


def test_production_composition_owns_independent_worker_and_kill_switch(tmp_path, monkeypatch):
    from test_research_market_access import research_composition

    runtime, _, _ = research_composition(tmp_path, monkeypatch, enabled=False)
    path = tmp_path / "config/app.yaml"
    with path.open("a", encoding="utf8") as file:
        file.write(
            "notifications:\n  external_enabled: true\n  destinations:\n    desk:\n"
            "      destination_id: group1\n      destination_revision: 1\n"
            "      credential_ref: notifications/desk\n      channel: WEBHOOK\n"
            "      allowlisted_hosts: [alerts.example.org]\n"
        )
    monkeypatch.setenv("TPM_NOTIFICATION_DESK", json.dumps({"url": "https://alerts.example.org/a"}))
    calls = []

    async def recorder(dest, body):
        calls.append(dest.alias)
        return ACCEPTED

    worker = runtime.external_notifications.worker
    worker._send = recorder
    with TestClient(create_app(runtime_factory=lambda: runtime), base_url=URL) as client:
        assert client.get(TARGETS).json()["externalEnabled"]
        target = write(client, TARGETS, settings(client))
        url = TARGETS + "/" + target["targetId"] + "/test"
        assert write(client, url, confirm(target))["status"] == "SENT"
        native = runtime._runtime._liveness_owner._dispatcher
        assert native._native_in_app
        path.write_text(
            path.read_text("utf8").replace("external_enabled: true", "external_enabled: false"),
            encoding="utf8",
        )
        write(client, url, confirm(target), status=503)
        assert calls == ["desk"] and native._native_in_app
    assert worker.gate.stopping


def test_edit_during_test_credential_lookup_prevents_any_send(case):
    with local(case) as client:
        target = write(client, TARGETS, settings(client))
        reads = []

        def edit():
            reads.append(True)
            if len(reads) == 2:
                saved = case.store.target(target["targetId"])
                case.store.reconcile(saved, case.now, active=False)
            return case.config

        case.worker.gate.configuration = edit
        url = TARGETS + "/" + target["targetId"] + "/test"
        write(client, url, confirm(target), status=409)
        assert len(reads) == 2 and not case.calls
