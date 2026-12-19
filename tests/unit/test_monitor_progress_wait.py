"""Bounded progress observation cannot grant time or authority to a read."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from trade_plan_monitor.runtime.progress import ProgressSnapshot
from trade_plan_monitor.state.index_evidence_flights import EvidenceFailure, EvidenceUnavailable
from trade_plan_monitor.web import monitor_read_consistency as consistency
from trade_plan_monitor.web import monitor_read_ownership as ownership


@pytest.fixture
def scheduled():
    now = datetime(2026, 12, 19, tzinfo=UTC)
    return ProgressSnapshot(uuid4(), now, "SCHEDULED", now, now, now, (1.0, 1.0))


@pytest.mark.parametrize(("available", "budget"), [(15, 1.5), (0.12, 0.04)])
def test_wait_reserves_most_of_original_lease(monkeypatch, scheduled, available, budget):
    tick = 0.0

    async def advance(delay):
        nonlocal tick
        tick += delay

    monkeypatch.setattr(consistency, "asyncio", SimpleNamespace(sleep=advance))
    monkeypatch.setattr(consistency, "monotonic", lambda: tick)
    monkeypatch.setattr(ownership, "monotonic", lambda: tick)
    lease = ownership.ReadLease(Event(), available)
    result = asyncio.run(consistency.yield_to_due_progress(scheduled, lambda: scheduled, lease))
    assert result == "limit"
    assert tick == pytest.approx(budget)
    assert lease.deadline == available


def test_observer_cancelled_during_wait_does_not_probe(monkeypatch, scheduled):
    lease = ownership.ReadLease(Event(), ownership.monotonic() + 15)
    probe = Mock(return_value=scheduled)

    async def cancel(delay):
        lease.cancelled.set()

    monkeypatch.setattr(consistency, "asyncio", SimpleNamespace(sleep=cancel))
    with pytest.raises(EvidenceUnavailable) as error:
        asyncio.run(consistency.yield_to_due_progress(scheduled, probe, lease))
    assert error.value.reason == EvidenceFailure.CANCELLED
    probe.assert_not_called()


def test_owner_change_or_activation_change_cannot_extend_wait(scheduled):
    successor = replace(scheduled, monotonic_bounds=(2.0, 2.0))
    changed = replace(successor, runtime_generation=uuid4())
    fields = ("token", "progress")
    assert consistency.due_progress_retry(scheduled, successor, fields)
    assert not consistency.due_progress_retry(scheduled, changed, fields)
    assert not consistency.due_progress_retry(scheduled, successor, (*fields, "activation"))
    probe = Mock(return_value=changed)
    assert asyncio.run(consistency.yield_to_due_progress(scheduled, probe, None)) == "changed"
    probe.assert_called_once_with()
