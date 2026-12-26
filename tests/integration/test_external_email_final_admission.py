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
from trade_plan_monitor.notifications.external_admission import AdmissionBlocked
from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports import ACCEPTED, registry
from trade_plan_monitor.state.external_delivery_repository import ExternalConflict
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


def _test_command(target):
    return {
        "confirmed": True,
        "expectedRevision": target.revision,
        "destinationId": target.destination_id,
        "destinationRevision": target.destination_revision,
    }


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("external_off", "EXTERNAL_DISABLED"),
        ("disable_target", "DESTINATION_CHANGED"),
        ("generation", "GENERATION_CHANGED"),
        ("recipient", "DESTINATION_CHANGED"),
        ("unreadable", "ADMISSION_UNAVAILABLE"),
    ],
)
@pytest.mark.parametrize("port", [465, 587])
def test_synthetic_message_denied_after_login_never_sends(case, monkeypatch, port, change, reason):
    """P4-R1. A test message has the same last admission as business mail."""
    item = _email_delivery(case, monkeypatch, port)
    target = case.store.target(item.target_id)
    command = _test_command(target)
    owner, read = case.generation, case.store.target

    def point(recipient):
        fields = {**_FIELDS, "port": port, "recipient": recipient}
        monkeypatch.setenv("TPM_NOTIFICATION_DESK", json.dumps(fields))

    def unreadable(_target_id):
        raise RuntimeError("private@example.org")

    def intervene():
        if change == "external_off":
            case.toggle(False)
        elif change == "disable_target":
            case.store.reconcile(target, case.now, active=False)
        elif change == "generation":
            case.generation = uuid4()
        elif change == "recipient":
            point("other@example.org")
        else:
            monkeypatch.setattr(case.store, "target", unreadable)

    events = _smtp(monkeypatch, port, intervene)
    case.worker._send = registry.send
    with pytest.raises(AdmissionBlocked) as denied:
        asyncio.run(case.service.test_target(target.target_id, command, "test-key"))
    assert str(denied.value) == denied.value.reason == reason
    assert "login" in events and "send" not in events and events[-1] == "close"

    # Restored conditions cannot revive the key. It is SUPPRESSED, not UNKNOWN.
    case.toggle(True)
    case.generation = owner
    point(_FIELDS["recipient"])
    monkeypatch.setattr(case.store, "target", read)
    if change == "disable_target":
        case.store.reconcile(
            read(target.target_id),
            case.now,
            active=True,
            destination_id=target.destination_id,
            destination_revision=target.destination_revision,
            credential_ref=target.credential_ref,
        )
    before = list(events)
    with pytest.raises(ExternalConflict):
        asyncio.run(case.service.test_target(target.target_id, command, "test-key"))
    assert events == before


@pytest.mark.parametrize("port", [465, 587])
def test_synthetic_message_unchanged_after_login_sends_once(case, monkeypatch, port):
    item = _email_delivery(case, monkeypatch, port)
    command = _test_command(case.store.target(item.target_id))
    events = _smtp(monkeypatch, port, lambda: None)
    case.worker._send = registry.send
    first = asyncio.run(case.service.test_target(item.target_id, command, "test-key"))
    assert first["status"] == "SENT"
    assert asyncio.run(case.service.test_target(item.target_id, command, "test-key")) == first
    assert events.count("connect") == events.count("send") == 1


def _refusal(stage, code):
    """F17. Hooks for a login reply (454/535) or a single RCPT reply (450/550)."""

    def on_login():
        if stage == "login":
            raise smtplib.SMTPAuthenticationError(code, b"synthetic-password")

    def on_send():
        if stage == "rcpt":
            raise smtplib.SMTPRecipientsRefused(
                {_FIELDS["recipient"]: (code, b"private@example.org")}
            )

    return on_login, on_send


@pytest.mark.parametrize("stage", ["login", "rcpt"])
@pytest.mark.parametrize("port", [465, 587])
def test_temporary_refusal_follows_planned_backoff(case, monkeypatch, port, stage):
    item = _email_delivery(case, monkeypatch, port)
    events = _smtp(monkeypatch, port, *_refusal(stage, 454 if stage == "login" else 450))
    case.worker._send = registry.send
    for number, delay in enumerate((30, 60, 300), start=1):
        row = _dispatch(case, item)
        assert (row.status, row.reason, row.attempts) == (
            "RETRY_WAIT",
            "TEMPORARILY_UNAVAILABLE",
            number,
        )
        assert not case.store.due(case.now + timedelta(seconds=delay - 1))
        case.now += timedelta(seconds=delay)
        [item] = case.worker.prepare()
    assert events.count("send") == (0 if stage == "login" else 3)


@pytest.mark.parametrize(
    ("stage", "code", "reason"),
    [("login", 535, "AUTH_FAILED"), ("rcpt", 550, "RECIPIENT_REJECTED")],
)
@pytest.mark.parametrize("port", [465, 587])
def test_permanent_refusal_stops_without_retry(case, monkeypatch, port, stage, code, reason):
    item = _email_delivery(case, monkeypatch, port)
    events = _smtp(monkeypatch, port, *_refusal(stage, code))
    case.worker._send = registry.send
    row = _dispatch(case, item)
    assert (row.status, row.reason, row.attempts) == ("FAILED", reason, 1)
    assert case.store.due(case.now + timedelta(days=1)) == []
    assert events.count("send") == (0 if stage == "login" else 1)


@pytest.mark.parametrize("stage", ["login", "rcpt"])
@pytest.mark.parametrize("port", [465, 587])
def test_temporary_refusal_stops_at_four_attempt_ceiling(case, monkeypatch, port, stage):
    # Event lifetime can expire first in live dispatch, so drive the durable
    # ceiling with real SMTP transport results, as the recovery suite does.
    row = _email_delivery(case, monkeypatch, port)
    events = _smtp(monkeypatch, port, *_refusal(stage, 454 if stage == "login" else 450))
    dest = resolve_destination(case.config, "desk")
    assert dest is not None
    for delay in (30, 60, 300, None):
        result = asyncio.run(registry.send(dest, "test"))
        assert (result.status, result.reason_code) == ("RETRY_WAIT", "TEMPORARILY_UNAVAILABLE")
        marked = case.store.start(case.store.claim(row, case.now), case.now)
        row = case.store.finish(marked, case.now, result.status, result.reason_code)
        if delay:
            assert row.status == "RETRY_WAIT"
            assert not case.store.due(case.now + timedelta(seconds=delay - 1))
            case.now += timedelta(seconds=delay)
            assert case.store.due(case.now) == [row]
        else:
            assert row.status == "FAILED"
            assert case.store.due(case.now + timedelta(hours=1)) == []
    assert [a.number for a in case.store.attempts(row.delivery_id)] == [1, 2, 3, 4]
    assert events.count("send") == (0 if stage == "login" else 4)
