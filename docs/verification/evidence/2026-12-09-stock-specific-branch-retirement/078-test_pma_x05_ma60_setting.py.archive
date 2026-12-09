"""Verify X05's MA60 period declaration and the existing BROKEN index window."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS, _history
from tests.unit.test_pma_x05_broken_source import _analyze as _prove_broken
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_ma60_setting_offline
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS
from trade_plan_monitor.market_index.formulas import calculate_linked_index_facts

_SPAN = (136, 144)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_ma60_setting_binds_the_retained_source_and_registry(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-ma60-setting-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    terms = truth["semantic_assertion"]
    assert declaration == span["quote"] == "MA60周期60"
    assert terms["setting"] == "MA60" and terms["predicate_added"] is False
    assert terms["does_not_invent_an_irrelevant_data_gate"] is True
    assert schema12_plan.monitoring.indicator_formula_version == "daily-ta-v2"
    assert PARAMETERS["MA60"] == {"period": terms["value"]} == {"period": 60}

    result = analyze_x05_ma60_setting_offline(schema12_plan, retained_source, ma60_span=_SPAN)
    assert result.relation_id == truth["atom_id"] == "X05-R-SETTING-MA60"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((115, 126), (478, 494))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False


def test_x05_broken_ma60_needs_the_full_index_window(schema12_plan, retained_source):
    # The first 59 closes are 100 and D is 40, so the completed 60-session mean is 99.
    full = _history(40)
    facts = calculate_linked_index_facts(
        reference_market=schema12_plan.reference_market, bars=full, session_dates=_DAYS,
        decision_session=_D, evidence_cutoff=_CUTOFF,
    )
    assert len(full) == 60 and facts.ma60 == Decimal(99)
    admitted = _prove_broken(schema12_plan, retained_source, full)
    assert admitted.candidate_content_hash == CANDIDATE_SHA256
    assert admitted.below_ma60 == admitted.outcome == "SATISFIED"

    incomplete = _prove_broken(schema12_plan, retained_source, full[1:])
    assert incomplete.below_low20 == "SATISFIED"
    assert incomplete.below_ma60 == incomplete.outcome == "MISSING_INPUT"


def test_x05_ma60_setting_rejects_period_59_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("MA60周期60".encode(), "MA60周期59".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_ma60_setting_offline(schema12_plan, changed, ma60_span=_SPAN)


def test_x05_ma60_setting_rejects_period_59_in_the_registry(
    schema12_plan, retained_source, monkeypatch,
):
    monkeypatch.setitem(PARAMETERS, "MA60", {"period": 59})
    with pytest.raises(ValueError, match="retained X05 MA60 period"):
        analyze_x05_ma60_setting_offline(schema12_plan, retained_source, ma60_span=_SPAN)


@pytest.mark.parametrize("span", [(127, 135), (145, 154), (136, 154), (478, 494), (136.0, 144)])
def test_x05_ma60_setting_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 MA60 setting span"):
        analyze_x05_ma60_setting_offline(schema12_plan, retained_source, ma60_span=span)
