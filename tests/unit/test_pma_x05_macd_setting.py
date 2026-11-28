"""Verify X05's MACD observation declaration without adding an S0 or S1 data gate."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s0_source import _analyze as _prove_s0
from tests.unit.test_pma_x05_s0_source import _series
from tests.unit.test_pma_x05_s1_source import _analyze as _prove_s1
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_macd_setting_offline
from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json

_SPAN = (155, 166)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_macd_setting_binds_the_exact_monitoring_field(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-macd-setting-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    terms = truth["semantic_assertion"]
    assert declaration == span["quote"] == "MACD至少500观察"
    assert terms["setting"] == "MACD" and terms["predicate_added"] is False
    assert terms["does_not_invent_an_irrelevant_data_gate"] is True
    assert schema12_plan.monitoring.macd_min_observations == terms["value"] == 500

    result = analyze_x05_macd_setting_offline(schema12_plan, retained_source, macd_span=_SPAN)
    assert result.relation_id == truth["atom_id"] == "X05-R-SETTING-MACD"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ()
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False


def test_x05_macd_setting_does_not_gate_s0_or_s1(schema12_plan, retained_source):
    declaration = analyze_x05_macd_setting_offline(
        schema12_plan, retained_source, macd_span=_SPAN,
    )
    s0_series = _series(1000, count=20)
    s1_series = _s1_series()
    assert len(s0_series.bars) == 20 and len(s1_series.bars) == 21
    s0 = _prove_s0(schema12_plan, retained_source, s0_series)
    s1 = _prove_s1(schema12_plan, retained_source, s1_series)
    for result in (s0, s1):
        assert result.candidate_content_hash == declaration.candidate_content_hash
        assert result.outcome == "SATISFIED"


def test_x05_macd_setting_rejects_499_in_the_candidate(schema12_payload, retained_source):
    schema12_payload["monitoring"]["macd_min_observations"] = 499
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    assert changed.monitoring.macd_min_observations == 499
    with pytest.raises(ValueError, match="retained X05 MACD observation minimum"):
        analyze_x05_macd_setting_offline(changed, retained_source, macd_span=_SPAN)


def test_x05_macd_setting_rejects_499_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("MACD至少500观察".encode(), "MACD至少499观察".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_macd_setting_offline(schema12_plan, changed, macd_span=_SPAN)


@pytest.mark.parametrize("span", [(145, 154), (167, 179), (145, 166), (155, 179), (155.0, 166)])
def test_x05_macd_setting_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 MACD setting span"):
        analyze_x05_macd_setting_offline(schema12_plan, retained_source, macd_span=span)
