"""Verify the retained X05 broken-market strong exception is disabled."""

import json
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _history
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_s2_source import _EQUAL_ON_BOTH_DAYS
from tests.unit.test_pma_x05_session_alignment import _D
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_broken_strong_disabled_offline
from trade_plan_monitor.decision.market_exception_policy import (
    select_exception,
    validate_exception_quantity,
)
from trade_plan_monitor.decision.x05_single_floor_sizing import calculate_x05_single_floor
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_NAME_SPAN = (927, 937)
_PERMISSION_SPAN = (937, 946)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {
        "broken_strong_span": _NAME_SPAN,
        "permission_span": _PERMISSION_SPAN,
        "decision_session": _D,
        "stock_series": _s1_series(closes=_EQUAL_ON_BOTH_DAYS),
        "index_bars": _history(90),
        "higher_priority_risk": "UNSATISFIED",
        "minimum": 100,
        "increment": 100,
    }
    return analyze_x05_broken_strong_disabled_offline(plan, source, **(inputs | changes))


def test_x05_broken_strong_remains_closed_when_strength_and_s2_pass(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-broken-strong-disabled-truth.json").read_bytes())
    text = retained_source.decode("utf-8")
    for key in ("evidence_span", "supporting_span"):
        span = oracle[key]
        assert text[span["start"]:span["end"]] == span["quote"]
        assert span["source_sha256"] == SOURCE_SHA256

    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    result = _analyze(schema12_plan, retained_source, stock_series=series)
    permission = oracle["semantic_assertion"]["broken_strong_permission"]
    assert result.permission == permission == "DISABLED"
    assert result.spans == (_NAME_SPAN,)
    assert result.supporting_spans == (_PERMISSION_SPAN, (478, 494), (560, 611), (721, 743))
    assert result.relation_id == oracle["atom_id"] == "X05-R-EXCEPTIONS-DISABLED"
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D and result.regime == "BROKEN"
    assert result.strength_outcome == result.s2_outcome == "SATISFIED"
    assert result.selection.route == "BROKEN_STRONG" and result.selection.group == "S2"
    assert result.selection.blockers == ("EXCEPTION_DISABLED",)
    assert not result.selection.eligible
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False

    sizing = calculate_x05_single_floor(
        schema12_plan, regime=result.regime, atr_fen=Decimal(1), close_fen=series.bars[-1].close,
        quote_comparable=True, minimum=100, increment=100, total_qty=0,
    )
    assert sizing.blocker == "MARKET_BROKEN"
    assert sizing.confirmation_group is sizing.candidate_quantity is None
    assert sizing.authority_granted is False

    rule, = schema12_plan.ordinary_rules
    permissions = rule.market_policy.exception_routes.model_copy(
        update={"broken_strong": "PER_OCCURRENCE"},
    )
    base = rule.pretrade_policy.sizing.base_qty
    control = select_exception(
        regime=result.regime, strength="STRONG", base_quantity=base, minimum=100, increment=100,
        confirmation=result.s2_outcome, risk="UNSATISFIED", permissions=permissions,
    )
    assert (control.route, control.group, control.eligible) == ("BROKEN_STRONG", "S2", True)
    quantity = validate_exception_quantity(
        route="BROKEN_STRONG", base_quantity=base, minimum=100, increment=100,
        capacity=100, proposed_quantity=100,
    )
    assert (quantity.candidate_quantity, quantity.blockers, quantity.authorized_quantity) == (
        100, (), 0,
    )


@pytest.mark.parametrize(("risk", "s2_outcome", "blockers"), [
    ("SATISFIED", "UNSATISFIED", ("CONFIRMATION_UNMET", "HIGHER_PRIORITY_RISK")),
    ("MISSING_INPUT", "MISSING_INPUT", ("CONFIRMATION_UNKNOWN", "RISK_INPUT_UNKNOWN")),
])
def test_x05_broken_strong_keeps_s2_and_risk_evidence(
    schema12_plan, retained_source, risk, s2_outcome, blockers,
):
    result = _analyze(schema12_plan, retained_source, higher_priority_risk=risk)
    assert result.strength_outcome == "SATISFIED"
    assert result.s2_outcome == s2_outcome
    assert result.selection.blockers == ("EXCEPTION_DISABLED", *blockers)
    assert not result.selection.eligible


def test_x05_candidate_rejects_enabling_the_broken_strong_exception(schema12_payload):
    routes = schema12_payload["ordinary_rules"][0]["market_policy"]["exception_routes"]
    routes["broken_strong"] = "PER_OCCURRENCE"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("spans", [
    {"broken_strong_span": (919, 926)},
    {"broken_strong_span": (919, 962)},
    {"permission_span": (919, 926)},
    {"permission_span": (947, 961)},
], ids=["weak-minimum", "combined-sentence", "wrong-permission", "no-bypass-span"])
def test_x05_rejects_misbound_broken_strong_clause(schema12_plan, retained_source, spans):
    with pytest.raises(ValueError, match="retained X05 broken strong exception spans"):
        _analyze(schema12_plan, retained_source, **spans)


def test_x05_rejects_changed_broken_strong_permission_in_source(schema12_plan, retained_source):
    changed = retained_source.replace(b"DISABLED", b"ENABLED", 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize(
    "bars", [_history(95), _history(90)[1:]], ids=["not-broken", "missing-ma60"],
)
def test_x05_broken_strong_requires_a_verified_broken_state(schema12_plan, retained_source, bars):
    with pytest.raises(ValueError, match="verified broken X05 market state"):
        _analyze(schema12_plan, retained_source, index_bars=bars)
