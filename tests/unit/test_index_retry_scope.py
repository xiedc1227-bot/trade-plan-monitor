"""A retry can reuse only its own exact, successful, still-accounted index proof."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import Event
from unittest.mock import Mock

import pytest

from trade_plan_monitor.state import index_evidence_flights as evidence
from trade_plan_monitor.state.index_evidence import PAYLOAD_FIELDS, RawIndexCandidate


def row(value=1, text="日线" * 1024):
    fields = [None] * len(PAYLOAD_FIELDS)
    fields[0] = value
    fields[PAYLOAD_FIELDS.index("snapshot_json")] = text
    return RawIndexCandidate.from_values(("head",), tuple(fields))


SCOPE = ("db", ("index",), "formula", (1, "config"))
ROWS = row(), row(2)


def test_one_retry_rechecks_every_literal_and_no_later_caller_can_use_it():
    flights = evidence.IndexEvidenceFlights()
    scan = Mock(side_effect=lambda: iter(ROWS))
    verify = Mock(side_effect=tuple)
    cancel = Event()
    with evidence.index_retry_scope():
        assert flights.run(SCOPE, scan, verify, cancelled=cancel) == ROWS
        size = sum(item.compact().retained_size() for item in ROWS)
        assert flights.snapshot()["retained_bytes"] == size
        with evidence.index_retry_scope():
            assert flights.run(SCOPE, scan, verify, cancelled=Event()) == ROWS
        assert verify.call_count == 2 and flights.snapshot()["retained_bytes"] == size
        assert flights.run(SCOPE, scan, verify, cancelled=cancel) == ROWS
        assert verify.call_count == 2 and scan.call_count == 3
        assert flights.snapshot()["retained_bytes"] == 0
        assert flights.run(SCOPE, scan, verify, cancelled=cancel) == ROWS
    assert verify.call_count == 3 and flights.snapshot()["retry_reuses"] == 1


@pytest.mark.parametrize("changed", [
    ROWS[::-1], ROWS[1:], (*ROWS, row(3)), (row(True), row(2)), (row(1.0), row(2)),
    (row(text="日线" * 1024 + " "), row(2)), (row(text=("日线" * 1024).encode()), row(2)),
    (RawIndexCandidate(("head",), None, False), row(2)),
])
def test_order_count_types_missing_rows_and_unselected_bytes_force_full_rescan(changed):
    flights = evidence.IndexEvidenceFlights()
    cancel = Event()
    verify = Mock(side_effect=tuple)
    with evidence.index_retry_scope():
        flights.run(SCOPE, lambda: iter(ROWS), verify, cancelled=cancel)
        result = flights.run(SCOPE, lambda: iter(changed), verify, cancelled=cancel)
        assert all(a.exact(b) for a, b in zip(result, changed, strict=True))
    assert verify.call_count == 2 and flights.snapshot()["retry_reuses"] == 0
    assert flights.snapshot()["retained_bytes"] == 0


@pytest.mark.parametrize("change", ["owner", "scope", "scope_type", "observer"])
def test_retry_is_bound_to_original_scope_and_observer(change):
    flights = evidence.IndexEvidenceFlights()
    other = evidence.IndexEvidenceFlights() if change == "owner" else flights
    cancel = Event()
    verify = Mock(side_effect=tuple)
    scope = SCOPE
    if change == "scope":
        scope = (*SCOPE[:-1], (2, "config"))
    if change == "scope_type":
        scope = (*SCOPE[:-1], (True, "config"))
    with evidence.index_retry_scope():
        flights.run(SCOPE, lambda: iter(ROWS), verify, cancelled=cancel)
        if change == "observer":
            cancel = Event()
        assert other.run(scope, lambda: iter(ROWS), verify, cancelled=cancel) == ROWS
    assert verify.call_count == 2
    assert other.snapshot()["retained_bytes"] == flights.snapshot()["retained_bytes"] == 0


@pytest.mark.parametrize("change", ["deadline", "cancel", "shutdown"])
def test_retry_fence_is_checked_after_the_last_byte(monkeypatch, change):
    flights = evidence.IndexEvidenceFlights()
    cancel = Event()
    now = 1
    monkeypatch.setattr(evidence, "monotonic", lambda: now)

    def scan():
        nonlocal now
        yield from ROWS
        if change == "deadline":
            now = 2
        elif change == "cancel":
            cancel.set()
        else:
            flights.begin_shutdown()

    with evidence.index_retry_scope():
        flights.run(SCOPE, lambda: iter(ROWS), tuple, cancelled=cancel, deadline=2)
        with pytest.raises(evidence.EvidenceUnavailable) as exc:
            flights.run(SCOPE, scan, tuple, cancelled=cancel, deadline=3)
        expected = "WAIT_EXPIRED" if change == "deadline" else "CANCELLED"
        assert exc.value.reason == expected
    assert flights.snapshot()["retained_bytes"] == flights.snapshot()["retry_reuses"] == 0


def test_only_participants_that_joined_in_flight_can_retry_and_rows_are_charged_once():
    size = sum(item.compact().retained_size() for item in ROWS)
    flights = evidence.IndexEvidenceFlights(max_bytes=size)
    start, done, retry = Event(), Event(), Event()

    def verify(items):
        start.set()
        assert done.wait(4)
        return tuple(items)

    def read():
        cancel = Event()
        with evidence.index_retry_scope():
            assert flights.run(SCOPE, lambda: iter(ROWS), verify, cancelled=cancel) == ROWS
            assert retry.wait(4)
            assert flights.run(SCOPE, lambda: iter(ROWS), verify, cancelled=cancel) == ROWS

    with ThreadPoolExecutor(3) as pool:
        leader = pool.submit(read)
        try:
            assert start.wait(3)
            followers = [pool.submit(read) for _ in range(2)]
            with flights._condition:
                assert flights._condition.wait_for(lambda: flights.snapshot()["joins"] == 2, 3)
                done.set()
                assert flights._condition.wait_for(
                    lambda: flights.snapshot()["active_calls"] == 0, 3,
                )
            assert flights.snapshot()["retained_bytes"] == size
            # A new caller may not borrow a completed proof even under memory pressure.
            assert flights.run(SCOPE, lambda: iter(ROWS), tuple) == ROWS
            assert flights.snapshot()["budget_fallbacks"] == 1
            with pytest.raises(TimeoutError):
                flights.drain(timeout=0)
        finally:
            done.set()
            retry.set()
        for job in [leader, *followers]:
            job.result()
    flights.drain(timeout=1)
    stats = flights.snapshot()
    assert stats["physical_validations"] == 2 and stats["retry_reuses"] == 3
    assert stats["retained_bytes"] == 0 and stats["peak_retained_bytes"] == size


def test_failed_first_verification_and_oversized_input_cannot_be_reused():
    cancel = Event()
    for capacity in [1, 64 * 1024 * 1024]:
        flights = evidence.IndexEvidenceFlights(max_bytes=capacity)
        with evidence.index_retry_scope():
            with pytest.raises(ValueError, match="invalid"):
                flights.run(SCOPE, lambda: iter(ROWS), Mock(side_effect=ValueError("invalid")),
                            cancelled=cancel)
            assert flights.run(SCOPE, lambda: iter(ROWS), tuple, cancelled=cancel) == ROWS
        assert flights.snapshot()["physical_validations"] == 2
        assert flights.snapshot()["retained_bytes"] == 0


def test_error_in_caller_after_validation_releases_private_lease():
    flights = evidence.IndexEvidenceFlights()
    with pytest.raises(RuntimeError, match="postflight"), evidence.index_retry_scope():
        flights.run(SCOPE, lambda: iter(ROWS), tuple, cancelled=Event())
        assert flights.snapshot()["retained_bytes"] > 0
        raise RuntimeError("postflight")
    flights.drain(timeout=0)
    assert flights.snapshot()["retained_bytes"] == 0


def test_late_worker_cannot_pin_after_its_parent_has_left_the_scope():
    flights = evidence.IndexEvidenceFlights()
    entered, release = Event(), Event()

    def scan():
        entered.set()
        assert release.wait(3)
        yield from ROWS

    with ThreadPoolExecutor(1) as pool:
        with evidence.index_retry_scope():
            worker = pool.submit(copy_context().run, flights.run, SCOPE, scan, tuple,
                                 cancelled=Event())
            assert entered.wait(2)
        release.set()
        assert worker.result() == ROWS
    flights.drain(timeout=0)
    assert flights.snapshot()["retained_bytes"] == 0


def test_streaming_validation_leaves_no_input_for_retry():
    flights = evidence.IndexEvidenceFlights(max_bytes=1)
    cancel = Event()
    with evidence.index_retry_scope():
        for _ in range(2):
            assert flights.run(SCOPE, lambda: iter(ROWS), tuple, cancelled=cancel) == ROWS
            assert flights.snapshot()["retained_bytes"] == 0
    stats = flights.snapshot()
    assert stats["physical_validations"] == stats["budget_fallbacks"] == 2
    assert stats["retry_reuses"] == 0
