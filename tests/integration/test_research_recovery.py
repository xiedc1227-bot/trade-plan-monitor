"""Exercise startup recovery against real SQLite and an offline model transport."""

import asyncio
import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import httpx
import pytest
from research_report_fixture import (
    prepare,
    preview,
    report_client,
    respond,
    submit_report,
    write_config,
)
from sqlalchemy import select, text
from test_research_snapshots import API, DAY, SYMBOL, wait_job
from test_research_snapshots import runtime as runtime
from test_runtime_lifecycle import _service as monitor_service

from trade_plan_monitor.research.report_store import ReportStore
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import ResearchRepository, canonical_json


def read_job(runtime, receipt):
    with runtime.research_sessions() as session:
        return session.get(ResearchJob, receipt["jobId"])


def wait_for_claim(runtime, receipt):
    until = monotonic() + 5
    while monotonic() < until:
        row = read_job(runtime, receipt)
        if row.status == "RUNNING":
            assert row.dispatch_started_at is None
            return
        sleep(0.01)
    pytest.fail("report was not claimed")


@pytest.mark.parametrize("change", ["none", "model", "preview_hash", "market"])
def test_interrupted_and_unsent_requests_are_distinguished_on_restart(runtime, tmp_path, change):
    config = write_config(tmp_path)
    started = Event()
    calls = []

    async def interrupted(request):
        calls.append(request.content)
        started.set()
        await asyncio.Event().wait()  # cancelled by normal app teardown

    with report_client(runtime, config, interrupted) as client:
        original = client.get("/api/v1/ai-runtime").json()
        snapshot = prepare(client)
        view = preview(client, snapshot)
        # Send one request and queue another. Default concurrency is one.
        sent = submit_report(client, view)
        assert started.wait(timeout=5)
        queued_view = preview(client, snapshot)
        queued = submit_report(client, queued_view)
        assert read_job(runtime, sent).dispatch_started_at is not None
        assert read_job(runtime, queued).status == "QUEUED"
        assert read_job(runtime, queued).dispatch_started_at is None
        assert calls == [canonical_json(view["requestBody"]).encode()]

    if change == "model":
        write_config(tmp_path, model="replacement-model")
    elif change == "preview_hash":
        with runtime.research_sessions.begin() as session:
            session.get(ResearchJob, queued["jobId"]).preview_hash = "0" * 64
    elif change == "market":
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(SYMBOL, factors={DAY: Decimal("1.1")})

    resumed = []

    async def resumed_model(request):
        resumed.append(request.content)
        return respond(request)

    with report_client(runtime, config, resumed_model) as client:
        current = client.get("/api/v1/ai-runtime").json()
        assert original["providerId"] == current["providerId"]
        assert original["revision"] == current["revision"] == 0
        assert (original["model"] != current["model"]) == (change == "model")
        uncertain = wait_job(client, sent)
        assert uncertain["status"] == "UNKNOWN"
        assert uncertain["errorCode"] == "MODEL_INTERRUPTED"
        result = wait_job(client, queued)
        if change == "none":
            assert result["status"] == "SUCCEEDED", result
            assert resumed == [canonical_json(queued_view["requestBody"]).encode()]
            row = read_job(runtime, queued)
            assert row.dispatch_started_at and row.finished_at
            assert row.result_id == result["resultId"]
            assert json.loads(row.usage)["total_tokens"] == 120
            report = client.get(f"{API}/reports/{row.result_id}").json()
            assert report["previewId"] == queued_view["previewId"]
        else:
            assert result["status"] == "RECONFIRM_REQUIRED", result
            assert result["resultId"] is None
            assert read_job(runtime, queued).dispatch_started_at is None
            assert resumed == []

    # A second restart does not re-dispatch any of the terminal records.
    previous_count = len(resumed)
    with report_client(runtime, config, resumed_model) as client:
        assert wait_job(client, sent) == uncertain
        assert wait_job(client, queued) == result
    assert len(resumed) == previous_count


