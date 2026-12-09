"""Verify the X05 normal-or-transition predicate with both higher states known."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05
from tests.unit.test_pma_x05_weak_source import _history

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_normal_source_offline

_SPAN = (521, 535)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, bars, **changes):
    inputs = {
        "normal_span": _SPAN,
        "operator": "ALL",
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bars": bars,
    }
    return analyze_x05_normal_source_offline(plan, source, **(inputs | changes))


def test_x05_normal_binds_only_the_all_false_clause(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-normal-truth.json").read_bytes())
    span = oracle["evidence_span"]
    source_text = retained_source.decode("utf-8")
    assert source_text[span["start"]:span["end"]] == span["quote"]
    start, end = oracle["normal_span"]
    assert source_text[start:end] == span["quote"].split("。", 1)[0]
    assert oracle["semantic_assertion"]["normal_requires_all_higher_states_false"] is True
    assert oracle["semantic_assertion"]["unknown_fallback_to_normal"] is False

    result = _analyze(schema12_plan, retained_source, _history(100))
    assert result.spans == ((start, end),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-NORMAL-NOT-UNKNOWN"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert (result.not_broken, result.not_weak, result.outcome) == ("SATISFIED",) * 3
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("close_d", "expected"), [
    (90, ("UNSATISFIED", "SATISFIED")),
    (95, ("SATISFIED", "UNSATISFIED")),
], ids=["broken-true", "weak-true"])
def test_x05_normal_requires_both_higher_states_false(
    schema12_plan, retained_source, close_d, expected,
):
    result = _analyze(schema12_plan, retained_source, _history(close_d))
    assert (result.not_broken, result.not_weak) == expected
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(
    "missing_index", [0, 35, 59], ids=["missing-M60", "missing-M20_5", "missing-D"],
)
def test_x05_normal_keeps_missing_higher_states_unknown(
    schema12_plan, retained_source, missing_index,
):
    bars = _history(100)
    observed = bars[:missing_index] + bars[missing_index + 1:]
    result = _analyze(schema12_plan, retained_source, observed)
    assert (result.not_broken, result.not_weak, result.outcome) == ("MISSING_INPUT",) * 3


def test_x05_normal_requires_an_aligned_stock_observation(schema12_plan, retained_source):
    result = _analyze(schema12_plan, retained_source, _history(100), stock_bar=None)
    assert result.outcome == "MISSING_INPUT"


@pytest.mark.parametrize("close_d", [90, 95], ids=["broken-true", "weak-true"])
def test_x05_normal_rejects_an_or_assertion(schema12_plan, retained_source, close_d):
    with pytest.raises(ValueError, match="retained X05 normal conjunction"):
        _analyze(schema12_plan, retained_source, _history(close_d), operator="ANY")


def test_x05_normal_rejects_rewriting_both_false_to_either_false(schema12_plan, retained_source):
    changed = retained_source.replace(
        "更高状态均为假才是正常或过渡".encode(), "更高状态任一为假即正常或过渡".encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, _history(95))


@pytest.mark.parametrize("span", [(495, 520), (536, 550), (521, 550), (521, 534)])
def test_x05_normal_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 normal span"):
        _analyze(schema12_plan, retained_source, _history(100), normal_span=span)
