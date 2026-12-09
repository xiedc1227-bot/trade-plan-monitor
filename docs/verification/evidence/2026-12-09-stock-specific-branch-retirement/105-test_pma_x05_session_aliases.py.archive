"""Verify X05's D and D-1 aliases against complete exchange calendar evidence."""

import json
from datetime import date

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_s1_source import _analyze as _prove_s1
from tests.unit.test_pma_x05_s1_source import _s1_series
from tests.unit.test_pma_x05_s2_source import _EQUAL_ON_BOTH_DAYS
from tests.unit.test_pma_x05_s2_source import _analyze as _prove_s2
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_session_aliases_offline
from trade_plan_monitor.market_data.models import TradingDay

_SPAN = (167, 179)
_PREVIOUS = date(2026, 10, 30)
_CLOSED = (date(2026, 10, 31), date(2026, 11, 1), date(2026, 11, 2))
_CALENDAR = (
    TradingDay(
        exchange="SSE", cal_date=_PREVIOUS, is_open=True, previous_trade_date=date(2026, 10, 29),
    ),
    *(TradingDay(exchange="SSE", cal_date=day, is_open=False, previous_trade_date=_PREVIOUS)
      for day in _CLOSED),
    TradingDay(exchange="SSE", cal_date=_D, is_open=True, previous_trade_date=_PREVIOUS),
)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


@pytest.fixture
def across_closure():
    series = _s1_series(closes=_EQUAL_ON_BOTH_DAYS)
    sessions = (*series.session_dates[:-2], _D)
    assert sessions[-2:] == (_PREVIOUS, _D)
    bars = tuple(
        bar.model_copy(update={
            "trade_date": day, "bar_id": f"x05-closure-{day}",
            "available_at": _stock(day).available_at, "received_at": _stock(day).received_at,
        })
        for bar, day in zip(series.bars, sessions[-21:], strict=True)
    )
    return series.model_copy(update={"bars": bars, "session_dates": sessions})


def _analyze(plan, source, **changes):
    inputs = {
        "aliases_span": _SPAN,
        "session_offsets": (0, 1),
        "decision_session": _D,
        "previous_session": _PREVIOUS,
        "evidence_cutoff": _CUTOFF,
        "calendar": _CALENDAR,
    }
    return analyze_x05_session_aliases_offline(plan, source, **(inputs | changes))


def test_x05_session_aliases_follow_the_calendar_and_the_actual_s1_s2_dates(
    schema12_plan, retained_source, across_closure,
):
    truth = json.loads((FIXTURES / "pma-x05-session-aliases-truth.json").read_bytes())
    span = truth["evidence_span"]
    declaration = retained_source.decode("utf-8")[span["start"]:span["end"]]
    assert declaration == span["quote"] == "D是本日，D-1是前日。"
    terms = truth["semantic_assertion"]
    assert terms["D"] == "CURRENT_EVALUATION_EXCHANGE_SESSION"
    assert terms["D_minus_1"] == "PREVIOUS_EXCHANGE_SESSION"
    assert terms["calendar_days_substitute_exchange_sessions"] is False
    assert terms["aliases_do_not_assert_current_official_bar_available"] is True
    previous, current = across_closure.bars[-2:]
    result = _analyze(
        schema12_plan, retained_source, decision_session=current.trade_date,
        previous_session=previous.trade_date,
        session_offsets=(terms["D_offset"], terms["D_minus_1_offset"]),
        evidence_cutoff=_CUTOFF.replace(hour=15),
    )
    assert result.relation_id == truth["atom_id"] == "X05-R-SESSION-ALIASES"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((644, 720), (721, 743))
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D and result.outcome == "SATISFIED"
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is truth["authority_granted"] is False
    assert previous.trade_date == _PREVIOUS and current.trade_date == _D

    s1 = _prove_s1(schema12_plan, retained_source, across_closure)
    s2 = _prove_s2(schema12_plan, retained_source, across_closure)
    assert s1.decision_session == s2.decision_session == result.decision_session
    assert s1.candidate_content_hash == s2.candidate_content_hash == CANDIDATE_SHA256
    assert s1.nondecreasing_close == s1.rsi_outcome == s1.outcome == "SATISFIED"
    assert s2.previous_ma20_fen == previous.close == 1000
    assert s2.current_ma20_fen == current.close == 1001
    assert s2.outcome == "SATISFIED"


@pytest.mark.parametrize("missing", [-1, -2], ids=["missing-D-bar", "missing-D1-bar"])
def test_x05_session_aliases_do_not_supply_missing_official_bars(
    schema12_plan, retained_source, across_closure, missing,
):
    removed = across_closure.bars[missing].trade_date
    incomplete = across_closure.model_copy(update={
        "bars": tuple(bar for bar in across_closure.bars if bar.trade_date != removed),
        "suspended_dates": (removed,),
    })
    assert _analyze(schema12_plan, retained_source).outcome == "SATISFIED"
    assert _prove_s1(schema12_plan, retained_source, incomplete).outcome == "MISSING_INPUT"
    assert _prove_s2(schema12_plan, retained_source, incomplete).outcome == "MISSING_INPUT"


@pytest.mark.parametrize("calendar", [
    (),
    _CALENDAR[:-1],
    _CALENDAR[1:],
    (*_CALENDAR[:3], _CALENDAR[-1]),
    (*_CALENDAR[:-1], _CALENDAR[-1].model_copy(update={"exchange": "SZSE"})),
    (*_CALENDAR[:-1], _CALENDAR[-1].model_copy(update={"previous_trade_date": _CLOSED[-1]})),
], ids=["none", "missing-D", "missing-D1", "missing-closure", "wrong-market", "bad-predecessor"])
def test_x05_session_aliases_keep_unverified_calendar_unknown(
    schema12_plan, retained_source, calendar,
):
    proof = _analyze(schema12_plan, retained_source, calendar=calendar)
    assert proof.outcome == "MISSING_INPUT" and proof.authority_granted is False


def test_x05_session_aliases_require_the_current_session_to_be_completed(
    schema12_plan, retained_source,
):
    early = _CUTOFF.replace(hour=14, minute=59)
    before_close = _analyze(schema12_plan, retained_source, evidence_cutoff=early)
    assert before_close.outcome == "MISSING_INPUT"
    with pytest.raises(ValueError, match="current evaluation date"):
        _analyze(schema12_plan, retained_source, decision_session=_PREVIOUS)
    with pytest.raises(ValueError, match="open exchange session"):
        _analyze(
            schema12_plan, retained_source, decision_session=_CLOSED[-1],
            evidence_cutoff=_CUTOFF.replace(day=_CLOSED[-1].day),
        )


@pytest.mark.parametrize("day", [_CLOSED[-1], date(2026, 10, 29)])
def test_x05_session_aliases_reject_natural_day_and_other_wrong_predecessor(
    schema12_plan, retained_source, day,
):
    with pytest.raises(ValueError, match="previous exchange session"):
        _analyze(schema12_plan, retained_source, previous_session=day)


@pytest.mark.parametrize("offsets", [(1, 2), (0, 2), (0, 0), (0, True)])
def test_x05_session_aliases_reject_changed_offsets(schema12_plan, retained_source, offsets):
    with pytest.raises(ValueError, match="retained X05 session offsets"):
        _analyze(schema12_plan, retained_source, session_offsets=offsets)


@pytest.mark.parametrize("span", [(155, 166), (183, 218), (167, 178), (155, 179)])
def test_x05_session_aliases_reject_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 session alias span"):
        _analyze(schema12_plan, retained_source, aliases_span=span)
