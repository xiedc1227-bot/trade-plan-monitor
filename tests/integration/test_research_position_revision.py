"""Proposals lose transfer authority after independent changes to the real SQLite ledger."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from research_proposal_fixture import (
    OfflineModel,
    configure,
    confirm,
    pending,
    read,
    submit_proposal,
    transfer,
)
from research_report_fixture import report_client
from sqlalchemy import func, select
from test_research_snapshots import DAY, SYMBOL, URL, wait_job
from test_research_snapshots import runtime as runtime
from tests.integration.test_current_plan_api import coverage_review_payload, post, review_payload
from tests.integration.test_web_api import _FakeLifecycle
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate

from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_repository import DailyRepository
from trade_plan_monitor.state.external_delivery_models import ExternalDelivery
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.state.research_models import ResearchImport
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle


@pytest.fixture
def ledger(runtime, tmp_path):
    # Two independent service contexts share the same file. Only this operator
    # client may register holdings, save a plan and change its activation.
    with runtime.research_sessions.begin() as session:
        session.add(
            TradingCalendar(
                exchange="SZSE",
                cal_date=DAY,
                is_open=True,
                previous_trade_date=DAY - timedelta(days=3),
            )
        )
    plans = PersistentPlanWebLifecycle(database_path=tmp_path / "monitor.db", clock=runtime.now)
    app = create_app(
        runtime_factory=lambda: _FakeLifecycle(events=[]),
        plan_lifecycle_factory=lambda: plans,
    )
    with TestClient(app, base_url=URL) as client:
        yield client


def _inventory(ledger):
    result = ledger.get(
        "/api/v1/simulation-position-inventory",
        params={"symbol": SYMBOL, "asOfTradeDate": str(DAY)},
    )
    assert result.status_code == 200 and result.json()["status"] == "CURRENT"
    return result.json()["snapshot"]


def _register(ledger, core, tactical):
    post(
        ledger,
        "simulation-position-confirmations",
        {"symbol": SYMBOL, "coreQty": core, "tacticalQty": tactical, "expectedRevision": 0},
    )
    row = _inventory(ledger)
    assert row["known"] and row["revision"] == 1 and row["totalQty"] == core + tactical


def _fill(runtime, side, revision):
    # Exercise production lot settlement and revision increments independently of research.
    with runtime.research_sessions.begin() as session:
        repo = DailyRepository(session, clock=runtime.now, id_factory=lambda: str(uuid4()))
        DailyAccounting(repo).simulate(
            symbol=SYMBOL,
            identity=str(uuid4()),
            side=side,
            quantities={"TACTICAL": 100},
            expected_revision=revision,
            now=runtime.now(),
        )


def _activate(ledger):
    extracted = simulate(candidate())
    assert not extracted.validation_issues
    ledger.portal.call(ledger.app.state.plan_operation_service.record_plan_extraction, extracted)
    saved = post(
        ledger,
        "plan-drafts",
        {
            "planJson": daily_draft_json(extracted.draft),
            "sourceText": SOURCE,
            "dailyMapping": extracted.daily_mapping.model_dump(mode="json"),
            "extractionId": str(extracted.request_id),
            "expectedRevision": 0,
        },
    )
    reviewed = post(ledger, "plan-review-confirmations", coverage_review_payload(ledger, saved))
    post(
        ledger,
        "plan-activations",
        review_payload(saved, reviewId=reviewed["reviewId"], reviewRevision=reviewed["revision"]),
    )
    active = ledger.get(f"/api/v1/plan-activation-states/{SYMBOL}").json()
    assert active["revision"] == 1 and active["planVersionId"] == saved["id"]


@pytest.mark.parametrize("change", ["registration", "known_zero_buy", "round_trip", "activation"])
def test_history_stays_readable_but_current_authority_is_required_for_transfer(
    runtime,
    tmp_path,
    ledger,
    change,
):
    model = OfflineModel()
    config = configure(runtime, tmp_path)
    overrides = {}
    if change in ("known_zero_buy", "round_trip"):
        core, tactical = (0, 0) if change == "known_zero_buy" else (700, 200)
        _register(ledger, core, tactical)
        overrides = {
            "positionSource": "REGISTERED",
            "inventoryRevision": 1,
            "currentQty": core + tactical,
            "coreQty": core,
            "costFen": None,
        }
    before = _inventory(ledger)
    with report_client(runtime, config, model) as client:
        view = confirm(client, pending(client, **overrides))
        assert view["position"]["inventoryRevision"] == overrides.get("inventoryRevision")
        assert view["position"]["activationRevision"] == 0
        job = wait_job(client, submit_proposal(client, view))
        proposal = read(client, job)
        assert proposal["importable"] and not proposal["reasonCodes"]
        key = uuid4().hex
        original = transfer(client, proposal, key=key)
        assert original["sourceText"] == proposal["sectionA"]
        assert _inventory(ledger) == before
        if change == "registration":
            assert not before["known"]
            _register(ledger, 700, 200)  # Same quantities, different source of authority.
        elif change == "known_zero_buy":
            assert "当前持仓：0股" in proposal["sectionA"]
            assert all(c["purpose"] == "REMINDER" for c in proposal["rules"])
            _fill(runtime, "BUY", 1)
            assert _inventory(ledger)["totalQty"] == 100
        elif change == "round_trip":
            _fill(runtime, "SELL", 1)
            _fill(runtime, "BUY", 2)
            current = _inventory(ledger)
            assert current["totalQty"] == before["totalQty"] and current["revision"] == 3
        else:
            _activate(ledger)
            transfer(client, proposal, status=409)
            post(ledger, "plan-deactivations", {"symbol": SYMBOL, "expectedRevision": 1})
            state = ledger.get(f"/api/v1/plan-activation-states/{SYMBOL}").json()
            assert state["revision"] == 2 and state["planVersionId"] is None
            assert _inventory(ledger) == before

        historical = read(client, job)
        assert historical == {
            **proposal,
            "importable": False,
            "reasonCodes": ["RESEARCH_INPUT_CHANGED"],
        }
        transfer(client, proposal, key=key, status=409)
        transfer(client, proposal, status=409)
        confirm(client, view, status=409)
        submit_proposal(client, view, status=409)
        assert len(model.calls) == 1
    with runtime.research_sessions() as session:
        assert session.scalar(select(func.count()).select_from(ResearchImport)) == 1
        assert session.scalar(select(func.count()).select_from(ExternalDelivery)) == 0


def test_position_revision_blocks_first_dispatch_even_after_return_to_same_totals(
    runtime, tmp_path, ledger
):
    _register(ledger, 700, 200)
    model = OfflineModel()
    config = configure(runtime, tmp_path)
    with report_client(runtime, config, model) as client:
        plan = pending(client, positionSource="REGISTERED", inventoryRevision=1)
        view = confirm(client, plan)
        _fill(runtime, "SELL", 1)
        _fill(runtime, "BUY", 2)
        after = _inventory(ledger)
        assert (after["coreQty"], after["tacticalQty"], after["revision"]) == (700, 200, 3)
        submit_proposal(client, view, status=409)
        assert not model.calls
    with runtime.research_sessions() as session:
        assert not session.scalar(select(func.count()).select_from(ResearchImport))
        assert not session.scalar(select(func.count()).select_from(ExternalDelivery))
