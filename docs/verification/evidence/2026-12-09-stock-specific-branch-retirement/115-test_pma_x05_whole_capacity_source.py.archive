"""Verify X05 whole-quantity capacity after a dated legal quantity is fixed."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_buy_grid_source import _SESSION
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_whole_capacity_offline
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json

_SPAN = (781, 801)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, total_qty, **changes):
    inputs = {
        "capacity_span": _SPAN,
        "buy_session": _SESSION,
        "quantity": 100,
        "total_qty": total_qty,
    }
    return analyze_x05_whole_capacity_offline(plan, source, **(inputs | changes))


@pytest.mark.parametrize(("total_qty", "remaining", "outcome", "blocker"), [
    (2900, 100, "SATISFIED", None),
    (2901, 99, "UNSATISFIED", "MAX_QUANTITY_CAPACITY"),
    (None, None, "MISSING_INPUT", "POSITION_UNKNOWN"),
], ids=["exact-capacity", "one-share-short", "unknown-position"])
def test_x05_whole_capacity_preserves_the_preselected_legal_quantity(
    schema12_plan, retained_source, total_qty, remaining, outcome, blocker,
):
    oracle = json.loads((FIXTURES / "pma-x05-whole-capacity-truth.json").read_bytes())
    span, cap = (oracle[key] for key in ("evidence_span", "supporting_span"))
    source_text = retained_source.decode("utf-8")
    for row in (span, cap):
        assert source_text[row["start"]:row["end"]] == row["quote"]
        assert row["source_sha256"] == SOURCE_SHA256
    assert oracle["semantic_assertion"]["order"] == [
        "DERIVE_QUANTITY", "LEGAL_FLOOR", "CHECK_FULL_CAPACITY",
    ]
    assert oracle["semantic_assertion"]["capacity"] == "BLOCK_FULL"

    native = calculate_x05_single_floor(
        schema12_plan, atr_fen=Decimal(60), close_fen=Decimal(1000),
        regime="WEAK", quote_comparable=True, minimum=100, increment=100, total_qty=total_qty,
    )
    assert native.candidate_quantity == 100 and native.upper_bound == 125
    assert native.blocker == blocker and native.authority_granted is False
    result = _analyze(
        schema12_plan, retained_source, total_qty, quantity=native.candidate_quantity,
    )

    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((183, 218), (cap["start"], cap["end"]))
    assert result.relation_id == oracle["atom_id"] == "X05-R-WHOLE-FROZEN-ONCE"
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.buy_session == _SESSION
    assert result.position_limit == oracle["semantic_assertion"]["position_max_qty"] == 3000
    assert result.planned_quantity == 100 and result.remaining_capacity == remaining
    assert (result.outcome, result.blocker) == (outcome, blocker)
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


def test_x05_whole_capacity_does_not_round_an_illegal_quantity_to_fit(
    schema12_plan, retained_source,
):
    with pytest.raises(ValueError, match="verified legal X05 buy quantity"):
        _analyze(schema12_plan, retained_source, 2900, quantity=150)


def test_x05_whole_capacity_requires_a_verified_grid(
    schema12_plan, retained_source, monkeypatch,
):
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    with pytest.raises(ValueError, match="verified legal X05 buy quantity"):
        _analyze(schema12_plan, retained_source, 2900)


def test_x05_whole_capacity_rejects_a_different_candidate_cap(schema12_payload, retained_source):
    schema12_payload["position"]["max_qty"] = 3100
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 whole-capacity policy"):
        _analyze(changed, retained_source, 2901)


@pytest.mark.parametrize("span", [(802, 838), (781, 838), (781, 802), (318, 329)])
def test_x05_whole_capacity_rejects_a_misbound_clause(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 whole-capacity span"):
        _analyze(schema12_plan, retained_source, 2900, capacity_span=span)
