"""Verify the standalone X05 clause forbidding bypass of disabled exceptions."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_exception_no_bypass_offline
from trade_plan_monitor.decision.market_exception_policy import (
    select_exception,
    validate_exception_quantity,
)
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json
from trade_plan_monitor.domain.reviewed_fact_targets import (
    assess_unbound_fact,
    filter_unbound_facts,
)

_SPAN = (947, 961)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_exception_no_bypass_binds_both_disabled_routes(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-exception-no-bypass-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert truth["semantic_assertion"] == {
        "human_parameter_supply_may_enable": False,
        "generic_reviewed_fact_may_enable": False,
        "default_quantity_may_enable": False,
        "occurrence_approval_supplied": False,
    }

    proof = analyze_x05_exception_no_bypass_offline(
        schema12_plan, retained_source, bypass_span=_SPAN,
    )
    assert proof.relation_id == truth["atom_id"] == "X05-R-EXCEPTIONS-DISABLED"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ((937, 946),)
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False

    fact = {
        "kind": "TECHNICAL", "verified": True, "trade_date": "2026-11-09",
        "satisfied": True, "content_hash": proof.candidate_content_hash,
    }
    assessment = assess_unbound_fact(schema12_plan, fact)
    assert assessment.reason == "INVALID_FACT" and not assessment.usable
    assert filter_unbound_facts(schema12_plan, (fact,)) == ()


@pytest.mark.parametrize(("regime", "route", "minimum", "proposed", "candidate", "blockers"), [
    ("WEAK", "WEAK_MINIMUM", 600, None, 600, ()),
    ("BROKEN", "BROKEN_STRONG", 100, None, None, ("EXCEPTION_QUANTITY_REQUIRED",)),
    ("BROKEN", "BROKEN_STRONG", 100, 100, 100, ()),
])
def test_x05_exception_no_bypass_keeps_eligibility_blocked_for_any_quantity_result(
    schema12_plan, regime, route, minimum, proposed, candidate, blockers,
):
    rule, = schema12_plan.ordinary_rules
    base = rule.pretrade_policy.sizing.base_qty
    result = validate_exception_quantity(
        route=route, base_quantity=base, minimum=minimum, increment=100, capacity=1000,
        proposed_quantity=proposed,
    )
    assert (result.candidate_quantity, result.blockers, result.authorized_quantity) == (
        candidate, blockers, 0,
    )
    choice = select_exception(
        regime=regime, strength="STRONG", base_quantity=base, minimum=minimum, increment=100,
        confirmation="SATISFIED", risk="UNSATISFIED",
        permissions=rule.market_policy.exception_routes,
    )
    assert choice.route == route and choice.blockers == ("EXCEPTION_DISABLED",)
    assert not choice.eligible


@pytest.mark.parametrize(("key", "parent"), [
    ("human_fact", ("market_policy", "exception_routes")),
    ("default_quantity", ("quantity_policy",)),
])
def test_x05_rejects_candidate_fields_that_try_to_bypass_exception_permissions(
    schema12_payload, key, parent,
):
    target = schema12_payload["ordinary_rules"][0]
    for name in parent:
        target = target[name]
    target[key] = 100
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    assert [item["loc"] for item in error.value.__cause__.errors()] == [
        ("ordinary_rules", 0, *parent, key),
    ]


def test_x05_exception_no_bypass_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace("不能以人工事实".encode(), "可以用人工事实".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_exception_no_bypass_offline(schema12_plan, changed, bypass_span=_SPAN)


@pytest.mark.parametrize("span", [(937, 946), (919, 962), (946, 961), (947, 962)])
def test_x05_exception_no_bypass_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 exception no-bypass span"):
        analyze_x05_exception_no_bypass_offline(schema12_plan, retained_source, bypass_span=span)
