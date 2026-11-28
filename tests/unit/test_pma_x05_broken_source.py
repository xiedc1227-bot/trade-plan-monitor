"""Verify only the source-bound X05 BROKEN predicate over aligned daily bars."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _index, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_broken_source_offline

_SPAN = (478, 494)
# Local synthetic calendar with D fixed to the prior stock/index alignment fixture.
_DAYS = tuple(day for offset in range(90, -1, -1)
              if (day := _D - timedelta(days=offset)).weekday() < 5)[-60:]


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _history(close_d, *, equal_ma60_profile=False):
    # This profile has a prior 59-session sum of 5900 and last-20 lows above 100.
    history = [80] * 39 + [139] * 20 if equal_ma60_profile else [100] * 59
    return tuple(
        _index(day).model_copy(update={
            "open_points": Decimal(close), "close_points": Decimal(close),
            "high_points": Decimal(close + 1), "low_points": Decimal(close - 5),
        })
        for day, close in zip(_DAYS, [*history, close_d], strict=True)
    )


def _analyze(plan, source, bars, **changes):
    inputs = {
        "broken_span": _SPAN,
        "operator": "ALL",
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bars": bars,
    }
    return analyze_x05_broken_source_offline(plan, source, **(inputs | changes))


def test_x05_broken_binds_independent_truth_to_the_same_candidate(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-broken-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["op"] == "ALL"
    assert [leaf["comparator"] for leaf in oracle["semantic_assertion"]["children"]] == ["LT", "LT"]

    result = _analyze(schema12_plan, retained_source, _history(90))
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-BROKEN-LEAVES"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert (result.decision_session, result.outcome) == (_D, "SATISFIED")
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("close_d", "ma60_profile", "below_low20", "below_ma60"), [
    (95, False, "UNSATISFIED", "SATISFIED"),
    (96, False, "UNSATISFIED", "SATISFIED"),
    (100, True, "SATISFIED", "UNSATISFIED"),
    (101, True, "SATISFIED", "UNSATISFIED"),
], ids=["equal-low20", "above-low20", "equal-ma60", "above-ma60"])
def test_x05_broken_needs_both_strict_comparisons(
    schema12_plan, retained_source, close_d, ma60_profile, below_low20, below_ma60,
):
    result = _analyze(
        schema12_plan, retained_source, _history(close_d, equal_ma60_profile=ma60_profile),
    )
    assert (result.below_low20, result.below_ma60) == (below_low20, below_ma60)
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(("close_d", "missing_offset", "expected_low20"), [
    (90, 0, "MISSING_INPUT"),
    (90, 1, "MISSING_INPUT"),
    (90, 59, "SATISFIED"),
    (95, 59, "UNSATISFIED"),
], ids=["missing-D", "missing-low20-and-ma60", "missing-ma60", "missing-ma60-with-false-low20"])
def test_x05_broken_keeps_missing_observations_unknown(
    schema12_plan, retained_source, close_d, missing_offset, expected_low20,
):
    drop_day = _DAYS[-1 - missing_offset]
    bars = tuple(bar for bar in _history(close_d) if bar.bar_at.date() != drop_day)
    result = _analyze(schema12_plan, retained_source, bars)
    assert (result.below_low20, result.below_ma60) == (expected_low20, "MISSING_INPUT")
    assert result.outcome == "MISSING_INPUT"


def test_x05_broken_requires_the_same_day_certified_stock_bar(schema12_plan, retained_source):
    result = _analyze(schema12_plan, retained_source, _history(90), stock_bar=None)
    assert result.outcome == "MISSING_INPUT"


def test_x05_broken_rejects_duplicate_current_index_observations(schema12_plan, retained_source):
    bars = _history(90)
    with pytest.raises(ValueError, match="DUPLICATE_IDENTITY"):
        _analyze(schema12_plan, retained_source, (*bars, bars[-1]))


def test_x05_broken_rejects_an_or_assertion(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 broken conjunction"):
        _analyze(schema12_plan, retained_source, _history(95), operator="ANY")


def test_x05_broken_rejects_rewriting_and_to_or(schema12_plan, retained_source):
    changed = retained_source.replace("I<L20且I<M60".encode(), "I<L20或I<M60".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, _history(95))


@pytest.mark.parametrize("span", [(495, 520), (478, 493), (478.0, 494)])
def test_x05_broken_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 broken span"):
        _analyze(schema12_plan, retained_source, _history(90), broken_span=span)
