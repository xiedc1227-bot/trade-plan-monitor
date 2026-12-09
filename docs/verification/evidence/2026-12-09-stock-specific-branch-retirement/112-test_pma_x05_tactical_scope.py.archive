"""Verify the retained X05 ordinary BUY bucket declaration."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_tactical_scope_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (884, 897)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_tactical_scope_binds_the_existing_buy_bucket(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-tactical-scope-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "买入只涉及TACTICAL"
    rule, = schema12_plan.ordinary_rules
    assert rule.side == "BUY"
    assert rule.bucket == truth["semantic_assertion"]["buy_bucket"] == "TACTICAL"

    proof = analyze_x05_tactical_scope_offline(schema12_plan, retained_source, bucket_span=_SPAN)
    assert proof.relation_id == truth["atom_id"] == "X05-R-TACTICAL-ONLY-NO-EXIT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_tactical_scope_rejects_core_in_the_candidate(schema12_payload):
    schema12_payload["ordinary_rules"][0]["bucket"] = "CORE"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("ordinary_rules", 0, "bucket")]


def test_x05_tactical_scope_rejects_core_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("买入只涉及TACTICAL".encode(), "买入只涉及CORE".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_tactical_scope_offline(schema12_plan, changed, bucket_span=_SPAN)


@pytest.mark.parametrize("span", [(860, 883), (898, 917), (884, 917), (884, 898), (884.0, 897)])
def test_x05_tactical_scope_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 tactical bucket span"):
        analyze_x05_tactical_scope_offline(schema12_plan, retained_source, bucket_span=span)
