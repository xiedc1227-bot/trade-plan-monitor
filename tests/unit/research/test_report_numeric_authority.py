"""F08: a displayed number must be the exact value of the one metric its label names."""

import json
import unicodedata
from copy import deepcopy
from decimal import Decimal

import pytest
from test_evidence import _series
from test_report import _document, _envelope, _place, _reply

from trade_plan_monitor.research.evidence import build_evidence
from trade_plan_monitor.research.report import (
    ReportError,
    build_report_prompt,
    finalize_report,
    instructs_trade,
)

_PRICE_PREFIXES = (
    "quote.price",
    "structure.prior_low.",
    "structure.prior_high.",
    "indicator.ma20",
    "indicator.ma60",
    "indicator.boll_upper",
    "indicator.boll_middle",
    "indicator.boll_lower",
)


def _build(series):
    evidence = build_evidence(series, retrieved_at=series.cutoff, supplement=None, identity={})
    return _envelope(evidence)


@pytest.fixture
def levels():
    return _build(_series())


@pytest.fixture
def opened_lower():
    """The anchor opens at 9.50 and closes at 9.60, so open and close differ."""
    series = _series()
    bars = list(series.bars)
    bars[-1] = bars[-1].model_copy(update={"open": Decimal("950")})
    return _build(series.model_copy(update={"bars": tuple(bars)}))


def _metric(document, metric):
    return next(o["value"] for o in document["evidence"]["observations"] if o["metric"] == metric)


def _prices(document):
    found = set()
    for o in document["evidence"]["observations"]:
        if o["metric"].startswith(_PRICE_PREFIXES):
            found.add(Decimal(str(o["value"])))
        elif o["metric"] == "ohlcv.latest_bar":
            found.update(Decimal(str(o["value"][k])) for k in ("open", "high", "low", "close"))
    return found


def _finish(document, sample, text, field="technical"):
    prompt = build_report_prompt(document, 100_000)
    reply = _place(_reply(document, sample), field, text)
    return finalize_report(document, reply, prompt.evidence_ids)


def _assert_downgraded(result, text):
    assert "unverified_report_value" in result["gateReasons"], text
    assert (result["decision"], result["directionalAllowed"]) == ("HOLD", False), text
    assert text not in json.dumps(result, ensure_ascii=False), text


def _assert_kept(result, text):
    assert "unverified_report_value" not in result["gateReasons"], text
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", text)


@pytest.mark.parametrize(
    "metric",
    [
        "indicator.volume_ratio5",
        "indicator.rsi.value",
        "indicator.macd_dif",
        "indicator.boll_bandwidth",
        "indicator.atr.value",
    ],
)
def test_unlabeled_yuan_amount_cannot_borrow_a_non_price_metric(sample, levels, metric):
    value = str(_metric(levels, metric))
    assert Decimal(value) not in _prices(levels)
    text = f"{value} 元仍是关键区域。"
    _assert_downgraded(_finish(levels, sample, text), text)


def test_prior_volume_and_bar_volume_never_back_a_price(sample, levels):
    bar = _metric(levels, "ohlcv.latest_bar")
    for value in (str(bar["volume"]), "100"):
        assert Decimal(value) not in _prices(levels)
        text = f"{value} 元一带仍有承接。"
        _assert_downgraded(_finish(levels, sample, text), text)


@pytest.mark.parametrize(
    "text",
    [
        "开盘价 9.60 元。",
        "收盘价为 9.50 元。",
        "今开 9.6 元。",
        "9.60 元的开盘价。",
        "最高价 9.60 元。",
        "最低价 30 元。",
        "30 元的最低价。",
        "收盘价 30 元。",
    ],
    ids=["open-as-close", "close-as-open", "synonym", "number-first", "high", "low", "nf-low", "c"],
)
def test_latest_bar_fields_are_not_interchangeable(sample, opened_lower, text):
    bar = _metric(opened_lower, "ohlcv.latest_bar")
    assert (Decimal(bar["open"]), Decimal(bar["close"])) == (Decimal("9.5"), Decimal("9.6"))
    assert (Decimal(bar["high"]), Decimal(bar["low"])) == (Decimal("30"), Decimal("1"))
    _assert_downgraded(_finish(opened_lower, sample, text), text)


def test_each_latest_bar_field_quoted_under_its_own_label_is_kept(sample, opened_lower):
    text = "开盘价 9.50 元，最高价 30 元，最低价 1 元，收盘价 9.60 元。"
    _assert_kept(_finish(opened_lower, sample, text), text)


