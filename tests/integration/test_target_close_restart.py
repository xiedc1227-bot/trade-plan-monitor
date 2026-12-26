"""A failed single-target close must survive a crash, not only an orderly stop.

Each restart below uses a new SQLite engine, a new session factory, a new store and
a new worker. Nothing in memory crosses the simulated process boundary.
"""

import asyncio
import json
from datetime import timedelta

import pytest
from external_fixture import append_event
from notification_fixture import Scenario
from sqlalchemy import select, text

from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.models import AuditLog


class Process:
    """One simulated process: its own engine and SQLite connections."""

    def __init__(self, path, monkeypatch, engines):
        self.path = path
        self.monkeypatch = monkeypatch
        self.engines = engines

    def boot(self, previous=None) -> Scenario:
        engine = create_sqlite_engine(self.path)
        upgrade_database(engine)
        self.engines.append(engine)
        # Default configuration: global external switch on, both aliases present.
        case = Scenario(create_session_factory(engine), self.monkeypatch)
        case.engine = engine
        if previous is not None:
            case.now = previous.now
        return case

    def crash(self, case: Scenario) -> None:
        # No ``stop``: the process dies and every connection with it.
        case.engine.dispose()


@pytest.fixture
def process(tmp_path, monkeypatch):
    engines = []
    try:
        yield Process(tmp_path / "external.sqlite", monkeypatch, engines)
    finally:
        for engine in engines:
            engine.dispose()


def _fail_target_close(sessions):
    # A real SQLite writer failure on the deactivation of any target.
    with sessions.begin() as session:
        session.execute(
            text(
                "CREATE TRIGGER fail_target_close BEFORE UPDATE OF active"
                " ON notification_targets WHEN OLD.active = 1 AND NEW.active = 0"
                " BEGIN SELECT RAISE(ABORT, 'injected close failure'); END"
            )
        )


def _restore_target_close(sessions):
    with sessions.begin() as session:
        session.execute(text("DROP TRIGGER fail_target_close"))


def send(case, item):
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


def _crash_after_one_failed_close(process):
    """Remove ``desk``. Its only close write fails once. Append, then die before stop."""
    case = process.boot()
    item = case.enqueue()
    home = case.subscribe("home")
    before = case.store.target(item.target_id)
    original = case.config
    _fail_target_close(case.store.sessions)
    case.config = original.model_copy(
        update={"destinations": {"home": original.destinations["home"]}}
    )
    assert not case.worker.prepare()
    assert case.store.target(item.target_id) == before
    _restore_target_close(case.store.sessions)
    during = append_event(case.store.sessions, now=case.now)
    process.crash(case)
    return case, item, home, before, during


def test_failed_close_intent_is_durable_and_holds_no_recipient(process):
    case, item, _, before, _ = _crash_after_one_failed_close(process)
    reopened = process.boot(case)
    with reopened.store.sessions() as session:
        [intent] = session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "EXTERNAL_TARGET_CLOSE")
        ).all()
    assert intent.entity_id == item.target_id
    assert json.loads(intent.details_json) == {"revision": before.revision}
    stored = intent.details_json + intent.action + intent.entity_id
    assert "private" not in stored and "alerts.example.org" not in stored
    assert "desk" not in stored and "notifications/" not in stored
    assert reopened.store.pending_closes() == {item.target_id: before.revision}


