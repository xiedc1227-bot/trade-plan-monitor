"""Offline handoff across the actual proposal, extraction and plan service boundaries."""

import json
import time
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from research_proposal_fixture import (
    OfflineModel,
    binding,
    configure,
    confirm,
    pending,
    read,
    submit_proposal,
    transfer,
)
from sqlalchemy import func, select
from test_research_position_revision import _activate, _fill, _inventory, _register
from test_research_position_revision import ledger as ledger
from test_research_snapshots import URL, wait_job
from test_research_snapshots import runtime as runtime
from tests.integration.test_current_plan_api import post
from tests.unit.test_official_close_extraction import candidate

from trade_plan_monitor.state.external_delivery_models import ExternalDelivery
from trade_plan_monitor.state.models import PlanVersion
from trade_plan_monitor.state.research_models import ResearchImport, ResearchJob
from trade_plan_monitor.web.ai_service import ConfiguredAIWebLifecycle
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle


class Model:
    def __init__(self):
        self.proposal = OfflineModel()
        self.answer = None
        self.requests = []

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        if self.answer is None:
            return self.proposal(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-extraction",
                "object": "chat.completion",
                "created": 1,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(self.answer, ensure_ascii=False),
                        },
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 55, "total_tokens": 175},
            },
        )


def _client(runtime, path, model, *, database=None, clock=None, version=1):
    plans = PersistentPlanWebLifecycle(
        database_path=database or path.parent / "monitor.db",
        config_path=path,
        clock=clock or runtime.now,
    )
    ai = ConfiguredAIWebLifecycle(
        config_path=path,
        review_store=plans,
        client_factory=lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(model), trust_env=False
        ),
    )
    return TestClient(
        create_app(
            runtime_factory=lambda: runtime,
            monitor_contract_version=version,
            read_service=runtime.read_service if version == 2 else None,
            ai_lifecycle_factory=lambda: ai,
            plan_lifecycle_factory=lambda: plans,
        ),
        base_url=URL,
        headers={"X-Monitor-Contract-Version": str(version)},
    )


def _prepare(client, model, **inputs):
    return _prepared_input(client, model, pending(client, **inputs))


def _prepared_input(client, model, data):
    view = confirm(client, data)
    proposal = read(client, wait_job(client, submit_proposal(client, view)))
    source = transfer(client, proposal)
    assert proposal["requiredInputChars"] > len(source["sourceText"])
    assert len(model.requests) == 2
    answer = candidate()
    rules = []
    offset = 6
    for rule in proposal["rules"]:
        index = 0 if rule["purpose"] == "SEVERE_EXIT" else 2 if rule["volumeMultiple"] else 1
        template = answer["rules"][index]
        end = offset + len(template["clauses"])
        rules.append(
            {
                **template,
                "number": rule["number"],
                "close_fen": rule["priceFen"],
                "clauses": list(range(offset, end)),
            }
        )
        offset = end
    model.answer = {**answer, "rules": rules, "effective_date": proposal["tradeDate"]}
    return {
        "researchImportId": source["importId"],
        "sourceText": source["sourceText"],
        "providerId": binding(client, "EXTRACT_PLAN")["providerId"],
        "expectedRevision": 0,
    }


def _wait(client, receipt, status="SUCCEEDED"):
    for _ in range(300):
        res = client.get("/api/v1/plan-extractions/" + receipt["operationId"])
        assert res.status_code == 200, res.text
        view = res.json()
        if view["status"] not in {"RUNNING", "QUEUED"}:
            break
        time.sleep(0.01)
    assert view["status"] == status, view
    return view


def _draft(client, command, result):
    preview = post(
        client,
        "plan-review-previews",
        {
            "candidateJson": result["draftPlanJson"],
            "sourceText": command["sourceText"],
            "mapping": result["dailyMapping"],
        },
    )
    assert preview["candidateJson"] == result["draftPlanJson"]
    return {k: v for k, v in command.items() if k != "providerId"} | {
        "extractionId": result["id"],
        "planJson": preview["candidateJson"],
        "dailyMapping": result["dailyMapping"],
    }


