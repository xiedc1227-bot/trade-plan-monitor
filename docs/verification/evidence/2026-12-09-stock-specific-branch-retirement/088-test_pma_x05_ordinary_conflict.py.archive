"""Verify X05's ordinary conflict policy on synthetic condition outcomes."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ordinary_conflict_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (277, 290)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {"conflict_span": _SPAN, "buy_satisfied": True, "sell_satisfied": True}
    return analyze_x05_ordinary_conflict_offline(plan, source, **(inputs | changes))


@pytest.mark.parametrize(("buy", "sell", "blocked"), [
    (True, True, ("BUY", "SELL")),
    (True, False, ()),
    (False, True, ()),
    (False, False, ()),
], ids=["both", "buy-only", "sell-only", "neither"])
def test_x05_ordinary_conflict_only_blocks_when_both_sides_are_satisfied(
    schema12_plan, retained_source, buy, sell, blocked,
):
    truth = json.loads((FIXTURES / "pma-x05-ordinary-conflict-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "普通买卖同时满足则双边阻断"
    assert (
        schema12_plan.execution_policy.ordinary_conflict
        == truth["semantic_assertion"]["ordinary_conflict"]
        == "BLOCK_BOTH"
    )
    proof, blocked_sides = _analyze(
        schema12_plan, retained_source, buy_satisfied=buy, sell_satisfied=sell,
    )
    assert blocked_sides == blocked
    assert proof.relation_id == truth["atom_id"] == "X05-R-CONFLICT-PRIORITY-INVALIDATION"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False
    assert [rule.side for rule in schema12_plan.ordinary_rules] == ["BUY"]


def test_x05_ordinary_conflict_rejects_a_changed_candidate_policy(schema12_payload):
    schema12_payload["execution_policy"]["ordinary_conflict"] = "ALLOW_BUY"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("execution_policy", "ordinary_conflict")]


def test_x05_ordinary_conflict_rejects_a_changed_source_policy(schema12_plan, retained_source):
    changed = retained_source.replace("则双边阻断".encode(), "则允许买入".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(253, 277), (291, 301), (277, 316), (277, 291), (277.0, 290)])
def test_x05_ordinary_conflict_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 ordinary conflict span"):
        _analyze(schema12_plan, retained_source, conflict_span=span)
