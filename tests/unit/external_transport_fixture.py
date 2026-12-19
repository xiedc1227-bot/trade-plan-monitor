"""Offline notification credentials and a local capture in place of the HTTP transport."""

import json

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