def test_empty_to_inactive_draft_restart_replay_and_manual_paste(runtime, tmp_path):
    path, model = configure(runtime, tmp_path), Model()
    key, save_key = uuid4().hex, uuid4().hex
    with _client(runtime, path, model) as client:
        initial = _inventory(client)
        command = _prepare(client, model)
        receipt = post(client, "plan-extractions", command, 202, key=key)
        result = _wait(client, receipt)
        assert len(model.requests) == 3
        assert "76543.21" not in str(model.requests[-1])
        assert result["promptVersion"] == "plan-extract-v14"
    with _client(runtime, path, model) as client:
        assert post(client, "plan-extractions", command, 202, key=key) == receipt
        another_key = uuid4().hex
        assert post(client, "plan-extractions", command, 202, key=another_key) == receipt
        post(
            client,
            "plan-extractions",
            {**command, "sourceText": command["sourceText"] + " "},
            409,
            key=another_key,
        )
        restored = _wait(client, receipt)
        assert restored["draftPlanJson"] == result["draftPlanJson"]
        assert restored["sourceCoverage"] == result["sourceCoverage"]
        payload = _draft(client, command, restored)
        saved = post(client, "plan-drafts", payload, key=save_key)
        assert saved["status"] == "DRAFT" and not saved["canActivate"]
        assert saved["version"] == 1 and not saved["reviewId"]
        assert post(client, "plan-drafts", payload, key=save_key) == saved
        post(client, "plan-drafts", payload, 409)
        post(client, "plan-extractions", command, 409)
        assert len(model.requests) == 3
        manual = {k: v for k, v in command.items() if k != "researchImportId"}
        manual["sourceText"] = manual["sourceText"].replace("示例股份", "示例证券")
        model.answer["name"] = "示例证券"
        other = _wait(client, post(client, "plan-extractions", manual, 202))
        second = post(client, "plan-drafts", _draft(client, manual, other))
        assert second["id"] != saved["id"] and second["status"] == "DRAFT"
        assert _inventory(client) == initial and not initial["known"]
        with runtime.research_sessions() as session:
            trace = session.scalars(select(ResearchImport)).one()
            assert trace.plan_version_id == saved["id"] and not trace.edited
            assert (
                trace.original_source_hash
                == trace.submitted_source_hash
                == result["sourceTextSha256"]
            )
            assert trace.extraction_id == result["id"]
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 2
            assert session.scalar(select(func.count()).select_from(ExternalDelivery)) == 0


@pytest.mark.parametrize("change", ["registration", "round_trip", "activation", "configuration"])
def test_draft_rechecks_after_extraction(runtime, tmp_path, ledger, change):
    path, model = configure(runtime, tmp_path), Model()
    inputs = {}
    if change == "round_trip":
        _register(ledger, 700, 200)
        inputs = {"inventoryRevision": 1, "positionSource": "REGISTERED"}
    with _client(runtime, path, model) as client:
        command = _prepare(client, model, **inputs)
        result = _wait(client, post(client, "plan-extractions", command, 202))
        payload = _draft(client, command, result)
        if change == "registration":
            _register(ledger, 700, 200)
        elif change == "round_trip":
            _fill(runtime, "SELL", 1)
            _fill(runtime, "BUY", 2)
            assert _inventory(ledger)["totalQty"] == 900
        elif change == "activation":
            _activate(ledger)
            # Taking the latest activation revision alone cannot make the proposal current.
            payload["expectedRevision"] = 1
        else:
            path.write_text(
                path.read_text("utf-8").replace("local-proposal", "replacement"), "utf-8"
            )
        post(client, "plan-drafts", payload, 409)
        post(client, "plan-extractions", command, 409)
        assert len(model.requests) == 3
        with runtime.research_sessions() as session:
            assert session.get(ResearchImport, command["researchImportId"]).plan_version_id is None


