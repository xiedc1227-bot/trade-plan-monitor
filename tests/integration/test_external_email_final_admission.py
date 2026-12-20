"""F06. An SMTP login can outlive the send-start admission. Recheck before DATA."""

import asyncio
import json
import smtplib
from datetime import timedelta
from uuid import uuid4

import pytest
from external_fixture import append_event
from notification_fixture import case as case

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.transports import ACCEPTED, registry
from trade_plan_monitor.state.models import AlertEvent

_FIELDS = dict(
    host="relay.example.org",
    username="mailer",
    password="synthetic-password",
    sender="sender@example.org",
    recipient="private@example.org",
)


def _email_delivery(case, monkeypatch, port):
    case.config = NotificationConfiguration.model_validate(
        {
            "external_enabled": True,
            "destinations": {
                "desk": {
                    "channel": "EMAIL",
                    "destination_id": "desk",
                    "destination_revision": 1,
                    "credential_ref": "notifications/desk",
                }
            },
        }
    )
    monkeypatch.setenv("TPM_NOTIFICATION_DESK", json.dumps({**_FIELDS, "port": port}))
    target = case.subscribe(channel="EMAIL")
    event = append_event(case.store.sessions, "BUY", now=case.now)
    case.store.scan(target, case.now)
    [item] = case.store.deliveries(str(event.event_id))
    return item


def _smtp(monkeypatch, port, on_login, on_send=None):
    events = []

    class Session:
        def __init__(self, *_args, **_kwargs):
            events.append("connect")

        def starttls(self, *, context):
            events.append("starttls")

        def login(self, *_args):
            events.append("login")
            on_login()

        def send_message(self, *_args, **_kwargs):
            events.append("send")
            if on_send:
                on_send()
            return {}

        def close(self):
            events.append("close")

    def prohibited(*args, **kwargs):
        pytest.fail("unexpected SMTP transport")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session if port == 465 else prohibited)
    monkeypatch.setattr(smtplib, "SMTP", Session if port == 587 else prohibited)
    return events


def _dispatch(case, item):
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ("acknowledge", "SUPPRESSED"),
        ("disable_target", "SUPPRESSED"),
        ("external_off", "SUPPRESSED"),
        ("generation", "HOLD"),
    ],
)
@pytest.mark.parametrize("port", [465, 587])
def test_state_change_during_login_never_sends_body(case, monkeypatch, port, change, status):
    item = _email_delivery(case, monkeypatch, port)

    def intervene():
        if change == "acknowledge":
            with case.store.sessions.begin() as session:
                session.get(AlertEvent, item.event_id).acknowledged_at = case.now.isoformat()
        elif change == "disable_target":
            case.store.reconcile(case.store.target(item.target_id), case.now, active=False)
        elif change == "external_off":
            case.toggle(False)
        else:
            case.generation = uuid4()

    events = _smtp(monkeypatch, port, intervene)
    case.worker._send = registry.send
    row = _dispatch(case, item)
    assert "send" not in events and events[-1] == "close"
    assert "login" in events
    # Definitely unsent: the intent is withdrawn, not recorded as SENT or UNKNOWN.
    assert (row.status, row.attempts) == (status, 0)
    assert row.status not in {"SENT", "UNKNOWN"}
    assert not case.store.attempts(row.delivery_id)


@pytest.mark.parametrize("port", [465, 587])
def test_unchanged_state_after_login_still_sends_once(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)
    events = _smtp(monkeypatch, port, lambda: None)
    case.worker._send = registry.send
    row = _dispatch(case, item)
    assert events.count("send") == 1 and events.index("login") < events.index("send")
    assert (row.status, row.attempts) == ("SENT", 1)


@pytest.mark.parametrize("port", [465, 587])
def test_timeout_after_data_stays_unknown_without_resend(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)

    def lost():
        raise TimeoutError("private@example.org")

    events = _smtp(monkeypatch, port, lambda: None, lost)
    case.worker._send = registry.send
    row = _dispatch(case, item)
    assert events.count("send") == 1
    assert (row.status, row.attempts) == ("UNKNOWN", 1)
    assert [a.status for a in case.store.attempts(row.delivery_id)] == ["UNKNOWN"]
    assert case.store.due(case.now + timedelta(days=1)) == []


def test_custom_two_argument_transport_still_receives_two_arguments(case, monkeypatch):
    item = _email_delivery(case, monkeypatch, 465)
    calls = []

    async def two(destination, body):
        calls.append((destination.alias, body))
        return ACCEPTED

    case.worker._send = two
    row = _dispatch(case, item)
    assert len(calls) == 1 and calls[0][0] == "desk"
    assert (row.status, row.attempts) == ("SENT", 1)
