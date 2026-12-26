"""Exercise report APIs with real snapshots, SQLite and recorded single-attempt model calls."""

import json
import re
import socket
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from research_report_fixture import (
    post,
    prepare,
    preview,
    preview_command,
    report_client,
    report_command,
    respond,
    submit_report,
    write_config,
)
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from test_chart_series import read as chart
from test_research_snapshots import API, DAY, SYMBOL, client_for, submit, wait_job
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.cache import Namespace
from trade_plan_monitor.cache.memory import MemoryStore
from trade_plan_monitor.config import CacheConfiguration, ChartConfiguration, ResearchConfiguration
from trade_plan_monitor.research.cn_prompt import REPORT_PROMPT_VERSION
from trade_plan_monitor.research.report_store import ReportStore
from trade_plan_monitor.state.models import ActivePlan
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

REPORTS = f"{API}/reports"


@pytest.fixture
def calls():
    return []


@pytest.fixture
def model(calls):
    async def handler(request):
        calls.append(request.content)
        return respond(request)

    return handler


def generate(client, snap, key=None):
    view = preview(client, snap)
    job = wait_job(client, submit_report(client, view, key))
    assert job["status"] == "SUCCEEDED", job
    return load_report(client, job["resultId"])


def load_report(client, identifier):
    res = client.get(f"{REPORTS}/{identifier}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["reportId"] == identifier
    assert body["reportHash"] == content_hash({k: v for k, v in body.items() if k != "reportHash"})
    return body


def test_capabilities_and_exact_outbound_immutable_body(runtime, tmp_path, model, calls, caplog):
    path = write_config(tmp_path)
    with report_client(runtime, path, model) as client:
        runtime_view = client.get("/api/v1/ai-runtime").json()
        cap = client.get(f"{API}/capabilities").json()
        assert cap["enabled"]
        ops = {r["operation"]: r for r in cap["operations"]}
        assert set(ops) == {"EXTRACT_PLAN", "RESEARCH_REPORT", "PLAN_PROPOSAL"}
        assert len({op["modelBindingHash"] for op in ops.values()}) == 3
        assert ops["RESEARCH_REPORT"]["available"]
        assert ops["EXTRACT_PLAN"]["providerId"] == runtime_view["providerId"]
        assert not ops["EXTRACT_PLAN"]["canImport"]
        assert "EXTRACTION_V14_REQUIRED" in ops["EXTRACT_PLAN"]["reasonCodes"]
        assert not ops["PLAN_PROPOSAL"]["available"]
        snap = prepare(client)
        key = uuid4().hex
        view = preview(client, snap, key)
        assert preview(client, snap, key) == view
        assert not calls
        body = view["requestBody"]
        assert [m["role"] for m in body["messages"]] == ["system", "user"]
        evidence = json.loads(body["messages"][1]["content"])
        assert evidence["snapshot_id"] == snap["snapshotId"]
        assert evidence["as_of"] == snap["asOf"]
        assert evidence["retrieved_at"] == snap["retrievedAt"]
        assert evidence["quality"]["coverage_ratio"] == snap["quality"]["coverageRatio"]
        assert evidence["quality"]["freshness_ratio"] == snap["quality"]["freshnessRatio"]
        assert {o["evidence_id"]: o["as_of"] for o in evidence["observations"]} == {
            o["evidenceId"]: o["asOf"] for o in snap["evidence"]["observations"]
        }
        assert view["previewHash"] == content_hash(
            {
                "requestBody": body,
                "omissions": view["omissions"],
                "modelBindingHash": ops["RESEARCH_REPORT"]["modelBindingHash"],
            }
        )
        receipt = submit_report(client, view, key=key)
        job = wait_job(client, receipt)
        assert job["status"] == "SUCCEEDED", job
        report = load_report(client, job["resultId"])
        assert report["snapshot"] == snap
        assert report["directionalAllowed"] and report["rawConfidence"] == 90
        assert submit_report(client, view, key=key) == receipt
        assert calls == [canonical_json(body).encode()]
        assert client.get("/api/v1/ai-runtime").json() == runtime_view
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ActivePlan)) == 0
            docs = list(session.scalars(select(ResearchDocument)))
            assert {r.kind for r in docs} == {"SNAPSHOT", "REPORT_PREVIEW", "REPORT"}
            assert all("fixture-secret-value" not in r.payload for r in docs)
        for private in ("fixture-secret-value", "currentQty", "costFen", "brokerAccount"):
            assert private not in canonical_json([cap, view, report]) + caplog.text
        assert body["messages"][1]["content"] not in caplog.text


