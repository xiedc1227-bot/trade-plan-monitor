"""Verify both S2 closes against the MA20 for their own trading date."""

import json
from fractions import Fraction

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_session_alignment import _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_s2_source_offline

_SPAN = (721, 743)
_EQUAL_ON_BOTH_DAYS = (981,) + (1001,) * 17 + (1002, 1000, 1001)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, series, **changes):
    inputs = {
        "stock_series": series,
        "s2_span": _SPAN,
        "operator": "ALL",
        "close_ma20_offsets": ((0, 0), (1, 1)),
        "decision_session": _D,
        "higher_priority_risk": "UNSATISFIED",
    }
    return analyze_x05_s2_source_offline(plan, source, **(inputs | changes))


def test_x05_s2_binds_the_same_candidate_and_accepts_each_own_day_equality(
    schema12_plan, retained_source,
):
    oracle = json.loads((FIXTURES / "pma-x05-s2-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["op"] == "ALL"
    assert oracle["semantic_assertion"]["children"][0]["reference"] == "X05-R-S1-ALL"

    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    result = _analyze(schema12_plan, retained_source, series)
    assert result.relation_id == oracle["atom_id"] == "X05-R-S2-OWN-DAYS"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((644, 720), (860, 883), (840, 859))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert result.previous_ma20_fen == series.bars[-2].close == 1000
    assert result.current_ma20_fen == series.bars[-1].close == 1001
    assert (result.s1_outcome, result.previous_outcome, result.current_outcome, result.outcome) == (
        "SATISFIED", "SATISFIED", "SATISFIED", "SATISFIED",
    )
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


def test_x05_s2_rejects_previous_close_below_its_own_ma20(schema12_plan, retained_source):
    closes = (1021,) + (999,) * 17 + (1006, 1000, 1001)
    result = _analyze(schema12_plan, retained_source, _s1_series(closes=closes))
    assert result.previous_ma20_fen == Fraction("1000.5")
    assert result.current_ma20_fen == Fraction("999.5")
    assert (result.s1_outcome, result.previous_outcome, result.current_outcome, result.outcome) == (
        "SATISFIED", "UNSATISFIED", "SATISFIED", "UNSATISFIED",
    )


def test_x05_s2_rejects_current_close_below_its_own_ma20(schema12_plan, retained_source):
    closes = (980,) + (1001,) * 17 + (1003, 1000, 1001)
    result = _analyze(schema12_plan, retained_source, _s1_series(closes=closes))
    assert result.previous_ma20_fen == 1000
    assert result.current_ma20_fen == Fraction("1001.05")
    assert (result.s1_outcome, result.previous_outcome, result.current_outcome, result.outcome) == (
        "UNSATISFIED", "SATISFIED", "UNSATISFIED", "UNSATISFIED",
    )


@pytest.mark.parametrize(("risk", "expected"), [
    ("SATISFIED", "UNSATISFIED"), ("MISSING_INPUT", "MISSING_INPUT"),
])
def test_x05_s2_retains_the_s1_requirement(schema12_plan, retained_source, risk, expected):
    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    result = _analyze(schema12_plan, retained_source, series, higher_priority_risk=risk)
    assert result.previous_outcome == result.current_outcome == "SATISFIED"
    assert result.s1_outcome == result.outcome == expected


def test_x05_s2_does_not_use_current_ma20_when_previous_history_is_short(
    schema12_plan, retained_source,
):
    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS[1:], volumes=(100,) * 20)
    result = _analyze(schema12_plan, retained_source, series)
    assert result.current_ma20_fen == 1001
    assert result.current_outcome == "SATISFIED"
    assert result.previous_ma20_fen is None
    assert result.previous_outcome == result.outcome == "MISSING_INPUT"


def test_x05_s2_does_not_fill_a_gap_in_previous_ma20_with_extra_history(
    schema12_plan, retained_source,
):
    series = _s1_series(closes=(970,) + _EQUAL_ON_BOTH_DAYS, volumes=(100,) * 22)
    missing = series.bars[1].trade_date
    series = series.model_copy(update={
        "bars": (series.bars[0], *series.bars[2:]), "suspended_dates": (missing,),
    })
    result = _analyze(schema12_plan, retained_source, series)
    assert result.current_outcome == "SATISFIED"
    assert result.previous_ma20_fen is None
    assert result.previous_outcome == result.outcome == "MISSING_INPUT"


@pytest.mark.parametrize("missing", [-2, -1], ids=["missing-D1", "missing-D"])
def test_x05_s2_does_not_fall_back_to_an_earlier_day(schema12_plan, retained_source, missing):
    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    removed = series.bars[missing]
    series = series.model_copy(update={
        "bars": tuple(bar for bar in series.bars if bar.trade_date != removed.trade_date),
        "suspended_dates": (removed.trade_date,),
    })
    result = _analyze(schema12_plan, retained_source, series)
    assert result.s1_outcome == result.previous_outcome == result.outcome == "MISSING_INPUT"
    if missing == -1:
        assert result.current_outcome == "MISSING_INPUT"


def test_x05_s2_keeps_missing_s1_even_when_one_ma20_comparison_is_false(
    schema12_plan, retained_source,
):
    closes = (1021,) + (999,) * 17 + (1006, 1000, 1001)
    result = _analyze(
        schema12_plan, retained_source, _s1_series(closes=closes),
        higher_priority_risk="MISSING_INPUT",
    )
    assert result.previous_outcome == "UNSATISFIED"
    assert result.s1_outcome == result.outcome == "MISSING_INPUT"


@pytest.mark.parametrize("offsets", [((0, 1), (1, 1)), ((0, 0), (1, 0)), ((0, 1), (1, 0))])
def test_x05_s2_rejects_a_ma20_from_another_day(schema12_plan, retained_source, offsets):
    with pytest.raises(ValueError, match="retained X05 S2 own-day MA20"):
        _analyze(
            schema12_plan, retained_source, _s1_series(closes=_EQUAL_ON_BOTH_DAYS),
            close_ma20_offsets=offsets,
        )


def test_x05_s2_rejects_or(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 S2 conjunction"):
        _analyze(schema12_plan, retained_source, _s1_series(), operator="ANY")


def test_x05_s2_rejects_source_rewrite_to_or(schema12_plan, retained_source):
    rewritten = retained_source.replace("S2为S1且".encode(), "S2为S1或".encode(), 1)
    assert rewritten != retained_source and len(rewritten) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, rewritten, _s1_series())


@pytest.mark.parametrize("span", [(644, 720), (745, 780), (721, 742)])
def test_x05_s2_rejects_misbound_clause(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 S2 span"):
        _analyze(schema12_plan, retained_source, _s1_series(), s2_span=span)
