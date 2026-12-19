"""Concurrent v2 observers across one real coordinator progress transition."""

import asyncio
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta

from test_monitor_evidence_sharing import hold_first, seed, until
from test_runtime_status_projection import _current_status

from trade_plan_monitor.runtime.progress import RuntimeProgress
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.web.monitor_read_ownership import current_read_lease
from trade_plan_monitor.web.runtime_status_websocket import RuntimeStatusEventStream


def _record_business_checks(reader, monkeypatch):
    inventory_reads = defaultdict(list)
    activation_checks = []
    evaluate = DailyAccounting.evaluation_current
    identities = reader._identities

    def checked(accounting, snapshot, **kwargs):
        inventory = kwargs["inventory"]
        inventory_reads[current_read_lease.get()].append(
            (kwargs["now"], inventory["total_qty"], inventory["sellable_tactical"])
        )
        return evaluate(accounting, snapshot, **kwargs)

    def reread():
        rows = identities()
        activation_checks.append(current_read_lease.get())
        return rows

    monkeypatch.setattr(DailyAccounting, "evaluation_current", checked)
    monkeypatch.setattr(reader, "_identities", reread)
    return inventory_reads, activation_checks


def test_three_heartbeats_and_health_recheck_after_scheduled_progress(tmp_path, monkeypatch):
    env = _current_status(tmp_path, monkeypatch)
    reader, owner = env.reader, env.current[0]
    now = env.now
    progress = RuntimeProgress(
        owner.generation, clock=lambda: now, monotonic=lambda: (now - env.now).total_seconds(),
    )

    def schedule():
        step = progress.begin_step(timeout_seconds=1)
        assert progress.complete_step(step, next_wake_at=now + timedelta(seconds=10))

    def authority():
        return replace(
            owner, progress=progress.snapshot(),
            token=(owner.token, progress.authority_token(), owner.block_reason),
        )

    async def scenario():
        nonlocal now
        schedule()
        reader._clock = lambda: now
        reader._authority = authority
        verifier = reader._index_verifier
        stream = RuntimeStatusEventStream(read_service=reader, unit_of_work_factory=env.work)
        sequences = (3, 7, 11)
        entered, release = hold_first(monkeypatch)
        tasks = [asyncio.create_task(stream._current_heartbeat_frame(i)) for i in sequences]
        tasks.append(asyncio.create_task(reader.get_health()))
        try:
            await until(entered.is_set)
            # All four first snapshots are pinned before the scheduled wake.
            await until(lambda: verifier.snapshot()["joins"] == 3)
            now = progress.snapshot().next_wake_at
            schedule()
            release.set()
            *frames, health = await asyncio.gather(*tasks)
            status = health.runtime_status
            assert health.observed_at == status.last_progress_at == now
            assert status.next_wake_at == progress.snapshot().next_wake_at
            assert status.coordinator.state == "SCHEDULED" and status.mode == "MONITORING"
            scope, = status.scopes
            assert scope.status == "READY" and scope.plan_hash == env.plan_hash
            assert scope.activation_revision == owner.plans[0].activation_revision
            assert str(scope.plan_version_id) == owner.plans[0].plan_version_id
            expected = health.model_dump(mode="json", by_alias=True)
            for frame, sequence in zip(frames, sequences, strict=True):
                assert frame["type"] == "heartbeat" and frame["sequence"] == sequence
                for field in ("runtimeGeneration", "observedAt", "runtimeStatus"):
                    assert frame[field] == expected[field]

            assert len(inventory_reads) == 4 and None not in inventory_reads
            assert set(activation_checks) == set(inventory_reads)
            for reads in inventory_reads.values():
                assert reads == [(env.now, 100, 100), (now, 100, 100)]
            stats = verifier.snapshot()
            assert stats["physical_validations"] == 1 and stats["retry_reuses"] == 4
            assert stats["retained_bytes"] == 0 and reader.outstanding_work == 0
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            await reader.stop()

    try:
        seed(env.sessions, env.now)
        inventory_reads, activation_checks = _record_business_checks(reader, monkeypatch)
        asyncio.run(scenario())
    finally:
        env.close()