def test_indicator_levels_are_bound_to_their_own_indicator(sample, levels):
    ma20, ma60 = (str(_metric(levels, f"indicator.ma{n}")) for n in (20, 60))
    upper, lower = (str(_metric(levels, f"indicator.boll_{k}")) for k in ("upper", "lower"))
    assert len({Decimal(v) for v in (ma20, ma60, upper, lower)}) == 4
    for text in (
        f"MA20 为 {ma60} 元。",
        f"60 日均线 {ma20} 元。",
        f"{upper} 元的布林下轨。",
        f"布林上轨 {lower} 元。",
        f"MA(20) 位于 {upper} 元。",
    ):
        _assert_downgraded(_finish(levels, sample, text), text)
    for text in (
        f"MA20 为 {ma20} 元。",
        f"20 日均线 {ma20} 元。",
        f"MA(60) 位于 {ma60} 元。",
        f"{upper} 元的布林上轨与 {lower} 元的布林下轨。",
    ):
        _assert_kept(_finish(levels, sample, text), text)


def test_structural_levels_reject_a_value_from_another_metric(sample, levels):
    low = next(
        str(o["value"])
        for o in levels["evidence"]["observations"]
        if o["metric"].startswith("structure.prior_low.")
    )
    close = str(_metric(levels, "quote.price"))
    bar = _metric(levels, "ohlcv.latest_bar")
    assert Decimal(low) != Decimal(str(bar["low"]))
    for text in (f"前高 {low} 元。", f"ATR 为 {close} 元。", f"{close} 元附近的强压力。"):
        with pytest.raises(ReportError, match="RESEARCH_RESPONSE_INVALID"):
            _finish(levels, sample, text)
    # The bar's own low is not a dated prior low, even when the label says "最低".
    text = f"最低价 {low} 元。"
    _assert_downgraded(_finish(levels, sample, text), text)


@pytest.mark.parametrize("field", ["summary", "technical", "risks", "claim"])
@pytest.mark.parametrize(
    "text",
    [
        "跌到 9.60 时就止损。",
        "9.60 一旦失守，就止损。",
        "若跌破 9.6，清仓。",
        "回落至 9.6 附近可低吸。",
        "站上 10.2 后加仓。",
        "12.8 是第一目标。",
        "MA(20) 在 9.60，跌破即离场。",
        "Take profit near 12.8.",
        "A stop loss around 9.6 is sensible.",
        "可逢高抛空。",
        "适合加空。",
        "Consider short-selling the stock.",
    ],
)
def test_detached_instructions_and_short_synonyms_never_survive(sample, field, text):
    document = _document(sample)
    prompt = build_report_prompt(document, 100_000)
    baseline = finalize_report(document, _reply(document, sample), prompt.evidence_ids)
    assert (baseline["decision"], baseline["directionalAllowed"]) == ("BUY", True)
    reply = _place(_reply(document, sample), field, text)
    with pytest.raises(ReportError, match="RESEARCH_RESPONSE_INVALID"):
        finalize_report(document, reply, prompt.evidence_ids)


@pytest.mark.parametrize(
    "text",
    [
        "跌到 9.60 时就止损。",
        "回落至 9.6 附近可低吸。",
        "12.8 是第一目标。",
        "Consider short-selling the stock.",
    ],
)
def test_stored_detached_instruction_is_detected(text):
    assert instructs_trade({"summary": text})
    assert instructs_trade({"risks": [text]})


def test_descriptive_prose_without_priced_orders_is_not_an_instruction(sample):
    text = "近 5 日资金净买入 1.2 亿元，MA(20) 与 RSI(14) 维持多头排列，止损纪律不变。"
    assert not instructs_trade({"summary": text})
    document = _document(sample)
    prompt = build_report_prompt(document, 100_000)
    reply = _place(_reply(document, sample), "technical", text)
    result = finalize_report(document, deepcopy(reply), prompt.evidence_ids)
    assert (result["decision"], result["directionalAllowed"]) == ("BUY", True)
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", text)


def test_without_evidence_a_quoted_close_only_downgrades_to_read_only_hold(sample):
    document = _document(sample, omit=("price", "kline", "indicators", "company", "fundamental"))
    prompt = build_report_prompt(document, 100_000)
    reply = _place(deepcopy(sample["analysis"]), "technical", "收盘价 9.60 元。")
    result = finalize_report(document, reply, prompt.evidence_ids)
    assert result["decision"] == "HOLD" and result["confidence"] <= 35
    assert not result["directionalAllowed"] and not result["evidenceClaims"]
    assert "9.60" not in json.dumps(result, ensure_ascii=False)
