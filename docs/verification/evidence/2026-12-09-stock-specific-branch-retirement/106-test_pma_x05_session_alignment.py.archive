"""Only compare certified stock and index observations for the fixed X05 session."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_session_alignment_offline
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar
from trade_plan_monitor.market_index.models import MarketIndexBar

_D = date(2026, 11, 3)
_PRIOR = date(2026, 11, 2)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_CUTOFF = datetime.combine(_D, time(16), _SHANGHAI)
_SPAN = (403, 413)


def _stock(day=_D, *, late=False):
    close = datetime.combine(day, time(15), _SHANGHAI)
    return CertifiedDailyBar(
        bar_id=f"x05-local-{day}", symbol="600000.SH", trade_date=day,
        open=1000, high=1001, low=999, close=1000, volume_shares=100, official=True,
        provider="x05-local-synthetic", basis_id="x05-local-qfq", adjustment_as_of=_D,
        available_at=close, received_at=_CUTOFF + timedelta(minutes=1) if late else close,
    )


def _index(day=_D, *, late=False, daily=True):
    close = datetime.combine(day, time(15), _SHANGHAI)
    return MarketIndexBar(
        index_code="000001.SH", interval="OFFICIAL_DAILY" if daily else "FIVE_MINUTE",
        bar_at=close, open_points=Decimal(3000), high_points=Decimal(3001),
        low_points=Decimal(2999), close_points=Decimal(3000),
        observed_at=_CUTOFF + timedelta(minutes=1) if late else close,
        provider_revision=1, source_kind="OFFICIAL" if daily else "PROVISIONAL",
    )


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {
        "alignment_span": _SPAN,
        "decision_session": _D,
        "session_dates": (_PRIOR, _D),
        "evidence_cutoff": _CUTOFF,
        "stock_bar": _stock(),
        "index_bar": _index(),
    }
    return analyze_x05_session_alignment_offline(plan, source, **(inputs | changes))


def test_x05_session_alignment_binds_the_same_verified_trading_date(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-board-truth.json").read_bytes())
    alignment = oracle["alignment_assertion"]
    start, end = alignment["span"]
    assert retained_source.decode("utf-8")[start:end] == alignment["quote"]
    assert alignment["dates_aligned"] is True

    result = _analyze(schema12_plan, retained_source)
    assert result.spans == ((start, end),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"]
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert (result.decision_session, result.outcome) == (_D, "SATISFIED")
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize("changes", [
    {"stock_bar": _stock(_PRIOR)},
    {"index_bar": _index(_PRIOR)},
    {"stock_bar": _stock(_PRIOR), "index_bar": _index(_PRIOR)},
], ids=["wrong-stock-day", "wrong-index-day", "old-pair-is-not-D"])
def test_x05_session_alignment_rejects_a_supplied_observation_for_the_wrong_day(
    schema12_plan, retained_source, changes,
):
    with pytest.raises(ValueError, match="X05 observation does not match the decision session"):
        _analyze(schema12_plan, retained_source, **changes)


@pytest.mark.parametrize("span", [(331, 402), (331, 413), (403, 412)])
def test_x05_session_alignment_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 alignment span"):
        _analyze(schema12_plan, retained_source, alignment_span=span)


@pytest.mark.parametrize("changes", [
    {"stock_bar": None},
    {"index_bar": None},
    {"stock_bar": None, "index_bar": None},
    {"session_dates": (_PRIOR,)},
    {"stock_bar": _stock(late=True)},
    {"index_bar": _index(late=True)},
    {"index_bar": _index(daily=False)},
], ids=["missing-stock", "missing-index", "missing-both", "unverified-session",
        "late-stock", "late-index", "intraday-index"])
def test_x05_missing_or_unverified_observations_stay_unknown(
    schema12_plan, retained_source, changes,
):
    result = _analyze(schema12_plan, retained_source, **changes)
    assert (result.decision_session, result.outcome) == (_D, "MISSING_INPUT")
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
