"""Verify X05's standalone declaration that there is no risk exit."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_no_risk_exit_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (906, 911)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_no_risk_exit_binds_the_empty_risk_branches(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-no-risk-exit-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "无风险清仓"
    assert len(schema12_plan.risk_branches) == truth["semantic_assertion"]["risk_branch_count"] == 0

    proof = analyze_x05_no_risk_exit_offline(schema12_plan, retained_source, no_exit_span=_SPAN)
    assert proof.relation_id == truth["atom_id"] == "X05-R-TACTICAL-ONLY-NO-EXIT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_no_risk_exit_rejects_a_nonempty_risk_list(schema12_payload):
    schema12_payload["risk_branches"] = [{"rule_id": "x05-unexpected-risk"}]
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("risk_branches",)]


def test_x05_no_risk_exit_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace("无风险清仓".encode(), "有风险清仓".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_no_risk_exit_offline(schema12_plan, changed, no_exit_span=_SPAN)


@pytest.mark.parametrize("span", [(898, 905), (912, 917), (884, 917), (906, 912), (906.0, 911)])
def test_x05_no_risk_exit_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 no risk exit span"):
        analyze_x05_no_risk_exit_offline(schema12_plan, retained_source, no_exit_span=span)
