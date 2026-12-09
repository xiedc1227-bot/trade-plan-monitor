"""Verify only the retained X05 one-fen price tick declaration."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_price_tick_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (232, 240)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_price_tick_binds_the_exact_one_fen_declaration(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-price-tick-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    assert declaration == span["quote"] == "最小价格单位1分"
    assert schema12_plan.trading_rules.tick_size_fen == truth["semantic_assertion"]["tick_size_fen"]
    assert schema12_plan.trading_rules.tick_size_fen == 1

    proof = analyze_x05_price_tick_offline(schema12_plan, retained_source, tick_span=_SPAN)
    assert proof.relation_id == truth["atom_id"] == "X05-R-SETTLEMENT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_price_tick_rejects_two_fen_in_the_candidate(schema12_payload):
    schema12_payload["trading_rules"]["tick_size_fen"] = 2
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("trading_rules", "tick_size_fen")]


def test_x05_price_tick_rejects_two_fen_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("最小价格单位1分".encode(), "最小价格单位2分".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_price_tick_offline(schema12_plan, changed, tick_span=_SPAN)


@pytest.mark.parametrize("span", [(226, 231), (241, 251), (219, 251), (232, 241), (232.0, 240)])
def test_x05_price_tick_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 price tick span"):
        analyze_x05_price_tick_offline(schema12_plan, retained_source, tick_span=span)
