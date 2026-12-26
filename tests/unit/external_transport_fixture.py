"""Offline notification credentials and a local capture in place of the HTTP transport."""

import json

import httpcore
import httpx

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.target_secrets import resolve_destination

VARIABLE = "TPM_NOTIFICATION_DESK"


def configuration(channel="WEBHOOK", **options):
    if channel == "WEBHOOK":
        options.setdefault("allowlisted_hosts", ["alerts.example.org"])
    return NotificationConfiguration.model_validate(
        {
            "external_enabled": True,
            "destinations": {
                "desk": {
                    "destination_id": "group-1",
                    "destination_revision": 2,
                    "credential_ref": "notifications/desk",
                    "channel": channel,
                    **options,
                }
            },
        }
    )


def verified(monkeypatch, channel, **fields):
    monkeypatch.setenv(VARIABLE, json.dumps(fields))
    result = resolve_destination(configuration(channel), "desk")
    assert result is not None
    return result


def capture(monkeypatch, response):
    requests = []

    def handle(request):
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    def transport(**kwargs):
        assert kwargs == {"trust_env": False, "retries": 0}
        return httpx.MockTransport(handle)

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", transport)
    return requests


class _RecordingStream(httpcore.AsyncMockStream):
    def __init__(self, buffer, written):
        super().__init__(buffer)
        self._written = written

    async def write(self, buffer, timeout=None):
        self._written.append(bytes(buffer))


class _RecordingBackend(httpcore.AsyncMockBackend):
    """In-memory network: the real httpx/httpcore stack runs, no socket is opened."""

    def __init__(self, reply, written, hosts):
        super().__init__([reply])
        self._written = written
        self._hosts = hosts

    async def connect_tcp(self, host, port, *args, **kwargs):
        self._hosts.append((host, port))
        return _RecordingStream(list(self._buffer), self._written)


def raw_reply(status, reason, headers):
    lines = [f"HTTP/1.1 {status} {reason}", *(f"{k}: {v}" for k, v in headers), ""]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def real_transport(monkeypatch, reply):
    """Keep the real AsyncHTTPTransport and only swap its network backend."""
    written, hosts = [], []
    real = httpx.AsyncHTTPTransport

    def transport(**kwargs):
        assert kwargs == {"trust_env": False, "retries": 0}
        built = real(**kwargs)
        built._pool._network_backend = _RecordingBackend(reply, written, hosts)
        return built

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", transport)
    return written, hosts, real
