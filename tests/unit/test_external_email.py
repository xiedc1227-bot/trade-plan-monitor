"""No real mail. Exercise TLS, envelopes, escaped content and ambiguous DATA replies."""

import asyncio
import json
import smtplib
import ssl
import threading

import pytest
from tests.unit.external_transport_fixture import VARIABLE, configuration, verified

from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports.registry import send

_FIELDS = dict(
    host="relay.example.org",
    username="mailer",
    password="synthetic-password",
    sender="sender@example.org",
    recipient="private@example.org",
)


@pytest.mark.parametrize(
    ("case", "expected", "reason"),
    [
        ("ok", "SENT", "ACCEPTED"),
        ("auth", "FAILED", "AUTH_FAILED"),
        ("refused", "FAILED", "RECIPIENT_REJECTED"),
        ("tls", "FAILED", "TRANSPORT_ERROR"),
        ("throttled", "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        ("disconnect", "UNKNOWN", "TRANSPORT_ERROR"),
        ("timeout", "UNKNOWN", "TIMEOUT"),
        ("close", "SENT", "ACCEPTED"),
    ],
)
@pytest.mark.parametrize("port", [465, 587])
def test_mail_delivery_isolated_and_clean(monkeypatch, caplog, case, expected, reason, port):
    events = []
    thread = threading.get_ident()
    errors = {"marker": "private@example.org"}

    class Session:
        def __init__(self, host, actual_port, *, timeout, context=None):
            assert threading.get_ident() != thread
            assert (host, actual_port) == (_FIELDS["host"], port)
            assert timeout > 0
            if port == 465:
                assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
                events.append("tls")
            else:
                assert context is None

        def starttls(self, *, context):
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            events.append("starttls")
            if case == "tls":
                raise smtplib.SMTPNotSupportedError("private@example.org")

        def login(self, username, password):
            assert events == (["tls"] if port == 465 else ["starttls"])
            assert (username, password) == ("mailer", "synthetic-password")
            if case == "tls":
                raise ssl.SSLError("private@example.org")
            events.append("login")
            if case == "auth":
                raise smtplib.SMTPAuthenticationError(535, b"synthetic-password")

        def send_message(self, mail, *, from_addr, to_addrs):
            assert (from_addr, to_addrs) == (_FIELDS["sender"], [_FIELDS["recipient"]])
            assert "Bcc" not in mail and "\n" not in mail["Subject"]
            assert "&lt;script&gt;" in mail.get_body(("html",)).get_content()
            assert "<script>" in mail.get_body(("plain",)).get_content()
            events.append("send")
            if case == "timeout":
                raise TimeoutError("private@example.org")
            if case == "disconnect":
                raise smtplib.SMTPServerDisconnected("private@example.org")
            if case == "throttled":
                raise smtplib.SMTPDataError(451, b"private@example.org")
            if case == "refused":
                raise smtplib.SMTPRecipientsRefused(errors)
            return {}

        def close(self):
            events.append("close")
            if case == "close":
                raise OSError("private@example.org")

    def prohibited(*args, **kwargs):
        pytest.fail("unexpected SMTP transport")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session if port == 465 else prohibited)
    monkeypatch.setattr(smtplib, "SMTP", Session if port == 587 else prohibited)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    result = asyncio.run(send(dest, "test\r\nBcc: unknown@example.org\n<script>"))
    assert (result.status, result.reason_code) == (expected, reason)
    assert events[-1] == "close"
    assert events.count("send") == (0 if case in {"auth", "tls"} else 1)
    for secret in ("private@example.org", "synthetic-password"):
        assert secret not in caplog.text + repr(result) + repr(dest)


@pytest.mark.parametrize(
    "invalid",
    [
        {"recipient": "a@example.org,other@example.org"},
        {"recipient": "a@example.org\nBcc: other@example.org"},
        {"recipient": ["a@example.org"]},
        {"sender": "display <a@example.org>"},
        {"host": "server/redirect"},
        {"port": 25},
        {"password": ""},
    ],
)
def test_one_recipient_and_encrypted_delivery_only(monkeypatch, invalid):
    monkeypatch.setenv(VARIABLE, json.dumps({**_FIELDS, **invalid}))
    assert resolve_destination(configuration("EMAIL"), "desk") is None


