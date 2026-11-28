"""Reconcile the four accepted X05 market-state clauses on one offline snapshot."""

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

from trade_plan_monitor.ai.source_x05_offline import (
    analyze_x05_broken_source_offline,
    analyze_x05_market_input_pause_offline,
    analyze_x05_normal_source_offline,
    analyze_x05_weak_source_offline,
)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _accepted_results(plan, source, bars):
    snapshot = {
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bars": bars,
    }
    results = (
        analyze_x05_broken_source_offline(
            plan, source, broken_span=(478, 494), operator="ALL", **snapshot,
        ),
        analyze_x05_weak_source_offline(
            plan, source, weak_span=(495, 520), operator="ALL", **snapshot,
        ),
        analyze_x05_normal_source_offline(
            plan, source, normal_span=(521, 535), operator="ALL", **snapshot,
        ),
        analyze_x05_market_input_pause_offline(
            plan, source, pause_span=(536, 550), missing_state="UNKNOWN", **snapshot,
        ),
    )
    assert tuple(result.spans for result in results) == (
        ((478, 494),), ((495, 520),), ((521, 535),), ((536, 550),),
    )
    for result in results:
        assert result.decision_session == _D
        assert result.source_sha256 == SOURCE_SHA256
        assert result.candidate_content_hash == CANDIDATE_SHA256
        assert result.status == "PARTIAL_OFFLINE"
        assert result.authority_granted is False
    return results


@pytest.mark.parametrize(("close_d", "expected_state", "weak_inputs", "normal_inputs"), [
    (90, "BROKEN",
     ("UNSATISFIED", "SATISFIED", "SATISFIED"), ("UNSATISFIED", "SATISFIED")),
    (95, "WEAK",
     ("SATISFIED", "SATISFIED", "SATISFIED"), ("SATISFIED", "UNSATISFIED")),
    (100, "NORMAL_OR_TRANSITION",
     ("SATISFIED", "UNSATISFIED", "SATISFIED"), ("SATISFIED", "SATISFIED")),
], ids=["broken-over-two-true-weak-comparisons", "weak-after-broken-false", "both-higher-false"])
def test_x05_market_state_order_on_one_complete_snapshot(
    schema12_plan, retained_source, close_d, expected_state, weak_inputs, normal_inputs,
):
    oracle = json.loads((FIXTURES / "pma-x05-normal-truth.json").read_bytes())
    priority = oracle["semantic_assertion"]["state_priority"]
    assert priority == ["BROKEN", "WEAK", "NORMAL_OR_TRANSITION"]
    broken, weak, normal, pause = _accepted_results(
        schema12_plan, retained_source, _history(close_d),
    )
    assert (weak.not_broken, weak.below_ma20, weak.falling_ma20) == weak_inputs
    assert (normal.not_broken, normal.not_weak) == normal_inputs
    assert tuple(result.outcome for result in (broken, weak, normal)) == tuple(
        "SATISFIED" if state == expected_state else "UNSATISFIED" for state in priority
    )
    assert (pause.outcome, pause.buy_blocker) == ("NOT_TRIGGERED", None)


@pytest.mark.parametrize(("missing_index", "weak_inputs"), [
    (0, ("UNSATISFIED", "SATISFIED")),
    (35, ("UNSATISFIED", "MISSING_INPUT")),
    (59, ("MISSING_INPUT", "MISSING_INPUT")),
], ids=["missing-M60-despite-false-close-comparison", "missing-M20_5", "missing-D"])
def test_x05_market_state_unknown_blocks_buy_without_falling_through(
    schema12_plan, retained_source, missing_index, weak_inputs,
):
    oracle = json.loads((FIXTURES / "pma-x05-normal-truth.json").read_bytes())
    truth = oracle["semantic_assertion"]
    assert truth["missing_state"] == "UNKNOWN" and truth["unknown_blocks_buy"] is True
    assert truth["unknown_fallback_to_normal"] is False
    bars = _history(100)
    observed = bars[:missing_index] + bars[missing_index + 1:]
    broken, weak, normal, pause = _accepted_results(schema12_plan, retained_source, observed)

    assert (weak.below_ma20, weak.falling_ma20) == weak_inputs
    assert (normal.not_broken, normal.not_weak) == ("MISSING_INPUT", "MISSING_INPUT")
    assert tuple(result.outcome for result in (broken, weak, normal, pause)) == (
        "MISSING_INPUT", "MISSING_INPUT", "MISSING_INPUT", "MISSING_INPUT",
    )
    assert pause.buy_blocker == "MARKET_INPUT_UNKNOWN"
