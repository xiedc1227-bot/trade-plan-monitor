"""Verify X05's priority declaration on synthetic risk outcomes."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_risk_priority_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (291, 301)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {"priority_span": _SPAN, "severe_satisfied": True, "ordinary_satisfied": True}
    return analyze_x05_risk_priority_offline(plan, source, **(inputs | changes))


@pytest.mark.parametrize(("severe", "ordinary", "selected"), [
    (True, True, "SEVERE_TECHNICAL"),
    (True, False, "SEVERE_TECHNICAL"),
    (False, True, "ORDINARY_TECHNICAL"),
    (False, False, None),
], ids=["both", "severe-only", "ordinary-only", "neither"])
def test_x05_risk_priority_uses_only_the_satisfied_outcomes(
    schema12_plan, retained_source, severe, ordinary, selected,
):
    truth = json.loads((FIXTURES / "pma-x05-risk-priority-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "严重风险先于普通风险"
    assert (
        schema12_plan.execution_policy.risk_priority
        == truth["semantic_assertion"]["risk_priority"]
        == "SEVERE_THEN_ORDINARY"
    )

    proof, selected_risk = _analyze(
        schema12_plan, retained_source, severe_satisfied=severe, ordinary_satisfied=ordinary,
    )
    assert selected_risk == selected
    assert proof.relation_id == truth["atom_id"] == "X05-R-CONFLICT-PRIORITY-INVALIDATION"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False
    assert schema12_plan.risk_branches == ()


def test_x05_risk_priority_rejects_a_changed_candidate_policy(schema12_payload):
    schema12_payload["execution_policy"]["risk_priority"] = "ORDINARY_THEN_SEVERE"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("execution_policy", "risk_priority")]


def test_x05_risk_priority_rejects_a_changed_source_policy(schema12_plan, retained_source):
    changed = retained_source.replace(
        "严重风险先于普通风险".encode(), "普通风险先于严重风险".encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(277, 290), (302, 316), (277, 316), (291, 302), (291.0, 301)])
def test_x05_risk_priority_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 risk priority span"):
        _analyze(schema12_plan, retained_source, priority_span=span)
