"""Reports approved by the old permissive quality gate cannot seed directional proposals."""

import json
from contextlib import ExitStack
from pathlib import Path

import pytest
from research_proposal_fixture import (
    OfflineModel,
    binding,
    configure,
    confirm,
    submit_proposal,
)
from research_report_fixture import post, preview, report_client, submit_report
from sqlalchemy import func, select
from test_research_recovery import read_job, wait_for_claim
from test_research_snapshots import API, submit, wait_job
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.research.report_store import PROPOSAL
from trade_plan_monitor.state.research_models import ResearchJob
from trade_plan_monitor.state.research_repository import ResearchRepository

GATES = (
    "trade_plan_monitor.research.adapter.effective_quality",
    "trade_plan_monitor.research.qd.professional_report.quality.effective_quality",
)
HELD = {"currentQty": 900, "coreQty": 700, "costFen": 7654321}
EMPTY = {"currentQty": 0, "coreQty": 0, "costFen": None}


def incomplete_supplement():
    path = Path(__file__).parents[1] / "fixtures/research/supplement.json"
    supplement = json.loads(path.read_text(encoding="utf-8"))
    supplement["company"]["asOf"] = "2026-10-30"
    rows = supplement["financials"]
    supplement["financials"] = [row for row in rows if row["metric"] != "market_cap"]
    assert len(supplement["financials"]) == len(rows) - 1
    return supplement


def create_report(client, snapshot):
    job = wait_job(client, submit_report(client, preview(client, snapshot)))
    assert job["status"] == "SUCCEEDED", job
    return client.get(f"{API}/reports/{job['resultId']}").json()


def allow_legacy_quality(legacy):
    for gate in GATES:
        legacy.setattr(gate, lambda snapshot, quality: quality)


def create_legacy_report(client):
    ready = wait_job(client, submit(client, allowFetch=True, supplement=incomplete_supplement()))
    assert ready["status"] == "SUCCEEDED", ready
    snapshot = client.get(f"{API}/snapshots/{ready['resultId']}").json()
    old = create_report(client, snapshot)
    assert old["decision"] == old["rawDecision"] == "BUY"
    assert old["directionalAllowed"] is True
    return snapshot, old


def confirmed_plan(client, report, holding):
    command = {
        **binding(client),
        "reportId": report["reportId"],
        "reportHash": report["reportHash"],
        "asOfTradeDate": report["tradeDate"],
        "positionSource": "MANUAL",
        "inventoryRevision": None,
        "maxQty": 1800,
        "templateVersion": "cn-daily-plan-v1",
        **holding,
    }
    view = confirm(client, post(client, "plan-inputs", command))
    evidence = json.loads(view["requestBody"]["messages"][1]["content"])
    return view, evidence["report"]


def stored(runtime, identifiers):
    with runtime.research_sessions() as session:
        rows = [ResearchRepository(session).get_document(i) for i in identifiers]
        return [(row.payload, row.content_hash) for row in rows]


def only_reminders(candidates):
    return bool(candidates) and all(
        c["purpose"] == "REMINDER" and c["quantity"] == 0 for c in candidates
    )


def assert_conservative(report):
    assert report["decision"] == "HOLD"
    assert report["confidence"] <= 35
    assert report["directionalAllowed"] is False


@pytest.mark.parametrize("holding", [HELD, EMPTY], ids=["held", "empty"])
def test_legacy_report_is_downgraded_without_rewriting_history(
    runtime, tmp_path, monkeypatch, holding
):
    config = configure(runtime, tmp_path)
    model = OfflineModel()

    with monkeypatch.context() as legacy:
        allow_legacy_quality(legacy)
        with report_client(runtime, config, model) as client:
            snapshot, old = create_legacy_report(client)
            old_bytes = client.get(f"{API}/reports/{old['reportId']}").content

            old_confirmed, projected = confirmed_plan(client, old, holding)
            assert projected["decision"] == "BUY"
            if holding is HELD:
                assert "SEVERE_EXIT" in {c["purpose"] for c in old_confirmed["candidates"]}
            else:
                assert only_reminders(old_confirmed["candidates"])

    history = (snapshot["snapshotId"], old["reportId"], old_confirmed["inputId"])
    before = stored(runtime, history)

    with report_client(runtime, config, model) as client:
        # The old approval must fail by itself, before any newer input exists.
        submit_proposal(client, old_confirmed, status=409)

        current, projected = confirmed_plan(client, old, holding)
        assert only_reminders(current["candidates"])
        assert_conservative(projected)

        fresh = create_report(client, snapshot)
        assert_conservative(fresh)
        assert fresh["rawDecision"] == "BUY"
        assert client.get(f"{API}/reports/{old['reportId']}").content == old_bytes

    assert stored(runtime, history) == before
    assert model.calls == []
    assert runtime.calls == 1
    with runtime.research_sessions() as session:
        jobs = select(func.count()).select_from(ResearchJob).where(ResearchJob.kind == PROPOSAL)
        assert session.scalar(jobs) == 0


def test_claimed_legacy_proposal_requires_reconfirmation_after_restart(
    runtime, tmp_path, monkeypatch
):
    config = configure(runtime, tmp_path)
    model = OfflineModel()

    # Cleanup runs after the first client closes, even when an assertion fails.
    with monkeypatch.context() as legacy, ExitStack() as cleanup:
        allow_legacy_quality(legacy)
        with report_client(runtime, config, model) as client:
            snapshot, old = create_legacy_report(client)
            confirmed, projected = confirmed_plan(client, old, HELD)
            assert projected["decision"] == "BUY"
            assert "SEVERE_EXIT" in {c["purpose"] for c in confirmed["candidates"]}

            slot = client.app.state.ai_web_lifecycle._extraction_slots
            assert slot.acquire(blocking=False)
            cleanup.callback(slot.release)
            receipt = submit_proposal(client, confirmed)
            wait_for_claim(runtime, receipt)

    assert model.calls == []
    assert read_job(runtime, receipt).dispatch_started_at is None
    history = (snapshot["snapshotId"], old["reportId"], confirmed["inputId"])
    before = stored(runtime, history)

    with report_client(runtime, config, model) as client:
        result = wait_job(client, receipt)
        assert result["status"] == "RECONFIRM_REQUIRED", result
        assert result["resultId"] is None

    assert read_job(runtime, receipt).dispatch_started_at is None
    assert model.calls == []
    assert runtime.calls == 1
    assert stored(runtime, history) == before