def test_queue_revalidates_binding_after_wait_and_never_retries(runtime, tmp_path):
    path, model = configure(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        ai = client.app.state.ai_operation_service
        with ai._extraction_slots:
            receipt = post(client, "plan-extractions", command, 202)
            post(client, "plan-extractions", command, 409)
            path.write_text(
                path.read_text("utf-8").replace(
                    "accept_ai_clause_treatments: true", "accept_ai_clause_treatments: false"
                ),
                "utf-8",
            )
        _wait(client, receipt, "PROVIDER_ERROR")
        post(client, "plan-extractions", command, 409)
        assert len(model.requests) == 2


def test_edited_source_requires_new_evidence_and_preserves_both_hashes(runtime, tmp_path):
    path, model = configure(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        key = uuid4().hex
        first = _wait(client, post(client, "plan-extractions", command, 202, key=key))
        price = model.answer["rules"][0]["close_fen"]
        old, new = f"{price / 100:.2f}元", f"{(price - 1) / 100:.2f}元"
        source = command["sourceText"].replace(old, new)
        assert source != command["sourceText"]
        edited = {**command, "sourceText": source}
        post(client, "plan-extractions", edited, 409, key=key)
        payload = _draft(client, command, first)
        post(client, "plan-drafts", {**payload, "sourceText": source}, 409)
        model.answer["rules"][0]["close_fen"] -= 1
        result = _wait(client, post(client, "plan-extractions", edited, 202))
        post(client, "plan-drafts", payload, 409)
        saved = post(client, "plan-drafts", _draft(client, edited, result))
        with runtime.research_sessions() as session:
            trace = session.get(ResearchImport, command["researchImportId"])
            assert trace.edited and trace.plan_version_id == saved["id"]
            assert trace.original_source_hash == first["sourceTextSha256"]
            assert trace.submitted_source_hash == sha256(source.encode()).hexdigest()
            assert trace.extraction_id == result["id"] != first["id"]


def test_cannot_swap_evidence_or_partially_commit(runtime, tmp_path, monkeypatch):
    from trade_plan_monitor.web import plan_service

    path, model = configure(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        post(client, "plan-extractions", {**command, "researchImportId": str(uuid4())}, 409)
        result = _wait(client, post(client, "plan-extractions", command, 202))
        payload = _draft(client, command, result)
        draft = json.loads(payload["planJson"])
        draft["position"]["max_qty"] *= 100
        for change in (
            {"researchImportId": None},
            {"researchImportId": str(uuid4())},
            {"extractionId": None},
            {"extractionId": str(uuid4())},
            {"planJson": json.dumps(draft, ensure_ascii=False)},
            {
                "dailyMapping": {
                    **payload["dailyMapping"],
                    "bindings": payload["dailyMapping"]["bindings"][:-1],
                }
            },
        ):
            post(client, "plan-drafts", {**payload, **change}, 409)
        key = uuid4().hex

        def interrupt(work, **kwargs):
            row = work.daily.session.get(ResearchImport, command["researchImportId"])
            assert row.plan_version_id == str(kwargs["response"].id)
            raise plan_service.PlanSaveBlockedError("simulated write failure")

        with monkeypatch.context() as patch:
            patch.setattr(plan_service, "complete_replay", interrupt)
            post(client, "plan-drafts", payload, 422, key=key)
        with runtime.research_sessions() as session:
            assert session.get(ResearchImport, command["researchImportId"]).plan_version_id is None
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 0
        assert post(client, "plan-drafts", payload, key=key)["status"] == "DRAFT"


@pytest.mark.parametrize("running", [False, True])
def test_unfinished_receipt_is_never_automatically_dispatched(runtime, tmp_path, running):
    path, model = configure(runtime, tmp_path), Model()
    key = uuid4().hex
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        service = client.app.state.ai_operation_service._research_imports
        identity, _, _ = service.submit(
            key,
            str(uuid4()),
            command["researchImportId"],
            command["providerId"],
            command["sourceText"],
        )
        if running:
            service.start(identity, command["researchImportId"], command["sourceText"])
    with _client(runtime, path, model) as client:
        replay = post(client, "plan-extractions", command, 202, key=key)
        assert replay["operationId"] == identity
        _wait(client, replay, "CANCELLED")
        with runtime.research_sessions() as session:
            assert session.get(ResearchJob, identity).stage == "INTERRUPTED"
        assert len(model.requests) == 2
        _wait(client, post(client, "plan-extractions", command, 202))
        assert len(model.requests) == 3


@pytest.mark.parametrize("tactical,edit", [(0, False), (600, False), (1200, False), (0, True)])
def test_standard_v14_preserves_the_ordinary_rules_to_an_inactive_draft(
    runtime, tmp_path, tactical, edit
):
    from test_research_ordinary_flow import extraction_response, ordinary_config

    from trade_plan_monitor.research.ordinary_rules import ordinary_draft

    path, model = ordinary_config(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        view = pending(client, coreQty=600, currentQty=600 + tactical)
        proposal = read(client, wait_job(client, submit_proposal(client, confirm(client, view))))
        source = transfer(client, proposal)
        report = client.get(f"/api/v1/research/reports/{proposal['reportId']}").json()
        expected = ordinary_draft(report, view["position"], proposal["rules"])
        if edit:
            from trade_plan_monitor.ai.source_ordinary_plan import ordinary_source
            from trade_plan_monitor.domain.daily_plan_validation import (
                daily_draft_json,
                load_daily_draft_json,
            )

            expected = load_daily_draft_json(
                daily_draft_json(expected)
                .replace('"value":"950"', '"value":"949"')
                .replace('"execution_open_max_fen":950', '"execution_open_max_fen":949')
            )
            source["sourceText"] = ordinary_source(expected)
        model.answer = json.loads(extraction_response(expected))
        command = {
            "researchImportId": source["importId"],
            "sourceText": source["sourceText"],
            "providerId": binding(client, "EXTRACT_PLAN")["providerId"],
            "expectedRevision": 0,
        }
        if edit:
            first = transfer(client, proposal)
            original = {
                **command,
                "sourceText": first["sourceText"],
                "researchImportId": first["importId"],
            }
            edited_answer = model.answer
            model.answer = json.loads(
                extraction_response(ordinary_draft(report, view["position"], proposal["rules"]))
            )
            previous = _wait(client, post(client, "plan-extractions", original, 202))
            saved_original = post(client, "plan-drafts", _draft(client, original, previous))
            model.answer = edited_answer
            post(
                client,
                "plan-extractions",
                {
                    **command,
                    "sourceText": source["sourceText"].replace(
                        "ordinary_rules[0].quantity = 600", "ordinary_rules[0].quantity = 60000"
                    ),
                },
                409,
            )
        result = _wait(client, post(client, "plan-extractions", command, 202))
        payload = _draft(client, command, result)
        saved = post(client, "plan-drafts", payload)
        if edit:
            assert saved_original["planId"] != saved["planId"]
        assert saved["status"] == "DRAFT" and not saved["canActivate"]
        assert len(model.requests) == 3 + int(edit) and not _inventory(client)["known"]
        rules = json.loads(saved["planJson"])["ordinary_rules"]
        if tactical:
            assert [(r["side"], r["quantity"]) for r in rules] == [("SELL", tactical)]
        else:
            ceiling = 949 if edit else 950
            assert [(r["rule_id"], r["quantity"], r["execution_open_max_fen"]) for r in rules] == [
                ("A1", 600, ceiling),
                ("A2", 600, ceiling),
            ]
            assert rules[1]["independent_signal"]["prior_rule_id"] == "A1"


def test_production_composition_cold_start_to_draft(tmp_path, monkeypatch):
    from functools import partial
    from types import SimpleNamespace

    import test_production_certification_gate as fixture
    from research_report_fixture import post as research_post
    from research_report_fixture import preview, submit_report
    from test_live_pipeline_acceptance import NOW
    from test_research_market_access import research_composition
    from test_research_snapshots import API, SYMBOL, submit

    from trade_plan_monitor.state.models import ActivePlan

    monkeypatch.setattr(
        fixture,
        "create_monitor_composition",
        partial(fixture.create_monitor_composition, monitor_contract_version=2),
    )
    live, sdk, _ = research_composition(tmp_path, monkeypatch, enabled=False)
    path = tmp_path / "config/app.yaml"
    with path.open("a", encoding="utf-8") as stream:
        stream.write(configure(SimpleNamespace(), tmp_path).read_text("utf-8"))
    model = Model()
    with _client(
        live, path, model, database=tmp_path / "monitor.sqlite3", clock=lambda: NOW, version=2
    ) as client:
        sdk.calls.clear()
        local = wait_job(client, submit(client, allowFetch=False))
        assert local["status"] == "FAILED" and not sdk.calls
        supplement = {
            "schemaVersion": "research-supplement-v1",
            "symbol": SYMBOL,
            "company": {
                "name": "示例股份",
                "board": "深市主板",
                "source": "fixture",
                "asOf": "2026-09-04",
            },
            "financials": [],
            "news": [],
        }
        ready = wait_job(client, submit(client, allowFetch=True, supplement=supplement))
        assert ready["status"] == "SUCCEEDED", ready
        assert [op for op, _ in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
        sdk.calls.clear()
        snap = client.get(f"{API}/snapshots/{ready['resultId']}").json()
        job = wait_job(client, submit_report(client, preview(client, snap)))
        report = client.get(f"{API}/reports/{job['resultId']}").json()
        data = research_post(
            client,
            "plan-inputs",
            {
                **binding(client),
                "reportId": report["reportId"],
                "reportHash": report["reportHash"],
                "asOfTradeDate": snap["tradeDate"],
                "positionSource": "MANUAL",
                "inventoryRevision": None,
                "currentQty": 900,
                "coreQty": 700,
                "maxQty": 1800,
                "templateVersion": "cn-daily-plan-v1",
            },
        )
        assert data["candidates"], data
        command = _prepared_input(client, model, data)
        result = _wait(client, post(client, "plan-extractions", command, 202))
        saved = post(client, "plan-drafts", _draft(client, command, result))
        assert saved["status"] == "DRAFT" and not saved["canActivate"]
        assert not sdk.calls and len(model.requests) == 3
        with live.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ActivePlan)) == 0
            assert session.scalar(select(func.count()).select_from(ExternalDelivery)) == 0
            assert session.scalars(select(ResearchImport)).one().plan_version_id == saved["id"]


@pytest.mark.parametrize("setting", ["research", "clauses", "prompt", "model"])
def test_restart_does_not_restore_authority_with_new_settings(runtime, tmp_path, setting):
    path, model = configure(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        with runtime.research_sessions() as session:
            trace = session.get(ResearchImport, command["researchImportId"])
            proposal_id = trace.proposal_id
        proposal = client.get(f"/api/v1/research/proposals/{proposal_id}").json()
        post(
            client,
            "plan-extractions",
            {**command, "sourceText": proposal["sectionA"] + "\n" + proposal["sectionB"]},
            409,
        )
        result = _wait(client, post(client, "plan-extractions", command, 202))
        payload = _draft(client, command, result)
    if setting == "research":
        runtime.research_configuration = type(runtime.research_configuration)()
        path.write_text(path.read_text("utf-8").replace("enabled: true", "enabled: false"), "utf-8")
    elif setting == "clauses":
        configure(runtime, tmp_path, clauses=False)
    elif setting == "prompt":
        configure(runtime, tmp_path, prompt="plan-extract-v12")
    else:
        configure(runtime, tmp_path, model="another-model")
    with _client(runtime, path, model) as client:
        post(client, "plan-drafts", payload, 409)
        post(client, "plan-drafts", {**payload, "researchImportId": None}, 409)
        post(client, "plan-extractions", command, 409)
        assert len(model.requests) == 3
        if setting == "research":
            manual = {k: v for k, v in command.items() if k != "researchImportId"}
            extracted = _wait(client, post(client, "plan-extractions", manual, 202))
            assert (
                post(client, "plan-drafts", _draft(client, manual, extracted))["status"] == "DRAFT"
            )
    configure(runtime, tmp_path)
    with _client(runtime, path, model) as client:
        assert (
            _wait(client, {"operationId": result["id"]})["sourceTextSha256"]
            == result["sourceTextSha256"]
        )
        with runtime.research_sessions() as session:
            assert session.get(ResearchImport, command["researchImportId"]).plan_version_id is None


def test_reject_unrelated_edits_before_model_dispatch(runtime, tmp_path):
    path, model = configure(runtime, tmp_path), Model()
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        original = command["sourceText"]
        for source in (
            original.replace("001234.SZ", "000001.SZ"),
            original.replace("1800股", "180000股"),
            original + "\n成本：76543.21元",
        ):
            assert original != source
            post(client, "plan-extractions", {**command, "sourceText": source}, 409)
        assert len(model.requests) == 2
        _wait(client, post(client, "plan-extractions", command, 202))
        assert len(model.requests) == 3


def test_timeout_and_restart_do_not_repeat_model_or_save(runtime, tmp_path):
    path, model = configure(runtime, tmp_path), Model()
    key = uuid4().hex
    with _client(runtime, path, model) as client:
        command = _prepare(client, model)
        model.answer = httpx.ReadTimeout("no response")
        receipt = post(client, "plan-extractions", command, 202, key=key)
        _wait(client, receipt, "PROVIDER_ERROR")
        assert len(model.requests) == 3
    with _client(runtime, path, model) as client:
        assert post(client, "plan-extractions", command, 202, key=key) == receipt
        assert len(model.requests) == 3
        with runtime.research_sessions() as session:
            trace = session.get(ResearchImport, command["researchImportId"])
            assert trace.plan_version_id is None
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 0


def test_simultaneous_replays_create_one_extraction_and_one_draft(runtime, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path, model = configure(runtime, tmp_path), Model()
    key, save_key = uuid4().hex, uuid4().hex
    with _client(runtime, path, model) as client, ThreadPoolExecutor(max_workers=2) as pool:
        command = _prepare(client, model)

        def submit(_):
            return post(client, "plan-extractions", command, 202, key=key)

        first, second = pool.map(submit, range(2))
        assert first == second
        payload = _draft(client, command, _wait(client, first))

        def save(_):
            return post(client, "plan-drafts", payload, key=save_key)

        one, two = pool.map(save, range(2))
        assert one == two and len(model.requests) == 3
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(PlanVersion)) == 1
