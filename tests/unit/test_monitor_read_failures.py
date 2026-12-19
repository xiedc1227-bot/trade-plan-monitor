"""Diagnose rejected reads without exposing business data or changing public errors."""

import asyncio
from datetime import datetime
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

from trade_plan_monitor.diagnostics import monitor_reads
from trade_plan_monitor.runtime.status_authority import RuntimeReadAuthority
from trade_plan_monitor.state.index_evidence_flights import EvidenceFailure, EvidenceUnavailable
from trade_plan_monitor.web import monitor_read_ownership
from trade_plan_monitor.web.errors import ApiError, ApiErrorCode
from trade_plan_monitor.web.runtime_status_read_service import RuntimeStatusReadService
from trade_plan_monitor.web.runtime_status_websocket import RuntimeStatusEventStream


def reader():
    owner = RuntimeReadAuthority("secret-token", "STOPPED", None, None, owner_absent=True)
    return RuntimeStatusReadService(
        None, lambda: owner, clock=lambda: datetime(2026, 12, 18, tzinfo=ZoneInfo("Asia/Shanghai")),
    )


@pytest.mark.parametrize("reason", [EvidenceFailure.QUEUE_FULL, EvidenceFailure.WAIT_EXPIRED])
def test_heartbeat_and_health_classify_separate_reads_without_logging_payload(caplog, reason):
    service = reader()
    stream = RuntimeStatusEventStream(read_service=service, unit_of_work_factory=lambda: None)
    service._assemble = Mock(side_effect=EvidenceUnavailable("secret-source", reason))

    async def scenario():
        with pytest.raises(ApiError) as failure:
            await stream._current_heartbeat_frame(1)
        assert failure.value.code == ApiErrorCode.SERVICE_UNAVAILABLE
        with monitor_reads.read_origin("/api/v1/health", request_id="a" * 32):
            with pytest.raises(ApiError):
                await service.get_health()
        await service.stop()

    asyncio.run(scenario())
    messages = [r.getMessage() for r in caplog.records if r.name == monitor_reads.__name__]
    assert len(messages) == 2
    assert "source=heartbeat request_id=- " in messages[0]
    assert "source=health request_id=" + "a" * 32 in messages[1]
    for message in messages:
        assert f"stage=snapshot reason={reason.value} at_epoch_ms=" in message
        assert "attempt=1 " in message
        assert "secret" not in message and "queued=" in message and "retained_bytes=" in message


def test_paused_admission_is_not_reported_as_evidence_timeout(caplog):
    service = reader()
    service.begin_shutdown()
    with pytest.raises(ApiError):
        asyncio.run(service.get_dashboard())
    assert "stage=admission reason=READ_PAUSED " in caplog.text
    assert "attempt=0 " in caplog.text


def test_diagnostic_sink_cannot_change_error_or_leak_arbitrary_values(monkeypatch):
    service = reader()
    service._assemble = Mock(side_effect=EvidenceUnavailable("private", "arbitrary"))
    logger = Mock(side_effect=OSError("sink unavailable"))
    monkeypatch.setattr(monitor_reads._LOG, "warning", logger)
    with pytest.raises(ApiError) as failure:
        asyncio.run(service.get_dashboard())
    assert failure.value.code == ApiErrorCode.SERVICE_UNAVAILABLE
    assert "READ_FAILED" in logger.call_args.args
    assert "arbitrary" not in str(logger.call_args) and "private" not in str(logger.call_args)


@pytest.mark.parametrize("expiry", ["snapshot", "authority_after"])
def test_even_the_leading_read_cannot_publish_after_its_original_deadline(
    monkeypatch, caplog, expiry,
):
    service = reader()
    now = 100.0
    monkeypatch.setattr(monitor_read_ownership, "monotonic", lambda: now)
    authority = service._authority
    calls = 0

    def capture():
        nonlocal now, calls
        calls += 1
        if calls == 2 and expiry == "authority_after":
            now += 15
        return authority()

    def snapshot(*args):
        nonlocal now
        if expiry == "snapshot":
            now += 15
        return object(), ()

    service._authority = capture
    service._assemble = snapshot
    service._identities = Mock(return_value=())
    with pytest.raises(ApiError) as failure:
        asyncio.run(service._read())
    assert failure.value.code == ApiErrorCode.SERVICE_UNAVAILABLE
    assert f"stage={expiry} reason=WAIT_EXPIRED" in caplog.text
    assert service._identities.call_count == int(expiry == "authority_after")
    assert not service.outstanding_work
