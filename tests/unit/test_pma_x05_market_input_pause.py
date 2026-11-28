"""Verify that missing required X05 market observations pause BUY offline."""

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

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_market_input_pause_offline

_SPAN = (536, 550)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, bars, **changes):
    inputs = {
        "pause_span": _SPAN,
        "missing_state": "UNKNOWN",
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bars": bars,
    }
    return analyze_x05_market_input_pause_offline(plan, source, **(inputs | changes))


def test_x05_missing_input_buy_pause_binds_exact_source_and_candidate(
    schema12_plan, retained_source,
):
    oracle = json.loads((FIXTURES / "pma-x05-normal-truth.json").read_bytes())
    span = oracle["evidence_span"]
    source_text = retained_source.decode("utf-8")
    assert source_text[span["start"]:span["end"]] == span["quote"]
    start, end = oracle["pause_span"]
    assert source_text[start:end] == span["quote"].split("。", 1)[1]
    truth = oracle["semantic_assertion"]
    assert truth["missing_state"] == "UNKNOWN" and truth["unknown_blocks_buy"] is True
    assert truth["unknown_fallback_to_normal"] is False

    result = _analyze(schema12_plan, retained_source, _history(100)[1:])
    assert result.spans == ((start, end),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-NORMAL-NOT-UNKNOWN"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert (result.outcome, result.buy_blocker) == ("MISSING_INPUT", "MARKET_INPUT_UNKNOWN")
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize("close_d", [90, 95, 100], ids=["broken", "weak", "normal-or-transition"])
def test_x05_complete_market_inputs_do_not_trigger_the_missing_input_pause(
    schema12_plan, retained_source, close_d,
):
    result = _analyze(schema12_plan, retained_source, _history(close_d))
    assert result.outcome == "NOT_TRIGGERED"
    assert result.buy_blocker is None
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize(
    "missing_index", [0, 35, 58, 59],
    ids=["missing-M60-only", "missing-M20_5", "missing-recent-session", "missing-D"],
)
def test_x05_missing_required_index_observation_pauses_buy(
    schema12_plan, retained_source, missing_index,
):
    bars = _history(100)
    observed = bars[:missing_index] + bars[missing_index + 1:]
    result = _analyze(schema12_plan, retained_source, observed)
    assert (result.outcome, result.buy_blocker) == ("MISSING_INPUT", "MARKET_INPUT_UNKNOWN")


def test_x05_missing_aligned_stock_observation_pauses_buy(schema12_plan, retained_source):
    result = _analyze(schema12_plan, retained_source, _history(100), stock_bar=None)
    assert (result.outcome, result.buy_blocker) == ("MISSING_INPUT", "MARKET_INPUT_UNKNOWN")


def test_x05_pause_rejects_defaulting_missing_input_to_normal(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 unknown market input policy"):
        _analyze(
            schema12_plan, retained_source, _history(100)[1:],
            missing_state="NORMAL_OR_TRANSITION",
        )


def test_x05_pause_rejects_rewriting_missing_inputs_as_normal(schema12_plan, retained_source):
    changed = retained_source.replace(
        "必要输入缺失为未知，暂停买入".encode(), "必要输入缺失按正常，继续买入".encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, _history(100)[1:])


@pytest.mark.parametrize("span", [(521, 535), (521, 550), (536, 549)])
def test_x05_pause_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 buy pause span"):
        _analyze(schema12_plan, retained_source, _history(100)[1:], pause_span=span)
