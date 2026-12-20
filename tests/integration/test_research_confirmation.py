"""Confirm complete, disjoint selections against the latest durable revision."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from research_proposal_fixture import (
    OfflineModel,
    configure,
    confirm,
    decisions,
    pending,
    plan_command,
    submit_proposal,
)
from research_report_fixture import post, report_client
from sqlalchemy import func, select
from test_research_snapshots import API
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import content_hash


@pytest.fixture
def setup(runtime, tmp_path):
    model = OfflineModel()
    with report_client(runtime, configure(runtime, tmp_path), model) as client:
        yield client, model


@pytest.mark.parametrize(
    "case",
    [
        "candidateId",
        "levelId",
        "priceFen",
        "purpose",
        "evidenceRefs",
        "reverse",
        "refs_missing",
        "overlap",
        "incomplete",
        "all_excluded",
        "duplicate",
        "excluded_duplicate",
        "foreign",
        "float",
        "bool",
    ],
)
def test_forged_partition_never_consumes_input_or_sends(setup, case):
    client, model = setup
    view = pending(client)
    path = f"plan-inputs/{view['inputId']}/confirm"
    command = decisions(view, 1)
    item = command["selectedCandidates"][0]
    excluded = command["excludedCandidateIds"]
    if case in ("candidateId", "levelId", "priceFen", "purpose", "evidenceRefs"):
        item[case] = view["candidates"][1][case]
        assert item[case] != view["candidates"][0][case]
    elif case == "refs_missing":
        item["evidenceRefs"].pop()
    elif case == "reverse":
        item["evidenceRefs"].reverse()
    elif case == "overlap":
        excluded.append(item["candidateId"])
    elif case == "incomplete":
        excluded.clear()
    elif case == "all_excluded":
        command = decisions(view, 0)
    elif case == "duplicate":
        command["selectedCandidates"].append(item)
    elif case == "excluded_duplicate":
        excluded.append(excluded[0])
    elif case == "foreign":
        excluded.append("forged")
    else:
        item["priceFen"] = True if case == "bool" else float(item["priceFen"])
    post(client, path, command, status=422)
    approved = confirm(client, view)
    assert approved["status"] == "CONFIRMED"
    assert not model.calls


def test_pending_and_wrong_binding_or_digest_blocked_without_dispatch(setup):
    client, model = setup
    plan = pending(client)
    submit_proposal(client, {**plan, "previewHash": "0" * 64}, status=409)
    path = f"plan-inputs/{plan['inputId']}/confirm"
    for field in ("inputHash", "modelBindingHash"):
        post(client, path, {**decisions(plan), field: "0" * 64}, status=409)
    key = uuid4().hex
    view = confirm(client, plan, key=key)
    assert view["inputId"] != plan["inputId"] and view["inputHash"] != plan["inputHash"]
    assert view["previewHash"] == content_hash(
        {
            "modelBindingHash": view["modelBindingHash"],
            "requestBody": view["requestBody"],
            "omissions": [],
        }
    )
    assert confirm(client, plan, key=key) == view
    confirm(client, plan, 1, key=key, status=409)
    confirm(client, plan, status=409)
    for field in ("inputHash", "previewHash", "modelBindingHash", "providerId"):
        bad = str(uuid4()) if field == "providerId" else "0" * 64
        submit_proposal(client, {**view, field: bad}, status=409)
    revised = confirm(client, view, count=1)
    assert len(revised["selectedCandidates"]) == 1
    submit_proposal(client, view, status=409)
    assert not model.calls


@pytest.mark.parametrize("same_key", [False, True])
def test_concurrent_confirmation_has_one_durable_child(setup, runtime, same_key):
    client, model = setup
    view = pending(client)
    key = uuid4().hex

    def submit(index):
        return client.post(
            f"{API}/plan-inputs/{view['inputId']}/confirm",
            json=decisions(view, 1 if same_key else index + 1),
            headers={"Idempotency-Key": key if same_key else uuid4().hex},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(submit, range(2)))
    assert sorted(r.status_code for r in replies) == ([200, 200] if same_key else [200, 409])
    if same_key:
        assert replies[0].json() == replies[1].json()
    with runtime.research_sessions() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(ResearchDocument)
                .where(ResearchDocument.kind == "CONFIRMED_INPUT")
            )
            == 1
        )
        assert (
            session.scalar(
                select(func.count()).select_from(ResearchJob).where(ResearchJob.kind == "PROPOSAL")
            )
            == 0
        )
    assert not model.calls


def test_new_position_or_cap_invalidates_older_confirmed_inputs(setup):
    client, model = setup
    data = plan_command(client, coreQty=None)
    key = uuid4().hex
    view = post(client, "plan-inputs", data, key)
    assert view["position"]["coreQty"] == 600 and view["position"]["inventoryRevision"] is None
    assert post(client, "plan-inputs", data, key) == view
    post(client, "plan-inputs", {**data, "maxQty": 2100}, key, status=409)
    for override in ({"maxQty": 2100}, {"currentQty": 0}):
        old = confirm(client, view)
        view = post(client, "plan-inputs", {**data, **override})
        submit_proposal(client, old, status=409)
    assert all(c["purpose"] == "REMINDER" for c in view["candidates"])
    assert not model.calls


def test_unknown_report_revision_and_bad_quantities_are_rejected(setup):
    client, model = setup
    data = plan_command(client)
    for key in ("reportHash", "modelBindingHash"):
        post(client, "plan-inputs", {**data, key: "b" * 64}, status=409)
    for change in (
        {"coreQty": 301},
        {"maxQty": 800},
        {"tacticalQty": 300},
        {"inventoryRevision": 0},
        {"symbol": "000001.SZ"},
    ):
        post(client, "plan-inputs", {**data, **change}, status=422)
    assert not model.calls


def test_oversized_input_does_not_displace_usable_confirmation(setup):
    client, model = setup
    command = plan_command(client)
    prior = confirm(client, post(client, "plan-inputs", command))
    post(client, "plan-inputs", {**command, "maxQty": 1_000_000_000}, status=422)
    confirm(client, prior, count=1)
    assert not model.calls