@pytest.mark.parametrize(
    "summary",
    ["建议在 9.60 元止损，目标看至 12.80 元。", "若失守前低，可考虑新建空单。"],
    ids=["priced-instruction", "short-entry"],
)
def test_trade_instruction_summary_fails_instead_of_being_saved(runtime, tmp_path, summary):
    def handler(request):
        response = respond(request)
        body = response.json()
        content = json.loads(body["choices"][0]["message"]["content"])
        content["summary"] = summary
        body["choices"][0]["message"]["content"] = json.dumps(content, ensure_ascii=False)
        return httpx.Response(200, json=body)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        job = wait_job(client, submit_report(client, preview(client, prepare(client))))
        assert job["status"] == "FAILED", job
        assert job["errorCode"] == "RESEARCH_RESPONSE_INVALID"
        assert job["resultId"] is None
        with runtime.research_sessions() as session:
            kinds = {r.kind for r in session.scalars(select(ResearchDocument))}
        assert "REPORT" not in kinds


def test_prompt_v2_requires_qualitative_cited_prose(runtime, tmp_path, model, calls):
    assert REPORT_PROMPT_VERSION == "cn-research-v2"
    with report_client(runtime, write_config(tmp_path), model) as client:
        system = preview(client, prepare(client))["requestBody"]["messages"][0]["content"]
    for rule in (
        "summary、analysis、risks 和 evidence_claims.text 只写定性文字，不写具体数值",
        "禁止猜测、取整或推算价格、ATR 及价位",
        "禁止把 MA 或 BOLL 改称支撑或压力",
        "不写目标或止损指令",
        "证据缺项用独立句子说明",
        "evidence_refs 逐字复制",
        "一条真实且有引用的 thesis",
        "覆盖不足",
    ):
        assert rule in system
    assert not any(word in system.lower() for word in ("开空", "做空", "short"))
    # The confidence range is the only number the model is shown.
    assert re.findall(r"\d+(?:\.\d+)?", system) == ["0", "100"]
    assert not calls


FABRICATED = "支撑位 98765.43 元。"


@pytest.mark.parametrize(
    ("field", "text", "reason"),
    [
        ("summary", FABRICATED, "unsupported_level:summary"),
        ("analysis.technical", FABRICATED, "unsupported_level:analysis.technical"),
        ("analysis.fundamental", FABRICATED, "unsupported_level:analysis.fundamental"),
        ("analysis.sentiment", FABRICATED, "unsupported_level:analysis.sentiment"),
        ("risks", FABRICATED, "unsupported_level:risks"),
        ("evidence_claims.text", FABRICATED, "unsupported_level:evidence_claims.text"),
        ("risks", "止损设在 98765.43 元。", "priced_instruction:risks"),
        ("summary", "可考虑新建空单 98765.43。", "short_entry:summary"),
        ("model_note", FABRICATED, "schema"),
    ],
)
def test_rejected_response_keeps_only_usage_and_safe_reason(
    runtime, tmp_path, calls, caplog, field, text, reason
):
    usage = {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}

    def handler(request):
        calls.append(request.content)
        body = respond(request).json()
        content = json.loads(body["choices"][0]["message"]["content"])
        if field == "risks":
            content["risks"] = [text]
        elif field == "evidence_claims.text":
            content["evidence_claims"][0]["text"] = text
        elif field.startswith("analysis."):
            content["analysis"][field.removeprefix("analysis.")] = text
        else:
            content[field] = text
        body["choices"][0]["message"]["content"] = json.dumps(content, ensure_ascii=False)
        body["usage"] = usage
        return httpx.Response(200, json=body)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        view = preview(client, prepare(client))
        key = uuid4().hex
        receipt = submit_report(client, view, key)
        job = wait_job(client, receipt)
        assert job["status"] == "FAILED", job
        assert job["errorCode"] == "RESEARCH_RESPONSE_INVALID"
        assert job["resultId"] is None
        assert job["warnings"] == [f"response_rejected:{reason}"]
        # Neither a replay nor a new key may dispatch the consumed preview again.
        assert submit_report(client, view, key) == receipt
        submit_report(client, view, status=409)
        assert len(calls) == 1
        with runtime.research_sessions() as session:
            row = session.scalar(select(ResearchJob).where(ResearchJob.kind == "REPORT"))
            assert json.loads(row.usage) == usage
            docs = list(session.scalars(select(ResearchDocument)))
            assert "REPORT" not in {doc.kind for doc in docs}
            jobs = session.execute(select(ResearchJob.__table__)).all()
            # str(row) may be truncated, so every column value is inspected in full.
            stored = [str(value) for row in jobs for value in row]
            stored += [doc.payload for doc in docs]
        for private in ("98765.43", "model_note"):
            assert not any(private in value for value in stored)
            assert private not in canonical_json(job) + caplog.text


