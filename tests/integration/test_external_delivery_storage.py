"""External delivery state retains original recipients across changes and worker lifetimes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from external_fixture import NOW, append_event, save_target
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.external_delivery_models import ExternalDelivery
from trade_plan_monitor.state.external_delivery_repository import (
    ExternalConflict,
    ExternalNotFound,
    ExternalStore,
)
from trade_plan_monitor.state.models import DeliveryAttempt, RequestIdempotency


@pytest.fixture
def store(tmp_path):
    engine = create_sqlite_engine(tmp_path / "delivery.db")
    try:
        upgrade_database(engine)
        yield ExternalStore(create_session_factory(engine))
    finally:
        engine.dispose()


def _job(store):
    target = save_target(store)
    event = append_event(store.sessions)
    assert store.scan(target, NOW) == 1
    return store.deliveries(str(event.event_id))[0]


def _sending(store):
    return store.start(store.claim(_job(store), NOW), NOW)


def test_native_attempts_and_original_destination_unchanged(store):
    one = save_target(store)
    two = save_target(
        store,
        alias="mirror",
        destination_id="dest_b",
        credential_ref="notifications/mirror",
        destination_revision=8,
    )
    event = append_event(store.sessions)
    for t in one, two:
        assert store.scan(t, NOW) == 1
        assert store.scan(t, NOW) == 0
    deliveries = store.deliveries(str(event.event_id))
    assert len(deliveries) == 2
    for job, t in zip(deliveries, (one, two), strict=True):
        assert job.alias == t.alias and job.channel == "WEBHOOK"
        assert job.target_revision == t.revision
        done = store.finish(store.start(store.claim(job, NOW), NOW), NOW, "SENT", "ACCEPTED")
        (first,) = store.attempts(done.delivery_id)
        assert t.destination_id == done.destination_id == first.destination_id
        assert t.destination_revision == done.destination_revision == first.destination_revision
        assert first.status == "SENT" and first.number == 1
    with store.sessions() as session:
        assert session.scalar(select(func.count()).select_from(DeliveryAttempt)) == 0
        assert session.scalar(select(func.count()).select_from(ExternalDelivery)) == 2
    assert store.event(event.event_id).acknowledged_at is None
    assert store.due(NOW) == []


def test_save_serializes_conflicting_edits_and_replays_original_receipt(store):
    first = save_target(store, key="once", request_hash="d" * 64)
    with ThreadPoolExecutor(max_workers=4) as pool:
        replayed = list(
            pool.map(lambda _: save_target(store, key="once", request_hash="d" * 64), range(4))
        )
    assert {item.target_id for item in replayed} == {first.target_id}
    assert store.targets() == [first]
    with pytest.raises(ExternalConflict):
        save_target(store, key="once", request_hash="e" * 64)
    edited = save_target(
        store, target_id=first.target_id, expected_revision=1, categories=("REMINDER",)
    )
    assert edited.revision == 2
    with pytest.raises(ExternalConflict):
        save_target(store, target_id=first.target_id, expected_revision=1)
    replay = store.replay("once", "d" * 64)
    assert replay.revision == 1 and replay.target_id == first.target_id
    assert store.target(first.target_id) == edited
    with store.sessions() as session:
        assert first.credential_ref not in session.get(RequestIdempotency, "once").response_json
    with pytest.raises(ExternalNotFound):
        store.target("unknown")


@pytest.mark.parametrize(
    "field,bad",
    [
        ("alias", "https://example.org/incoming"),
        ("alias", "mail@example.org"),
        ("credential_ref", "notifications/https://example.invalid/secret"),
        ("destination_id", "mail@example.org"),
        ("categories", ("OTHER",)),
        ("categories", ()),
        ("symbols", ("ANY",)),
        ("channel", "SMS"),
    ],
)
def test_invalid_reference_or_subscription_is_rolled_back(store, field, bad):
    with pytest.raises(ValueError):
        save_target(store, **{field: bad}, key="bad", request_hash="f" * 64)
    assert not store.targets() and store.replay("bad", "f" * 64) is None


def test_only_local_references_are_durable(store):
    save_target(store)
    with pytest.raises(IntegrityError), store.sessions.begin() as session:
        session.execute(text("UPDATE notification_targets SET binding_ref='notifications/a@b'"))


def test_first_concurrent_claim_owns_the_lease_and_attempt(store):
    job = _job(store)

    def worker(_):
        try:
            return store.claim(job, NOW)
        except ExternalConflict:
            return None

    with ThreadPoolExecutor(max_workers=5) as pool:
        (claimed,) = [item for item in pool.map(worker, range(5)) if item]
    sending = store.start(claimed, NOW)
    with pytest.raises(ExternalConflict):
        store.start(claimed, NOW)
    assert len(store.attempts(job.delivery_id)) == 1
    assert store.recover(NOW + timedelta(seconds=60)) == 1
    with pytest.raises(ExternalConflict):
        store.finish(sending, NOW, "SENT", "ACCEPTED")
    with pytest.raises(ExternalConflict):
        store.abort_unsent(sending, NOW, "HOLD", "NO_OWNER")
    assert store.attempts(job.delivery_id)[0].status == "UNKNOWN"


def test_guard_rollback_does_not_claim_an_attempt_or_keep_an_idempotency_key(store):
    def fault():
        raise ExternalConflict

    with pytest.raises(ExternalConflict):
        save_target(store, guard=fault, key="guard", request_hash="a" * 64)
    assert store.replay("guard", "a" * 64) is None and not store.targets()
    original = _job(store)
    with pytest.raises(ExternalConflict):
        store.claim(original, NOW, guard=fault)
    claim = store.claim(original, NOW)
    with pytest.raises(ExternalConflict):
        store.start(claim, NOW, guard=fault)
    assert store.attempts(claim.delivery_id) == []
    sent = store.start(claim, NOW)
    failed = store.finish(sent, NOW, "FAILED", "REJECTED")
    with pytest.raises(ExternalConflict):
        store.retry(failed, NOW, guard=fault, key="guard", request_hash="a" * 64)
    assert store.replay("guard", "a" * 64) is None
    assert store.delivery(failed.delivery_id) == failed


def test_manual_confirmation_only_releases_one_new_attempt(store):
    failed = store.finish(_sending(store), NOW, "UNKNOWN", "TIMEOUT")
    assert store.due(NOW + timedelta(days=1)) == []
    manual = store.retry(failed, NOW, key="once", request_hash="a" * 64)
    assert store.retry(failed, NOW, key="once", request_hash="a" * 64) == manual
    with pytest.raises(ExternalConflict):
        store.retry(failed, NOW)
    claim = store.claim(manual, NOW)
    unsent = store.abort_unsent(store.start(claim, NOW), NOW, "HOLD", "STOPPING")
    assert unsent.attempts == 1 and unsent.status == "HOLD"
    later = NOW + timedelta(seconds=30)
    marked = store.start(store.claim(unsent, later), later)
    outcome = store.finish(marked, later, "RETRY_WAIT", "THROTTLED")
    assert outcome.status == "FAILED"
    attempts = store.attempts(outcome.delivery_id)
    assert [a.status for a in attempts] == ["UNKNOWN", "FAILED"]
    assert store.due(NOW + timedelta(days=1)) == []


def test_transport_details_cannot_enter_reason_code(store):
    sending = _sending(store)
    with pytest.raises(ValueError):
        store.finish(sending, NOW, "FAILED", "https://example.invalid/token=private")
    assert store.delivery(sending.delivery_id) == sending
    assert store.attempts(sending.delivery_id)[0].status == "IN_FLIGHT"


def test_rebind_after_dispatch_cannot_redirect_retry(store):
    sending = _sending(store)
    target = store.target(sending.target_id)
    store.reconcile(target, NOW, active=True, destination_id="dest_b")
    out = store.finish(sending, NOW, "RETRY_WAIT", "THROTTLED")
    assert out.status == "SUPPRESSED"
    assert store.attempts(out.delivery_id)[0].destination_id == "dest_a"
    assert not store.due(NOW + timedelta(minutes=1))