@pytest.mark.parametrize("rotate_secret", [False, True])
def test_claimed_unsent_report_survives_restart_and_resolves_credentials_at_send(
    runtime, tmp_path, rotate_secret
):
    config = write_config(tmp_path)
    calls = []

    async def handler(request):
        calls.append(request)
        return respond(request)

    with report_client(runtime, config, handler) as client:
        view = preview(client, prepare(client))
        slot = client.app.state.ai_web_lifecycle._extraction_slots
        # Hold the occupied capacity through shutdown. The job is RUNNING but
        # has never submitted a request or committed a dispatch marker.
        assert slot.acquire(blocking=False)
        receipt = submit_report(client, view)
        wait_for_claim(runtime, receipt)
    slot.release()
    assert not calls
    original = "fixture-secret-value"
    expected = "replacement-key" if rotate_secret else original
    if rotate_secret:
        config.write_text(config.read_text("utf-8").replace(original, expected), encoding="utf-8")
    with report_client(runtime, config, handler) as client:
        job = wait_job(client, receipt)
        assert job["status"] == "SUCCEEDED", job
    assert len(calls) == 1
    assert calls[0].headers["authorization"] == f"Bearer {expected}"
    assert calls[0].content == canonical_json(view["requestBody"]).encode()
    assert original.encode() not in calls[0].content and expected.encode() not in calls[0].content


@pytest.mark.parametrize("change", ["model", "preview_hash", "market"])
def test_waiting_report_rechecks_frozen_identity_after_acquiring_slot(runtime, tmp_path, change):
    config = write_config(tmp_path)
    calls = []

    async def handler(request):
        calls.append(request.content)
        return respond(request)

    with report_client(runtime, config, handler) as client:
        view = preview(client, prepare(client))
        with client.app.state.ai_web_lifecycle._extraction_slots:
            receipt = submit_report(client, view)
            wait_for_claim(runtime, receipt)
            if change == "model":
                write_config(tmp_path, model="replaced-before-dispatch")
            elif change == "preview_hash":
                with runtime.research_sessions.begin() as session:
                    session.get(ResearchJob, receipt["jobId"]).preview_hash = "0" * 64
            else:
                with runtime.research_sessions.begin() as session:
                    ResearchRepository(session).correct_inputs(
                        SYMBOL, factors={DAY: Decimal("1.1")}
                    )
        result = wait_job(client, receipt)
        assert result["status"] == "RECONFIRM_REQUIRED", result
        assert read_job(runtime, receipt).dispatch_started_at is None
        assert not calls


@pytest.mark.parametrize("phase", ["save_command", "mark_dispatch"])
def test_binding_drift_while_waiting_for_the_sqlite_writer(runtime, tmp_path, monkeypatch, phase):
    config = write_config(tmp_path)
    calls = []

    async def handler(request):
        calls.append(request.content)
        return respond(request)

    with report_client(runtime, config, handler) as client:
        view = preview(client, prepare(client))
        original = getattr(ReportStore, phase)

        def change_after_preflight(*args, **kwargs):
            write_config(tmp_path, model="changed-during-write")
            return original(*args, **kwargs)

        monkeypatch.setattr(ReportStore, phase, change_after_preflight)
        if phase == "save_command":
            submit_report(client, view, status=409)
            with runtime.research_sessions() as session:
                assert session.scalar(select(ResearchJob).filter_by(kind="REPORT")) is None
        else:
            receipt = submit_report(client, view)
            assert wait_job(client, receipt)["status"] == "RECONFIRM_REQUIRED"
            assert read_job(runtime, receipt).dispatch_started_at is None
        assert calls == []


def test_existing_extraction_gets_shared_slot_before_a_waiting_report(runtime, tmp_path):
    order = []

    async def handler(request):
        if len(json.loads(request.content)["messages"]) == 1:
            order.append("extract")
            return httpx.Response(400)  # closed failure, no retries or drafts
        order.append("report")
        return respond(request)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        view = preview(client, prepare(client))
        # Occupy the single shared model slot, queue research first and then extraction.
        with client.app.state.ai_web_lifecycle._extraction_slots:
            receipt = submit_report(client, view)
            wait_for_claim(runtime, receipt)
            response = client.post(
                "/api/v1/plan-extractions",
                json={
                    "providerId": view["providerId"],
                    "expectedRevision": 0,
                    "sourceText": "华亚智能：回踩 20.10 至 20.50 分批关注。",
                },
                headers={"Idempotency-Key": uuid4().hex},
            )
            assert response.status_code == 202, response.text
            assert response.json()["status"] == "QUEUED"
            assert order == []
        assert wait_job(client, receipt)["status"] == "SUCCEEDED"
        assert order == ["extract", "report"]


