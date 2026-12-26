"""Vendor business codes and independently frozen signatures for three bot channels."""

import asyncio
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from tests.unit.external_transport_fixture import VARIABLE, capture, configuration, verified

from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports import bots
from trade_plan_monitor.notifications.transports.registry import send

_SAMPLES = json.loads(
    (Path(__file__).parents[1] / "fixtures/notifications/bots.json").read_text("utf8")
)


@pytest.mark.parametrize("channel", _SAMPLES)
@pytest.mark.parametrize(
    ("case", "status"),
    [
        ("success", "SENT"),
        ("rejected", "FAILED"),
        ("malformed", "UNKNOWN"),
        ("timeout", "UNKNOWN"),
    ],
)
def test_vendor_result_and_signature(monkeypatch, caplog, channel, case, status):
    caplog.set_level(logging.DEBUG)
    fixture = _SAMPLES[channel]
    monkeypatch.setattr(bots, "time", SimpleNamespace(time=lambda: 1785400000))
    fields = {} if channel == "WECOM" else {"secret": "synthetic-sign"}
    dest = verified(monkeypatch, channel, token="synthetic-bot", **fields)
    reply = (
        httpx.ReadTimeout(fixture[case])
        if case == "timeout"
        else httpx.Response(200, json=fixture[case])
    )
    sent = capture(monkeypatch, reply)
    result = asyncio.run(send(dest, "test"))
    assert result.status == status
    assert len(sent) == 1
    url = sent[0].url
    assert (url.scheme, url.host, url.path) == ("https", fixture["host"], fixture["path"])
    body = json.loads(sent[0].content)
    if channel == "FEISHU":
        assert not url.query
        assert body == {
            "msg_type": "text",
            "content": {"text": "test"},
            "timestamp": fixture["timestamp"],
            "sign": fixture["signature"],
        }
    else:
        assert body == {"msgtype": "text", "text": {"content": "test"}}
        if channel == "DINGTALK":
            assert dict(url.params) == {
                "access_token": "synthetic-bot",
                "timestamp": fixture["timestamp"],
                "sign": fixture["signature"],
            }
        else:
            assert dict(url.params) == {"key": "synthetic-bot"}
    for secret in ("synthetic-bot", "synthetic-sign", "private-marker"):
        assert secret not in caplog.text + repr(result) + repr(dest)


@pytest.mark.parametrize("channel", _SAMPLES)
@pytest.mark.parametrize("token", ["", "../evil", "token?x=y", "https://ew.example/hook"])
def test_vendor_rejects_endpoint_injection(monkeypatch, channel, token):
    monkeypatch.setenv(VARIABLE, json.dumps({"token": token}))
    assert resolve_destination(configuration(channel), "desk") is None


@pytest.mark.parametrize("body", [b"", b"OK", b"[]", pytest.param(b"x" * 65_537, id="oversized")])
def test_invalid_vendor_reply_never_counts_as_acceptance(monkeypatch, body):
    destination = verified(monkeypatch, "FEISHU", token="bot")
    capture(monkeypatch, httpx.Response(200, content=body))
    assert asyncio.run(send(destination, "test")).status == "UNKNOWN"


def test_dual_feishu_status_cannot_hide_rejection(monkeypatch):
    destination = verified(monkeypatch, "FEISHU", token="bot")
    capture(monkeypatch, httpx.Response(200, json={"code": 0, "StatusCode": 1}))
    assert asyncio.run(send(destination, "test")).status == "FAILED"
    capture(monkeypatch, httpx.Response(200, content=b'{"code":1,"code":0}'))
    assert asyncio.run(send(destination, "test")).status == "UNKNOWN"