def test_multiple_rejected_fields_are_reported_once_each(runtime, tmp_path):
    def handler(request):
        body = respond(request).json()
        content = json.loads(body["choices"][0]["message"]["content"])
        content["summary"] = FABRICATED
        content["risks"] = ["止损设在 98765.43 元。"] * 2
        claim = {**content["evidence_claims"][0], "text": FABRICATED}
        content["evidence_claims"] = [claim, claim]
        body["choices"][0]["message"]["content"] = json.dumps(content, ensure_ascii=False)
        return httpx.Response(200, json=body)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        job = wait_job(client, submit_report(client, preview(client, prepare(client))))
        assert job["status"] == "FAILED", job
        assert job["errorCode"] == "RESEARCH_RESPONSE_INVALID"
        assert job["resultId"] is None
        assert job["warnings"] == [
            "response_rejected:priced_instruction:risks",
            "response_rejected:unsupported_level:evidence_claims.text",
            "response_rejected:unsupported_level:summary",
        ]


def test_invalid_references_are_dropped_and_raw_tendency_survives(runtime, tmp_path):
    with report_client(
        runtime, write_config(tmp_path), lambda req: respond(req, bad_reference=True)
    ) as client:
        report = generate(client, prepare(client))
        assert report["rawDecision"] == "BUY" and report["rawConfidence"] == 90
        assert report["decision"] == "HOLD" and report["confidence"] <= 35
        assert not report["directionalAllowed"] and not report["evidenceClaims"]
        assert "missing_supported_thesis" in report["gateReasons"]
        assert "ev_wrong" not in canonical_json(report)


@pytest.mark.parametrize("field", ["snapshotId", "snapshotHash", "providerId", "modelBindingHash"])
def test_preview_checks_identity_before_generation(runtime, tmp_path, model, calls, field):
    with report_client(runtime, write_config(tmp_path), model) as client:
        command = preview_command(client, prepare(client))
        command[field] = "a" * 64 if field.endswith("Hash") else str(uuid4())
        post(client, "report-previews", command, status=409)
        assert calls == []


@pytest.mark.parametrize("field", ["previewId", "previewHash", "providerId", "modelBindingHash"])
def test_unconfirmed_or_changed_preview_never_calls_model(runtime, tmp_path, model, calls, field):
    with report_client(runtime, write_config(tmp_path), model) as client:
        view = preview(client, prepare(client))
        command = report_command(view)
        post(client, "reports", {**command, "costFen": 1}, status=422)
        post(client, "reports", {**command, "requestBody": {}}, status=422)
        assert client.post(REPORTS, json=command).status_code == 422
        command[field] = "a" * 64 if field.endswith("Hash") else str(uuid4())
        post(client, "reports", command, status=409)
        assert calls == []


@pytest.mark.parametrize("cause", ["calendar", "correction", "config", "disabled"])
def test_inputs_are_current_on_enqueue(runtime, tmp_path, calls, model, cause):
    path = write_config(tmp_path)
    with report_client(runtime, path, model) as client:
        view = preview(client, prepare(client))
        if cause == "calendar":
            runtime.instant += timedelta(days=1)
        elif cause == "correction":
            with runtime.research_sessions.begin() as session:
                ResearchRepository(session).correct_inputs(SYMBOL, factors={DAY: Decimal("1.1")})
        elif cause == "config":
            write_config(tmp_path, "different-model")
        else:
            path.write_text(path.read_text().replace("enabled: true", "enabled: false"))
        submit_report(client, view, status=409)
        assert not calls


def test_racing_confirmations_share_one_receipt_while_other_commands_conflict(
    runtime, tmp_path, calls, model
):
    with report_client(runtime, write_config(tmp_path), model) as client:
        snap = prepare(client)
        key = uuid4().hex
        with ThreadPoolExecutor(4) as pool:
            views = list(pool.map(lambda _: preview(client, snap, key), range(4)))
            assert all(v == views[0] for v in views)
            receipts = list(pool.map(lambda v: submit_report(client, v, key), views))
        assert all(r == receipts[0] for r in receipts)
        assert wait_job(client, receipts[0])["status"] == "SUCCEEDED"
        submit_report(client, views[0], status=409)
        another = prepare(client)
        post(client, "report-previews", preview_command(client, another), key, 409)
        submit_report(client, preview(client, another), key, status=409)
        assert len(calls) == 1
        with runtime.research_sessions() as session:
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(ResearchJob)
                    .where(ResearchJob.kind == "REPORT")
                )
                == 1
            )


