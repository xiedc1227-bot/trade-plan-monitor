"""Verify the retained X05 weak minimum exception is disabled in isolation."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s1_source import _analyze as _prove_s1
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_weak_minimum_disabled_offline
from trade_plan_monitor.decision.market_exception_policy import (
    select_exception,
    validate_exception_quantity,
)
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_NAME_SPAN = (919, 926)
_PERMISSION_SPAN = (937, 946)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, s1, **changes):
    inputs = {
        "weak_minimum_span": _NAME_SPAN,
        "permission_span": _PERMISSION_SPAN,
        "s1": s1,
        "strength": "STRONG",
        "minimum": 600,
        "increment": 100,
    }
    return analyze_x05_weak_minimum_disabled_offline(plan, source, **(inputs | changes))


def test_x05_weak_minimum_stays_closed_when_every_other_condition_qualifies(
    schema12_plan, retained_source,
):
    oracle = json.loads((FIXTURES / "pma-x05-weak-minimum-disabled-truth.json").read_bytes())
    text = retained_source.decode("utf-8")
    for key in ("evidence_span", "supporting_span"):
        span = oracle[key]
        assert text[span["start"]:span["end"]] == span["quote"]
        assert span["source_sha256"] == SOURCE_SHA256

    s1 = _prove_s1(schema12_plan, retained_source, _s1_series())
    assert s1.outcome == s1.no_higher_priority_risk == "SATISFIED"
    result = _analyze(schema12_plan, retained_source, s1)
    permission = oracle["semantic_assertion"]["weak_minimum_permission"]
    assert result.permission == permission == "DISABLED"
    assert result.spans == (_NAME_SPAN,)
    assert result.supporting_spans == (_PERMISSION_SPAN, (644, 720))
    assert result.relation_id == oracle["atom_id"] == "X05-R-EXCEPTIONS-DISABLED"
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.s1_outcome == "SATISFIED"
    assert result.selection.route == "WEAK_MINIMUM" and result.selection.group == "S1"
    assert result.selection.blockers == ("EXCEPTION_DISABLED",)
    assert not result.selection.eligible
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False

    rule, = schema12_plan.ordinary_rules
    permissions = rule.market_policy.exception_routes.model_copy(
        update={"weak_minimum": "PER_OCCURRENCE"},
    )
    base = rule.pretrade_policy.sizing.base_qty
    assert base // 2 == 500 < 600 <= base
    control = select_exception(
        regime="WEAK", strength="STRONG", base_quantity=base, minimum=600, increment=100,
        confirmation=s1.outcome, risk="UNSATISFIED", permissions=permissions,
    )
    assert (control.route, control.group, control.eligible) == ("WEAK_MINIMUM", "S1", True)
    quantity = validate_exception_quantity(
        route="WEAK_MINIMUM", base_quantity=base, minimum=600, increment=100,
        capacity=600, proposed_quantity=None,
    )
    assert (quantity.candidate_quantity, quantity.blockers, quantity.authorized_quantity) == (
        600, (), 0,
    )
    sizing = calculate_x05_single_floor(
        schema12_plan, regime="WEAK", atr_fen=Decimal(1), close_fen=Decimal(1000),
        quote_comparable=True, minimum=600, increment=100, total_qty=0,
    )
    assert sizing.upper_bound == 500 and sizing.candidate_quantity is None
    assert sizing.blocker == "MARKET_QUANTITY_BELOW_MINIMUM"
    assert sizing.authority_granted is False


@pytest.mark.parametrize(("series", "expected"), [
    (_s1_series(), "SATISFIED"),
    (_s1_series(volumes=(100,) * 20 + (101,)), "UNSATISFIED"),
    (None, "MISSING_INPUT"),
], ids=["ordinary-s1-passes", "ordinary-s1-volume-fails", "ordinary-s1-missing"])
@pytest.mark.parametrize("strength", ["NOT_STRONG", "UNKNOWN"])
def test_x05_disabled_exception_does_not_change_ordinary_s1(
    schema12_plan, retained_source, series, expected, strength,
):
    s1 = _prove_s1(schema12_plan, retained_source, series)
    result = _analyze(schema12_plan, retained_source, s1, strength=strength, minimum=100)
    assert s1.outcome == result.s1_outcome == expected
    assert result.selection.route is None
    assert result.selection.group == "S1"
    assert result.selection.blockers == ()
    assert not result.selection.eligible and result.authority_granted is False
    sizing = calculate_x05_single_floor(
        schema12_plan, regime="WEAK", atr_fen=Decimal(1), close_fen=Decimal(1000),
        quote_comparable=True, minimum=100, increment=100, total_qty=0,
    )
    assert sizing.confirmation_group == "S1"
    assert sizing.candidate_quantity == 500 and sizing.blocker is None
    assert sizing.authority_granted is False


def test_x05_candidate_rejects_enabling_the_weak_minimum_exception(schema12_payload):
    routes = schema12_payload["ordinary_rules"][0]["market_policy"]["exception_routes"]
    routes["weak_minimum"] = "PER_OCCURRENCE"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("spans", [
    {"weak_minimum_span": (927, 937)},
    {"weak_minimum_span": (919, 962)},
    {"permission_span": (927, 937)},
    {"permission_span": (947, 961)},
], ids=["neighbor-exception", "combined-sentence", "wrong-permission", "no-bypass-span"])
def test_x05_rejects_misbound_weak_minimum_clause(schema12_plan, retained_source, spans):
    s1 = _prove_s1(schema12_plan, retained_source, _s1_series())
    with pytest.raises(ValueError, match="retained X05 weak minimum exception spans"):
        _analyze(schema12_plan, retained_source, s1, **spans)


def test_x05_rejects_changed_permission_in_source(schema12_plan, retained_source):
    s1 = _prove_s1(schema12_plan, retained_source, _s1_series())
    changed = retained_source.replace(b"DISABLED", b"ENABLED", 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, s1)


def test_x05_rejects_s1_proof_from_a_different_candidate(schema12_plan, retained_source):
    s1 = _prove_s1(schema12_plan, retained_source, _s1_series())
    with pytest.raises(ValueError, match="retained X05 S1 proof"):
        _analyze(schema12_plan, retained_source, replace(s1, candidate_content_hash="0" * 64))
