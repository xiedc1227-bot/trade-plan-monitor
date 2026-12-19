"""Full, exact reads must still coalesce when the original text exceeds the lease."""

from concurrent.futures import ThreadPoolExecutor
from itertools import repeat
from threading import Event

import pytest

from trade_plan_monitor.state.index_evidence import PAYLOAD_FIELDS, RawIndexCandidate
from trade_plan_monitor.state.index_evidence_flights import (
    EvidenceFailure,
    EvidenceUnavailable,
    IndexEvidenceFlights,
)


def candidate(value):
    payload = [None] * len(PAYLOAD_FIELDS)
    payload[0] = "identity"
    payload[PAYLOAD_FIELDS.index("snapshot_json")] = value
    return RawIndexCandidate.from_values(("index",), tuple(payload))


TEXT = '{"data": [' + '"示例  \u00e9", ' * 1024 + '0]}'


def test_default_budget_round_trips_more_than_64_mib_without_rescanning():
    row = candidate(TEXT)
    limit = 64 * 1024 * 1024
    count = limit // row.retained_size() + 1
    scans = 0
    flights = IndexEvidenceFlights()

    def scan():
        nonlocal scans
        scans += 1
        return repeat(row, count)

    def verify(rows):
        return sum(row.exact(other) for other in rows)

    assert flights.run(("full",), scan, verify) == count
    assert scans == 1 and flights.snapshot()["budget_fallbacks"] == 0
    assert 0 < flights.snapshot()["peak_retained_bytes"] <= limit
    assert flights.snapshot()["retained_bytes"] == 0


def test_packed_prefix_is_discarded_when_even_compact_data_cannot_fit():
    row = candidate(TEXT)
    flights = IndexEvidenceFlights(max_bytes=row.compact().retained_size())
    rows = (row, candidate(TEXT + " "))
    assert flights.run(("all",), lambda: iter(rows), tuple) == rows
    assert flights.snapshot()["budget_fallbacks"] == 1
    assert flights.snapshot()["retained_bytes"] == 0


def test_completed_proof_never_extends_a_joined_observers_deadline(monkeypatch):
    now = 1.0
    monkeypatch.setattr("trade_plan_monitor.state.index_evidence_flights.monotonic", lambda: now)
    flights = IndexEvidenceFlights()
    row = candidate(TEXT)
    entered, release = Event(), Event()

    def verify(values):
        result = tuple(values)
        entered.set()
        assert release.wait(4)
        return result

    def scan():
        return iter((row,))

    with ThreadPoolExecutor(2) as pool:
        leader = pool.submit(flights.run, ("s",), scan, verify)
        try:
            assert entered.wait(3)
            follower = pool.submit(flights.run, ("s",), scan, verify, deadline=1.01)
            with flights._condition:
                assert flights._condition.wait_for(lambda: flights.snapshot()["joins"] == 1, 3)
                now = 1.02
        finally:
            release.set()
        assert leader.result() == (row,)
        with pytest.raises(EvidenceUnavailable) as expired:
            follower.result()
        assert expired.value.reason is EvidenceFailure.WAIT_EXPIRED
    assert flights.snapshot()["retained_bytes"] == flights.snapshot()["active_calls"] == 0


def test_over_budget_original_bytes_share_only_while_verification_runs():
    rows = (candidate(TEXT), candidate(TEXT + " "), candidate(None))
    flights = IndexEvidenceFlights(max_bytes=8_192)
    assert sum(row.retained_size() for row in rows) > 8_192
    entered, release = Event(), Event()

    def verify(iterator):
        originals = tuple(iterator)
        entered.set()
        assert release.wait(4)
        return originals

    def read():
        return flights.run(("all",), lambda: iter(rows), verify)

    with ThreadPoolExecutor(8) as pool:
        tasks = [pool.submit(read)]
        try:
            assert entered.wait(3)
            assert flights.snapshot()["budget_fallbacks"] == 0
            tasks.extend(pool.submit(read) for _ in range(7))
            with flights._condition:
                assert flights._condition.wait_for(lambda: flights.snapshot()["joins"] == 7, 3)
        finally:
            release.set()
        assert all(t.result() == rows for t in tasks)
    stats = flights.snapshot()
    assert 0 < stats["peak_retained_bytes"] <= 8192
    assert stats["retained_bytes"] == 0 and stats["physical_validations"] == 1
    assert read() == rows and flights.snapshot()["physical_validations"] == 2


@pytest.mark.parametrize("changed", [TEXT + " ", TEXT.encode(), TEXT.replace("0", "1")],
                         ids=["whitespace", "blob", "mutation"])
def test_compact_comparison_is_byte_and_type_exact(changed):
    flights = IndexEvidenceFlights(max_bytes=8192)
    first, second = candidate(TEXT), candidate(changed)
    entered, release = Event(), Event()

    def verify(values):
        entered.set()
        assert release.wait(4)
        return tuple(values)

    with ThreadPoolExecutor(2) as pool:
        leader = pool.submit(flights.run, ("a",), lambda: iter((first,)), verify)
        try:
            assert entered.wait(3)
            follower = pool.submit(flights.run, ("a",), lambda: iter((second,)), verify)
            with flights._condition:
                assert flights._condition.wait_for(lambda: flights.snapshot()["queued_owners"], 3)
        finally:
            release.set()
        assert leader.result() == (first,)
        assert follower.result() == (second,)
    assert flights.snapshot()["joins"] == 0 and flights.snapshot()["retained_bytes"] == 0


def test_late_reader_compares_before_validation_of_remaining_batches(monkeypatch):
    rows = (candidate(TEXT),) * 256
    flights = IndexEvidenceFlights()
    started, comparing, paused = Event(), Event(), Event()
    original = flights._yield_to_comparisons

    def pause(flight, deadline):
        if comparing.is_set():
            paused.set()
        original(flight, deadline)

    monkeypatch.setattr(flights, "_yield_to_comparisons", pause)

    def validate(values):
        first = next(values)
        started.set()
        assert comparing.wait(3)
        return (first, *values)

    def compare_scan():
        comparing.set()
        assert paused.wait(3)
        return iter(rows)

    with ThreadPoolExecutor(2) as pool:
        leader = pool.submit(flights.run, ("a",), lambda: iter(rows), validate)
        assert started.wait(3)
        follower = pool.submit(flights.run, ("a",), compare_scan, validate)
        assert leader.result() == follower.result() == rows
    assert flights.snapshot()["joins"] == 1
