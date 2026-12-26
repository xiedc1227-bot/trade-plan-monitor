"""Verify exact model payloads, proposal receipts, import provenance and recovery."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from threading import Event
from uuid import uuid4

import pytest
from research_proposal_fixture import (
    OfflineModel,
    binding,
    configure,
    confirm,
    pending,
    plan_command,
    proposal_command,
    read,
    submit_proposal,
    transfer,
)
from research_report_fixture import post, report_client, respond
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import set_committed_value
from test_research_recovery import read_job, wait_for_claim
from test_research_snapshots import API, DAY, SYMBOL, wait_job
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.ai.prompts import PLAN_EXTRACTION_PROMPT_V14, build_plan_extraction_prompt
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchImport
from trade_plan_monitor.state.research_repository import ResearchRepository, canonical_json


def test_preview_to_import_is_exact_single_use_and_private(runtime, tmp_path):
    model = OfflineModel()
    config = configure(runtime, tmp_path)
    key = uuid4().hex
    with report_client(runtime, config, model) as client:
        plan = pending(client)
        assert plan["status"] == "PENDING" and "requestBody" not in plan
        assert len(plan["candidates"]) == 2
        confirmed = confirm(client, plan)
        assert not model.calls
        receipt = submit_proposal(client, confirmed, key)
        job = wait_job(client, receipt)
        result = read(client, job)
        assert result["importable"], result
        assert result["inputId"] == confirmed["inputId"]
        assert "76543.21" in result["sectionB"] and "76543.21" not in result["sectionA"]
        assert len(result["rules"]) == 2
        assert submit_proposal(client, confirmed, key) == receipt
        submit_proposal(client, confirmed, status=409)
        assert model.calls == [canonical_json(confirmed["requestBody"]).encode()]
        assert all(
            k not in model.calls[0]
            for k in [b"costFen", b"7654321", b"fixture-secret", b"inventoryRevision"]
        )
        source = transfer(client, result, key=key)
        assert transfer(client, result, key=key) == source
        assert (
            source["sourceText"] == result["sectionA"]
            and "人工研究附件" not in source["sourceText"]
        )
        assert source["sourceHash"] == sha256(result["sectionA"].encode()).hexdigest()
        with runtime.research_sessions() as session:
            trace = session.get(ResearchImport, source["importId"])
            assert trace.original_source_hash == source["sourceHash"]
            assert trace.proposal_id == result["proposalId"]
            assert not trace.edited and not trace.plan_version_id and not trace.extraction_id
    with report_client(runtime, config, model) as client:
        assert read(client, job) == result
        assert transfer(client, result, key=key) == source
        assert len(model.calls) == 1


def test_excluded_choice_is_never_sent_and_corrupts_entire_reply(runtime, tmp_path):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        plan = pending(client)
        excluded = plan["candidates"][1]
        view = confirm(client, plan, 1)

        def inject(reply):
            reply["choices"].append(
                {k: excluded[k] for k in ("candidateId", "levelId", "evidenceRefs")}
            )

        model.edit = inject
        job = wait_job(client, submit_proposal(client, view))
        assert job["status"] == "FAILED" and job["resultId"] is None
        assert job["errorCode"] == "RESEARCH_RESPONSE_INVALID"
        payload = json.loads(model.calls[0])["messages"][1]["content"]
        assert excluded["candidateId"] not in payload and excluded["levelId"] not in payload
        assert len(json.loads(payload)["candidates"]) == 1


@pytest.mark.parametrize(
    "mode", ["price", "shares", "action", "truncated", "empty", "reference", "duplicate"]
)
def test_provider_has_no_authority_to_edit_proposals(runtime, tmp_path, mode):
    model = OfflineModel()

    def alter(reply):
        item = reply["choices"][0]
        if mode == "empty":
            reply["choices"] = []
        elif mode == "truncated":
            model.finish = "length"
        elif mode == "duplicate":
            reply["choices"].append(item)
        elif mode == "reference":
            item["evidenceRefs"][1] = "unknown"
        else:
            field, value = {
                "price": ("priceFen", 1125),
                "shares": ("quantity", 90000),
                "action": ("purpose", "BUY"),
            }[mode]
            item[field] = value

    model.edit = alter
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        view = confirm(client, pending(client))
        job = wait_job(client, submit_proposal(client, view))
        assert len(model.calls) == 1
        if mode == "empty":
            result = read(client, job)
            assert not result["importable"] and result["sectionA"] == "暂不提供可导入正文。"
            transfer(client, result, status=422)
        else:
            assert job["status"] == "FAILED" and job["resultId"] is None


@pytest.mark.parametrize("phase", ["confirm", "submit", "transfer", "history", "revoked"])
def test_stale_market_and_unavailable_authority_block_even_after_cache_hit(
    runtime, tmp_path, phase
):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        plan = pending(client)
        report_path = f"{API}/reports/{plan['reportId']}"
        assert client.get(report_path).status_code == 200
        if phase != "confirm":
            view = confirm(client, plan)
        key = uuid4().hex
        if phase not in ("confirm", "submit"):
            job = wait_job(client, submit_proposal(client, view))
            result = read(client, job)
            assert result["importable"]
            transfer(client, result, key=key)
        if phase == "history":
            runtime.instant += timedelta(days=1)
        elif phase == "revoked":
            runtime.revoked = True
        else:
            with runtime.research_sessions.begin() as session:
                ResearchRepository(session).correct_inputs(SYMBOL, factors={DAY: Decimal("1.2")})
        assert client.get(report_path).status_code == 200
        if phase == "confirm":
            confirm(client, plan, status=409)
        elif phase == "submit":
            submit_proposal(client, view, status=409)
        else:
            historical = read(client, job)
            assert not historical["importable"] and historical["sectionA"] == result["sectionA"]
            transfer(client, result, key=key, status=409)
            transfer(client, result, status=409)
        assert len(model.calls) == (0 if phase in ("confirm", "submit") else 1)


@pytest.mark.parametrize("field", ["proposalHash", "modelBindingHash", "providerId"])
def test_prepare_import_rejects_changed_provenance(runtime, tmp_path, field):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        result = read(
            client, wait_job(client, submit_proposal(client, confirm(client, pending(client))))
        )
        bad = str(uuid4()) if field == "providerId" else "0" * 64
        transfer(client, result, status=409, **{field: bad})
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ResearchImport)) == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"prompt": "plan-extract-v12"},
        {"clauses": False},
        {"enabled": False},
        {"model": "replacement"},
    ],
)
def test_restart_changes_import_authority_without_rewriting_history(runtime, tmp_path, changes):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        plan = pending(client)
        job = wait_job(client, submit_proposal(client, confirm(client, plan)))
        result = read(client, job)
        assert result["importable"]
    with report_client(runtime, configure(runtime, tmp_path, **changes), model) as client:
        historical = read(client, job)
        assert historical["proposalHash"] == result["proposalHash"] and not historical["importable"]
        transfer(client, result, status=409)
        if changes.get("enabled") is False:
            post(client, "plan-inputs", plan_command(client), status=409)
        assert len(model.calls) == 1


@pytest.mark.parametrize("options", [{"prompt": "plan-extract-v12"}, {"clauses": False}])
def test_non_v14_or_clause_disabled_extractor_cannot_receive_even_current_proposal(
    runtime, tmp_path, options
):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path, **options), model) as client:
        view = confirm(client, pending(client))
        job = wait_job(client, submit_proposal(client, view))
        result = read(client, job)
        assert result["sectionA"].startswith("A：") and not result["importable"]
        assert result["reasonCodes"] == ["EXTRACTION_UNAVAILABLE"]
        transfer(client, result, status=409)


@pytest.mark.parametrize("restart", ["same", "model", "disabled", "reselected"])
def test_unsent_recovery_requires_current_model_and_confirmed_leaf(runtime, tmp_path, restart):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        original = client.get("/api/v1/ai-runtime").json()
        view = confirm(client, pending(client))
        slots = client.app.state.ai_web_lifecycle._extraction_slots
        assert slots.acquire(blocking=False)
        receipt = submit_proposal(client, view)
        wait_for_claim(runtime, receipt)
        if restart == "reselected":
            confirm(client, view, count=1)
    slots.release()
    assert not model.calls
    config = configure(
        runtime,
        tmp_path,
        enabled=restart != "disabled",
        model="new-model" if restart == "model" else "local-proposal",
    )
    with report_client(runtime, config, model) as client:
        current = client.get("/api/v1/ai-runtime").json()
        assert (
            original["providerId"] == current["providerId"]
            and original["revision"] == current["revision"] == 0
        )
        job = wait_job(client, receipt)
        if restart == "same":
            result = read(client, job)
            assert result["importable"]
            assert model.calls == [canonical_json(view["requestBody"]).encode()]
        else:
            assert job["status"] == "RECONFIRM_REQUIRED"
            assert not model.calls and read_job(runtime, receipt).dispatch_started_at is None


def test_crash_after_dispatch_does_not_repeat_ambiguous_proposal(runtime, tmp_path):
    sent = Event()
    model = OfflineModel()

    async def interrupted(request):
        data = json.loads(json.loads(request.content)["messages"][1]["content"])
        if "candidates" in data:
            sent.set()
            await asyncio.Event().wait()
        return respond(request)

    with report_client(runtime, configure(runtime, tmp_path), interrupted) as client:
        view = confirm(client, pending(client))
        receipt = submit_proposal(client, view)
        assert sent.wait(timeout=5)
        assert read_job(runtime, receipt).dispatch_started_at is not None
        # A second writer can supersede the input while the network is blocked.
        confirm(client, view, count=1)
    with report_client(runtime, configure(runtime, tmp_path, model="changed"), model) as client:
        job = wait_job(client, receipt)
        assert job["status"] == "UNKNOWN" and job["errorCode"] == "MODEL_INTERRUPTED"
        assert not model.calls


@pytest.mark.parametrize("change", ["model", "proposal"])
def test_config_change_during_final_verification_rolls_back_marker(
    runtime, tmp_path, monkeypatch, change
):
    model = OfflineModel()
    path = configure(runtime, tmp_path)
    with report_client(runtime, path, model) as client:
        view = confirm(client, pending(client))
        slots = client.app.state.ai_web_lifecycle._extraction_slots
        assert slots.acquire(blocking=False)
        try:
            receipt = submit_proposal(client, view)
            wait_for_claim(runtime, receipt)

            def drift():
                text = path.read_text(encoding="utf-8")
                if change == "model":
                    text = text.replace("local-proposal", "another-model")
                else:
                    text = text.replace("proposal_enabled: true", "proposal_enabled: false")
                path.write_text(text, encoding="utf-8")

            monkeypatch.setattr(runtime, "ensure_local_current", drift)
        finally:
            slots.release()
        assert wait_job(client, receipt)["status"] == "RECONFIRM_REQUIRED"
        assert read_job(runtime, receipt).dispatch_started_at is None and not model.calls


@pytest.mark.parametrize("shortfall", [0, 1])
def test_transfer_requires_capacity_for_the_complete_v14_prompt(runtime, tmp_path, shortfall):
    model = OfflineModel()
    path = configure(runtime, tmp_path)
    with report_client(runtime, path, model) as client:
        command = plan_command(client)
        proposal = confirm(client, post(client, "plan-inputs", command))
        source = read(client, wait_job(client, submit_proposal(client, proposal)))["sectionA"]
    full = build_plan_extraction_prompt(source, prompt_version=PLAN_EXTRACTION_PROMPT_V14)
    limit = len(full) - shortfall
    assert limit > len(source)
    path.write_text(path.read_text(encoding="utf-8").replace("50000", str(limit)), encoding="utf-8")
    # Reconfirm the existing report with the newly bound model and limit.
    with report_client(runtime, path, model) as client:
        fresh = post(client, "plan-inputs", {**command, **binding(client)})
        view = confirm(client, fresh)
        result = read(client, wait_job(client, submit_proposal(client, view)))
        assert result["sectionA"] == source
        assert result["importable"] is (shortfall == 0)
        transfer(client, result, status=409 if shortfall else 200)
        assert len(model.calls) == 2


@pytest.mark.parametrize("same_key", [True, False])
def test_parallel_submit_can_reserve_one_dispatch(runtime, tmp_path, same_key):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        view = confirm(client, pending(client))
        key = uuid4().hex

        def send(i):
            return client.post(
                f"{API}/proposals",
                json=proposal_command(view),
                headers={"Idempotency-Key": key if same_key or not i else uuid4().hex},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(send, range(2)))
        assert sorted(r.status_code for r in results) == ([202, 202] if same_key else [202, 409])
        identifiers = {r.json()["jobId"] for r in results if r.status_code == 202}
        assert len(identifiers) == 1
        read(client, wait_job(client, {"jobId": identifiers.pop()}))
        assert len(model.calls) == 1


def test_late_proposal_after_reselection_is_read_only(runtime, tmp_path):
    started, release = Event(), Event()
    model = OfflineModel()

    async def paused(request):
        result = model(request)
        if model.calls:
            started.set()
            async with asyncio.timeout(8):
                while not release.is_set():
                    await asyncio.sleep(0.01)
        return result

    with report_client(runtime, configure(runtime, tmp_path), paused) as client:
        initial = confirm(client, pending(client))
        receipt = submit_proposal(client, initial)
        assert started.wait(5)
        try:
            current = confirm(client, initial, 1)
        finally:
            release.set()
        past = read(client, wait_job(client, receipt))
        assert not past["importable"] and past["inputId"] == initial["inputId"]
        transfer(client, past, status=409)
        latest = read(client, wait_job(client, submit_proposal(client, current)))
        assert latest["importable"] and latest["inputId"] == current["inputId"]
        assert len(latest["rules"]) == 1 and len(model.calls) == 2


def test_storage_integrity_is_rechecked_despite_cached_report(runtime, tmp_path):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        plan = pending(client)
        view = confirm(client, plan)
        job = wait_job(client, submit_proposal(client, view))
        result = read(client, job)
        assert result["importable"]
        # SQLite refuses direct edits. Simulate corruption on read instead of
        # weakening that trigger, keeping this fault local to the test.
        with pytest.raises(IntegrityError, match="immutable research evidence"):
            with runtime.research_sessions.begin() as session:
                report = session.get(ResearchDocument, plan["reportId"])
                report.payload = "{}"

        def corrupt(report, context):
            if report.document_id == plan["reportId"]:
                set_committed_value(report, "payload", "{}")

        event.listen(ResearchDocument, "load", corrupt)
        try:
            assert not read(client, job)["importable"]
            transfer(client, result, status=409)
        finally:
            event.remove(ResearchDocument, "load", corrupt)
        assert len(model.calls) == 1
