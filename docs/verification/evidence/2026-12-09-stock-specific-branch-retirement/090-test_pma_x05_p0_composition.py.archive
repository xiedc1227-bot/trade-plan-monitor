"""Exercise X05's retained P0 relations together using one dated snapshot per case."""

import json
from datetime import date
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_offline_output import output_case as output_case
from tests.unit.test_pma_x05_offline_output import review as review
from tests.unit.test_pma_x05_offline_output import source as source
from tests.unit.test_pma_x05_offline_output import x05_output_draft as x05_output_draft
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_s2_source import _EQUAL_ON_BOTH_DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05
from tests.unit.test_pma_x05_weak_source import _history

from trade_plan_monitor.ai.source_x05_offline import (
    X05OfflineSourceOpportunityReplay,
    analyze_x05_board_source_offline,
    analyze_x05_broken_source_offline,
    analyze_x05_broken_strong_disabled_offline,
    analyze_x05_buy_grid_offline,
    analyze_x05_exception_no_bypass_offline,
    analyze_x05_market_input_pause_offline,
    analyze_x05_next_session_validity_offline,
    analyze_x05_normal_source_offline,
    analyze_x05_ordinary_routes_offline,
    analyze_x05_ordinary_strength_independence_offline,
    analyze_x05_relative_strength_offline,
    analyze_x05_s0_source_offline,
    analyze_x05_s1_source_offline,
    analyze_x05_s2_source_offline,
    analyze_x05_session_aliases_offline,
    analyze_x05_session_alignment_offline,
    analyze_x05_signal_quantity_freeze_offline,
    analyze_x05_weak_minimum_disabled_offline,
    analyze_x05_weak_source_offline,
    analyze_x05_whole_capacity_offline,
)
from trade_plan_monitor.decision.relative_strength import strength_from_predicates
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain.market_quantity_rules import official_buy_grid
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.market_data.daily_indicators import calculate_daily_ta_v2
from trade_plan_monitor.market_data.models import TradingDay

_BUY_SESSION = date(2026, 11, 4)
_CALENDAR = (
    TradingDay(exchange="SSE", cal_date=_DAYS[-2], is_open=True, previous_trade_date=_DAYS[-3]),
    TradingDay(exchange="SSE", cal_date=_D, is_open=True, previous_trade_date=_DAYS[-2]),
    TradingDay(exchange="SSE", cal_date=_BUY_SESSION, is_open=True, previous_trade_date=_D),
)


