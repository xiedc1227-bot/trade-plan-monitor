"""Verify only the X05 monitoring formula version declaration."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_formula_version_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (115, 126)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_formula_version_binds_the_exact_retained_declaration(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-formula-version-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    terms = truth["semantic_assertion"]
    assert declaration == span["quote"] == terms["value"] == "daily-ta-v2"
    assert terms["setting"] == "FORMULA" and terms["predicate_added"] is False
    assert terms["does_not_invent_an_irrelevant_data_gate"] is True

    result = analyze_x05_formula_version_offline(schema12_plan, retained_source, formula_span=_SPAN)
    assert result.relation_id == truth["atom_id"] == "X05-R-SETTING-FORMULA"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ()
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.indicator_formula_version == schema12_plan.monitoring.indicator_formula_version
    assert result.indicator_formula_version == declaration
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False


@pytest.mark.parametrize("version", ["daily-ta-v1", "daily-ta-v3"])
def test_x05_formula_version_rejects_a_candidate_version_change(schema12_payload, version):
    schema12_payload["monitoring"]["indicator_formula_version"] = version
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


def test_x05_formula_version_rejects_a_source_version_change(schema12_plan, retained_source):
    changed = retained_source.replace(b"daily-ta-v2", b"daily-ta-v3", 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_formula_version_offline(schema12_plan, changed, formula_span=_SPAN)


@pytest.mark.parametrize("span", [(85, 114), (127, 135), (115, 166), (114, 126), (115.0, 126)])
def test_x05_formula_version_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 formula version span"):
        analyze_x05_formula_version_offline(schema12_plan, retained_source, formula_span=span)
