"""Verify unfrozen X04 truth and the retained Schema7 engineering witness."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_market_regime import index_fixture
from tests.unit.test_relative_strength import stock_fixture

from trade_plan_monitor.decision.market_exception_decision import evaluate_market_exception
from trade_plan_monitor.decision.market_exception_policy import validate_exception_quantity
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_issues,
    daily_draft_json,
    load_daily_draft_json,
)

FIXTURES = Path(__file__).parents[1] / "fixtures/plan_assurance"
SOURCE_SHA256 = "0fdac08028d8a800cb6238bae677cefb56623ee15a826166f88e64cb5e2acdde"
WITNESS_CONTENT_SHA256 = "f644130fce5fe71372f1342899a619fa71a5fbaa0d20c44b386d71fae4b149c6"
RETAINED_ARTIFACTS = {
    "semantic_proposal": "0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07",
    "engineering_witness": "2cab4a1cf1a7284b182e23592d569a5441f36d62e6d90aec5afd8628249171ab",
}


@pytest.fixture(scope="module")
def x04():
    source = (FIXTURES / "pma-x04-source.txt").read_bytes()
    assert sha256(source).hexdigest() == SOURCE_SHA256
    truth = json.loads((FIXTURES / "pma-x04-truth.json").read_bytes())
    draft = load_daily_draft_json((FIXTURES / "pma-x04-witness.json").read_text(encoding="utf-8"))
    assert daily_draft_content_sha256(draft) == WITNESS_CONTENT_SHA256
    return source.decode("utf-8"), truth, draft


def test_x04_independent_anchors_preserve_permission_without_occurrence_approval(x04):
    source, truth, _ = x04
    assert len(source) == 1252 and len(source.encode("utf-8")) == 2950
    assert truth["retained_artifacts_sha256"] == RETAINED_ARTIFACTS
    assert truth["origin"] == "CONSTRUCTED_NATURAL_LANGUAGE"
    assert truth["expected_case"] == "PASS_FOR_HUMAN_REVIEW"
    assert truth["missing_parameters"] == []
    assert truth["manifest_frozen"] is truth["authority_granted"] is False
    assert truth["semantic_completeness_certified"] is False
    atoms = {row["atom_id"]: row for row in truth["obligations"]}
    assert len(atoms) == len(truth["obligations"]) == 58
    relations = {row["relation_id"]: row for row in truth["relations"]}
    assert len(relations) == len(truth["relations"])
    assert set(relations) == {
        "X04-REL-DATE-AND-HUMAN", "X04-REL-COMPLETE-P0",
        "X04-REL-PERMISSION-NOT-APPROVAL", "X04-REL-EXCEPTION-EXECUTION-FENCE",
    }
    for relation in relations.values():
        assert relation["authority_granted"] is False
        assert set(relation["inputs"]) <= atoms.keys()
    relation_spans = (span for row in relations.values() for span in row["evidence_spans"])
    for row in (*atoms.values(), *relation_spans):
        assert (row["source_ref"], row["source_sha256"]) == ("MAIN-X04", SOURCE_SHA256)
        assert 0 <= row["start"] < row["end"] <= len(source)
        assert source[row["start"]:row["end"]] == row["quote"]
    permission = relations["X04-REL-PERMISSION-NOT-APPROVAL"]
    assert permission["permission"] == "PER_OCCURRENCE"
    assert permission["applicable_routes"] == ["WEAK_MINIMUM", "BROKEN_STRONG"]
    assert permission["occurrence_approval_supplied"] is permission["qe_supplied"] is False
    fence = relations["X04-REL-EXCEPTION-EXECUTION-FENCE"]
    assert fence["default_qe"] is None and fence["source_approves_occurrence"] is False


def test_x04_witness_round_trips_both_permissions_without_defaults(x04):
    _, truth, draft = x04
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert daily_draft_issues(draft) == ()
    plan = draft.to_executable()
    assert plan is not None
    assert (plan.schema_version, plan.execution_version) == (7, "condition-plan-v3")
    assert plan.activation.model_dump(mode="json") == truth["activation_oracle"]["activation"]
    assert truth["activation_oracle"]["human_enable_required"] is True
    rule, = plan.ordinary_rules
    assert plan.position.max_qty == 3000
    assert rule.quantity_policy.base_quantity == 100
    assert rule.market_policy.exception_policy == "REVIEW_PER_OCCURRENCE"
    assert rule.market_policy.exception_routes.model_dump() == {
        "weak_minimum": "PER_OCCURRENCE", "broken_strong": "PER_OCCURRENCE",
    }
    assert not {"quantity", "qe", "approved_quantity", "approval_id"} & rule.model_dump().keys()


@pytest.mark.parametrize(("regime", "last_index_close", "route", "group", "quantity"), [
    ("WEAK", 195, "WEAK_MINIMUM", "S1", 100),
    ("BROKEN", 180, "BROKEN_STRONG", "S2", None),
])
def test_x04_per_occurrence_permissions_give_zero_unapproved_quantity(
    x04, regime, last_index_close, route, group, quantity,
):
    _, _, draft = x04
    plan = draft.to_executable()
    rule, = plan.ordinary_rules
    day = date(2026, 11, 13)
    history = (day - timedelta(days=offset) for offset in range(83, -1, -1))
    days = tuple(session for session in history if session.weekday() < 5)
    _, _, bar_templates, fixture_cutoff = index_fixture(len(days))
    timezone = fixture_cutoff.tzinfo
    cutoff = datetime.combine(day, time(17), timezone)
    index_prices = (200,) * 58 + (190, last_index_close)
    index_bars = tuple(bar.model_copy(update={
        "bar_at": datetime.combine(session, time(15), timezone),
        "observed_at": datetime.combine(session, time(16), timezone),
        "open_points": Decimal(price), "close_points": Decimal(price),
        "high_points": Decimal(price + 1), "low_points": Decimal(price - 1),
    }) for bar, session, price in zip(bar_templates, days, index_prices, strict=True))
    stock = stock_fixture(days, cutoff)
    stock_prices = (Decimal(940 + index + 2 * (index % 2)) for index in range(len(days)))
    stock_bars = tuple(bar.model_copy(update={
        "open": price, "close": price, "high": price + 1, "low": price - 1,
    }) for bar, price in zip(stock.bars, stock_prices, strict=True))
    decision = evaluate_market_exception(
        plan, rule, series=stock.model_copy(update={"bars": stock_bars}), index_bars=index_bars,
        session_dates=days, decision_session=day, cutoff=cutoff,
        inventory={"known": True, "total_qty": 0}, risk="UNSATISFIED",
    )
    assert decision.market.regime == regime and decision.strength.strength == "STRONG"
    assert (decision.selection.group, decision.selection.blocker) == (group, None)
    calculation = decision.calculation
    assert (calculation.route, calculation.candidate_quantity) == (route, quantity)
    assert calculation.authorized_quantity == 0
    assert calculation.approval is decision.approval_binding is None
    assert calculation.blockers == ("EXCEPTION_APPROVAL_REQUIRED",)


def test_x04_broken_quantity_validation_requires_explicit_qe(x04):
    _, _, draft = x04
    rule, = draft.ordinary_rules
    result = validate_exception_quantity(
        route="BROKEN_STRONG", base_quantity=rule.quantity_policy.base_quantity,
        minimum=100, increment=100, capacity=500, proposed_quantity=None,
    )
    assert result.candidate_quantity is None and result.authorized_quantity == 0
    assert result.blockers == ("EXCEPTION_QUANTITY_REQUIRED",)
