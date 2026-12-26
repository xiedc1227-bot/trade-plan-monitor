"""V17 batch two. End-to-end signed-off subscriptions with simulated HTTP only."""

import asyncio
import json

import httpx
import pytest
from external_fixture import append_event
from notification_fixture import case as case
from test_notification_targets import HISTORY, TARGETS, local, write

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.transports import registry


@pytest.mark.parametrize("missing", ["TELEGRAM", "DISCORD"])
def test_chat_credentials_removed_after_enqueue_are_isolated(case, missing, monkeypatch, caplog):
    destinations = {
        "telegram": {"token": "13579:private-token", "chat_id": -100000010},
        "discord": {"webhook_id": "987654321", "token": "private-token"},
    }
    case.config = NotificationConfiguration.model_validate(
        {
            "external_enabled": True,
            "destinations": {
                alias: {
                    "channel": alias.upper(),
                    "destination_id": alias,
                    "destination_revision": 1,
                    "credential_ref": "notifications/" + alias,
                }
                for alias in destinations
            },
        }
    )
    for alias, fields in destinations.items():
        monkeypatch.setenv("TPM_NOTIFICATION_" + alias.upper(), json.dumps(fields))
    requests = []

    def receive(request: httpx.Request):
        requests.append(request)
        if request.url.host == "api.telegram.org":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": {"message_id": 7, "chat": {"id": -100000010}},
                },
            )
        assert request.url.host == "discord.com"
        return httpx.Response(200, json={"id": "7", "webhook_id": "987654321"})

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **_: httpx.MockTransport(receive))
    case.worker._send = registry.send
    with local(case, version=2) as client:
        listed = client.get(TARGETS).json()["destinations"]
        assert len(listed) == 2
        for draft in listed:
            write(
                client, TARGETS, {**draft, "enabled": True, "symbols": [], "categories": ["RISK"]}
            )
        assert not requests
        event = append_event(case.store.sessions, "RISK_EXIT")
        due = case.worker.prepare()
        assert len(due) == 2
        monkeypatch.delenv("TPM_NOTIFICATION_" + missing)
        for job in due:
            asyncio.run(case.worker.dispatch(job))
        assert len(requests) == 1
        other = "DISCORD" if missing == "TELEGRAM" else "TELEGRAM"
        assert requests[0].url.host == ("discord.com" if other == "DISCORD" else "api.telegram.org")
        public = client.get(HISTORY, params={"eventId": str(event.event_id)})
        items = {row["channel"]: row for row in public.json()["items"]}
        assert items[missing]["status"] == "HOLD" and not items[missing]["attempts"]
        assert items[other]["status"] == "SENT" and len(items[other]["attempts"]) == 1
        body = str(json.loads(requests[0].content))
        assert str(event.event_id) in body and "模拟交易 · 仅提醒，不会自动下单" in body
        assert "private evidence" not in body
        for sensitive in ("987654321", "private-token", "-100000010", "notifications/"):
            assert sensitive not in public.text + caplog.text
