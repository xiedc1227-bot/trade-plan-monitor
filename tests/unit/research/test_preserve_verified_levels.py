"""F08: a blocked report keeps only verified, advice-free technical data sentences."""

import json
import unicodedata
from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest
from test_evidence import _series

from trade_plan_monitor.research.evidence import build_evidence
from trade_plan_monitor.research.report import ReportError, build_report_prompt, finalize_report


def _envelope(data):
    evidence = data["evidence"]
    return {
        "snapshotId": str(uuid4()),
        "schemaVersion": "research-snapshot-v1",
        "symbol": evidence["instrument"]["symbol"],
        "asOf": evidence["asOf"],
        "tradeDate": evidence["asOf"][:10],
        "retrievedAt": evidence["retrievedAt"],
        "seriesHash": "a" * 64,
        "basisId": evidence["collection"]["basisId"],
        "formulaVersion": evidence["collection"]["formulaVersion"],
        **data,
    }


@pytest.fixture
def levels():
    series = _series()
    return _envelope(
        build_evidence(series, retrieved_at=series.cutoff, supplement=None, identity={})
    )


@pytest.mark.parametrize(
    ("label", "prefix"),
    [
        ("前低", "structure.prior_low."),
        ("前高", "structure.prior_high."),
        ("ATR14", "indicator.atr"),
    ],
)
def test_level_keeps_only_the_previewed_precision(levels, sample, label, prefix):
    values = {
        Decimal(str(item["value"]))
        for item in levels["evidence"]["observations"]
        if item["metric"].startswith(prefix)
    }
    assert values
    exact = min(values)
    text = f"{label}为{exact}元。"
    result = _finalize(levels, sample, text)
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", text)

    changed = exact.quantize(Decimal("0.01"))
    if changed in values:
        changed = exact + Decimal("0.00001")
    assert changed not in values
    with pytest.raises(ReportError, match="RESEARCH_RESPONSE_INVALID"):
        _finalize(levels, sample, f"{label}为{changed}元。")


def _finalize(document, sample, technical):
    prompt = build_report_prompt(document, 100_000)
    reply = deepcopy(sample["analysis"])
    reply["evidence_claims"][0]["evidence_refs"] = [
        next(
            o["evidenceId"]
            for o in document["evidence"]["observations"]
            if o["metric"] == "quote.price"
        )
    ]
    reply["analysis"]["technical"] = technical
    reply["analysis"]["fundamental"] = "基本面稳健。"
    reply["analysis"]["sentiment"] = "情绪偏多。"
    return finalize_report(document, reply, prompt.evidence_ids)


def _blocked(result):
    assert "missing_supported_thesis" in result["gateReasons"]
    assert (result["decision"], result["directionalAllowed"]) == ("HOLD", False)
    assert result["confidence"] <= 35
    assert result["summary"] == "核心观点缺少有效引用，仅保留可核验的证据。"
    assert (result["analysis"]["fundamental"], result["analysis"]["sentiment"]) == ("", "")


def test_verified_levels_survive_a_missing_thesis(sample, levels):
    atr = levels["indicators"]["ATR14"]
    text = f"支撑位：5.50450 元，压力为13.50123元。ATR14：{atr}。"
    result = _finalize(levels, sample, text)
    _blocked(result)
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", text)


def test_number_first_verified_levels_survive_a_missing_thesis(sample, levels):
    text = "5.50450 元附近的支撑与 13.50123 元一线的压力均来自冻结快照。"
    result = _finalize(levels, sample, text)
    _blocked(result)
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", text)


@pytest.mark.parametrize(
    "extra",
    [
        "趋势向上，动能良好。",
        "可以关注 5.50450 元附近的支撑。",
        "建议守住前低 5.50450 元。",
        "量能温和放大。",
    ],
    ids=["plain", "advice", "suggest", "plain-2"],
)
def test_plain_or_advisory_sentences_are_cleared_beside_verified_levels(sample, levels, extra):
    kept = "支撑位：5.50450 元。"
    result = _finalize(levels, sample, kept + extra)
    _blocked(result)
    assert result["analysis"]["technical"] == unicodedata.normalize("NFKC", kept)


def test_pure_commentary_is_still_cleared(sample, levels):
    result = _finalize(levels, sample, "整体趋势偏强，短期仍有上行空间。")
    _blocked(result)
    assert result["analysis"]["technical"] == ""


def test_unverified_price_sentence_is_dropped_and_still_downgrades(sample, levels):
    close = next(
        str(o["value"]) for o in levels["evidence"]["observations"] if o["metric"] == "quote.price"
    )
    wrong = str(Decimal(close) + Decimal("1.37"))
    result = _finalize(levels, sample, f"支撑位：5.50450 元。{wrong} 元仍是合理区间。")
    assert "unverified_report_value" in result["gateReasons"]
    assert (result["decision"], result["directionalAllowed"]) == ("HOLD", False)
    assert result["analysis"]["technical"] == "支撑位:5.50450 元。"
    assert wrong not in json.dumps(result, ensure_ascii=False)