def test_recipient_change_binds_new_identity_but_password_rotation_does_not(monkeypatch):
    one = verified(monkeypatch, "EMAIL", **_FIELDS)
    other = verified(monkeypatch, "EMAIL", **{**_FIELDS, "recipient": "other@example.org"})
    rotated = verified(monkeypatch, "EMAIL", **{**_FIELDS, "password": "rotated"})
    assert one.destination_id != other.destination_id
    assert one.destination_id == rotated.destination_id


def test_stop_while_waiting_for_login_prevents_late_send(monkeypatch):
    logged_in = threading.Event()
    release = threading.Event()
    actions = []

    class DelayedSession:
        def login(self, *_args):
            logged_in.set()
            release.wait(5)

        def send_message(self, *_args, **_kwargs):
            actions.append("send")

        def close(self):
            actions.append("close")

    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *_a, **_kw: DelayedSession())
    dest = verified(monkeypatch, "EMAIL", **_FIELDS)

    async def scenario():
        task = asyncio.create_task(send(dest, "test"))
        try:
            assert await asyncio.to_thread(logged_in.wait, 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()

    asyncio.run(scenario())
    assert actions == ["close"]


class _Refused(Exception):
    pass


@pytest.mark.parametrize("decision", ["allow", "deny"])
@pytest.mark.parametrize("port", [465, 587])
def test_final_admission_runs_after_login_and_before_data(monkeypatch, decision, port):
    events = []
    thread = threading.get_ident()

    class Session:
        def __init__(self, *_args, **_kwargs):
            events.append("connect")

        def starttls(self, *, context):
            events.append("starttls")

        def login(self, *_args):
            events.append("login")

        def send_message(self, *_args, **_kwargs):
            events.append("send")
            return {}

        def close(self):
            events.append("close")

    def admit():
        assert threading.get_ident() != thread
        events.append("admit")
        if decision == "deny":
            raise _Refused("private@example.org")

    def prohibited(*args, **kwargs):
        pytest.fail("unexpected SMTP transport")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session if port == 465 else prohibited)
    monkeypatch.setattr(smtplib, "SMTP", Session if port == 587 else prohibited)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    setup = ["connect"] if port == 465 else ["connect", "starttls"]
    if decision == "deny":
        # The denial crosses the worker thread unchanged, never as a transport result.
        with pytest.raises(_Refused):
            asyncio.run(send(dest, "test", admit=admit))
        assert events == [*setup, "login", "admit", "close"]
    else:
        result = asyncio.run(send(dest, "test", admit=admit))
        assert (result.status, result.reason_code) == ("SENT", "ACCEPTED")
        assert events == [*setup, "login", "admit", "send", "close"]


@pytest.mark.parametrize("port", [465, 587])
def test_final_admission_skipped_when_login_fails(monkeypatch, port):
    calls = []

    class Session:
        def __init__(self, *_args, **_kwargs):
            pass

        def starttls(self, *, context):
            pass

        def login(self, *_args):
            raise smtplib.SMTPAuthenticationError(535, b"synthetic-password")

        def send_message(self, *_args, **_kwargs):
            pytest.fail("no DATA after a failed login")

        def close(self):
            pass

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session)
    monkeypatch.setattr(smtplib, "SMTP", Session)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    result = asyncio.run(send(dest, "test", admit=lambda: calls.append("admit")))
    assert (result.status, result.reason_code) == ("FAILED", "AUTH_FAILED")
    assert calls == []


