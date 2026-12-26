"""Resolve generic destinations locally and send exactly one bounded HTTPS request."""

import asyncio
import json
import logging

import httpx
import pytest
from pydantic import ValidationError
from tests.unit.external_transport_fixture import VARIABLE, capture, configuration, verified

from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports.registry import send

_URL = "https://alerts.example.org/private-route"


@pytest.mark.parametrize(
    "url",
    [
        "https://alerts.example.org.evil.invalid/private-route",
        "https://sub.alerts.example.org/private-route",
        "https://user:password@alerts.example.org/private-route",
        _URL + "?key=private",
        _URL + "#private",
        _URL.replace("https:", "http:"),
        "https://alerts.example.org/" + "x" * 2048,
    ],
)
def test_unsafe_or_unlisted_endpoint_is_unresolvable(monkeypatch, caplog, url):
    config = configuration()
    monkeypatch.setenv(VARIABLE, json.dumps({"url": url}))
    assert resolve_destination(config, "desk") is None
    assert url not in caplog.text + repr(config) + config.model_dump_json()


@pytest.mark.parametrize(
    "invalid",
    [
        {"allowlisted_hosts": ["*.example.org"]},
        {"allowlisted_hosts": []},
        {"channel": "EMAIL", "allowlisted_hosts": ["alerts.example.org"]},
        {"token": "private-route"},
        {"secret": "private-route"},
        {"allow_redirects": True},
    ],
)
def test_configuration_boundaries(invalid):
    with pytest.raises(ValidationError) as exc:
        configuration(**invalid)
    assert "private-route" not in str(exc.value) + exc.value.json()


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        "[]",
        "{",
        '{"url": "x", "url": "https://alerts.example.org"}',
        '{"url": "https://alerts.example.org", "secret": "private-route"}',
        '{"url": "https://alerts.example.org", "allow_redirects": true}',
    ],
)
def test_invalid_private_data_is_local_failure(monkeypatch, raw):
    monkeypatch.setenv(VARIABLE, raw)
    assert resolve_destination(configuration(), "desk") is None


def test_immutable_snapshot_binds_actual_recipient_without_leaking_it(monkeypatch):
    config = configuration()
    first = verified(monkeypatch, "WEBHOOK", url=_URL)
    assert first.destination_revision == 2
    assert len(first.destination_id) == 64
    assert _URL not in repr(first)
    assert resolve_destination(config, "other") is None
    assert (
        resolve_destination(config.model_copy(update={"external_enabled": False}), "desk") == first
    )
    with pytest.raises(TypeError):
        first.credentials["url"] = "other"
    second = verified(monkeypatch, "WEBHOOK", url=_URL + "-new-recipient")
    assert first.destination_id != second.destination_id
    requests = capture(monkeypatch, httpx.Response(204))
    result = asyncio.run(send(first, "synthetic"))
    assert result.status == "SENT" and len(requests) == 1
    assert str(requests[0].url) == _URL
    assert json.loads(requests[0].content) == {"text": "synthetic"}
    monkeypatch.delenv(VARIABLE)
    assert resolve_destination(config, "desk") is None


@pytest.mark.parametrize(
    ("response", "status", "reason"),
    [
        (httpx.Response(202), "SENT", "ACCEPTED"),
        (httpx.Response(307, headers={"Location": _URL}), "FAILED", "UNSAFE_REDIRECT"),
        (httpx.Response(400, text=_URL), "FAILED", "REMOTE_REJECTED"),
        (httpx.Response(401), "FAILED", "AUTH_FAILED"),
        (httpx.Response(429), "RETRY_WAIT", "RATE_LIMITED"),
        (httpx.Response(503), "RETRY_WAIT", "TEMPORARILY_UNAVAILABLE"),
        (httpx.Response(504), "UNKNOWN", "TRANSPORT_ERROR"),
        (httpx.ConnectError(_URL), "RETRY_WAIT", "CONNECT_FAILED"),
        (httpx.ReadTimeout(_URL), "UNKNOWN", "TIMEOUT"),
        (httpx.WriteError(_URL), "UNKNOWN", "TRANSPORT_ERROR"),
    ],
)
def test_execute_once_no_redirect_or_address_in_logs(monkeypatch, caplog, response, status, reason):
    caplog.set_level(logging.DEBUG)
    destination = verified(monkeypatch, "WEBHOOK", url=_URL)
    requests = capture(monkeypatch, response)
    result = asyncio.run(send(destination, "test"))
    assert len(requests) == 1
    assert (result.status, result.reason_code) == (status, reason)
    assert "private-route" not in repr(result) + caplog.text
