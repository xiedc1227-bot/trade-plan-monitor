"""Verify X05 next-session validity using synthetic certified calendar rows."""

import json
from dataclasses import replace
from datetime import date

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_signal_quantity_freeze import _SIGNAL_ID, _confirm
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_next_session_validity_offline
from trade_plan_monitor.market_data.models import TradingDay

_SPAN = (809, 820)
_FRIDAY = date(2026, 11, 6)
_SATURDAY = date(2026, 11, 7)
_SUNDAY = date(2026, 11, 8)
_MONDAY = date(2026, 11, 9)
_TUESDAY = date(2026, 11, 10)


def _row(day, is_open, previous, *, exchange="SSE"):
    return TradingDay(
        exchange=exchange, cal_date=day, is_open=is_open, previous_trade_date=previous,
    )


_CALENDAR = (
    _row(_FRIDAY, True, date(2026, 11, 5)),
    _row(_SATURDAY, False, _FRIDAY),
    _row(_SUNDAY, False, _FRIDAY),
    _row(_MONDAY, True, _FRIDAY),
    _row(_TUESDAY, True, _MONDAY),
)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


@pytest.fixture
def signal(schema12_plan, retained_source):
    return _confirm(schema12_plan, retained_source, buy_session=_MONDAY).check_refresh(
        signal_id=_SIGNAL_ID, recalculated_quantity=200, reported_planned_quantity=100,
    )


def _analyze(plan, source, signal, **changes):
    inputs = {
        "window_span": _SPAN,
        "signal": signal,
        "confirmed_session": _FRIDAY,
        "calendar": _CALENDAR,
    }
    return analyze_x05_next_session_validity_offline(plan, source, **(inputs | changes))


def test_x05_next_session_uses_the_same_frozen_signal_and_exact_source(
    schema12_plan, retained_source, signal,
):
    oracle = json.loads((FIXTURES / "pma-x05-whole-capacity-truth.json").read_bytes())
    window = oracle["next_exchange_session"]
    span = window["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert window["execution_window"] == "NEXT_EXCHANGE_SESSION_ONLY"

    result = _analyze(schema12_plan, retained_source, signal)
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((802, 808),)
    assert result.relation_id == oracle["atom_id"] == "X05-R-WHOLE-FROZEN-ONCE"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.signal_id == signal.signal_id == _SIGNAL_ID
    assert result.planned_quantity == signal.planned_quantity == 100
    assert result.confirmed_session == _FRIDAY and result.valid_session == _MONDAY
    assert result.outcome_on(_MONDAY) == "SATISFIED"
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize("evaluation_session", [_FRIDAY, _SATURDAY, _SUNDAY, _TUESDAY])
def test_x05_next_session_rejects_every_other_date(
    schema12_plan, retained_source, signal, evaluation_session,
):
    result = _analyze(schema12_plan, retained_source, signal, calendar=_CALENDAR[:-1])
    assert result.outcome_on(evaluation_session) == "UNSATISFIED"
    assert result.planned_quantity == 100


def test_x05_next_session_moves_past_a_certified_weekday_closure(
    schema12_plan, retained_source, signal,
):
    closure = (*_CALENDAR[:3], _row(_MONDAY, False, _FRIDAY), _row(_TUESDAY, True, _FRIDAY))
    result = _analyze(schema12_plan, retained_source, signal, calendar=closure)
    assert result.valid_session == _TUESDAY
    assert result.outcome_on(_MONDAY) == "UNSATISFIED"
    assert result.outcome_on(_TUESDAY) == "SATISFIED"


@pytest.mark.parametrize("calendar", [
    (),
    _CALENDAR[1:],
    _CALENDAR[:3],
    (_CALENDAR[0], *_CALENDAR[2:]),
    (*_CALENDAR[:3], _CALENDAR[-1]),
    (*_CALENDAR[:3], _row(_MONDAY, True, _SUNDAY)),
    (*_CALENDAR[:3], _row(_MONDAY, True, _FRIDAY, exchange="SZSE")),
], ids=["none", "missing-confirmed-day", "no-successor", "missing-closure",
        "gap-before-later-open", "wrong-predecessor", "wrong-exchange"])
def test_x05_next_session_keeps_incomplete_or_unverified_calendar_unknown(
    schema12_plan, retained_source, signal, calendar,
):
    result = _analyze(schema12_plan, retained_source, signal, calendar=calendar)
    assert result.valid_session is None
    assert result.outcome_on(_MONDAY) == result.outcome_on(_TUESDAY) == "MISSING_INPUT"
    assert result.planned_quantity == 100 and result.authority_granted is False


def test_x05_next_session_rejects_a_freeze_proof_from_another_candidate(
    schema12_plan, retained_source, signal,
):
    changed = replace(signal, candidate_content_hash="0" * 64)
    with pytest.raises(ValueError, match="retained X05 frozen signal"):
        _analyze(schema12_plan, retained_source, changed)


@pytest.mark.parametrize("span", [(802, 808), (821, 838), (809, 838), (808, 820)])
def test_x05_next_session_rejects_a_misbound_clause(schema12_plan, retained_source, signal, span):
    with pytest.raises(ValueError, match="retained X05 next-session span"):
        _analyze(schema12_plan, retained_source, signal, window_span=span)
