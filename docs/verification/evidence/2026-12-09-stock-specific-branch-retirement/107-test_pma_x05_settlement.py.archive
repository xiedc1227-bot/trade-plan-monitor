"""Verify the retained X05 T+1 declaration for one synthetic acquired lot."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_next_session_validity import (
    _CALENDAR,
    _FRIDAY,
    _MONDAY,
    _SATURDAY,
    _SUNDAY,
    _TUESDAY,
    _row,
)
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_settlement_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (219, 226)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {
        "settlement_span": _SPAN,
        "acquired_session": _FRIDAY,
        "evaluation_session": _MONDAY,
        "remaining_quantity": 100,
        "reported_sellable_quantity": 100,
        "calendar": _CALENDAR,
    }
    return analyze_x05_settlement_offline(plan, source, **(inputs | changes))


def test_x05_t1_binds_the_retained_settlement_and_keeps_same_day_shares_locked(
    schema12_plan, retained_source,
):
    truth = json.loads((FIXTURES / "pma-x05-settlement-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "卖出遵守T+1"
    assert (
        schema12_plan.trading_rules.settlement
        == truth["semantic_assertion"]["settlement"]
        == "NEXT_EXCHANGE_SESSION"
    )

    same = _analyze(
        schema12_plan, retained_source, evaluation_session=_FRIDAY,
        reported_sellable_quantity=0, calendar=_CALENDAR[:1],
    )
    next_open = _analyze(schema12_plan, retained_source)
    for result, day in ((same, _FRIDAY), (next_open, _MONDAY)):
        assert result.relation_id == truth["atom_id"] == "X05-R-SETTLEMENT"
        assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
        assert result.supporting_spans == ()
        assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
        assert result.candidate_content_hash == CANDIDATE_SHA256
        assert result.decision_session == day and result.outcome == "SATISFIED"
        assert result.status == "PARTIAL_OFFLINE"
        assert result.authority_granted is truth["authority_granted"] is False
    with pytest.raises(ValueError, match="T\\+1 sellable quantity"):
        _analyze(schema12_plan, retained_source, evaluation_session=_FRIDAY)
    with pytest.raises(ValueError, match="T\\+1 sellable quantity"):
        _analyze(schema12_plan, retained_source, reported_sellable_quantity=0)


@pytest.mark.parametrize("day", [_SATURDAY, _SUNDAY])
def test_x05_t1_rejects_a_calendar_day_in_place_of_an_open_session(
    schema12_plan, retained_source, day,
):
    with pytest.raises(ValueError, match="open exchange session"):
        _analyze(schema12_plan, retained_source, evaluation_session=day)


def test_x05_t1_uses_a_certified_weekday_closure_and_does_not_expire_after_t1(
    schema12_plan, retained_source,
):
    closure = (
        *_CALENDAR[:3], _row(_MONDAY, False, _FRIDAY), _row(_TUESDAY, True, _FRIDAY),
    )
    with pytest.raises(ValueError, match="open exchange session"):
        _analyze(schema12_plan, retained_source, calendar=closure)
    reopened = _analyze(
        schema12_plan, retained_source, evaluation_session=_TUESDAY, calendar=closure,
    )
    assert reopened.outcome == "SATISFIED"
    later = _analyze(schema12_plan, retained_source, evaluation_session=_TUESDAY)
    assert later.outcome == "SATISFIED"


@pytest.mark.parametrize("changes", [
    {"calendar": ()},
    {"calendar": _CALENDAR[1:]},
    {"calendar": _CALENDAR[:3]},
    {"calendar": (*_CALENDAR[:2], *_CALENDAR[3:])},
    {"calendar": (*_CALENDAR[:3], _row(_MONDAY, True, _FRIDAY, exchange="SZSE"))},
    {"acquired_session": None},
    {"remaining_quantity": None, "reported_sellable_quantity": 0},
    {"reported_sellable_quantity": None},
], ids=["no-calendar", "missing-buy-day", "missing-next-day", "calendar-gap", "wrong-market",
        "unknown-acquisition", "unknown-lot", "unknown-claim"])
def test_x05_t1_keeps_missing_evidence_unknown(schema12_plan, retained_source, changes):
    result = _analyze(schema12_plan, retained_source, **changes)
    assert result.outcome == "MISSING_INPUT" and result.authority_granted is False


def test_x05_t1_rejects_same_day_settlement_in_candidate(schema12_payload):
    schema12_payload["trading_rules"]["settlement"] = "SAME_SESSION"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


def test_x05_t1_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace(b"T+1", b"T+0", 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(226, 231), (232, 240), (241, 251), (219, 251), (219, 225)])
def test_x05_t1_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 settlement span"):
        _analyze(schema12_plan, retained_source, settlement_span=span)
