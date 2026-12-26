"""Real SQLite, an adjustable process identity and an entirely local transport."""

import json
from uuid import uuid4

import pytest
from external_fixture import NOW, append_event, save_target

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.external_admission import ExternalAdmission
from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.notifications.transports import ACCEPTED
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.external_delivery_repository import ExternalStore
from trade_plan_monitor.web.notification_service import NotificationService


class Scenario:
    def __init__(self, sessions, monkeypatch):
        self.store = ExternalStore(sessions)
        self.monkeypatch = monkeypatch
        self.now = NOW
        self.generation = uuid4()
        self.allowed = True
        self.calls = []
        self.result = ACCEPTED
        self.config = NotificationConfiguration.model_validate(
            {
                "external_enabled": True,
                "destinations": {
                    alias: {
                        "channel": "WEBHOOK",
                        "destination_id": alias,
                        "destination_revision": 1,
                        "credential_ref": f"notifications/{alias}",
                        "allowlisted_hosts": ["alerts.example.org"],
                    }
                    for alias in ("desk", "home")
                },
            }
        )
        self.point("desk", "private-a")
        self.point("home", "private-c")
        self.restart()

    def point(self, alias, address):
        self.monkeypatch.setenv(
            "TPM_NOTIFICATION_" + alias.upper(),
            json.dumps(
                {
                    "url": "https://alerts.example.org/" + address,
                }
            ),
        )

    def toggle(self, enabled):
        self.config = self.config.model_copy(update={"external_enabled": enabled})

    def restart(self):
        self.generation = uuid4()
        gate = ExternalAdmission(
            self.store,
            configuration=lambda: self.config,
            clock=lambda: self.now,
            admission=lambda event, now: self.allowed,
            generation=lambda: self.generation,
        )
        self.service = NotificationService(gate, transport=self.send)
        self.worker = self.service.worker

    async def send(self, destination, body):
        self.calls.append((destination.alias, destination.credentials["url"], body))
        return self.result

    def subscribe(self, alias="desk", **kwargs):
        dest = resolve_destination(self.config, alias)
        assert dest is not None
        return save_target(
            self.store,
            alias=alias,
            destination_id=dest.destination_id,
            credential_ref=dest.credential_ref,
            **kwargs,
        )

    def enqueue(self, side="BUY"):
        target = self.subscribe()
        event = append_event(self.store.sessions, side, now=self.now)
        self.store.scan(target, self.now)
        [item] = self.store.deliveries(str(event.event_id))
        return item


@pytest.fixture
def case(tmp_path, monkeypatch):
    engine = create_sqlite_engine(tmp_path / "external.sqlite")
    upgrade_database(engine)
    try:
        yield Scenario(create_session_factory(engine), monkeypatch)
    finally:
        engine.dispose()
