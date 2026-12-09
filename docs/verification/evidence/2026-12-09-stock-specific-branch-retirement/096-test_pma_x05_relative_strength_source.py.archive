"""Check the standalone X05 strength relation on aligned stock and index history."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _index, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_relative_strength_offline
from trade_plan_monitor.market_data.daily_data import DailySeries

_SPAN = (560, 611)
_WINDOW = _DAYS[-21:]


def _stock_series(*, first=60, five=96, offset19=144):
    closes = [first, offset19] + [120] * 13 + [five] + [120] * 5
    bars = tuple(
        _stock(day).model_copy(update={
            "open": Decimal(close), "close": Decimal(close),
            "high": Decimal(close + 1), "low": Decimal(close - 1),
        })
        for day, close in zip(_WINDOW, closes, strict=True)
    )
    return DailySeries(
        symbol=bars[-1].symbol, provider=bars[-1].provider, basis_id=bars[-1].basis_id,
        adjustment_as_of=_D, quote_comparable=True, session_dates=_DAYS, suspended_dates=(),
        cutoff=_CUTOFF, bars=bars,
    )


def _index_history():
    closes = [80] + [120] * 14 + [100] + [120] * 5
    return tuple(
        _index(day).model_copy(update={
            "open_points": Decimal(close), "close_points": Decimal(close),
            "high_points": Decimal(close + 1), "low_points": Decimal(close - 1),
        })
        for day, close in zip(_WINDOW, closes, strict=True)
    )


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    inputs = {
        "strength_span": _SPAN,
        "operator": "ALL",
        "return_windows": ((5, 5), (20, 20)),
        "decision_session": _D,
        "session_dates": _DAYS,
        "evidence_cutoff": _CUTOFF,
        "stock_series": _stock_series(),
        "index_bars": _index_history(),
    }
    return analyze_x05_relative_strength_offline(plan, source, **(inputs | changes))


def test_x05_strength_binds_exact_source_and_includes_ma20_equality(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-strength-truth.json").read_bytes())
    span = oracle["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert oracle["semantic_assertion"]["op"] == "ALL"
    assert oracle["semantic_assertion"]["trading_dates_aligned"] is True
    assert [leaf["comparator"] for leaf in oracle["semantic_assertion"]["children"]] == [
        "GT", "GT", "GTE",
    ]
    series = _stock_series()
    assert sum(bar.close for bar in series.bars[-20:]) / 20 == series.bars[-1].close

    result = _analyze(schema12_plan, retained_source, stock_series=series)
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.relation_id == oracle["atom_id"] == "X05-R-STRENGTH-ALL"
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert result.endpoint_dates == (_WINDOW[0], _WINDOW[-6], _D)
    assert (result.outperform5, result.outperform20, result.above_ma20, result.outcome) == (
        "SATISFIED", "SATISFIED", "SATISFIED", "SATISFIED",
    )
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("prices", "expected"), [
    ({"five": 100, "offset19": 140}, ("UNSATISFIED", "SATISFIED", "SATISFIED")),
    ({"first": 80}, ("SATISFIED", "UNSATISFIED", "SATISFIED")),
    ({"offset19": 164}, ("SATISFIED", "SATISFIED", "UNSATISFIED")),
], ids=["equal-five-day-return", "equal-twenty-day-return", "below-ma20"])
def test_x05_strength_requires_all_three_conditions(
    schema12_plan, retained_source, prices, expected,
):
    result = _analyze(schema12_plan, retained_source, stock_series=_stock_series(**prices))
    assert (result.outperform5, result.outperform20, result.above_ma20) == expected
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(
    "missing_index", [0, 15, 20], ids=["missing-D20", "missing-D5", "missing-D"],
)
def test_x05_strength_keeps_missing_index_observations_unknown(
    schema12_plan, retained_source, missing_index,
):
    bars = _index_history()
    observed = bars[:missing_index] + bars[missing_index + 1:]
    result = _analyze(
        schema12_plan, retained_source, index_bars=observed,
        stock_series=_stock_series(offset19=164),
    )
    assert (result.outperform5, result.outperform20) == ("MISSING_INPUT",) * 2
    assert result.above_ma20 == "UNSATISFIED"
    assert result.outcome == "MISSING_INPUT"


def test_x05_strength_does_not_fill_a_suspended_stock_session(schema12_plan, retained_source):
    series = _stock_series()
    stock = series.model_copy(update={
        "bars": series.bars[:15] + series.bars[16:], "suspended_dates": (_WINDOW[15],),
    })
    result = _analyze(schema12_plan, retained_source, stock_series=stock)
    assert (result.outperform5, result.outperform20, result.above_ma20, result.outcome) == (
        "MISSING_INPUT", "MISSING_INPUT", "MISSING_INPUT", "MISSING_INPUT",
    )


@pytest.mark.parametrize("windows", [((4, 5), (20, 20)), ((5, 5), (20, 19)), ((5, 5), (5, 5))])
def test_x05_strength_rejects_mismatched_return_windows(schema12_plan, retained_source, windows):
    with pytest.raises(ValueError, match="retained X05 aligned return windows"):
        _analyze(schema12_plan, retained_source, return_windows=windows)


@pytest.mark.parametrize("side", ["stock", "index"])
def test_x05_strength_rejects_an_off_calendar_window(schema12_plan, retained_source, side):
    slot = next(i for i in range(1, len(_WINDOW)) if (_WINDOW[i] - _WINDOW[i - 1]).days > 1)
    wrong_day = _WINDOW[slot - 1] + timedelta(days=1)
    if side == "stock":
        series = _stock_series().model_copy(update={
            "session_dates": tuple(sorted((*_DAYS, wrong_day))), "suspended_dates": (wrong_day,),
        })
        changes = {"stock_series": series}
    else:
        bars = _index_history()
        changes = {"index_bars": bars[:slot] + (_index(wrong_day),) + bars[slot + 1:]}
    with pytest.raises(ValueError, match="certified X05 return window"):
        _analyze(schema12_plan, retained_source, **changes)


def test_x05_strength_rejects_using_the_next_session_as_the_five_day_endpoint(
    schema12_plan, retained_source,
):
    bars = _index_history()
    misaligned = bars[:15] + (bars[16],) + bars[16:]
    with pytest.raises(ValueError, match="certified X05 return window"):
        _analyze(schema12_plan, retained_source, index_bars=misaligned)


def test_x05_strength_rejects_index_substitution_in_the_window(schema12_plan, retained_source):
    bars = _index_history()
    wrong_index = bars[15].model_copy(update={"index_code": "000688.SH"})
    with pytest.raises(ValueError, match="retained X05 board mapping"):
        _analyze(
            schema12_plan, retained_source, index_bars=bars[:15] + (wrong_index,) + bars[16:],
        )


def test_x05_strength_rejects_or(schema12_plan, retained_source):
    with pytest.raises(ValueError, match="retained X05 strength conjunction"):
        _analyze(schema12_plan, retained_source, operator="ANY")


def test_x05_strength_rejects_rewriting_and_to_or(schema12_plan, retained_source):
    changed = retained_source.replace(
        "指数5日收益率、个股20日收益率".encode(), "指数5日收益率或个股20日收益率".encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(612, 628), (560, 628), (560, 610)])
def test_x05_strength_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 strength span"):
        _analyze(schema12_plan, retained_source, strength_span=span)
