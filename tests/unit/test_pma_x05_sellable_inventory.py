"""Verify the retained X05 sellable-inventory clause for one synthetic lot."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_next_session_validity import _CALENDAR, _FRIDAY, _MONDAY
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_sellable_inventory_offline

_SPAN = (226, 231)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    operands = {
        "inventory_span": _SPAN,
        "acquired_session": _FRIDAY,
        "evaluation_session": _MONDAY,
        "remaining_quantity": 100,
        "reported_sellable_quantity": 100,
        "requested_quantity": 100,
        "calendar": _CALENDAR,
    }
    return analyze_x05_sellable_inventory_offline(plan, source, **(operands | changes))


@pytest.mark.parametrize(("sellable", "expected"), [
    (100, "SATISFIED"),
    (200, "SATISFIED"),
    (0, "UNSATISFIED"),
    (99, "UNSATISFIED"),
], ids=["exactly-enough", "more-than-enough", "verified-zero", "one-share-short"])
def test_x05_sellable_inventory_uses_only_verified_t1_quantity(
    schema12_plan, retained_source, sellable, expected,
):
    truth = json.loads((FIXTURES / "pma-x05-sellable-inventory-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "和可卖库存"
    assert truth["semantic_assertion"]["sellable_inventory_required"] is True
    assert [rule.side for rule in schema12_plan.ordinary_rules] == ["BUY"]
    assert schema12_plan.risk_branches == schema12_plan.alert_rules == ()
    proof, outcome = _analyze(
        schema12_plan, retained_source, remaining_quantity=sellable,
        reported_sellable_quantity=sellable,
    )
    assert outcome == expected
    assert proof.relation_id == truth["atom_id"] == "X05-R-SETTLEMENT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ((219, 226),)
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_sellable_inventory_respects_the_retained_same_day_lock(schema12_plan, retained_source):
    _, outcome = _analyze(
        schema12_plan, retained_source, evaluation_session=_FRIDAY,
        reported_sellable_quantity=0, calendar=_CALENDAR[:1],
    )
    assert outcome == "UNSATISFIED"
    with pytest.raises(ValueError, match=r"T\+1 sellable quantity"):
        _analyze(schema12_plan, retained_source, evaluation_session=_FRIDAY)


@pytest.mark.parametrize("changes", [
    {"calendar": ()},
    {"calendar": (*_CALENDAR[:2], *_CALENDAR[3:])},
    {"acquired_session": None},
    {"remaining_quantity": None, "reported_sellable_quantity": 0},
    {"reported_sellable_quantity": None},
    {"requested_quantity": None},
], ids=["no-calendar", "calendar-gap", "unknown-acquisition", "unknown-lot-reported-as-zero",
        "unknown-sellable", "unknown-request"])
def test_x05_sellable_inventory_keeps_missing_evidence_unknown(
    schema12_plan, retained_source, changes,
):
    proof, outcome = _analyze(schema12_plan, retained_source, **changes)
    assert outcome == "MISSING_INPUT" and proof.authority_granted is False


def test_x05_sellable_inventory_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace("和可卖库存".encode(), "无须可卖库存".encode(), 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(219, 226), (232, 240), (241, 251), (219, 231), (226, 230)])
def test_x05_sellable_inventory_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 sellable inventory span"):
        _analyze(schema12_plan, retained_source, inventory_span=span)