def test_crash_after_failed_close_never_replays_pending_or_close_interval_events(process):
    case, item, home, before, during = _crash_after_one_failed_close(process)

    # Alias restored, new process, new connections, 31 seconds later.
    case = process.boot(case)
    case.now += timedelta(seconds=31)
    due = case.worker.prepare()
    # Only the unaffected target receives the close-interval event.
    assert [(d.target_id, d.event_id) for d in due] == [(home.target_id, str(during.event_id))]
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    assert all(d.target_id != item.target_id for d in case.store.deliveries(str(during.event_id)))
    desk = case.store.target(item.target_id)
    assert desk.active and desk.revision > before.revision
    # The completed close retired the intent by advancing the revision.
    assert case.store.pending_closes() == {}
    assert send(case, due[0]).status == "SENT"
    assert [call[0] for call in case.calls] == ["home"]

    fresh = append_event(case.store.sessions, "RISK_EXIT", now=case.now)
    mine = [d for d in case.worker.prepare() if d.target_id == item.target_id]
    assert [d.event_id for d in mine] == [str(fresh.event_id)]
    assert send(case, mine[0]).status == "SENT"
    sent = [call for call in case.calls if call[0] == "desk"]
    assert len(sent) == 1 and str(fresh.event_id) in sent[0][2]
    assert item.event_id not in sent[0][2] and str(during.event_id) not in sent[0][2]
    assert sum(item.event_id in call[2] for call in case.calls) == 0
    assert sum(str(during.event_id) in call[2] for call in case.calls) == 1

    # Another crash and restart: nothing is closed or replayed again.
    revision = case.store.target(item.target_id).revision
    process.crash(case)
    case = process.boot(case)
    case.now += timedelta(seconds=31)
    assert all(d.target_id != item.target_id for d in case.worker.prepare())
    assert case.store.target(item.target_id).revision == revision
    assert case.store.target(item.target_id).active


def test_shutdown_of_a_fresh_process_finishes_an_inherited_close(process):
    case, item, home, before, during = _crash_after_one_failed_close(process)

    # The next process stops before it ever scans.
    case = process.boot(case)
    asyncio.run(case.worker.stop())
    closed = case.store.target(item.target_id)
    assert not closed.active and closed.revision == before.revision + 1
    assert case.store.target(home.target_id).active
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    process.crash(case)

    case = process.boot(case)
    case.now += timedelta(seconds=31)
    due = case.worker.prepare()
    assert [(d.target_id, d.event_id) for d in due] == [(home.target_id, str(during.event_id))]
    assert all(d.target_id != item.target_id for d in case.store.deliveries(str(during.event_id)))
    fresh = append_event(case.store.sessions, now=case.now)
    mine = [d for d in case.worker.prepare() if d.target_id == item.target_id]
    assert [d.event_id for d in mine] == [str(fresh.event_id)]
    assert send(case, mine[0]).status == "SENT"
    assert [call[0] for call in case.calls] == ["desk"]


def test_stale_close_intent_never_closes_a_newer_target_revision(process):
    case, item, home, before, during = _crash_after_one_failed_close(process)

    # Offline, the target is edited twice. Each edit is a new epoch that already
    # suppressed the old work and rebuilt the cursor at the highest sequence.
    case = process.boot(case)
    fields = dict(
        target_id=item.target_id,
        channel=before.channel,
        alias=before.alias,
        categories=before.categories,
        symbols=before.symbols,
        destination_id=before.destination_id,
        destination_revision=before.destination_revision,
        credential_ref=before.credential_ref,
        now=case.now,
    )
    paused = case.store.save(enabled=False, expected_revision=before.revision, **fields)
    edited = case.store.save(enabled=True, expected_revision=paused.revision, **fields)
    assert edited.active and edited.revision == before.revision + 2
    assert case.store.pending_closes() == {}
    process.crash(case)

    case = process.boot(case)
    case.now += timedelta(seconds=31)
    due = case.worker.prepare()
    assert [(d.target_id, d.event_id) for d in due] == [(home.target_id, str(during.event_id))]
    # Not closed and reopened: the stale revision intent is ignored.
    current = case.store.target(item.target_id)
    assert current.active and current.revision == edited.revision
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    fresh = append_event(case.store.sessions, now=case.now)
    mine = [d for d in case.worker.prepare() if d.target_id == item.target_id]
    assert [d.event_id for d in mine] == [str(fresh.event_id)]
    assert send(case, mine[0]).status == "SENT"
    assert case.store.target(item.target_id).revision == edited.revision
    sent = [call for call in case.calls if call[0] == "desk"]
    assert len(sent) == 1 and str(fresh.event_id) in sent[0][2]
