"""Verify X05's exact declaration that there is no ordinary SELL."""

import json
from copy import deepcopy

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_no_ordinary_sell_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (898, 905)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_no_ordinary_sell_binds_the_candidate_with_only_its_buy(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-no-ordinary-sell-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "无普通SELL"
    sides = [rule.side for rule in schema12_plan.ordinary_rules]
    assert sides == ["BUY"]
    assert sides.count("SELL") == truth["semantic_assertion"]["ordinary_sell_count"] == 0

    proof = analyze_x05_no_ordinary_sell_offline(schema12_plan, retained_source, no_sell_span=_SPAN)
    assert proof.relation_id == truth["atom_id"] == "X05-R-TACTICAL-ONLY-NO-EXIT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_no_ordinary_sell_rejects_an_appended_sell(schema12_payload):
    ordinary_rules = schema12_payload["ordinary_rules"]
    sell = deepcopy(ordinary_rules[0])
    sell.update(side="SELL", rule_id="x05-unexpected-sell")
    ordinary_rules.append(sell)
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("ordinary_rules",)]


def test_x05_no_ordinary_sell_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace("无普通SELL".encode(), "有普通SELL".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_no_ordinary_sell_offline(schema12_plan, changed, no_sell_span=_SPAN)


@pytest.mark.parametrize("span", [(884, 897), (906, 911), (912, 917), (884, 917), (898, 906)])
def test_x05_no_ordinary_sell_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 no ordinary SELL span"):
        analyze_x05_no_ordinary_sell_offline(schema12_plan, retained_source, no_sell_span=span)
