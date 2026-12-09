"""Verify a supplied X05 quantity against the exact dated BUY grid intersection."""

import json
from datetime import date

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_buy_grid_offline
from trade_plan_monitor.domain import market_quantity_rules

_SPAN = (183, 218)
_SESSION = date(2026, 11, 2)
_RULE_HASH = "1d876e3d60ce25581263c35e9a5037933eff827943b553942aa14dfa3327daf4"


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, quantity, *, span=_SPAN, buy_session=_SESSION):
    return analyze_x05_buy_grid_offline(
        plan, source, grid_span=span, buy_session=buy_session, quantity=quantity,
    )


def test_x05_buy_grid_binds_the_candidate_and_dated_rule(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-legal-grid-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    truth = oracle["semantic_assertion"]
    assert truth["simulation_grid_shares"] == 100
    assert truth["positive"] and truth["official_rule_owner_required"]
    assert truth["operation"] == "INTERSECTION" and truth["resize_to_pass"] is False
    result = _analyze(schema12_plan, retained_source, 100)

    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-LEGAL-GRID"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert (result.quantity, result.buy_session, result.outcome) == (100, _SESSION, "SATISFIED")
    assert result.market_rules is not None
    assert result.market_rules.version == "cn-equity-buy-grid-2026-07-06"
    assert result.market_rules.content_hash == _RULE_HASH
    assert (result.market_rules.minimum, result.market_rules.increment) == (100, 100)
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize("quantity", [0, 99, 150])
def test_x05_buy_grid_rejects_an_invalid_quantity_without_resizing(
    schema12_plan, retained_source, quantity,
):
    result = _analyze(schema12_plan, retained_source, quantity)
    assert (result.quantity, result.outcome) == (quantity, "UNSATISFIED")
    assert result.authority_granted is False


@pytest.mark.parametrize(("minimum", "increment", "quantity", "expected"), [
    (200, 100, 100, "UNSATISFIED"),
    (125, 75, 300, "UNSATISFIED"),
    (125, 75, 125, "UNSATISFIED"),
    (125, 75, 200, "SATISFIED"),
], ids=["below-minimum-only", "wrong-increment-only", "off-simulation-grid-only",
        "increment-anchored-at-minimum"])
def test_x05_buy_grid_requires_each_constraint_in_synthetic_rules(
    schema12_plan, retained_source, monkeypatch, minimum, increment, quantity, expected,
):
    retained_rules = market_quantity_rules.official_buy_grid(schema12_plan.symbol, _SESSION)
    assert retained_rules is not None
    synthetic = retained_rules.model_copy(update={"minimum": minimum, "increment": increment})
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: synthetic)

    result = _analyze(schema12_plan, retained_source, quantity)
    assert result.market_rules == synthetic
    assert result.market_rules.content_hash != _RULE_HASH
    assert (result.quantity, result.outcome) == (quantity, expected)
    assert result.authority_granted is False


def test_x05_buy_grid_keeps_unavailable_rules_unknown(schema12_plan, retained_source, monkeypatch):
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    result = _analyze(schema12_plan, retained_source, 100)
    assert result.market_rules is None and result.outcome == "MISSING_INPUT"
    assert result.quantity == 100 and result.authority_granted is False


def test_x05_buy_grid_does_not_backdate_the_retained_rules(schema12_plan, retained_source):
    old = _analyze(schema12_plan, retained_source, 100, buy_session=date(2026, 7, 3))
    effective = _analyze(schema12_plan, retained_source, 100, buy_session=date(2026, 7, 6))
    assert old.market_rules is None and old.outcome == "MISSING_INPUT"
    assert effective.market_rules is not None and effective.outcome == "SATISFIED"


@pytest.mark.parametrize("span", [(219, 251), (183, 212), (781, 838)])
def test_x05_buy_grid_rejects_misbound_clause(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 buy grid span"):
        _analyze(schema12_plan, retained_source, 100, span=span)


def test_x05_buy_grid_rejects_a_source_rewrite(schema12_plan, retained_source):
    rewritten = retained_source.replace("模拟网格相交".encode(), "模拟网格任选".encode(), 1)
    assert rewritten != retained_source and len(rewritten) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, rewritten, 100)
