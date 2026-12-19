"""Process boundaries, ownership changes and isolated delivery under real SQLite."""

import asyncio
from datetime import timedelta

import pytest
from external_fixture import append_event
from notification_fixture import case as case
from sqlalchemy import select

from trade_plan_monitor.notifications.transports import ACCEPTED, TransportResult
from trade_plan_monitor.state.models import DeliveryAttempt

LIMITED = TransportResult("RETRY_WAIT", "RATE_LIMITED")


def send(case, item):
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


@pytest.mark.parametrize("started", [False, True])
@pytest.mark.parametrize("startup", [False, True])
def test_lease_recovery_distinguishes_network_boundary(case, started, startup):
    item = case.enqueue()
    lease = case.store.claim(item, case.now)
    if started:
        case.store.start(lease, case.now)
    if startup:
        case.restart()
        due = case.worker.prepare()
    else:
        assert case.store.recover(case.now) == 0
        case.now += timedelta(seconds=61)
        assert case.store.recover(case.now) == 1
        due = case.store.due(case.now)
    if started:
        assert due == []
        assert case.store.delivery(item.delivery_id).status == "UNKNOWN"
        assert case.store.attempts(item.delivery_id)[0].status == "UNKNOWN"
        assert not case.calls
    else:
        assert send(case, due[0]).status == "SENT"
        assert len(case.calls) == 1
    case.restart()
    assert not case.worker.prepare()


def test_retry_schedule_and_four_attempt_ceiling_are_durable(case):
    # Persist the worst-case transport schedule separately from the shorter
    # live event lifetime. A real event can expire earlier (covered below).
    row = case.enqueue()
    for delay in (30, 60, 300, None):
        claimed = case.store.claim(row, case.now)
        marked = case.store.start(claimed, case.now)
        row = case.store.finish(marked, case.now, LIMITED.status, LIMITED.reason_code)
        if delay:
            assert row.status == "RETRY_WAIT"
            assert not case.store.due(case.now + timedelta(seconds=delay - 1))
            case.now += timedelta(seconds=delay)
            case.restart()
            assert case.worker.prepare() == [row]
        else:
            assert row.status == "FAILED"
            assert not case.store.due(case.now + timedelta(hours=1))
    assert [a.number for a in case.store.attempts(row.delivery_id)] == [1, 2, 3, 4]


def test_real_retry_stops_at_expiration(case):
    item = case.enqueue()
    case.result = LIMITED
    for delay in (30, 60, 300):
        assert send(case, item).status == "RETRY_WAIT"
        case.now += timedelta(seconds=delay)
        item = case.worker.prepare()[0]
    assert send(case, item).status == "SUPPRESSED"
    assert len(case.calls) == 3


@pytest.mark.parametrize("initial", [LIMITED, TransportResult("UNKNOWN", "TIMEOUT")])
def test_rebound_alias_never_inherits_work_or_replays_old_events(case, initial):
    item = case.enqueue()
    case.result = initial
    old = send(case, item)
    case.point("desk", "private-b")
    case.restart()
    case.now += timedelta(seconds=31)
    append_event(case.store.sessions, now=case.now)
    assert not case.worker.prepare()
    row = case.store.delivery(old.delivery_id)
    assert row.status == ("UNKNOWN" if old.status == "UNKNOWN" else "SUPPRESSED")
    assert len(case.calls) == 1 and case.calls[0][1].endswith("private-a")
    fresh = append_event(case.store.sessions, "RISK_EXIT", now=case.now)
    [new] = case.worker.prepare()
    assert new.event_id == str(fresh.event_id) and new.destination_id != old.destination_id
    case.result = ACCEPTED
    assert send(case, new).status == "SENT"
    assert case.calls[-1][1].endswith("private-b")
    assert str(fresh.event_id) in case.calls[-1][2] and item.event_id not in case.calls[-1][2]


def test_disable_restart_skips_downtime_and_preserves_history(case):
    item = case.enqueue()
    case.toggle(False)
    case.restart()
    assert case.worker.prepare() == []
    append_event(case.store.sessions)
    case.toggle(True)
    case.restart()
    assert case.worker.prepare() == []
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    append_event(case.store.sessions)
    [new] = case.worker.prepare()
    assert send(case, new).status == "SENT"
    assert len(case.calls) == 1


def test_timeout_does_not_hold_writer_or_block_other_targets(case):
    async def exercise():
        case.subscribe()
        case.subscribe("home")
        event = append_event(case.store.sessions)
        fast = asyncio.Event()
        waiting = asyncio.Event()
        release = asyncio.Event()

        async def send_local(destination, message):
            if destination.alias == "desk":
                waiting.set()
                await release.wait()
                raise TimeoutError("private")
            fast.set()
            return ACCEPTED

        case.worker._send = send_local
        await case.worker.schedule()
        tasks = list(case.worker._active.values())
        await asyncio.wait_for(waiting.wait(), 3)
        await asyncio.wait_for(fast.wait(), 3)
        # A separate commit must succeed while desk is still inside transport.
        await asyncio.wait_for(asyncio.to_thread(append_event, case.store.sessions), 3)
        release.set()
        await asyncio.gather(*tasks)
        rows = case.store.deliveries(str(event.event_id))
        assert {r.alias: r.status for r in rows} == {"desk": "UNKNOWN", "home": "SENT"}
        with case.store.sessions() as session:
            assert session.scalar(select(DeliveryAttempt)) is None
        case.restart()
        assert all(row.event_id != str(event.event_id) for row in case.worker.prepare())

    asyncio.run(exercise())


