"""Real httpx/httpcore DEBUG traces must not reveal notification addresses (F16).

Only the network backend is replaced by an in-memory stream that answers 307 with a
``Location`` header echoing synthetic private route data.
"""

import asyncio
import logging

import httpx
import pytest
from tests.unit.external_transport_fixture import raw_reply, real_transport, verified

from trade_plan_monitor.notifications.transports.registry import send

_ECHO_TOKEN = "synthetic-echo-token"
_CHANNELS = {
    "WEBHOOK": (
        {"url": "https://alerts.example.org/private-route"},
        ("alerts.example.org", ["private-route"]),
    ),
    "FEISHU": (
        {"token": "synthetic-bot", "secret": "synthetic-sign"},
        ("open.feishu.cn", ["synthetic-bot", "synthetic-sign"]),
    ),
    "DINGTALK": (
        {"token": "synthetic-bot", "secret": "synthetic-sign"},
        ("oapi.dingtalk.com", ["synthetic-bot", "synthetic-sign"]),
    ),
    "WECOM": (
        {"token": "synthetic-bot"},
        ("qyapi.weixin.qq.com", ["synthetic-bot"]),
    ),
    "TELEGRAM": (
        {"token": "123456:private-token", "chat_id": -100000010},
        ("api.telegram.org", ["private-token", "-100000010"]),
    ),
    "DISCORD": (
        {"webhook_id": "987654321", "token": "private-token"},
        ("discord.com", ["private-token", "987654321"]),
    ),
}


def _echo(private):
    location = "https://echo.invalid/" + "/".join(private) + "?token=" + _ECHO_TOKEN
    reply = raw_reply(
        307,
        "Temporary Redirect",
        [("Location", location), ("Content-Length", "0")],
    )
    return location, reply


async def _direct_exchange(url):
    """An HTTP call outside the notification scope, through the same patched stack."""
    request = httpx.Request("POST", url, json={})
    async with httpx.AsyncHTTPTransport(trust_env=False, retries=0) as transport:
        response = await transport.handle_async_request(request)
        await response.aclose()
        return response.status_code


@pytest.mark.parametrize("channel", _CHANNELS)
def test_real_transport_debug_redirect_does_not_log_address(monkeypatch, caplog, channel):
    caplog.set_level(logging.DEBUG)
    fields, (host, private) = _CHANNELS[channel]
    destination = verified(monkeypatch, channel, **fields)
    location, reply = _echo(private)
    written, hosts, _ = real_transport(monkeypatch, reply)

    result = asyncio.run(send(destination, "test"))

    assert (result.status, result.reason_code) == ("FAILED", "UNSAFE_REDIRECT")
    assert hosts == [(host, 443)]
    head = written[0].split(b"\r\n", 1)[0].decode("ascii")
    method, target, _ = head.split(" ")
    assert method == "POST"
    full = f"https://{host}{target}"
    logged = caplog.text + "\n".join(r.getMessage() for r in caplog.records)
    for leak in (*private, _ECHO_TOKEN, location, "echo.invalid", target, full):
        assert leak not in logged
        assert leak not in repr(result)

    # The filter is scoped to the call: later low-level traces are still recorded.
    caplog.clear()
    assert asyncio.run(_direct_exchange("https://alerts.example.org/control-path")) == 307
    assert _ECHO_TOKEN in caplog.text
    assert any(r.name.startswith("httpcore.") for r in caplog.records)


def test_debug_trace_outside_notification_scope_is_reproducible(monkeypatch, caplog):
    """Control: without the notification scope the same trigger reaches the logs."""
    caplog.set_level(logging.DEBUG)
    location, reply = _echo(["private-route"])
    real_transport(monkeypatch, reply)
    assert asyncio.run(_direct_exchange("https://alerts.example.org/private-route")) == 307
    assert location in caplog.text
    assert logging.getLogger("httpcore.http11").getEffectiveLevel() == logging.DEBUG
