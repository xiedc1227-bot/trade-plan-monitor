"""The last admission and the durable send start are one ordered SQLite boundary."""

import asyncio

import pytest
from notification_fixture import Scenario
from notification_fixture import case as case
from tests.integration.test_daily_plan_chain import chain as chain
from tests.integration.test_daily_plan_chain import ready_chain
from tests.integration.test_source_coverage_delivery import _admission, _stale

from trade_plan_monitor.state.external_delivery_repository import ExternalStore
from trade_plan_monitor.state.models import PlanActivationState


def dispatch(case, item):
    asyncio.run(case.worker.dispatch(item))
    return case.store.delivery(item.delivery_id)


def revoke(case, item):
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


def change_target(case, item, change):
    target = case.store.target(item.target_id)
    if change == "disable":
        case.store.reconcile(target, case.now, active=False)
    else:
        case.subscribe(
            target_id=target.target_id,
            expected_revision=target.revision,
            categories=("TRADE", "RISK"),
        )


def test_source_evaluation_during_final_configuration_read_cannot_send(chain, monkeypatch):
    scenario = Scenario(chain.plans._session_factory, monkeypatch)
    scenario.worker.gate._native = _admission(chain)
    scenario.subscribe()
    _, ready = ready_chain(chain)
    assert len(ready.event_ids) == 1
    scenario.now = chain.now
    [item] = scenario.worker.prepare()
    reads = []

    def configuration():
        # Claim guard, start guard, then the final check outside the writer.
        reads.append(True)
        if len(reads) == 3:
            _stale(chain)
        return scenario.config

    scenario.worker.gate.configuration = configuration
    result = dispatch(scenario, item)
    assert len(reads) == 3
    assert scenario.worker.gate._native(scenario.store.event(item.event_id), chain.now) is False
    assert (result.status, result.attempts, scenario.calls) == ("HOLD", 0, [])
    assert not scenario.store.attempts(item.delivery_id)


class FinalNativeRead:
    """The real source authority, with a hook after its last read outside the writer."""

    def __init__(self, inner, after_final):
        self.inner = inner
        self.after_final = after_final
        self.reads = []
        self.in_session_reads = []

    def __call__(self, event, now):
        allowed = self.inner(event, now)
        self.reads.append(allowed)
        # Claim guard, start guard, then the final check. Commence has not run yet.
        if len(self.reads) == 3:
            self.after_final()
        return allowed

    def in_session(self, session, event, now):
        allowed = self.inner.in_session(session, event, now)
        self.in_session_reads.append(allowed)
        return allowed


def _source_scenario(chain, monkeypatch, after_final):
    scenario = Scenario(chain.plans._session_factory, monkeypatch)
    native = FinalNativeRead(_admission(chain), lambda: after_final(scenario))
    scenario.worker.gate._native = native
    scenario.subscribe()
    _, ready = ready_chain(chain)
    assert len(ready.event_ids) == 1
    scenario.now = chain.now
    [item] = scenario.worker.prepare()
    return scenario, native, item


def test_source_evaluation_after_final_native_read_before_send_start_cannot_send(
    chain, monkeypatch
):
    scenario, native, item = _source_scenario(chain, monkeypatch, lambda _: _stale(chain))
    result = dispatch(scenario, item)
    # The final read outside the writer still saw the old source and allowed it.
    assert native.reads == [True, True, True]
    # The send-start writer rereads the committed new evaluation and denies.
    assert native.in_session_reads == [False]
    assert native.inner(scenario.store.event(item.event_id), chain.now) is False
    assert (result.status, result.attempts, scenario.calls) == ("HOLD", 0, [])
    assert not scenario.store.attempts(item.delivery_id)


def test_current_source_is_rechecked_in_send_start_and_still_sends_once(chain, monkeypatch):
    scenario, native, item = _source_scenario(chain, monkeypatch, lambda _: None)
    result = dispatch(scenario, item)
    assert native.reads == [True, True, True]
    assert native.in_session_reads == [True]
    assert (result.status, result.attempts, len(scenario.calls)) == ("SENT", 1, 1)


