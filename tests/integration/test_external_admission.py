"""Verify both durable invalidations and the native authority at every send boundary."""

import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from notification_fixture import Scenario
from notification_fixture import case as case
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_daily_plan_chain import ready_chain
from tests.integration.test_source_coverage_delivery import (
    _admission,
    _stale,
)

from trade_plan_monitor.state.models import AlertEvent, PlanActivationState


def dispatch(case, item):
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


@pytest.mark.parametrize("authority", [False, None, "unknown", 1])
def test_only_explicit_positive_proof_can_send(case, authority):
    item = case.enqueue()
    case.allowed = authority
    row = dispatch(case, item)
    assert (row.status, row.attempts, case.calls) == ("HOLD", 0, [])
    case.allowed = True
    case.now += timedelta(seconds=30)
    assert dispatch(case, case.store.due(case.now)[0]).status == "SENT"


@pytest.mark.parametrize("side", ["BUY", "SELL", "RISK_EXIT", "REMINDER"])
def test_exact_five_minute_boundary_is_terminal(case, side):
    item = case.enqueue(side)
    case.now += timedelta(minutes=5)
    row = dispatch(case, item)
    assert (row.status, row.reason, row.attempts) == ("SUPPRESSED", "EXPIRED", 0)
    assert not case.calls


def test_activated_version_withdrawn_is_terminal(case):
    item = case.enqueue()
    event = case.store.event(item.event_id)
    with case.store.sessions.begin() as session:
        session.add(
            PlanActivationState(
                symbol=event.symbol,
                plan_version_id=None,
                revision=event.activation_revision + 1,
                changed_at=case.now.isoformat(),
            )
        )
    assert dispatch(case, item).reason == "REVOKED"
    assert not case.calls


@pytest.mark.parametrize("change", ["ack", "generation", "disable", "stop", "rebind", "remove"])
@pytest.mark.parametrize("boundary", ["claim", "start"])
def test_newer_authority_wins_even_after_acquiring_the_lease(case, change, boundary, monkeypatch):
    item = case.enqueue()
    original = getattr(case.store, boundary)

    def intervene(*args, **kwargs):
        row = original(*args, **kwargs)
        if change == "ack":
            with case.store.sessions.begin() as session:
                session.get(AlertEvent, item.event_id).acknowledged_at = case.now.isoformat()
        elif change == "generation":
            case.generation = uuid4()
        elif change == "disable":
            case.toggle(False)
        elif change == "stop":
            case.worker.gate.stopping = True
        elif change == "remove":
            monkeypatch.delenv("TPM_NOTIFICATION_DESK")
        else:
            case.point("desk", "private-b")
        return row

    monkeypatch.setattr(case.store, boundary, intervene)
    row = dispatch(case, item)
    status = "HOLD" if change in {"generation", "stop", "remove"} else "SUPPRESSED"
    assert (row.status, row.attempts, case.calls) == (status, 0, [])
    assert not case.store.attempts(row.delivery_id)


def test_missing_or_corrupt_authority_is_not_approval(case):
    item = case.enqueue()

    def broken(*args):
        raise ValueError("sensitive")

    case.worker.gate._native = broken
    row = dispatch(case, item)
    assert (row.status, row.reason) == ("HOLD", "ADMISSION_UNAVAILABLE")
    assert not case.calls


@pytest.mark.parametrize("invalidate", [False, True])
def test_native_source_rechecked_after_claim(chain, monkeypatch, invalidate):
    scenario = Scenario(chain.plans._session_factory, monkeypatch)
    scenario.worker.gate._native = _admission(chain)
    scenario.subscribe()
    _, ready = ready_chain(chain)
    assert len(ready.event_ids) == 1
    scenario.now = chain.now
    [item] = scenario.worker.prepare()
    original = scenario.store.claim

    def intervene(*args, **kwargs):
        row = original(*args, **kwargs)
        if invalidate:
            _stale(chain)
        return row

    monkeypatch.setattr(scenario.store, "claim", intervene)
    result = dispatch(scenario, item)
    assert result.status == ("HOLD" if invalidate else "SENT")
    assert len(scenario.calls) == (0 if invalidate else 1)


@pytest.mark.parametrize("change", ["ack", "disable", "recover", "expire"])
def test_stale_authority_during_last_native_read_cannot_send(case, change):
    item = case.enqueue()
    checks = []

    def slow_native(event, now):
        checks.append(event)
        if len(checks) == 3:
            if change == "ack":
                with case.store.sessions.begin() as session:
                    session.get(AlertEvent, item.event_id).acknowledged_at = now.isoformat()
            elif change == "disable":
                case.store.reconcile(case.store.target(item.target_id), now, active=False)
            elif change == "expire":
                case.now += timedelta(minutes=5)
            else:
                assert case.store.recover(now, startup=True) == 1
        return True

    case.worker.gate._native = slow_native
    result = dispatch(case, item)
    assert len(checks) == 3 and not case.calls
    assert result.status == ("UNKNOWN" if change == "recover" else "SUPPRESSED")
    assert result.attempts == int(change == "recover")