def test_history_cursor_and_old_charts_survive_correction_disable_and_restart(
    runtime, tmp_path, calls, model
):
    runtime.chart_configuration = ChartConfiguration(enhanced_enabled=True)
    with report_client(runtime, write_config(tmp_path), model) as client:
        original = prepare(client)
        old = generate(client, original)
        old_chart = chart(client, snapshotId=old["snapshotId"]).json()
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(
                SYMBOL, factors={DAY - timedelta(days=4): Decimal("1.1")}
            )
        second = generate(client, prepare(client))
        assert old["seriesHash"] != second["seriesHash"]
        assert old["snapshot"]["indicators"]["MA20"] != second["snapshot"]["indicators"]["MA20"]
        for report in (old, second):
            bars = chart(client, snapshotId=report["snapshotId"]).json()
            assert bars["seriesHash"] == report["seriesHash"]
            assert (
                bars["items"][-1]["indicators"]["MA20"] == report["snapshot"]["indicators"]["MA20"]
            )
        first_page = client.get(REPORTS, params={"symbol": SYMBOL, "limit": 1}).json()
        assert first_page["items"][0]["reportId"] == second["reportId"]
        assert first_page["nextCursor"] == second["reportId"]
        newest = generate(client, prepare(client))
        cursor = first_page["nextCursor"]
        page = client.get(REPORTS, params={"symbol": SYMBOL, "cursor": cursor, "limit": 1}).json()
        assert [r["reportId"] for r in page["items"]] == [old["reportId"]]
        assert page["nextCursor"] is None
        assert (
            client.get(REPORTS, params={"symbol": "600000.SH", "cursor": cursor}).status_code == 422
        )
        assert client.get(REPORTS, params={"symbol": SYMBOL, "limit": 101}).status_code == 422
        assert client.get(f"{REPORTS}/{original['snapshotId']}").status_code == 404
    runtime.research_configuration = ResearchConfiguration()
    with client_for(runtime) as client:
        assert not client.get(f"{API}/capabilities").json()["enabled"]
        assert load_report(client, old["reportId"]) == old
        assert chart(client, snapshotId=old["snapshotId"]).json() == old_chart
        assert (
            client.get(REPORTS, params={"symbol": SYMBOL}).json()["items"][0]["reportId"]
            == newest["reportId"]
        )
        submit(client, status=503)
    runtime.chart_configuration = ChartConfiguration()
    with client_for(runtime) as client:
        assert chart(client).status_code == 503
        assert load_report(client, second["reportId"]) == second
    assert len(calls) == 3 and runtime.calls == 1


def test_report_version_cache_counts_and_failures(runtime, tmp_path, calls, model, monkeypatch):
    path = write_config(tmp_path)
    with report_client(runtime, path, model) as client:
        report = generate(client, prepare(client))
    with runtime.research_sessions() as session:
        engine = session.get_bind()
    identifier = report["reportId"]
    evidence = []
    hashes = set()
    for enabled in (False, True):
        runtime.cache_configuration = CacheConfiguration(enabled=enabled)
        measurements = []
        checks = 0

        def count_checks(_conn, _cursor, statement, *_args):
            nonlocal checks
            if statement.startswith("SELECT research_documents.content_hash"):
                checks += 1

        with (
            report_client(runtime, path, model) as client,
            patch.object(
                socket.socket, "connect", side_effect=AssertionError("unexpected network")
            ),
        ):
            event.listen(engine, "before_cursor_execute", count_checks)
            tracemalloc.start()
            try:
                for _ in range(20):
                    before = perf_counter_ns()
                    r = client.get(f"{REPORTS}/{identifier}")
                    measurements.append((perf_counter_ns() - before) / 1_000_000)
                    assert r.status_code == 200
                    hashes.add(sha256(r.content).hexdigest())
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
                event.remove(engine, "before_cursor_execute", count_checks)
            stats = client.app.state.cache_manager.stats(Namespace.DOCUMENT)
            assert stats.loads == (1 if enabled else 20)
            assert checks >= 40 and len(calls) == 1 and runtime.calls == 1
            evidence.append(
                dict(
                    enabled=enabled,
                    checks=checks,
                    loads=stats.loads,
                    p95_ms=round(sorted(measurements)[18], 3),
                    peak_bytes=peak,
                    external=0,
                )
            )
            if enabled:
                with patch.object(MemoryStore, "read", side_effect=RuntimeError):
                    assert load_report(client, identifier) == report

                def unavailable(*_args):
                    raise SQLAlchemyError("private details")

                monkeypatch.setattr(ReportStore, "revision", unavailable)
                error = client.get(f"{REPORTS}/{identifier}")
                assert error.status_code == 503 and "private details" not in error.text
    assert len(hashes) == 1
    print(json.dumps({"reports": evidence, "sha256": hashes.pop()}))


