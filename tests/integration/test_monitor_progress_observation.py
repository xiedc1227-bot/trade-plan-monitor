"""Observer clocks can cross an owner deadline during authority capture."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from threading import Event
from unittest.mock import Mock

import pytest
from test_runtime_status_projection import _current_status

from trade_plan_monitor.runtime.progress import RuntimeProgress
from trade_plan_monitor.web import runtime_status_read_service as monitor
from trade_plan_monitor.web.errors import ApiError, ApiErrorCode


@pytest.fixture
def case(tmp_path, monkeypatch):
    env = _current_status(tmp_path, monkeypatch)
    env.reader._assemble = Mock(wraps=env.reader._assemble)
    env.reader._identities = Mock(wraps=env.reader._identities)
    try:
        yield env
    finally:
        env.close()


@pytest.mark.parametrize("read", ["get_dashboard", "get_health"])
@pytest.mark.parametrize("completes", ["scheduled", "due_timer", None])
def test_expired_first_capture_requires_fresh_owner_before_assembly(case, read, completes):
    owner = case.current[0]
    now = case.now
    due = now + timedelta(milliseconds=50)
    tracker = RuntimeProgress(
        owner.generation, clock=lambda: now, monotonic=lambda: (now - case.now).total_seconds()
    )
    tracker.complete_step(tracker.begin_step(timeout_seconds=1), next_wake_at=due)
    samples = []

    def complete():
        tracker.complete_step(
            tracker.begin_step(timeout_seconds=1), next_wake_at=now + timedelta(seconds=30)
        )

    def authority():
        nonlocal now
        sample = replace(owner, progress=tracker.snapshot(), token=tracker.authority_token())
        samples.append(sample)
        if len(samples) == 1:
            now = due + timedelta(milliseconds=1)
            if completes == "due_timer":
                asyncio.get_running_loop().call_later(0, complete)
            elif completes:
                asyncio.get_running_loop().call_soon(complete)
        return sample

    case.reader._authority = authority
    case.reader._clock = lambda: now
    response = asyncio.run(getattr(case.reader, read)())
    assert len(samples) == 3  # expired, fresh, and the final authority fence
    case.reader._assemble.assert_called_once_with(samples[1], now)
    case.reader._identities.assert_called_once_with()
    assert response.observed_at == now
    status = response.runtime_status
    scope, = status.scopes
    if completes:
        assert status.coordinator.state == "SCHEDULED"
        assert status.last_progress_at == now
        assert status.mode == "MONITORING" and not scope.read_only
    else:
        assert status.coordinator.state == "STALLED"
        assert status.coordinator.progress_due_at == due
        assert status.last_progress_at == case.now
        assert status.mode == "BLOCKED" and status.reason_code == "COORDINATOR_STALLED"
        assert scope.read_only
        if read == "get_dashboard":
            entry, = response.symbols
            assert entry.availability == "CACHED" and not entry.current_actionable
            assert entry.plan_runtime.evaluated_at == case.now


def test_deadline_equality_still_permits_current_evidence(case):
    owner = case.current[0]
    progress = replace(owner.progress, next_wake_at=case.now, progress_due_at=case.now)
    case.reader._authority = Mock(return_value=replace(owner, progress=progress))
    response = asyncio.run(case.reader.get_dashboard())
    assert response.symbols[0].current_actionable
    assert case.reader._authority.call_count == 2
    case.reader._identities.assert_called_once_with()


def test_repeated_expired_working_state_never_starts_index_work(case):
    owner = case.current[0]
    progress = replace(owner.progress, state="WORKING", next_wake_at=None,
                       progress_due_at=case.now - timedelta(microseconds=1))
    case.reader._authority = Mock(return_value=replace(owner, progress=progress))
    with pytest.raises(ApiError) as error:
        asyncio.run(case.reader.get_health())
    assert error.value.code is ApiErrorCode.SERVICE_UNAVAILABLE
    assert isinstance(error.value.__context__, monitor.RuntimeProgressBoundaryError)
    assert case.reader._authority.call_count == 2
    case.reader._assemble.assert_not_called()
    case.reader._identities.assert_not_called()


def test_progress_retry_can_never_bypass_the_activation_fence(case):
    owner = case.current[0]
    expired = replace(owner.progress, progress_due_at=case.now - timedelta(milliseconds=1))
    case.reader._authority = Mock(side_effect=[replace(owner, progress=expired), owner, owner])
    case.reader._identities = Mock(return_value=())
    with pytest.raises(ApiError) as error:
        asyncio.run(case.reader.get_dashboard())
    assert error.value.code is ApiErrorCode.SERVICE_UNAVAILABLE
    assert isinstance(error.value.__context__, monitor.RuntimeAuthorityChangedError)
    assert case.reader._authority.call_count == 3
    case.reader._assemble.assert_called_once_with(owner, case.now)
    case.reader._identities.assert_called_once_with()


@pytest.mark.parametrize("completes", [True, False])
def test_scheduled_turn_can_finish_after_one_yield_without_hiding_real_stalls(case, completes):
    now = case.now
    owner = case.current[0]
    tracker = RuntimeProgress(
        owner.generation, clock=lambda: now, monotonic=lambda: (now - case.now).total_seconds()
    )
    due = now + timedelta(milliseconds=50)
    tracker.complete_step(tracker.begin_step(timeout_seconds=1), next_wake_at=due)
    captures = []

    def complete():
        tracker.complete_step(
            tracker.begin_step(timeout_seconds=1), next_wake_at=now + timedelta(seconds=30)
        )

    def capture():
        nonlocal now
        sample = replace(owner, progress=tracker.snapshot(), token=tracker.authority_token())
        captures.append(sample)
        if len(captures) == 1:
            now = due + timedelta(milliseconds=2)
            if completes:
                asyncio.get_running_loop().call_later(0.025, complete)
        return sample

    case.reader._authority = capture
    case.reader._clock = lambda: now
    case.reader._progress_probe = Mock(wraps=tracker.snapshot)

    async def read():
        return await asyncio.wait_for(case.reader.get_dashboard(), timeout=3)

    response = asyncio.run(read())
    assert len(captures) == 3 and case.reader._progress_probe.called
    status = response.runtime_status
    assert status.coordinator.state == ("SCHEDULED" if completes else "STALLED")
    assert status.last_progress_at == (now if completes else case.now)
    assert status.scopes[0].read_only is not completes
    assert response.symbols[0].current_actionable is completes
    case.reader._assemble.assert_called_once_with(captures[1], now)
    case.reader._identities.assert_called_once_with()


def test_log_explains_which_checks_rejected_both_attempts(case, caplog):
    owner = case.current[0]
    changed = replace(owner, token="sensitive-owner", configuration_revision="private-revision")
    case.reader._authority = Mock(side_effect=[owner, changed, owner, changed])
    case.reader._identities = Mock(return_value=())
    with pytest.raises(ApiError):
        asyncio.run(case.reader.get_health())
    assert "reason=AUTHORITY_CHANGED" in caplog.text
    assert "1:token,configuration_revision,activation" in caplog.text
    assert "2:token,configuration_revision,activation" in caplog.text
    assert "sensitive-owner" not in caplog.text
    assert "private-revision" not in caplog.text


@pytest.mark.parametrize("boundary", ["during_capture", "during_assembly"])
def test_retry_waits_for_a_due_turn_already_starting(case, boundary):
    """Beginning overdue work inherits the old deadline until its genuine completion."""
    owner = case.current[0]
    now = case.now
    tracker = RuntimeProgress(
        owner.generation, clock=lambda: now, monotonic=lambda: (now - case.now).total_seconds()
    )
    due = now + timedelta(milliseconds=50)
    tracker.complete_step(tracker.begin_step(timeout_seconds=1), next_wake_at=due)
    captures = []

    def begin():
        token = tracker.begin_step(timeout_seconds=1)

        def complete():
            tracker.complete_step(token, next_wake_at=now + timedelta(seconds=30))

        asyncio.get_running_loop().call_later(0.03, complete)

    def capture():
        nonlocal now
        if boundary == "during_assembly" and len(captures) == 1:
            now = due + timedelta(milliseconds=1)
            asyncio.get_running_loop().call_soon(begin)
        sample = replace(owner, progress=tracker.snapshot(), token=tracker.authority_token())
        if boundary == "during_capture" and not captures:
            now = due + timedelta(milliseconds=1)
            asyncio.get_running_loop().call_soon(begin)
        captures.append(sample)
        return sample

    case.reader._authority = capture
    case.reader._clock = lambda: now
    case.reader._progress_probe = tracker.snapshot
    health = asyncio.run(case.reader.get_health())
    assert len(captures) == (3 if boundary == "during_capture" else 4)
    assert case.reader._assemble.call_count == len(captures) - 2
    assert case.reader._identities.call_count == case.reader._assemble.call_count
    assert health.runtime_status.last_progress_at == now
    assert health.runtime_status.coordinator.state == "SCHEDULED"
    assert health.runtime_status.scopes[0].status == "READY"


@pytest.mark.parametrize("boundary", ["capture", "assembly", "rearmed"])
@pytest.mark.parametrize("wake", ["late", "immediate", "clock_skew"])
def test_final_attempt_observes_completed_turn(case, boundary, wake):
    """Do not spend the only retry on an inherited stall or a due follow-up step."""
    owner = case.current[0]
    now = case.now
    tick = 0.0
    tracker = RuntimeProgress(owner.generation, clock=lambda: now, monotonic=lambda: tick)
    due = now + timedelta(milliseconds=50)
    tracker.complete_step(tracker.begin_step(timeout_seconds=1), next_wake_at=due)
    finished = Event()
    captures = []
    assemble = case.reader._assemble

    def schedule(delay):
        token = tracker.begin_step(timeout_seconds=1)
        tracker.complete_step(token, next_wake_at=now + timedelta(seconds=delay))

    def complete():
        nonlocal tick, now
        tick, now = 0.60, case.now + timedelta(seconds=0.60)
        schedule(30)
        finished.set()

    def advance():
        nonlocal tick, now
        tick, now = 0.055, due + timedelta(milliseconds=5)
        loop = asyncio.get_running_loop()
        if boundary == "rearmed":
            # Another reader already observed the initial deadline and yielded.
            # This reader's first recheck sees a new, immediately due schedule.
            schedule(0)
        elif wake == "immediate":
            loop.call_soon(schedule, 0)
        loop.call_later(0.36 if wake == "late" else 0.045, complete)

    def capture():
        if boundary in {"assembly", "rearmed"} and len(captures) == 1:
            advance()
        result = replace(owner, token=tracker.authority_token(), progress=tracker.snapshot())
        captures.append(result)
        if boundary == "capture" and len(captures) == 1:
            advance()
        return result

    def project(authority, observed):
        if len(captures) >= 2:
            assert finished.wait(timeout=2)
        return assemble(authority, observed)

    initial = tracker.snapshot()

    def probe():
        if wake == "clock_skew" and not finished.is_set():
            return initial
        return tracker.snapshot()

    case.reader._authority = capture
    case.reader._clock = lambda: now
    case.reader._progress_probe = probe
    case.reader._assemble = project
    health = asyncio.run(case.reader.get_health())
    assert health.runtime_status.last_progress_at == health.observed_at == now
    assert health.runtime_status.coordinator.state == "SCHEDULED"
    assert health.runtime_status.scopes[0].status == "READY"
    assert len(captures) == (3 if boundary == "capture" else 4)
    assert assemble.call_count == case.reader._identities.call_count == len(captures) - 2
    assert case.reader.outstanding_work == 0
