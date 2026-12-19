"""Exercise the stock detail HTTP route with a temporary, committed event ledger."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from tests.integration.test_persistent_monitor_read_service import _NOW, _seed_plan, _setup

from trade_plan_monitor.state.database import create_session_factory
from trade_plan_monitor.state.events import MonitorEventDraft, MonitorEventPayload, MonitorEventType
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService

SYMBOL = "003043.SZ"
PATH = f"/api/v1/symbols/{SYMBOL}/events"
START = _NOW.replace(hour=0, minute=0, second=0)
OLD = START - timedelta(days=8)


@pytest.fixture
def history(tmp_path):
    engine, work, reader, _ = _setup(tmp_path)
    try:
        _seed_plan(work, active=True)
        service = RuntimeStatusReadService(
            create_session_factory(engine), lambda: None, clock=lambda: _NOW,
            legacy_read_service=reader,
        )
        app = create_app(read_service=service, monitor_contract_version=2)
        yield TestClient(app), work, engine
    finally:
        engine.dispose()


def _query(client, start=START, end=_NOW, *, offset=0, limit=100):
    return client.get(PATH, params={
        "startAt": start.isoformat(), "endAt": end.isoformat(), "offset": offset, "limit": limit,
    })


def _snapshot(when, symbol=SYMBOL):
    return MonitorEventDraft(
        event_id=uuid4(), event_type=MonitorEventType.SYMBOL_SNAPSHOT_UPDATED,
        aggregate_id=symbol, occurred_at=when,
        payload=MonitorEventPayload(entity_id=symbol, symbol=symbol, result_hash="a" * 64),
    )


def test_activation_only_day_is_empty_despite_expired_global_replay(history):
    client, work, engine = history
    with work() as uow:
        uow.events.append(_snapshot(OLD, "600000.SH"))
        activation = uow.events.append(MonitorEventDraft(
            event_id=uuid4(), event_type=MonitorEventType.PLAN_ACTIVATED,
            aggregate_id=SYMBOL, occurred_at=_NOW,
            payload=MonitorEventPayload(entity_id="reviewed-v1", symbol=SYMBOL, revision=1),
        ))
        uow.commit()
    writes = []

    @event.listens_for(engine, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE", "REPLACE"}:
            writes.append(statement)

    response = _query(client)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [], "total": 0, "offset": 0, "limit": 100,
        "startAt": START.isoformat(), "endAt": _NOW.isoformat(),
    }
    with work() as uow:
        assert uow.events.current_sequence() == activation.sequence
        assert uow.events.replay_page_after(0).requires_snapshot
    assert writes == []


def test_history_includes_old_and_current_events_by_sequence_and_payload_symbol(history):
    client, work, _ = history
    alert_id = uuid4()
    with work() as uow:
        old = uow.events.append(_snapshot(OLD))
        uow.events.append(_snapshot(START, "600000.SH"))
        uow.events.append(_snapshot(START - timedelta(microseconds=1)))
        last = uow.events.append(_snapshot(_NOW))
        first = uow.events.append(MonitorEventDraft(
            event_id=uuid4(), event_type=MonitorEventType.SYMBOL_HEALTH_UPDATED,
            aggregate_id=SYMBOL, occurred_at=START,
            payload=MonitorEventPayload(entity_id=SYMBOL, symbol=SYMBOL, revision=1, status="LIVE"),
        ))
        for kind, identity, revision in (
            (MonitorEventType.ALERT_CREATED, alert_id, 0),
            (MonitorEventType.ALERT_ACKNOWLEDGED, uuid4(), 1),
        ):
            uow.events.append(MonitorEventDraft(
                event_id=identity, event_type=kind, aggregate_id=str(alert_id),
                occurred_at=START + timedelta(microseconds=1),
                payload=MonitorEventPayload(entity_id=str(alert_id), symbol=SYMBOL,
                                            revision=revision),
            ))
        uow.events.append(_snapshot(_NOW + timedelta(microseconds=1)))
        uow.commit()
    earlier = _query(client, OLD, OLD)
    assert earlier.status_code == 200, earlier.text
    assert [row["sequence"] for row in earlier.json()["items"]] == [old.sequence]
    page = _query(client, limit=2).json()
    assert page["total"] == 4
    assert [(row["eventType"], row["sequence"]) for row in page["items"]] == [
        ("DECISION", last.sequence), ("HEALTH", first.sequence),
    ]
    assert page["items"][0]["resultHash"] == "a" * 64
    alerts = _query(client, offset=2, limit=2).json()
    assert alerts["total"] == 4
    assert [row["eventType"] for row in alerts["items"]] == ["ALERT", "ALERT"]
    assert alerts["items"][0]["eventId"] == str(alert_id)
    assert _query(client, offset=4).json()["items"] == []


def test_history_limit_applies_to_matching_rows_across_pages(history):
    client, work, engine = history
    with work() as uow:
        uow.events.append(_snapshot(START, "600000.SH"))
        seed = uow.events.append(_snapshot(START))
        uow.commit()
    # Populate a full retained history without 9,999 separate writer transactions.
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO monitor_event
                (id, sequence, event_type, schema_version, aggregate_id, payload_json, occurred_at)
            SELECT :identity, :sequence, event_type, schema_version, aggregate_id,
                   payload_json, occurred_at
            FROM monitor_event WHERE sequence = :seed
        """), [
            {"identity": str(uuid4()), "sequence": seed.sequence + i, "seed": seed.sequence}
            for i in range(1, 10_000)
        ])
        connection.execute(text("UPDATE monitor_sequence SET last_sequence = :last"),
                           {"last": seed.sequence + 9_999})
    page = _query(client, offset=9_999, limit=100)
    assert page.status_code == 200
    assert page.json()["total"] == 10_000
    assert [row["sequence"] for row in page.json()["items"]] == [seed.sequence + 9_999]
    with work() as uow:
        uow.events.append(_snapshot(START))
        uow.commit()
    assert _query(client).status_code == 503


@pytest.mark.parametrize("damage", [
    "UPDATE monitor_event SET payload_json = '{}' WHERE event_type='symbol.snapshot.updated'",
    "UPDATE monitor_event SET payload_json = 'not-json' WHERE event_type='symbol.snapshot.updated'",
    "UPDATE monitor_sequence SET last_sequence = 0",
])
def test_unreadable_ledger_still_returns_a_sanitized_503(history, damage):
    client, work, engine = history
    with work() as uow:
        uow.events.append(_snapshot(START))
        uow.commit()
    with engine.begin() as connection:
        connection.execute(text(damage))
    response = _query(client)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "monitor_event" not in response.text
