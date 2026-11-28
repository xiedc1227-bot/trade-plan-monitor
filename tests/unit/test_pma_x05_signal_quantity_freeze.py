"""Verify the first confirmed X05 quantity survives refreshes of the same signal."""

import json
from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_buy_grid_source import _SESSION
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_signal_quantity_freeze_offline
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (802, 808)
_SIGNAL_ID = "x05-offline-confirmed-buy"


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _candidate(plan, atr):
    result = calculate_x05_single_floor(
        plan, atr_fen=Decimal(atr), close_fen=Decimal(1000), quote_comparable=True,
        regime="WEAK", minimum=100, increment=100, total_qty=2700,
    )
    assert result.blocker is None and result.candidate_quantity is not None
    return result.candidate_quantity


def _confirm(plan, source, **changes):
    inputs = {
        "freeze_span": _SPAN,
        "signal_id": _SIGNAL_ID,
        "buy_session": _SESSION,
        "confirmed_quantity": 100,
        "total_qty": 2700,
    }
    return analyze_x05_signal_quantity_freeze_offline(plan, source, **(inputs | changes))


def test_x05_signal_retains_first_confirmed_quantity_across_refreshes(
    schema12_plan, retained_source,
):
    oracle = json.loads((FIXTURES / "pma-x05-whole-capacity-truth.json").read_bytes())
    freeze = oracle["signal_quantity_freeze"]
    span = freeze["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert freeze["policy"] == "FREEZE" and freeze["quantity_changes_on_refresh"] is False

    first_quantity = _candidate(schema12_plan, 60)
    refreshed_quantity = _candidate(schema12_plan, 40)
    assert (first_quantity, refreshed_quantity) == (100, 200)
    first = _confirm(schema12_plan, retained_source, confirmed_quantity=first_quantity)
    refreshed = first.check_refresh(
        signal_id=_SIGNAL_ID, recalculated_quantity=refreshed_quantity,
        reported_planned_quantity=100,
    )
    again = refreshed.check_refresh(
        signal_id=_SIGNAL_ID, recalculated_quantity=first_quantity, reported_planned_quantity=100,
    )

    for proof in (first, refreshed, again):
        assert proof.signal_id == _SIGNAL_ID
        assert proof.planned_quantity == 100
        assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
        assert proof.supporting_spans == ((781, 801), (183, 218), (318, 329))
        assert proof.relation_id == oracle["atom_id"] == "X05-R-WHOLE-FROZEN-ONCE"
        assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
        assert proof.candidate_content_hash == CANDIDATE_SHA256
        assert proof.status == "PARTIAL_OFFLINE"
        assert proof.authority_granted is oracle["authority_granted"] is False
    recalculated = (first.recalculated_quantity, refreshed.recalculated_quantity)
    assert recalculated == (None, 200)
    assert again.recalculated_quantity == 100


@pytest.mark.parametrize("reported", [200, 99, 100.0])
def test_x05_signal_rejects_a_rewritten_frozen_quantity(schema12_plan, retained_source, reported):
    first = _confirm(schema12_plan, retained_source)
    with pytest.raises(ValueError, match="X05 frozen planned quantity"):
        first.check_refresh(
            signal_id=_SIGNAL_ID, recalculated_quantity=200, reported_planned_quantity=reported,
        )
    assert first.planned_quantity == 100


def test_x05_first_confirmation_proof_is_immutable(schema12_plan, retained_source):
    first = _confirm(schema12_plan, retained_source)
    with pytest.raises(FrozenInstanceError):
        first.planned_quantity = 200


def test_x05_signal_quantity_proof_cannot_be_reused_for_another_signal(
    schema12_plan, retained_source,
):
    first = _confirm(schema12_plan, retained_source)
    with pytest.raises(ValueError, match="same X05 signal"):
        first.check_refresh(
            signal_id="another-offline-signal", recalculated_quantity=200,
            reported_planned_quantity=100,
        )


def test_x05_signal_quantity_requires_a_verified_whole_confirmation(
    schema12_plan, retained_source,
):
    with pytest.raises(ValueError, match="verified whole X05 confirmation quantity"):
        _confirm(schema12_plan, retained_source, total_qty=2901)


def test_x05_schema12_rejects_switching_freeze_policy_to_recalculation(schema12_payload):
    schema12_payload["ordinary_rules"][0]["quantity_policy"]["signal_quantity_policy"] = "REFRESH"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


def test_x05_signal_quantity_rejects_a_source_rewrite(schema12_plan, retained_source):
    changed = retained_source.replace("信号数量冻结".encode(), "信号数量更新".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _confirm(schema12_plan, changed)


@pytest.mark.parametrize("span", [(781, 801), (802, 838), (809, 820), (821, 838), (802, 809)])
def test_x05_signal_quantity_rejects_a_misbound_clause(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 signal freeze span"):
        _confirm(schema12_plan, retained_source, freeze_span=span)
