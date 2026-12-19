"""Second-batch chat routes. No credential store, bot or server is contacted."""

import asyncio
import json
import logging

import httpx
import pytest
from tests.unit.external_transport_fixture import VARIABLE, capture, configuration, verified

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports.registry import send

_TELEGRAM = {"token": "123456:private-token", "chat_id": -100000010}
_DISCORD = {"webhook_id": "987654321", "token": "private-token"}
_DESTINATIONS = {"TELEGRAM": _TELEGRAM, "DISCORD": _DISCORD}
_RECIPIENT_KEY = {"TELEGRAM": "chat_id", "DISCORD": "webhook_id"}
_MESSAGE = "模拟交易 · 仅提醒，不会自动下单"


def _success(channel):
    if channel == "TELEGRAM":
        return {"ok": True, "result": {"message_id": 7, "chat": {"id": -100000010}}}
    return {"id": "12345", "webhook_id": "987654321"}


@pytest.mark.parametrize("channel", _DESTINATIONS)
@pytest.mark.parametrize(
    ("case", "status", "reason"),
    [
        ("success", "SENT", "ACCEPTED"),
        ("rate_limit", "RETRY_WAIT", "RATE_LIMITED"),
        ("bad_token", "FAILED", "AUTH_FAILED"),
        ("timeout", "UNKNOWN", "TIMEOUT"),
        ("wrong_receipt", "UNKNOWN", "INVALID_RESPONSE"),
        ("invalid", "UNKNOWN", "INVALID_RESPONSE"),
        ("redirect", "FAILED", "UNSAFE_REDIRECT"),
    ],
)
def test_chat_request_and_redacted_outcome(monkeypatch, caplog, channel, case, status, reason):
    caplog.set_level(logging.DEBUG)
    dest = verified(monkeypatch, channel, **_DESTINATIONS[channel])
    mismatch = _success(channel)
    if channel == "TELEGRAM":
        mismatch["result"]["chat"]["id"] = 4
    else:
        mismatch["webhook_id"] = "other"
    response = {
        "success": httpx.Response(200, json=_success(channel)),
        "rate_limit": httpx.Response(429, text="private-vendor"),
        "bad_token": httpx.Response(401, text="private-vendor"),
        "timeout": httpx.ReadTimeout("private-token"),
        "wrong_receipt": httpx.Response(200, json=mismatch),
        "invalid": httpx.Response(200, text="private-vendor"),
        "redirect": httpx.Response(307, headers={"Location": "https://invalid.example/"}),
    }[case]
    requests = capture(monkeypatch, response)
    result = asyncio.run(send(dest, _MESSAGE))
    assert (result.status, result.reason_code) == (status, reason)
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    if channel == "TELEGRAM":
        assert str(request.url) == "https://api.telegram.org/bot123456:private-token/sendMessage"
        assert json.loads(request.content) == {"chat_id": -100000010, "text": _MESSAGE}
    else:
        assert str(request.url) == (
            "https://discord.com/api/webhooks/987654321/private-token?wait=true"
        )
        assert json.loads(request.content) == {
            "content": _MESSAGE,
            "allowed_mentions": {"parse": []},
        }
    for private in ("private-token", "private-vendor", "987654321", "-100000010"):
        assert private not in caplog.text + repr(result) + repr(dest)


@pytest.mark.parametrize("channel", _DESTINATIONS)
@pytest.mark.parametrize("key", ["id", "token", "url"])
def test_fixed_routes_and_numeric_recipients(monkeypatch, channel, key):
    field = _RECIPIENT_KEY[channel] if key == "id" else key
    invalid = {**_DESTINATIONS[channel], field: "../redirect?token=bad"}
    monkeypatch.setenv(VARIABLE, json.dumps(invalid))
    assert resolve_destination(configuration(channel), "desk") is None


@pytest.mark.parametrize("channel", _DESTINATIONS)
def test_recipient_change_invalidates_old_binding(monkeypatch, channel):
    original = verified(monkeypatch, channel, **_DESTINATIONS[channel])
    fields = {**_DESTINATIONS[channel], _RECIPIENT_KEY[channel]: 123456789}
    rebound = verified(monkeypatch, channel, **fields)
    assert original.destination_revision == rebound.destination_revision
    assert original.destination_id != rebound.destination_id


@pytest.mark.parametrize("channel", _DESTINATIONS)
def test_removed_credential_stops_only_one_recipient(monkeypatch, channel):
    # Two saved aliases use independent references on the same channel.
    target = configuration(channel).destinations["desk"]
    other = target.model_copy(update={"credential_ref": "notifications/other"})
    config = NotificationConfiguration(
        external_enabled=True,
        destinations={
            "desk": target,
            "other": other,
        },
    )
    fields = {**_DESTINATIONS[channel], _RECIPIENT_KEY[channel]: 34567890}
    monkeypatch.setenv(VARIABLE, json.dumps(fields))
    monkeypatch.setenv("TPM_NOTIFICATION_OTHER", json.dumps(_DESTINATIONS[channel]))
    assert resolve_destination(config, "desk") is not None
    monkeypatch.delenv(VARIABLE)
    sent = capture(monkeypatch, httpx.Response(200, json=_success(channel)))
    assert resolve_destination(config, "desk") is None
    destination = resolve_destination(config, "other")
    assert destination is not None
    assert asyncio.run(send(destination, _MESSAGE)).status == "SENT"
    assert len(sent) == 1


@pytest.mark.parametrize(("code", "status"), [(429, "RETRY_WAIT"), (403, "FAILED")])
def test_telegram_rejection_inside_success_envelope(monkeypatch, code, status):
    dest = verified(monkeypatch, "TELEGRAM", **_TELEGRAM)
    capture(monkeypatch, httpx.Response(200, json={"ok": False, "error_code": code}))
    assert asyncio.run(send(dest, _MESSAGE)).status == status


def test_discord_does_not_accept_a_business_error_or_missing_receipt(monkeypatch):
    dest = verified(monkeypatch, "DISCORD", **_DISCORD)
    capture(monkeypatch, httpx.Response(200, json={"code": 10015, "message": "unknown"}))
    assert asyncio.run(send(dest, _MESSAGE)).status == "FAILED"
    capture(monkeypatch, httpx.Response(204))
    assert asyncio.run(send(dest, _MESSAGE)).status == "UNKNOWN"