def test_read_timeout_does_not_hold_writer_or_starve_monitor_heartbeat(runtime, tmp_path, caplog):
    caplog.set_level("DEBUG", logger="trade_plan_monitor")
    config = write_config(tmp_path)
    started, beat, release = Event(), Event(), Event()
    calls = []

    async def timeout(request):
        calls.append(request.content)
        started.set()
        while not release.is_set():
            await asyncio.sleep(0.01)
        raise httpx.ReadTimeout("private diagnostic")

    with runtime.research_sessions.begin() as session:
        path = session.get_bind().url.database
        session.execute(text("CREATE TABLE heartbeat_probe(n INTEGER)"))

    class Liveness:
        async def admit(self):
            pass

        async def heartbeat(self):
            if started.is_set() and not beat.is_set() and not release.is_set():
                # An independent writer with no lock wait can only commit outside
                # the research transaction. This is the monitor's actual heartbeat loop.
                with closing(sqlite3.connect(path, timeout=0)) as db:
                    db.execute("INSERT INTO heartbeat_probe VALUES (1)")
                    db.commit()
                beat.set()

    monitor = monitor_service(liveness_owner=Liveness(), heartbeat_interval_seconds=0.01)
    runtime.start, runtime.stop = monitor.start, monitor.stop
    key = uuid4().hex
    with report_client(runtime, config, timeout) as client:
        view = preview(client, prepare(client))
        receipt = submit_report(client, view, key=key)
        try:
            assert started.wait(timeout=5)
            assert beat.wait(timeout=5)
            with runtime.research_sessions() as session:
                assert session.scalar(text("SELECT count(*) FROM heartbeat_probe")) == 1
            assert read_job(runtime, receipt).status == "RUNNING"
        finally:
            release.set()
        unknown = wait_job(client, receipt)
        assert unknown["status"] == "UNKNOWN"
        assert unknown["errorCode"] == "MODEL_TIMEOUT"
        assert "private diagnostic" not in str(unknown)
        assert submit_report(client, view, key=key)["jobId"] == receipt["jobId"]
        assert len(calls) == 1
        for marker in ("fixture-secret-value", "private diagnostic", "evidence_id", "quote.price"):
            assert marker not in caplog.text


def test_atomic_success_rolls_back_document_when_receipt_write_fails(runtime, tmp_path):
    config = write_config(tmp_path)
    calls = []

    async def handler(request):
        calls.append(request.content)
        return respond(request)

    key = uuid4().hex
    with report_client(runtime, config, handler) as client:
        view = preview(client, prepare(client))
        with runtime.research_sessions.begin() as session:
            session.execute(
                text("""
                CREATE TRIGGER fail_after_report_insert BEFORE UPDATE OF status ON research_jobs
                WHEN NEW.kind = 'REPORT' AND NEW.status = 'SUCCEEDED'
                  AND EXISTS(SELECT 1 FROM research_documents WHERE document_id = NEW.result_id)
                BEGIN SELECT RAISE(ABORT, 'injected receipt write failure'); END
            """)
            )
        receipt = submit_report(client, view, key=key)
        unknown = wait_job(client, receipt)
        assert unknown["status"] == "UNKNOWN", unknown
        assert unknown["errorCode"] == "RESEARCH_DISPATCH_UNKNOWN"
        assert unknown["resultId"] is None
        assert json.loads(read_job(runtime, receipt).usage) == {}
        with runtime.research_sessions() as session:
            assert session.scalar(select(ResearchDocument).filter_by(kind="REPORT")) is None
    with report_client(runtime, config, handler) as client:
        assert submit_report(client, view, key=key)["jobId"] == receipt["jobId"]
        assert wait_job(client, receipt) == unknown
    assert len(calls) == 1