@pytest.mark.parametrize(
    ("stage", "code", "expected", "reason"),
    [
        ("login", 454, "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        ("login", 535, "FAILED", "AUTH_FAILED"),
        ("rcpt", 450, "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        ("rcpt", 550, "FAILED", "RECIPIENT_REJECTED"),
        ("partial", 450, "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        ("partial", 550, "FAILED", "RECIPIENT_REJECTED"),
        ("malformed", 450, "FAILED", "RECIPIENT_REJECTED"),
    ],
)
@pytest.mark.parametrize("port", [465, 587])
def test_explicit_temporary_refusal_retries_and_permanent_stops(
    monkeypatch, caplog, stage, code, expected, reason, port
):
    # F17: 454 at login and 450 at RCPT are definitely unaccepted, temporary refusals.
    events = []
    reply = (code, b"private@example.org")

    class Session:
        def __init__(self, *_args, **_kwargs):
            events.append("connect")

        def starttls(self, *, context):
            events.append("starttls")

        def login(self, *_args):
            events.append("login")
            if stage == "login":
                raise smtplib.SMTPAuthenticationError(code, b"synthetic-password")

        def send_message(self, *_args, **_kwargs):
            events.append("send")
            if stage == "rcpt":
                raise smtplib.SMTPRecipientsRefused({_FIELDS["recipient"]: reply})
            if stage == "malformed":
                raise smtplib.SMTPRecipientsRefused({_FIELDS["recipient"]: str(code)})
            return {_FIELDS["recipient"]: reply}

        def close(self):
            events.append("close")

    def prohibited(*args, **kwargs):
        pytest.fail("unexpected SMTP transport")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session if port == 465 else prohibited)
    monkeypatch.setattr(smtplib, "SMTP", Session if port == 587 else prohibited)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    admitted = []
    result = asyncio.run(send(dest, "test", admit=lambda: admitted.append("admit")))
    assert (result.status, result.reason_code) == (expected, reason)
    assert events[-1] == "close"
    assert events.count("send") == (0 if stage == "login" else 1)
    assert admitted == ([] if stage == "login" else ["admit"])
    for secret in ("private@example.org", "synthetic-password"):
        assert secret not in caplog.text + repr(result) + repr(dest)


@pytest.mark.parametrize(
    ("code", "expected", "reason"),
    [
        (-1, "UNKNOWN", "TRANSPORT_ERROR"),
        (250, "UNKNOWN", "TRANSPORT_ERROR"),
        (354, "UNKNOWN", "TRANSPORT_ERROR"),
        (600, "UNKNOWN", "TRANSPORT_ERROR"),
        (True, "UNKNOWN", "TRANSPORT_ERROR"),
        (451, "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        (554, "FAILED", "REMOTE_REJECTED"),
    ],
)
@pytest.mark.parametrize("port", [465, 587])
def test_malformed_data_reply_stays_unknown_without_resend(
    monkeypatch, caplog, code, expected, reason, port
):
    # F17: smtplib raises SMTPDataError(-1, ...) for a malformed reply after DATA.
    # Only an explicit 4yz/5yz proves refusal; anything else may already be accepted.
    events = []

    class Session:
        def __init__(self, *_args, **_kwargs):
            pass

        def starttls(self, *, context):
            pass

        def login(self, *_args):
            events.append("login")

        def send_message(self, *_args, **_kwargs):
            events.append("send")
            raise smtplib.SMTPDataError(code, b"private@example.org")

        def close(self):
            events.append("close")

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session)
    monkeypatch.setattr(smtplib, "SMTP", Session)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    result = asyncio.run(send(dest, "test"))
    assert (result.status, result.reason_code) == (expected, reason)
    assert events == ["login", "send", "close"]
    for secret in ("private@example.org", "synthetic-password"):
        assert secret not in caplog.text + repr(result) + repr(dest)


@pytest.mark.parametrize("port", [465, 587])
def test_timeout_during_login_retries_but_after_data_stays_unknown(monkeypatch, port):
    stage = {"value": "login"}

    class Session:
        def __init__(self, *_args, **_kwargs):
            pass

        def starttls(self, *, context):
            pass

        def login(self, *_args):
            if stage["value"] == "login":
                raise TimeoutError("private@example.org")

        def send_message(self, *_args, **_kwargs):
            raise TimeoutError("private@example.org")

        def close(self):
            pass

    monkeypatch.setattr(smtplib, "SMTP_SSL", Session)
    monkeypatch.setattr(smtplib, "SMTP", Session)
    dest = verified(monkeypatch, "EMAIL", port=port, **_FIELDS)
    before = asyncio.run(send(dest, "test"))
    assert (before.status, before.reason_code) == ("RETRY_WAIT", "CONNECT_FAILED")
    stage["value"] = "data"
    after = asyncio.run(send(dest, "test"))
    assert (after.status, after.reason_code) == ("UNKNOWN", "TIMEOUT")
