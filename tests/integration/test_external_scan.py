"""V11/V12. Each recipient has an independent high-water mark over committed alerts."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from external_fixture import NOW, append_event, daily_payload, save_target
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from test_delivery_eligibility_storage import _explicit_fixture
from test_notification_delivery import _payload

from trade_plan_monitor.notifications.outbox import AlertOutbox
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.external_delivery_models import ExternalDelivery
from trade_plan_monitor.state.external_delivery_repository import ExternalConflict, ExternalStore
from trade_plan_monitor.state.models import AlertEvent
from trade_plan_monitor.state.research_models import ResearchDocument
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)


@pytest.fixture
def store(tmp_path):
    engine = create_sqlite_engine(tmp_path / "external.db")
    try:
        upgrade_database(engine)
        yield ExternalStore(create_session_factory(engine))
    finally:
        engine.dispose()


def test_per_target_matrix_uses_signal_and_symbol_over_multiple_pages(store):
    one = save_target(store, categories=("TRADE", "RISK"), symbols=("001234.SZ",))
    two = save_target(
        store, categories=("REMINDER", "RISK"), alias="other", destination_id="dest_b"
    )
    expected = [
        ("BUY", "001234.SZ", [one]),
        ("SELL", "001234.SZ", [one]),
        ("RISK_EXIT", "001234.SZ", [one, two]),
        ("REMINDER", "001234.SZ", [two]),
        ("RISK_EXIT", "601234.SH", [two]),
        ("BUY", "601234.SH", []),
    ]
    matrix = [
        (
            append_event(store.sessions, side, symbol=symbol, exception=side == "REMINDER"),
            [t.target_id for t in recipients],
        )
        for side, symbol, recipients in expected
    ]
    for target in one, two:
        for _ in range(3):
            store.scan(target, NOW, limit=2)
    for event, recipient_ids in matrix:
        assert [row.target_id for row in store.deliveries(event.event_id)] == recipient_ids
    assert [target.cursor for target in store.targets()] == [matrix[-1][0].sequence] * 2


def test_only_committed_events_are_visible(store):
    target = save_target(store)
    with store.sessions() as session:
        event = AlertOutbox(
            session, clock=lambda: NOW, id_factory=lambda: str(uuid4())
        ).enqueue_daily(daily_payload())
        assert store.scan(target, NOW) == 0
        session.rollback()
    assert store.scan(target, NOW) == 0 and store.event(event.event_id) is None
    assert store.target(target.target_id).cursor == 0


def test_restart_after_failure_between_cursor_and_jobs_rolls_back_both(store):
    target = save_target(store)
    event = append_event(store.sessions)
    with store.sessions.begin() as session:
        session.execute(
            text(
                "CREATE TRIGGER scan_fault BEFORE INSERT ON external_deliveries "
                "WHEN (SELECT cursor FROM notification_targets LIMIT 1) > 0 "
                "BEGIN SELECT RAISE(ABORT,'injected error'); END"
            )
        )
    with pytest.raises(IntegrityError):
        store.scan(target, NOW)
    with store.sessions.begin() as session:
        session.execute(text("DROP TRIGGER scan_fault"))
    restart = ExternalStore(store.sessions)
    assert restart.target(target.target_id).cursor == 0
    assert not restart.deliveries(event.event_id)
    assert restart.scan(target, NOW) == 1
    assert restart.scan(target, NOW) == 0
    assert len(store.deliveries(event.event_id)) == 1


def test_cursor_write_failure_cannot_lose_or_duplicate_work(store):
    target = save_target(store)
    event = append_event(store.sessions)
    with store.sessions.begin() as session:
        session.execute(
            text(
                "CREATE TRIGGER cursor_fault BEFORE UPDATE OF cursor ON notification_targets "
                "BEGIN SELECT RAISE(ABORT,'injected error'); END"
            )
        )
    with pytest.raises(IntegrityError):
        store.scan(target, NOW)
    assert not store.deliveries(event.event_id) and store.target(target.target_id).cursor == 0
    with store.sessions.begin() as session:
        session.execute(text("DROP TRIGGER cursor_fault"))
    restart = ExternalStore(store.sessions)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: restart.scan(target, NOW), range(4))) == 1
    assert len(store.deliveries(event.event_id)) == 1
    assert store.target(target.target_id).cursor == event.sequence


def test_start_disable_reenable_and_subscription_changes_skip_backlog(store):
    past = append_event(store.sessions)
    target = save_target(store)
    assert target.cursor == past.sequence and store.scan(target, NOW) == 0
    old = append_event(store.sessions)
    same = store.reconcile(target, NOW, active=True)
    assert ExternalStore(store.sessions).scan(same, NOW) == 1
    stopped = store.reconcile(same, NOW, active=False)
    assert store.deliveries(old.event_id)[0].status == "SUPPRESSED"
    offline = append_event(store.sessions)
    assert store.scan(stopped, NOW) == 0
    enabled = store.reconcile(stopped, NOW, active=True)
    assert enabled.cursor == offline.sequence and store.scan(enabled, NOW) == 0
    before_edit = append_event(store.sessions, "SELL")
    changed = save_target(
        store,
        target_id=enabled.target_id,
        expected_revision=enabled.revision,
        categories=("TRADE",),
    )
    assert changed.cursor == before_edit.sequence and store.scan(changed, NOW) == 0
    fresh = append_event(store.sessions, "SELL")
    assert store.scan(enabled, NOW) == 0 and store.scan(changed, NOW) == 1
    assert store.deliveries(fresh.event_id)[0].target_revision == changed.revision


@pytest.mark.parametrize("previous", ["PENDING", "HOLD", "CLAIMED", "RETRY_WAIT", "UNKNOWN"])
def test_rebind_blocks_backlog_and_old_attempts_on_an_unchanged_alias(store, previous):
    original = save_target(store)
    event = append_event(store.sessions)
    store.scan(original, NOW)
    (job,) = store.due(NOW)
    if previous == "HOLD":
        job = store.defer(job, NOW, "HOLD", "ADMISSION_DENIED")
    elif previous != "PENDING":
        job = store.claim(job, NOW)
        if previous != "CLAIMED":
            job = store.finish(store.start(job, NOW), NOW, previous, "UNAVAILABLE")
    assert job.status == previous
    pending = append_event(store.sessions)
    new = store.reconcile(original, NOW, active=True, destination_id="dest_b")
    restart = ExternalStore(store.sessions)
    assert new.alias == original.alias and new.cursor == pending.sequence
    (old,) = restart.deliveries(event.event_id)
    assert old.status == ("UNKNOWN" if previous == "UNKNOWN" else "SUPPRESSED")
    assert old.destination_id == "dest_a"
    with pytest.raises(ExternalConflict):
        restart.retry(old, NOW)
    assert restart.scan(new, NOW) == 0 and not restart.due(NOW + timedelta(days=1))
    append_event(store.sessions)
    assert restart.scan(new, NOW) == 1
    assert restart.due(NOW)[0].destination_id == "dest_b"


def test_native_and_explicit_legacy_alerts_obsolete_daily_and_unknown_are_skipped(store):
    target = save_target(store)
    with store.sessions.begin() as session:
        AlertOutbox(session, clock=lambda: NOW, id_factory=lambda: str(uuid4())).enqueue(
            _payload(1)
        )
    _explicit_fixture(store.sessions)
    for schema in ("daily-plan-alert-v1", "invalid", None):
        event = append_event(store.sessions)
        with store.sessions.begin() as session:
            row = session.get(AlertEvent, str(event.event_id))
            body = json.loads(row.payload_json)
            row.payload_json = json.dumps(body | {"payload_schema_version": schema})
    fresh = append_event(store.sessions)
    assert store.scan(target, NOW) == 1
    assert store.due(NOW)[0].event_id == str(fresh.event_id)
    assert store.target(target.target_id).cursor == fresh.sequence


def test_invalid_row_identity_does_not_block_next_event(store):
    target = save_target(store)
    bad = append_event(store.sessions)
    with store.sessions.begin() as session:
        row = session.get(AlertEvent, str(bad.event_id))
        row.message_text = "tampered"
    good = append_event(store.sessions)
    assert store.scan(target, NOW) == 1
    assert store.due(NOW)[0].event_id == str(good.event_id)


def test_research_and_non_outbox_activity_creates_no_job(store):
    target = save_target(store)
    body = {"symbol": "001234.SZ", "sectionA": "offline", "signal_type": "BUY"}
    with store.sessions.begin() as session:
        ResearchRepository(session).append_document(
            ResearchDocument(
                document_id="proposal",
                kind="PROPOSAL",
                symbol=body["symbol"],
                as_of=NOW.isoformat(),
                schema_version="v1",
                content_hash=content_hash(body),
                payload=canonical_json(body),
                created_at=NOW.isoformat(),
            )
        )
    assert store.scan(target, NOW) == 0
    with store.sessions() as session:
        assert session.scalar(select(ExternalDelivery)) is None


def test_replay_private_daily_alert_cannot_be_scanned_even_if_miswired(tmp_path):
    from tests.integration.test_monitor_loop_reminders import inputs
    from tests.unit.test_monitor_loop_input import frozen
    from tests.unit.test_monitor_loop_schedule import calendar

    from trade_plan_monitor.backtest.loop_session import LoopSession

    with LoopSession(tmp_path, frozen(), calendar()) as loop:
        replay = ExternalStore(loop.factory)
        target = save_target(replay)
        (event_id,) = loop.evaluate(inputs()).event_ids
        (capture,) = loop.capture((event_id,))
        assert capture.status == "CAPTURED" and replay.event(event_id) == capture.event
        assert replay.scan(target, loop.now) == 0
        assert replay.deliveries(event_id) == []


def test_due_page_interleaves_targets_before_limiting(store):
    a = save_target(store)
    b = save_target(store, alias="desk2", destination_id="dest_b")
    for _ in range(10):
        append_event(store.sessions)
    for t in a, b:
        assert store.scan(t, NOW) == 10
    assert {job.target_id for job in store.due(NOW, limit=2)} == {a.target_id, b.target_id}
