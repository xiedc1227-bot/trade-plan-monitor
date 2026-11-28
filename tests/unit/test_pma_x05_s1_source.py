"""Source-bound S1 checks with consecutive certified daily observations."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s0_source import _series
from tests.unit.test_pma_x05_session_alignment import _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_s1_source_offline

_SPAN = (644, 720)
_CLOSES = (990, 1000) * 9 + (990, 995, 1000)


def _s1_series(closes=_CLOSES, volumes=(100,) * 21):
    series = _series(closes[-1], count=len(closes))
    bars = tuple(
        bar.model_copy(update={
            "open": Decimal(close), "close": Decimal(close),
            "high": Decimal(close + 1), "low": Decimal(close - 1),
            "volume_shares": volume,
        })
        for bar, close, volume in zip(series.bars, closes, volumes, strict=True)
    )
    return series.model_copy(update={"bars": bars})


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, stock_series, **changes):
    inputs = {
        "stock_series": stock_series,
        "s1_span": _SPAN,
        "operator": "ALL",
        "decision_session": _D,
        "higher_priority_risk": "UNSATISFIED",
    }
    return analyze_x05_s1_source_offline(plan, source, **(inputs | changes))


def test_x05_s1_binds_the_same_source_and_candidate(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-s1-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["op"] == "ALL"
    assert oracle["semantic_assertion"]["adjacent_exchange_sessions"] is True
    assert oracle["semantic_assertion"]["children"][0]["reference"] == "X05-R-S0-ALL"

    series = _s1_series(closes=(*_CLOSES[:-2], 980, 1020), volumes=(120,) + (100,) * 19 + (101,))
    result = _analyze(schema12_plan, retained_source, series)
    assert result.relation_id == oracle["atom_id"] == "X05-R-S1-ALL"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((860, 883), (840, 859))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert (
        result.s0_outcome, result.previous_close_in_range, result.nondecreasing_close,
        result.volume_outcome, result.rsi_outcome, result.no_higher_priority_risk, result.outcome,
    ) == ("SATISFIED",) * 7
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("closes", "field"), [
    ((1010, 1020) * 9 + (1010, 995, 1000), "s0_outcome"),
    ((*_CLOSES[:-2], 979, 1000), "previous_close_in_range"),
    ((*_CLOSES[:-2], 1000, 996), "nondecreasing_close"),
    ((*_CLOSES[:-1], 1021), "s0_outcome"),
])
def test_x05_s1_requires_each_close_condition(schema12_plan, retained_source, closes, field):
    result = _analyze(schema12_plan, retained_source, _s1_series(closes=closes))
    assert getattr(result, field) == "UNSATISFIED"
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(("volumes", "expected"), [
    ((81,) + (100,) * 20, "UNSATISFIED"),
    ((0,) * 21, "SATISFIED"),
    ((0,) * 20 + (1,), "UNSATISFIED"),
], ids=["oldest-session-counts", "known-zero-equals-zero", "positive-above-zero"])
def test_x05_s1_uses_exact_prior_twenty_volume_mean(
    schema12_plan, retained_source, volumes, expected,
):
    result = _analyze(schema12_plan, retained_source, _s1_series(volumes=volumes))
    assert result.volume_outcome == result.outcome == expected


def test_x05_s1_equal_close_passes_sequence_but_equal_rsi_fails(
    schema12_plan, retained_source,
):
    series = _s1_series(closes=(980, 1004) * 10 + (1004,))
    result = _analyze(schema12_plan, retained_source, series)
    assert result.s0_outcome == result.previous_close_in_range == "SATISFIED"
    assert result.nondecreasing_close == "SATISFIED"
    assert result.rsi_outcome == result.outcome == "UNSATISFIED"


def test_x05_s1_previous_rsi_must_be_defined(schema12_plan, retained_source):
    series = _s1_series(closes=(1000,) * 20 + (1001,))
    result = _analyze(schema12_plan, retained_source, series)
    assert result.volume_outcome == result.nondecreasing_close == "SATISFIED"
    assert result.rsi_outcome == result.outcome == "MISSING_INPUT"


def test_x05_s1_rsi_keeps_the_wilder_seed_before_the_volume_window(
    schema12_plan, retained_source,
):
    series = _s1_series(closes=(1001,) + (1000,) * 20 + (1001,), volumes=(100,) * 22)
    result = _analyze(schema12_plan, retained_source, series)
    assert result.rsi_outcome == result.outcome == "SATISFIED"


def test_x05_s1_rsi_saturation_is_not_a_strict_increase(schema12_plan, retained_source):
    result = _analyze(schema12_plan, retained_source, _s1_series(closes=tuple(range(980, 1001))))
    assert result.nondecreasing_close == "SATISFIED"
    assert result.rsi_outcome == result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(
    "missing_index", [0, 19, 20], ids=["missing-oldest", "missing-D1", "missing-D"],
)
def test_x05_s1_does_not_substitute_for_missing_volume_or_close(
    schema12_plan, retained_source, missing_index,
):
    series = _s1_series()
    removed = series.bars[missing_index]
    series = series.model_copy(update={
        "bars": series.bars[:missing_index] + series.bars[missing_index + 1:],
        "suspended_dates": (removed.trade_date,),
    })
    result = _analyze(schema12_plan, retained_source, series)
    assert result.volume_outcome == result.outcome == "MISSING_INPUT"
    if missing_index in {19, 20}:
        assert result.previous_close_in_range == result.nondecreasing_close == "MISSING_INPUT"


@pytest.mark.parametrize(("risk", "expected"), [
    ("SATISFIED", "UNSATISFIED"), ("MISSING_INPUT", "MISSING_INPUT"),
])
def test_x05_s1_requires_verified_absence_of_higher_priority_risk(
    schema12_plan, retained_source, risk, expected,
):
    result = _analyze(schema12_plan, retained_source, _s1_series(), higher_priority_risk=risk)
    assert result.no_higher_priority_risk == result.outcome == expected


def test_x05_s1_preserves_unknown_risk_even_when_a_close_condition_fails(
    schema12_plan, retained_source,
):
    series = _s1_series(closes=(*_CLOSES[:-2], 979, 1000))
    result = _analyze(schema12_plan, retained_source, series, higher_priority_risk="MISSING_INPUT")
    assert result.previous_close_in_range == "UNSATISFIED"
    assert result.outcome == "MISSING_INPUT"


def test_x05_s1_rejects_or(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 S1 conjunction"):
        _analyze(schema12_plan, retained_source, _s1_series(), operator="ANY")


def test_x05_s1_rejects_source_rewrite_to_or(schema12_plan, retained_source):
    rewritten = retained_source.replace("S1为S0且".encode(), "S1为S0或".encode(), 1)
    assert rewritten != retained_source and len(rewritten) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, rewritten, _s1_series())


@pytest.mark.parametrize("span", [(721, 743), (860, 883), (644, 719)])
def test_x05_s1_rejects_misbound_clause(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 S1 span"):
        _analyze(schema12_plan, retained_source, _s1_series(), s1_span=span)
