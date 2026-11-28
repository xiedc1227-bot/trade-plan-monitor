"""Verify the retained RSI14 declaration against the formula registry and S1."""

import json
from fractions import Fraction

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s1_source import _analyze as _prove_s1
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import (
    _x05_rsi14_pair,
    analyze_x05_rsi14_setting_offline,
)
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

_SPAN = (145, 154)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_rsi14_setting_binds_the_retained_source_registry_and_s1(
    schema12_plan, retained_source,
):
    truth = json.loads((FIXTURES / "pma-x05-rsi14-setting-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    terms = truth["semantic_assertion"]
    assert declaration == span["quote"] == "RSI14周期14"
    assert terms["setting"] == "RSI14" and terms["predicate_added"] is False
    assert terms["does_not_invent_an_irrelevant_data_gate"] is True
    assert schema12_plan.monitoring.indicator_formula_version == "daily-ta-v2"
    assert PARAMETERS["RSI14"] == {"period": terms["value"]} == {"period": 14}

    result = analyze_x05_rsi14_setting_offline(schema12_plan, retained_source, rsi14_span=_SPAN)
    assert result.relation_id == truth["atom_id"] == "X05-R-SETTING-RSI14"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((115, 126), (644, 720))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False

    s1 = _prove_s1(schema12_plan, retained_source, _s1_series())
    assert s1.candidate_content_hash == result.candidate_content_hash
    assert s1.source_sha256 == result.source_sha256 and s1.spans == ((644, 720),)
    assert s1.rsi_outcome == s1.outcome == "SATISFIED"


def test_x05_s1_rsi14_uses_fourteen_moves_for_the_seed_and_wilder_update():
    closes = tuple(range(1000, 1014)) + (1000, 1014)
    bars = _s1_series(closes=closes, volumes=(100,) * len(closes)).bars
    # The seed comprises 13 one-fen gains and one 13-fen loss.
    assert _x05_rsi14_pair(bars[:-1]) == (None, Fraction(50))
    # The next 14-fen gain updates the seed using Wilder's 13/14 prior weight.
    assert _x05_rsi14_pair(bars) == (Fraction(50), Fraction(18250, 267))


def test_x05_rsi14_setting_rejects_period_13_in_the_source(schema12_plan, retained_source):
    changed = retained_source.replace("RSI14周期14".encode(), "RSI14周期13".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_rsi14_setting_offline(schema12_plan, changed, rsi14_span=_SPAN)


def test_x05_rsi14_setting_rejects_period_13_in_the_registry(
    schema12_plan, retained_source, monkeypatch,
):
    monkeypatch.setitem(PARAMETERS, "RSI14", {"period": 13})
    with pytest.raises(ValueError, match="retained X05 S1 RSI14 period"):
        analyze_x05_rsi14_setting_offline(schema12_plan, retained_source, rsi14_span=_SPAN)


@pytest.mark.parametrize("span", [(136, 144), (155, 166), (145, 166), (644, 720), (145.0, 154)])
def test_x05_rsi14_setting_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 RSI14 setting span"):
        analyze_x05_rsi14_setting_offline(schema12_plan, retained_source, rsi14_span=span)
