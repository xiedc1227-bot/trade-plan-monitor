"""Verify the X05 S0 condition over the certified official stock close."""

import json
from decimal import Decimal
from fractions import Fraction

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_broken_source import _DAYS
from tests.unit.test_pma_x05_session_alignment import _CUTOFF, _D, _stock
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_s0_source_offline
from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json
from trade_plan_monitor.market_data.daily_data import DailySeries

_SPAN = (860, 883)


def _series(close, *, prior=1000, count=20, end_index=None):
    end_index = len(_DAYS) if end_index is None else end_index
    days = _DAYS[end_index - count:end_index]
    bars = tuple(
        _stock(day).model_copy(update={
            "open": Decimal(price), "close": Decimal(price),
            "high": Decimal(price + 1), "low": Decimal(price - 1),
        })
        for day, price in zip(days, [prior] * (count - 1) + [close], strict=True)
    )
    return DailySeries(
        symbol=bars[-1].symbol, provider=bars[-1].provider, basis_id=bars[-1].basis_id,
        adjustment_as_of=_D, quote_comparable=True, session_dates=_DAYS, suspended_dates=(),
        cutoff=_CUTOFF, bars=bars,
    )


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, stock_series, *, s0_span=_SPAN):
    return analyze_x05_s0_source_offline(
        plan, source, s0_span=s0_span, decision_session=_D, stock_series=stock_series,
    )


@pytest.mark.parametrize(("close", "prior"), [(980, 970), (1020, 1010), (1000, 1000)],
                         ids=["included-low", "included-high", "equal-ma20"])
def test_x05_s0_binds_source_and_accepts_both_endpoints_and_ma20_equality(
    schema12_plan, retained_source, close, prior,
):
    oracle = json.loads((FIXTURES / "pma-x05-s0-truth.json").read_bytes())
    span, support = (oracle[name] for name in ("evidence_span", "supporting_span"))
    source_text = retained_source.decode("utf-8")
    for row in (span, support):
        assert source_text[row["start"]:row["end"]] == row["quote"]
        assert row["source_sha256"] == SOURCE_SHA256
    assert oracle["semantic_assertion"]["confirmation"] == "OFFICIAL_DAILY_CLOSE"
    assert oracle["semantic_assertion"]["op"] == "ALL"

    result = _analyze(schema12_plan, retained_source, _series(close, prior=prior))
    assert result.relation_id == oracle["atom_id"] == "X05-R-S0-ALL"
    assert result.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert result.supporting_spans == ((support["start"], support["end"]),) == ((840, 859),)
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.decision_session == _D
    assert (result.price_outcome, result.ma20_outcome, result.outcome) == ("SATISFIED",) * 3
    assert result.close_fen == Decimal(close)
    if close == prior:
        assert result.ma20_fen == Fraction(close)
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


def test_x05_s0_exact_ma20_equality_with_nonconstant_closes(schema12_plan, retained_source):
    series = _series(986, prior=986)
    closes = [984, 988] * 9 + [986, 986]
    bars = tuple(
        bar.model_copy(update={
            "open": Decimal(close), "close": Decimal(close),
            "high": Decimal(close + 1), "low": Decimal(close - 1),
        })
        for bar, close in zip(series.bars, closes, strict=True)
    )
    series = series.model_copy(update={"bars": bars})
    result = _analyze(schema12_plan, retained_source, series)
    assert result.close_fen == result.ma20_fen == 986
    assert result.ma20_outcome == result.outcome == "SATISFIED"


def test_x05_s0_uses_same_day_ma20_excluding_the_twenty_first_bar(schema12_plan, retained_source):
    series = _series(980, prior=980, count=21)
    prior = series.bars[0].model_copy(update={
        "open": Decimal(1000), "close": Decimal(1000),
        "high": Decimal(1001), "low": Decimal(999),
    })
    series = series.model_copy(update={"bars": (prior, *series.bars[1:])})
    result = _analyze(schema12_plan, retained_source, series)
    assert result.ma20_fen == 980
    assert result.outcome == "SATISFIED"


@pytest.mark.parametrize(("close", "prior", "price_outcome", "ma20_outcome"), [
    (979, 970, "UNSATISFIED", "SATISFIED"),
    (1021, 1010, "UNSATISFIED", "SATISFIED"),
    (980, 1000, "SATISFIED", "UNSATISFIED"),
], ids=["below-zone", "above-zone", "below-ma20"])
def test_x05_s0_requires_both_range_and_ma20(
    schema12_plan, retained_source, close, prior, price_outcome, ma20_outcome,
):
    result = _analyze(schema12_plan, retained_source, _series(close, prior=prior))
    assert (result.price_outcome, result.ma20_outcome) == (price_outcome, ma20_outcome)
    assert result.outcome == "UNSATISFIED"


@pytest.mark.parametrize(("close", "price_outcome"), [
    (980, "SATISFIED"), (979, "UNSATISFIED"),
])
def test_x05_s0_missing_ma20_stays_unknown(schema12_plan, retained_source, close, price_outcome):
    result = _analyze(schema12_plan, retained_source, _series(close, count=19))
    assert result.price_outcome == price_outcome
    assert result.ma20_outcome == result.outcome == "MISSING_INPUT"


def test_x05_s0_does_not_fall_back_to_a_previous_close(schema12_plan, retained_source):
    previous = _series(1000, end_index=len(_DAYS) - 1)
    result = _analyze(schema12_plan, retained_source, previous)
    assert (result.price_outcome, result.ma20_outcome, result.outcome) == ("MISSING_INPUT",) * 3


def test_x05_s0_rejects_candidate_or(schema12_payload, retained_source):
    schema12_payload["ordinary_rules"][0]["condition"]["type"] = "ANY"
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 S0 conjunction"):
        _analyze(changed, retained_source, _series(1000))


@pytest.mark.parametrize("endpoint", ["include_low", "include_high"])
def test_x05_s0_rejects_open_endpoints(schema12_payload, retained_source, endpoint):
    schema12_payload["levels"]["low_buy"][endpoint] = False
    rule = schema12_payload["ordinary_rules"][0]
    rule["condition"]["conditions"][0]["range"][endpoint] = False
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 S0 closed range"):
        _analyze(changed, retained_source, _series(1000))


@pytest.mark.parametrize("change", [{"comparator": "GT"}, {"offset": 1}])
def test_x05_s0_rejects_changed_ma20_comparison(schema12_payload, retained_source, change):
    schema12_payload["ordinary_rules"][0]["condition"]["conditions"][1].update(change)
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 S0 same-day MA20"):
        _analyze(changed, retained_source, _series(1000))


@pytest.mark.parametrize("span", [(840, 859), (840, 883), (644, 720)])
def test_x05_s0_rejects_wrong_source_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 S0 span"):
        _analyze(schema12_plan, retained_source, _series(1000), s0_span=span)
