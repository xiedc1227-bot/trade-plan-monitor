"""Local report → proposal fixtures with an intercepted, offline model transport."""

import json
from copy import deepcopy
from pathlib import Path

import httpx
from research_report_fixture import post, preview, respond, submit_report, write_config
from test_research_snapshots import API, submit, wait_job

from trade_plan_monitor.config import ResearchConfiguration

SELECTION = ("candidateId", "levelId", "evidenceRefs", "priceFen", "purpose")


def configure(
    runtime,
    tmp_path,
    *,
    model="local-proposal",
    prompt="plan-extract-v14",
    clauses=True,
    enabled=True,
):
    runtime.research_configuration = ResearchConfiguration(enabled=True, proposal_enabled=enabled)
    file = write_config(tmp_path, model)
    text = file.read_text("utf-8").replace(
        "enabled: true", f"enabled: true\n  proposal_enabled: {str(enabled).lower()}"
    )
    file.write_text(
        text
        + f"  prompt_version: {prompt}\n  accept_ai_clause_treatments: {str(clauses).lower()}\n",
        encoding="utf-8",
    )
    return file


class OfflineModel:
    def __init__(self):
        self.calls = []
        self.edit = lambda result: None
        self.finish = "stop"

    def __call__(self, request):
        body = json.loads(request.content)
        data = json.loads(body["messages"][1]["content"])
        if "candidates" not in data:
            return respond(request)
        self.calls.append(request.content)
        result = {
            "schemaVersion": "proposal-choices-v1",
            "choices": [{k: c[k] for k in SELECTION[:3]} for c in data["candidates"]],
            "deferred": [],
            "researchNote": "仅演示严重风险与观察提醒",
        }
        self.edit(result)
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-proposal",
                "object": "chat.completion",
                "created": 1,
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(result, ensure_ascii=False),
                        },
                        "finish_reason": self.finish,
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            },
        )


def binding(client, operation="PLAN_PROPOSAL"):
    rows = client.get(f"{API}/capabilities").json()["operations"]
    selected = next(row for row in rows if row["operation"] == operation)
    return {k: selected[k] for k in ("providerId", "modelBindingHash")}


def plan_command(client, **changes):
    # A date-only disclosure on the close date is intentionally deferred by M1.
    fixture = Path(__file__).parents[1] / "fixtures/research/supplement.json"
    supplement = json.loads(fixture.read_text(encoding="utf-8"))
    supplement["company"]["asOf"] = "2026-10-30"
    ready = wait_job(client, submit(client, allowFetch=True, supplement=supplement))
    assert ready["status"] == "SUCCEEDED", ready
    snapshot = client.get(f"{API}/snapshots/{ready['resultId']}").json()
    job = wait_job(client, submit_report(client, preview(client, snapshot)))
    assert job["status"] == "SUCCEEDED", job
    report = client.get(f"{API}/reports/{job['resultId']}").json()
    return {
        **binding(client),
        "reportId": report["reportId"],
        "reportHash": report["reportHash"],
        "asOfTradeDate": snapshot["tradeDate"],
        "positionSource": "MANUAL",
        "inventoryRevision": None,
        "currentQty": 900,
        "maxQty": 1800,
        "coreQty": 700,
        "costFen": 7654321,
        "templateVersion": "cn-daily-plan-v1",
        **changes,
    }


def pending(client, **changes):
    return post(client, "plan-inputs", plan_command(client, **changes))


def decisions(plan, count=None):
    selected = deepcopy(plan["candidates"][:count])
    return {
        "inputHash": plan["inputHash"],
        "modelBindingHash": plan["modelBindingHash"],
        "selectedCandidates": [{k: c[k] for k in SELECTION} for c in selected],
        "excludedCandidateIds": [c["candidateId"] for c in plan["candidates"][len(selected) :]],
    }


def confirm(client, plan, count=None, **kwargs):
    return post(client, f"plan-inputs/{plan['inputId']}/confirm", decisions(plan, count), **kwargs)


def proposal_command(view):
    return {
        k: view[k]
        for k in ("inputId", "inputHash", "previewHash", "providerId", "modelBindingHash")
    }


def submit_proposal(client, view, key=None, status=202):
    return post(client, "proposals", proposal_command(view), key, status)


def read(client, job):
    assert job["status"] == "SUCCEEDED", job
    response = client.get(f"{API}/proposals/{job['resultId']}")
    assert response.status_code == 200, response.text
    return response.json()


def transfer(client, proposal, *, key=None, status=200, **changes):
    command = {
        **binding(client, "EXTRACT_PLAN"),
        "proposalHash": proposal["proposalHash"],
        **changes,
    }
    return post(client, f"proposals/{proposal['proposalId']}/prepare-import", command, key, status)