def test_shutdown_retries_a_failed_close_before_process_exit(case, monkeypatch):
    item = case.enqueue()
    case.toggle(False)
    original = case.store.reconcile
    attempts = []

    def locked_once(*args, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            raise RuntimeError("locked")
        return original(*args, **kwargs)

    monkeypatch.setattr(case.store, "reconcile", locked_once)

    async def immediate_stop():
        await case.worker.start()
        await case.worker.stop()

    asyncio.run(immediate_stop())
    assert len(attempts) == 2
    append_event(case.store.sessions)
    case.toggle(True)
    case.restart()
    assert not case.worker.prepare()
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"


def test_configuration_read_cannot_mask_a_late_target_edit(case):
    item = case.enqueue()
    reads = []

    def edit():
        reads.append(True)
        if len(reads) == 3:
            case.store.reconcile(case.store.target(item.target_id), case.now, active=False)
        return case.config

    case.worker.gate.configuration = edit
    result = send(case, item)
    assert len(reads) == 3 and not case.calls
    assert result.status == "SUPPRESSED" and not result.attempts


def test_disabled_cleanup_failure_is_retried_before_any_reenable(case, monkeypatch):
    item = case.enqueue()
    case.toggle(False)
    case.restart()
    reconcile = case.store.reconcile

    def locked(*args, **kwargs):
        raise RuntimeError("writer busy")

    monkeypatch.setattr(case.store, "reconcile", locked)
    with pytest.raises(RuntimeError):
        case.worker.prepare()
    append_event(case.store.sessions)
    case.toggle(True)
    monkeypatch.setattr(case.store, "reconcile", reconcile)
    assert not case.worker.prepare()
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    assert not case.calls


def test_removing_alias_closes_the_subscription_interval(case):
    item = case.enqueue()
    original = case.config
    case.config = original.model_copy(update={"destinations": {}})
    assert not case.worker.prepare()
    append_event(case.store.sessions)
    case.config = original
    assert not case.worker.prepare()
    assert case.store.delivery(item.delivery_id).status == "SUPPRESSED"
    fresh = append_event(case.store.sessions)
    [due] = case.worker.prepare()
    assert due.event_id == str(fresh.event_id)
    assert send(case, due).status == "SENT" and len(case.calls) == 1


def test_concurrent_dispatch_claims_only_once(case):
    async def exercise():
        item = case.enqueue()
        await asyncio.gather(*(case.worker.dispatch(item) for _ in range(8)))
        assert len(case.calls) == 1
        assert case.store.delivery(item.delivery_id).status == "SENT"
        assert len(case.store.attempts(item.delivery_id)) == 1

    asyncio.run(exercise())


def test_shutdown_during_send_keeps_unknown_until_manual_review(case):
    async def exercise():
        item = case.enqueue()
        started = asyncio.Event()

        async def pending(*_):
            started.set()
            await asyncio.Event().wait()

        case.worker._send = pending
        await case.worker.start()
        await asyncio.wait_for(started.wait(), 5)
        await case.worker.stop()
        case.restart()
        assert not case.worker.prepare()
        assert case.store.delivery(item.delivery_id).status == "UNKNOWN"

    asyncio.run(exercise())


def test_database_receipt_failure_cannot_retry_an_accepted_send(case, monkeypatch):
    item = case.enqueue()
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError("sensitive")

        patch.setattr(case.store, "finish", fail)
        assert send(case, item).status == "CLAIMED"
    case.restart()
    assert not case.worker.prepare()
    assert case.store.delivery(item.delivery_id).status == "UNKNOWN"
    assert len(case.calls) == 1


def test_missing_credentials_pause_only_that_target(case, monkeypatch):
    case.subscribe()
    case.subscribe("home")
    event = append_event(case.store.sessions)
    due = case.worker.prepare()
    monkeypatch.delenv("TPM_NOTIFICATION_DESK")
    for item in due:
        send(case, item)
    assert [call[0] for call in case.calls] == ["home"]
    rows = case.store.deliveries(str(event.event_id))
    desk = next(row for row in rows if row.alias == "desk")
    assert desk.status == "HOLD" and desk.attempts == 0


def test_simultaneous_targets_leave_capacity_for_admission_readers(case):
    async def exercise():
        for _ in range(16):
            case.subscribe()
        event = append_event(case.store.sessions)
        await case.worker.schedule()
        await asyncio.wait_for(asyncio.gather(*list(case.worker._active.values())), 12)
        rows = case.store.deliveries(str(event.event_id))
        assert len(rows) == len(case.calls) == 16
        assert all(row.status == "SENT" and row.attempts == 1 for row in rows)

    asyncio.run(exercise())
