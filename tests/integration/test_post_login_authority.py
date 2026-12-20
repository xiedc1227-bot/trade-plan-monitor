"""F06 review. After SMTP login, the plain native authority and the exact lease decide."""

import asyncio
from datetime import timedelta

import pytest
from notification_fixture import case as case
from test_external_email_final_admission import _email_delivery, _smtp

from trade_plan_monitor.notifications.transports import registry
from trade_plan_monitor.state.models import AlertEvent


def _run(case, item):
    case.worker._send = registry.send
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


def _native(case, after_login):
    """Wrap the plain native callback. ``after_login`` runs on each post-login call."""
    state = {"logged_in": False, "after": 0}

    def native(event, now):
        if state["logged_in"]:
            state["after"] += 1
            after_login()
        return case.allowed

    case.worker.gate._native = native
    return state


@pytest.mark.parametrize("port", [465, 587])
def test_native_denial_during_login_withholds_body(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)
    state = _native(case, lambda: None)

    def login():
        state["logged_in"] = True
        case.allowed = False

    events = _smtp(monkeypatch, port, login)
    row = _run(case, item)
    # The plain native callback (no ``in_session``) is consulted again after login.
    assert state["after"] >= 1
    assert "login" in events and "send" not in events and events[-1] == "close"
    assert (row.status, row.reason, row.attempts) == ("HOLD", "ADMISSION_DENIED", 0)
    assert not case.store.attempts(row.delivery_id)


@pytest.mark.parametrize("port", [465, 587])
def test_lease_recovered_during_login_withholds_body(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)

    def login():
        case.store.recover(case.now, startup=True)

    events = _smtp(monkeypatch, port, login)
    row = _run(case, item)
    assert "login" in events and "send" not in events
    # Recovery owns the outcome. It is never SENT and never automatically resent.
    assert (row.status, row.attempts) == ("UNKNOWN", 1)
    assert [a.status for a in case.store.attempts(row.delivery_id)] == ["UNKNOWN"]
    assert case.store.due(case.now + timedelta(days=1)) == []


@pytest.mark.parametrize("port", [465, 587])
def test_lease_recovered_after_native_read_withholds_body(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)
    # The lease is still present when the ordinary check reads it, then vanishes
    # before the final writer transaction. That transaction must observe it.
    state = _native(case, lambda: case.store.recover(case.now, startup=True))
    events = _smtp(monkeypatch, port, lambda: state.update(logged_in=True))
    row = _run(case, item)
    assert state["after"] == 1
    assert "send" not in events
    assert (row.status, row.attempts) == ("UNKNOWN", 1)
    assert case.store.due(case.now + timedelta(days=1)) == []


@pytest.mark.parametrize("port", [465, 587])
def test_acknowledged_after_native_read_withholds_body(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)

    def acknowledge():
        with case.store.sessions.begin() as session:
            session.get(AlertEvent, item.event_id).acknowledged_at = case.now.isoformat()

    state = _native(case, acknowledge)
    events = _smtp(monkeypatch, port, lambda: state.update(logged_in=True))
    row = _run(case, item)
    assert "send" not in events
    assert (row.status, row.reason, row.attempts) == ("SUPPRESSED", "ACKNOWLEDGED", 0)
    assert not case.store.attempts(row.delivery_id)


@pytest.mark.parametrize("port", [465, 587])
def test_post_login_admission_keeps_revision_and_sends_once(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)
    seen = []
    state = _native(case, lambda: seen.append(case.store.delivery(item.delivery_id)))

    def login():
        state["logged_in"] = True

    events = _smtp(monkeypatch, port, login, lambda: seen.append(None))
    row = _run(case, item)
    assert events.count("send") == 1 and events.index("login") < events.index("send")
    assert (row.status, row.attempts) == ("SENT", 1)
    [before, sent] = seen
    assert sent is None and before.status == "CLAIMED"
    # The final admission wrote nothing: finish succeeded on the commenced revision.
    assert row.revision == before.revision + 1
