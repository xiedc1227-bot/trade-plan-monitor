"""Verify the X05 MA20 period against the S0 reference and registered formula."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ma20_setting_offline
from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

_SPAN = (127, 135)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_ma20_setting_binds_the_actual_s0_reference(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-ma20-setting-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    terms = truth["semantic_assertion"]
    assert declaration == span["quote"] == "MA20周期20"
    assert terms["setting"] == "MA20" and terms["predicate_added"] is False
    assert terms["does_not_invent_an_irrelevant_data_gate"] is True

    rule, = schema12_plan.ordinary_rules
    reference = rule.condition.conditions[1].reference
    result = analyze_x05_ma20_setting_offline(schema12_plan, retained_source, ma20_span=_SPAN)
    assert result.relation_id == truth["atom_id"] == "X05-R-SETTING-MA20"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((115, 126), (860, 883))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert reference.formula_version == schema12_plan.monitoring.indicator_formula_version
    assert reference.formula_version == "daily-ta-v2"
    assert result.period == reference.parameters["period"] == PARAMETERS["MA20"]["period"]
    assert result.period == terms["value"] == 20
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False


def test_x05_ma20_setting_rejects_period_19_in_s0(schema12_payload, retained_source):
    leaves = schema12_payload["ordinary_rules"][0]["condition"]["conditions"]
    leaves[1]["reference"]["parameters"]["period"] = 19
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 S0 MA20 period"):
        analyze_x05_ma20_setting_offline(changed, retained_source, ma20_span=_SPAN)


def test_x05_ma20_setting_rejects_period_19_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("MA20周期20".encode(), "MA20周期19".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_ma20_setting_offline(schema12_plan, changed, ma20_span=_SPAN)


def test_x05_ma20_setting_rejects_registry_drift(schema12_plan, retained_source, monkeypatch):
    monkeypatch.setitem(PARAMETERS, "MA20", {"period": 19})
    with pytest.raises(ValueError, match="retained X05 S0 MA20 period"):
        analyze_x05_ma20_setting_offline(schema12_plan, retained_source, ma20_span=_SPAN)


@pytest.mark.parametrize("span", [(115, 126), (136, 144), (127, 144), (860, 883), (127.0, 135)])
def test_x05_ma20_setting_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 MA20 setting span"):
        analyze_x05_ma20_setting_offline(schema12_plan, retained_source, ma20_span=span)