@pytest.mark.parametrize(
    ("close", "drop_first", "state", "group", "bound", "quantity", "blocker"),
    [
        (100, False, "NORMAL_TRANSITION", "S0", 250, 200, None),
        (95, False, "WEAK", "S1", 125, 100, None),
        (90, False, "BROKEN", None, None, None, "MARKET_BROKEN"),
        (100, True, "UNKNOWN", None, None, None, "MARKET_INPUT_UNKNOWN"),
    ],
    ids=["normal-s0", "weak-s1", "broken-priority", "missing-ma60-blocks"],
)
def test_x05_p0_composes_same_candidate_and_dated_evidence(
    x05_output_draft, close, drop_first, state, group, bound, quantity, blocker,
):
    plan = x05_output_draft
    candidate_hash = schema12_plan_content_sha256(plan)
    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    text = source.decode("utf-8")
    oracle = json.loads((FIXTURES / "pma-x05-p0-composition-truth.json").read_bytes())
    assert oracle["relation_id"] == "X05-REL-COMPLETE-P0"
    assert oracle["operator"] == "DIRECTED_POLICY_GRAPH"
    assert oracle["evaluation_order"] == ["BROKEN", "WEAK", "NORMAL_OR_TRANSITION"]
    assert oracle["no_added_strength_gate_on_ordinary"] is True
    assert all(
        text[span["start"]:span["end"]] == span["quote"]
        and span["source_sha256"] == SOURCE_SHA256 for span in oracle["evidence_spans"]
    )

    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    series = series.model_copy(update={"bars": tuple(
        bar.model_copy(update={"high": bar.close + 31, "low": bar.close - 31})
        for bar in series.bars
    )})
    stock = series.bars[-1]
    index = _history(close)[int(drop_first):]
    daily = {"decision_session": _D, "session_dates": series.session_dates,
             "evidence_cutoff": series.cutoff}
    assert (stock.trade_date, index[-1].bar_at.date(), series.cutoff) == (_D, _D, _CUTOFF)
    snapshot = daily | {"stock_bar": stock, "index_bars": index}
    board = analyze_x05_board_source_offline(plan, source, board_span=(331, 413))
    aligned = analyze_x05_session_alignment_offline(
        plan, source, alignment_span=(403, 413), stock_bar=stock, index_bar=index[-1], **daily,
    )
    aliases = analyze_x05_session_aliases_offline(
        plan, source, aliases_span=(167, 179), session_offsets=(0, 1), decision_session=_D,
        previous_session=series.bars[-2].trade_date, evidence_cutoff=series.cutoff,
        calendar=_CALENDAR,
    )
    assert aligned.outcome == aliases.outcome == "SATISFIED"

    broken = analyze_x05_broken_source_offline(
        plan, source, broken_span=(478, 494), operator="ALL", **snapshot,
    )
    weak = analyze_x05_weak_source_offline(
        plan, source, weak_span=(495, 520), operator="ALL", **snapshot,
    )
    normal = analyze_x05_normal_source_offline(
        plan, source, normal_span=(521, 535), operator="ALL", **snapshot,
    )
    pause = analyze_x05_market_input_pause_offline(
        plan, source, pause_span=(536, 550), missing_state="UNKNOWN", **snapshot,
    )
    matched_states = [value for value, proof in (
        ("BROKEN", broken), ("WEAK", weak), ("NORMAL_TRANSITION", normal),
    ) if proof.outcome == "SATISFIED"]
    if pause.buy_blocker is not None:
        assert pause.buy_blocker == "MARKET_INPUT_UNKNOWN"
        assert not matched_states
        assert (broken.outcome, weak.outcome, normal.outcome) == ("MISSING_INPUT",) * 3
        actual_state = "UNKNOWN"
    else:
        actual_state, = matched_states
    assert actual_state == state

    strength = analyze_x05_relative_strength_offline(
        plan, source, strength_span=(560, 611), operator="ALL", return_windows=((5, 5), (20, 20)),
        stock_series=series, index_bars=index, **daily,
    )
    s0 = analyze_x05_s0_source_offline(
        plan, source, s0_span=(860, 883), decision_session=_D, stock_series=series,
    )
    s1 = analyze_x05_s1_source_offline(
        plan, source, s1_span=(644, 720), operator="ALL", decision_session=_D, stock_series=series,
        higher_priority_risk="UNSATISFIED",
    )
    s2 = analyze_x05_s2_source_offline(
        plan, source, s2_span=(721, 743), operator="ALL", close_ma20_offsets=((0, 0), (1, 1)),
        decision_session=_D, stock_series=series, higher_priority_risk="UNSATISFIED",
    )
    routes = analyze_x05_ordinary_routes_offline(plan, source, routes_span=(745, 780))
    no_bypass = analyze_x05_exception_no_bypass_offline(plan, source, bypass_span=(947, 961))
    proofs = [board, aligned, aliases, broken, weak, normal, pause, strength, s0, s1, s2, routes,
              no_bypass]
    grid_rules = official_buy_grid(plan.symbol, _BUY_SESSION)
    assert grid_rules is not None
    assert (grid_rules.minimum, grid_rules.increment) == (100, 100)
    atr_yuan = calculate_daily_ta_v2(series)[-1]["ATR14"]
    assert atr_yuan is not None
    sizing = calculate_x05_single_floor(
        plan, atr_fen=atr_yuan * Decimal(100), close_fen=stock.close,
        quote_comparable=series.quote_comparable,
        regime=actual_state, minimum=grid_rules.minimum, increment=grid_rules.increment,
        total_qty=0,
    )
    assert (sizing.confirmation_group, sizing.upper_bound, sizing.candidate_quantity,
            sizing.blocker, sizing.authority_granted) == (group, bound, quantity, blocker, False)

    if sizing.confirmation_group is not None:
        chosen = {"S0": s0, "S1": s1}[sizing.confirmation_group]
        assert chosen.outcome == "SATISFIED"
        ordinary = analyze_x05_ordinary_strength_independence_offline(
            plan, source, ordinary_span=(612, 628), extra_strength_gate=False,
            stock_series=series, index_bars=index, **daily,
        )
        assert ordinary.confirmation_group == sizing.confirmation_group
        assert ordinary.strength_outcome == strength.outcome
        assert (ordinary.candidate_content_hash, ordinary.source_sha256) == (
            candidate_hash, SOURCE_SHA256,
        )
        if actual_state == "NORMAL_TRANSITION":
            assert strength.outcome == "UNSATISFIED"

        selected = sizing.candidate_quantity
        assert selected is not None
        grid = analyze_x05_buy_grid_offline(
            plan, source, grid_span=(183, 218), buy_session=_BUY_SESSION, quantity=selected,
        )
        capacity = analyze_x05_whole_capacity_offline(
            plan, source, capacity_span=(781, 801), buy_session=_BUY_SESSION, quantity=selected,
            total_qty=0,
        )
        assert grid.market_rules == grid_rules
        assert grid.outcome == capacity.outcome == "SATISFIED"
        signal = analyze_x05_signal_quantity_freeze_offline(
            plan, source, freeze_span=(802, 808), signal_id="x05-p0-offline",
            buy_session=_BUY_SESSION, confirmed_quantity=selected, total_qty=0,
        )
        window = analyze_x05_next_session_validity_offline(
            plan, source, window_span=(809, 820), signal=signal, confirmed_session=_D,
            calendar=_CALENDAR,
        )
        assert (window.confirmed_session, window.valid_session) == (_D, _BUY_SESSION)
        assert window.outcome_on(_D) == "UNSATISFIED"
        assert window.outcome_on(_BUY_SESSION) == "SATISFIED"
        replay = X05OfflineSourceOpportunityReplay(plan, source, opportunity_span=(821, 838))
        first, repeated = replay.evaluate(signal), replay.evaluate(signal)
        assert first.triggered and not repeated.triggered
        assert first.planned_quantity == repeated.planned_quantity == selected
        proofs.extend((grid, capacity, signal, window, first, repeated))

    if actual_state == "WEAK":
        # Probe the disabled exception on a separate synthetic grid for this same S1 input.
        exception = analyze_x05_weak_minimum_disabled_offline(
            plan, source, weak_minimum_span=(919, 926), permission_span=(937, 946),
            s1=s1, strength=strength_from_predicates(strength.outcome), minimum=600, increment=100,
        )
        assert exception.s1_outcome == "SATISFIED"
        assert exception.selection.route == "WEAK_MINIMUM"
        assert exception.selection.blockers == ("EXCEPTION_DISABLED",)
        proofs.append(exception)
    elif actual_state == "BROKEN":
        assert (weak.below_ma20, weak.falling_ma20) == ("SATISFIED", "SATISFIED")
        exception = analyze_x05_broken_strong_disabled_offline(
            plan, source, broken_strong_span=(927, 937), permission_span=(937, 946),
            decision_session=_D, stock_series=series, index_bars=index,
            higher_priority_risk="UNSATISFIED", minimum=grid_rules.minimum,
            increment=grid_rules.increment,
        )
        assert exception.strength_outcome == strength.outcome == "SATISFIED"
        assert exception.s2_outcome == s2.outcome == "SATISFIED"
        assert exception.selection.blockers == ("EXCEPTION_DISABLED",)
        proofs.append(exception)

    expected_inputs = set(oracle["inputs"])
    if sizing.confirmation_group is None:
        expected_inputs -= {"X05-R-LEGAL-GRID", "X05-R-WHOLE-FROZEN-ONCE"}
    assert {proof.relation_id for proof in proofs} == expected_inputs
    envelopes = dict(zip(oracle["inputs"], oracle["evidence_spans"], strict=True))
    for proof in proofs:
        envelope = envelopes[proof.relation_id]
        assert all(envelope["start"] <= start < end <= envelope["end"]
                   for start, end in proof.spans)
        assert proof.source_sha256 == SOURCE_SHA256
        assert proof.candidate_content_hash == candidate_hash
        assert proof.status == "PARTIAL_OFFLINE"
        assert proof.authority_granted is oracle["authority_granted"] is False
        assert getattr(proof, "decision_session", _D) == _D