def test_missing_or_undersized_model_preserves_local_history(runtime, tmp_path, calls, model):
    path = write_config(tmp_path)
    with report_client(runtime, path, model) as client:
        snap = prepare(client)
        first = generate(client, snap)
        command = preview_command(client, snap)
    path.write_text(path.read_text().replace("50000", "500"))
    with report_client(runtime, path, model) as client:
        post(client, "report-previews", command, status=409)
        error = post(client, "report-previews", preview_command(client, snap), status=422)
        assert error["error"]["details"][0]["code"] == "RESEARCH_INPUT_TOO_LONG"
        assert load_report(client, first["reportId"]) == first
    path.write_text("research:\n  enabled: true\n")
    with report_client(runtime, path, model) as client:
        assert not client.get(f"{API}/capabilities").json()["operations"]
        post(client, "report-previews", command, status=409)
        assert load_report(client, first["reportId"]) == first
    assert len(calls) == 1


def test_production_empty_database_confirmed_report_end_to_end(tmp_path, monkeypatch, calls, model):
    from test_research_market_access import research_composition

    live, sdk, _ = research_composition(tmp_path, monkeypatch)
    path = tmp_path / "config/app.yaml"
    with path.open("a", encoding="utf-8") as stream:
        stream.write("ai:\n" + write_config(tmp_path).read_text("utf-8").split("ai:\n")[1])
    with report_client(live, path, model) as client:
        sdk.calls.clear()
        local = wait_job(client, submit(client, allowFetch=False))
        assert local["status"] == "FAILED" and not sdk.calls
        ready = wait_job(client, submit(client, allowFetch=True))
        assert ready["status"] == "SUCCEEDED", ready
        assert [op for op, _params in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
        sdk.calls.clear()
        snap = client.get(f"{API}/snapshots/{ready['resultId']}").json()
        result = generate(client, snap)
        assert load_report(client, result["reportId"]) == result
        assert len(calls) == 1 and sdk.calls == []
        with live.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ActivePlan)) == 0


def test_browser_fixture_binds_preview_report_evidence_and_chart(runtime, tmp_path, model, calls):
    from pathlib import Path

    from trade_plan_monitor.research.model_binding import preview_hash
    from trade_plan_monitor.research.report import build_report_prompt

    path = Path(__file__).parents[2] / "web/tests/fixtures/researchReport.json"
    sample = json.loads(path.read_text("utf-8"))
    report, view, series = sample["report"], sample["preview"], sample["chart"]
    assert report["reportHash"] == content_hash(
        {k: v for k, v in report.items() if k != "reportHash"}
    )
    snap = report["snapshot"]
    assert snap["snapshotHash"] == content_hash(
        {k: v for k, v in snap.items() if k != "snapshotHash"}
    )
    assert report["snapshotId"] == view["snapshotId"] == snap["snapshotId"]
    assert report["seriesHash"] == series["seriesHash"] == snap["seriesHash"]
    assert sample["history"]["items"][0]["reportHash"] == report["reportHash"]
    with report_client(runtime, write_config(tmp_path), model) as client:
        current = preview_command(client, snap)
    assert not calls
    assert (
        sample["capabilities"]["operations"][0]["modelBindingHash"]
        == view["modelBindingHash"]
        == report["modelBindingHash"]
        == current["modelBindingHash"]
    )
    assert (
        view["previewHash"]
        == report["previewHash"]
        == preview_hash(view["modelBindingHash"], view["requestBody"], tuple(view["omissions"]))
    )
    prompt = build_report_prompt(snap, sample["capabilities"]["operations"][0]["maxInputChars"])
    assert [p["content"] for p in view["requestBody"]["messages"]] == [
        prompt.system,
        prompt.evidence,
    ]
    assert all(
        set(claim["evidenceRefs"]) <= prompt.evidence_ids for claim in report["evidenceClaims"]
    )
    assert series["items"][-1]["time"] == report["asOf"]
    assert all(
        any(item["time"][:10] == level["tradeDate"] for item in series["items"])
        for level in snap["levels"]
    )