def test_unrelated_commit_before_send_start_does_not_block_current_source(chain, monkeypatch):
    # Another target's subscription commit is a SQL change unrelated to this source.
    scenario, native, item = _source_scenario(
        chain, monkeypatch, lambda scenario: scenario.subscribe(alias="home")
    )
    result = dispatch(scenario, item)
    assert native.reads == [True, True, True]
    assert native.in_session_reads == [True]
    assert (result.status, result.attempts, len(scenario.calls)) == ("SENT", 1, 1)


def test_in_session_source_authority_requires_a_runtime_generation(chain):
    _, ready = ready_chain(chain)
    [event_id] = ready.event_ids
    sessions = chain.plans._session_factory
    event = ExternalStore(sessions).event(event_id)
    with sessions.begin() as session:
        assert _admission(chain).in_session(session, event, chain.now) is True
        assert _admission(chain, generation=lambda: None).in_session(
            session, event, chain.now
        ) is False


@pytest.mark.parametrize("change", ["disable", "edit"])
def test_target_change_before_final_lease_read_cannot_send(case, monkeypatch, change):
    item = case.enqueue()
    original = case.store.delivery
    reads = []

    def lease(delivery_id):
        # Only the final check reads the started lease. It must not mask the edit.
        reads.append(delivery_id)
        if len(reads) == 1:
            change_target(case, item, change)
        return original(delivery_id)

    monkeypatch.setattr(case.store, "delivery", lease)
    asyncio.run(case.worker.dispatch(item))
    monkeypatch.setattr(case.store, "delivery", original)
    result = case.store.delivery(item.delivery_id)
    assert reads and not case.calls
    assert (result.status, result.reason, result.attempts) == ("SUPPRESSED", "TARGET_CHANGED", 0)
    assert not case.store.attempts(item.delivery_id)


@pytest.mark.parametrize("change", ["revoke", "disable", "edit"])
def test_change_during_last_native_read_is_seen_at_send_start(case, change):
    item = case.enqueue()
    checks = []

    def slow_native(event, now):
        checks.append(event)
        if len(checks) == 3:
            if change == "revoke":
                revoke(case, item)
            else:
                change_target(case, item, change)
        return True

    case.worker.gate._native = slow_native
    result = dispatch(case, item)
    assert len(checks) == 3 and not case.calls
    assert (result.status, result.attempts) == ("SUPPRESSED", 0)
    assert not case.store.attempts(item.delivery_id)


def test_send_start_commits_after_the_final_native_read(case, monkeypatch):
    item = case.enqueue()
    order = []
    native = case.worker.gate._native
    commence = case.store.commence

    def observed_native(event, now):
        order.append("native")
        return native(event, now)

    def observed_commence(*args, **kwargs):
        row = commence(*args, **kwargs)
        order.append("commence")
        return row

    case.worker.gate._native = observed_native
    monkeypatch.setattr(case.store, "commence", observed_commence)
    assert dispatch(case, item).status == "SENT"
    assert order == ["native", "native", "native", "commence"]
    assert len(case.calls) == 1


@pytest.mark.parametrize("change", ["revoke", "disable", "edit"])
def test_change_after_send_start_is_ordered_after_it_without_a_held_writer(case, change):
    item = case.enqueue()
    seen = []

    async def send_local(destination, body):
        # The start boundary has committed and released the writer before I/O.
        started = case.store.delivery(item.delivery_id)
        seen.append((started.status, started.attempts, started.started_at is not None))
        assert [a.status for a in case.store.attempts(item.delivery_id)] == ["IN_FLIGHT"]
        if change == "revoke":
            revoke(case, item)
        else:
            change_target(case, item, change)
        return await case.send(destination, body)

    case.worker._send = send_local
    result = dispatch(case, item)
    assert seen == [("CLAIMED", 1, True)]
    assert len(case.calls) == 1
    assert (result.status, result.attempts) == ("SENT", 1)
