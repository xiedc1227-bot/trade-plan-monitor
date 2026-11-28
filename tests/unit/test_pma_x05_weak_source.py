"""Check only the source-bound weak condition on the same aligned X05 session."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _index, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_weak_source_offline

_SPAN = (495, 520)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _history(close_d=95, *, outgoing=120):
    # D-25 lies just before M20_5. Its distinct close detects a one-day shift.
    closes = [100] * 34 + [110] + [outgoing] * 5 + [100] * 19 + [close_d]
    return tuple(
        _index(day).model_copy(update={
            "open_points": Decimal(close), "close_points": Decimal(close),
            "high_points": Decimal(close + 1), "low_points": Decimal(close - 5),
        })
        for day, close in zip(_DAYS, closes, strict=True)
    )


def _analyze(plan, source, bars, **changes):
    inputs = {
        "weak_span": _SPAN,
        "operator": "ALL",
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bars": bars,
    }
    return analyze_x05_weak_source_offline(plan, source, **(inputs | changes))


def test_x05_weak_binds_independent_truth_to_the_same_candidate(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-weak-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["op"] == "ALL"
    negation, below, falling = oracle["semantic_assertion"]["children"]
    assert negation == {"op": "NOT", "reference": "X05-R-BROKEN-LEAVES"}
    assert below["comparator"] == falling["comparator"] == "LT"

    result = _analyze(schema12_plan, retained_source, _history())
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-WEAK-LEAVES"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert (
        result.not_broken, result.below_ma20, result.falling_ma20, result.outcome,
    ) == ("SATISFIED",) * 4
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("close_d", "outgoing", "expected"), [
    (90, 120, ("UNSATISFIED", "SATISFIED", "SATISFIED")),
    (100, 120, ("SATISFIED", "UNSATISFIED", "SATISFIED")),
    (101, 120, ("SATISFIED", "UNSATISFIED", "SATISFIED")),
    (95, 99, ("SATISFIED", "SATISFIED", "UNSATISFIED")),
    (95, 98, ("SATISFIED", "SATISFIED", "UNSATISFIED")),
], ids=["broken-true", "equal-ma20", "above-ma20", "equal-ma20_5", "rising-ma20"])
def test_x05_weak_requires_all_three_conditions(
    schema12_plan, retained_source, close_d, outgoing, expected,
):
    result = _analyze(schema12_plan, retained_source, _history(close_d, outgoing=outgoing))
    assert (result.not_broken, result.below_ma20, result.falling_ma20) == expected
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(("close_d", "missing_index", "expected_ma20", "expected_falling"), [
    (95, 59, "MISSING_INPUT", "MISSING_INPUT"),
    (95, 0, "SATISFIED", "SATISFIED"),
    (95, 35, "SATISFIED", "MISSING_INPUT"),
    (100, 35, "UNSATISFIED", "MISSING_INPUT"),
], ids=["missing-D", "missing-M60-only", "missing-lookback", "missing-lookback-with-false-close"])
def test_x05_weak_keeps_missing_observations_unknown(
    schema12_plan, retained_source, close_d, missing_index, expected_ma20, expected_falling,
):
    bars = _history(close_d)
    observed = bars[:missing_index] + bars[missing_index + 1:]
    result = _analyze(schema12_plan, retained_source, observed)
    assert result.not_broken == "MISSING_INPUT"
    assert (result.below_ma20, result.falling_ma20) == (expected_ma20, expected_falling)
    assert result.outcome == "MISSING_INPUT"


def test_x05_weak_requires_aligned_stock_observation(schema12_plan, retained_source):
    result = _analyze(schema12_plan, retained_source, _history(), stock_bar=None)
    assert result.outcome == "MISSING_INPUT"


def test_x05_weak_rejects_an_or_assertion(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 weak conjunction"):
        _analyze(schema12_plan, retained_source, _history(90), operator="ANY")


@pytest.mark.parametrize("changed_clause", [
    "偏弱为明显破位为假或I<M20且M20<M20_5",
    "偏弱为明显破位为假且I<M20或M20<M20_5",
])
def test_x05_weak_rejects_rewriting_either_and_to_or(
    schema12_plan, retained_source, changed_clause,
):
    changed = retained_source.replace(
        "偏弱为明显破位为假且I<M20且M20<M20_5".encode(), changed_clause.encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, _history(90))


@pytest.mark.parametrize("span", [(478, 494), (521, 550), (495, 519)])
def test_x05_weak_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 weak span"):
        _analyze(schema12_plan, retained_source, _history(), weak_span=span)
