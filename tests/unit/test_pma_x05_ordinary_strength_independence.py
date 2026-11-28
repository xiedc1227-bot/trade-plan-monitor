"""Check S0/S1 selection independently of X05 relative strength on one snapshot."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_relative_strength_source import _stock_series
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05
from tests.unit.test_pma_x05_weak_source import _history

from trade_plan_monitor.ai.source_x05_offline import (
    analyze_x05_ordinary_strength_independence_offline,
)
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (612, 628)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {
        "ordinary_span": _SPAN,
        "extra_strength_gate": False,
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_series": _stock_series(first=120, five=144, offset19=96),
        "index_bars": _history(100),
    }
    return analyze_x05_ordinary_strength_independence_offline(plan, source, **(inputs | changes))


@pytest.mark.parametrize(("index_close", "regime", "group"), [
    (100, "NORMAL_TRANSITION", "S0"),
    (95, "WEAK", "S1"),
], ids=["normal-or-transition", "weak"])
@pytest.mark.parametrize("strength_missing", [False, True], ids=["not-strong", "strength-unknown"])
def test_x05_ordinary_confirmation_group_does_not_depend_on_strength(
    schema12_plan, retained_source, index_close, regime, group, strength_missing,
):
    oracle = json.loads((FIXTURES / "pma-x05-no-extra-strength-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["extra_strength_gate_on_ordinary_routes"] is False

    series = _stock_series(first=120, five=144, offset19=96)
    if strength_missing:
        # Only the stock's history is incomplete. D and the index's whole window are intact.
        series = series.model_copy(update={
            "bars": series.bars[:5] + series.bars[6:],
            "suspended_dates": (series.bars[5].trade_date,),
        })
    result = _analyze(
        schema12_plan, retained_source, stock_series=series, index_bars=_history(index_close),
    )
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-NO-EXTRA-STRENGTH"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert result.regime == regime
    assert result.strength_outcome == ("MISSING_INPUT" if strength_missing else "UNSATISFIED")
    assert result.confirmation_group == group
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False

    native = calculate_x05_single_floor(
        schema12_plan, regime=result.regime, atr_fen=Decimal(1), close_fen=series.bars[-1].close,
        quote_comparable=True, minimum=100, increment=100, total_qty=0,
    )
    assert native.confirmation_group == group and native.blocker is None
    assert native.authority_granted is False


def test_x05_ordinary_strength_analysis_requires_a_proven_ordinary_market_state(
    schema12_plan, retained_source,
):
    with pytest.raises(ValueError, match="verified normal or weak X05 market state"):
        _analyze(schema12_plan, retained_source, index_bars=_history(100)[1:])


def test_x05_ordinary_strength_analysis_rejects_an_extra_strength_gate(
    schema12_plan, retained_source,
):
    with pytest.raises(ValueError, match="retained X05 ordinary paths do not require strength"):
        _analyze(schema12_plan, retained_source, extra_strength_gate=True)


def test_x05_schema12_rejects_an_extra_strength_gate_in_the_candidate(schema12_payload):
    policy = schema12_payload["ordinary_rules"][0]["market_policy"]
    policy["extra_strength_gate_on_ordinary_routes"] = True
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


def test_x05_ordinary_strength_analysis_rejects_a_source_rewrite(schema12_plan, retained_source):
    changed = retained_source.replace("不额外依赖强势".encode(), "需额外依赖强势".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(560, 611), (560, 628), (612, 627)])
def test_x05_ordinary_strength_analysis_rejects_wrong_source_spans(
    schema12_plan, retained_source, span,
):
    with pytest.raises(ValueError, match="retained X05 ordinary strength span"):
        _analyze(schema12_plan, retained_source, ordinary_span=span)
