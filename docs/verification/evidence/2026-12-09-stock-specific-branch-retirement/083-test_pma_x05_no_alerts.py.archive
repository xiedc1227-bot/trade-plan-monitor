"""Verify X05's standalone declaration that there are no alerts."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_no_alerts_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (912, 917)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_no_alerts_binds_the_empty_alert_rules(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-no-alerts-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "无提醒规则"
    assert len(schema12_plan.alert_rules) == truth["semantic_assertion"]["alert_count"] == 0

    proof = analyze_x05_no_alerts_offline(schema12_plan, retained_source, no_alerts_span=_SPAN)
    assert proof.relation_id == truth["atom_id"] == "X05-R-TACTICAL-ONLY-NO-EXIT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_no_alerts_rejects_a_nonempty_alert_list(schema12_payload):
    schema12_payload["alert_rules"] = [{"rule_id": "x05-unexpected-alert"}]
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("alert_rules",)]


def test_x05_no_alerts_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace("无提醒规则".encode(), "有提醒规则".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_no_alerts_offline(schema12_plan, changed, no_alerts_span=_SPAN)


@pytest.mark.parametrize("span", [(898, 905), (906, 911), (884, 917), (912, 918), (912.0, 917)])
def test_x05_no_alerts_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 no alerts span"):
        analyze_x05_no_alerts_offline(schema12_plan, retained_source, no_alerts_span=span)
