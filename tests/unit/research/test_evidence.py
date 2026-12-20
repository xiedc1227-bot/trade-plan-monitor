import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.daily_indicators import calculate_daily_ta_v2
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.market_index.identity import BOARD_LABELS, resolve_board_reference
from trade_plan_monitor.research.evidence import build_evidence
from trade_plan_monitor.research.supplements import SupplementError, SupplementIn

_FIXTURES = Path(__file__).parents[2] / "fixtures" / "research"
_CASE = json.loads((_FIXTURES / "friday_close.json").read_text(encoding="utf-8"))
_FRIDAY = datetime.fromisoformat(_CASE["lastClose"]).astimezone(SHANGHAI)
_MONDAY = datetime.fromisoformat(_CASE["retrievedAt"]).astimezone(SHANGHAI)


def _series(count=61, volume=100):
    dates = []
    day = _FRIDAY.date()
    while len(dates) < count:
        if day.weekday() < 5:
            dates.append(day)
        day -= timedelta(days=1)
    dates.reverse()
    bars = []
    for i, day in enumerate(dates):
        close = datetime.combine(day, time(15), SHANGHAI)
        anchor = i == count - 1
        value = Decimal(900 + i)
        bars.append(
            CertifiedDailyBar(
                bar_id=f"test-{i}",
                symbol=_CASE["symbol"],
                trade_date=day,
                open=value,
                close=value,
                high=Decimal("3000")
                if anchor
                else Decimal("1350.123")
                if i == count - 3
                else value + 5,
                low=Decimal("100")
                if anchor
                else Decimal("550.45")
                if i == count - 2
                else value - 5,
                volume_shares=300 if anchor else volume,
                official=True,
                provider=_CASE["provider"],
                basis_id=_CASE["basis"],
                adjustment_as_of=dates[-1],
                received_at=close + timedelta(seconds=30),
                available_at=close,
            )
        )
    return DailySeries(
        symbol=_CASE["symbol"],
        bars=tuple(bars),
        basis_id=_CASE["basis"],
        provider=_CASE["provider"],
        adjustment_as_of=dates[-1],
        quote_comparable=True,
        session_dates=tuple(dates),
        suspended_dates=(),
        cutoff=_FRIDAY + timedelta(minutes=15),
    )


def _build(series, **kwargs):
    return build_evidence(
        series,
        retrieved_at=kwargs.pop("retrieved_at", _MONDAY),
        identity=kwargs.pop("identity", {}),
        supplement=kwargs.pop("supplement", None),
        **kwargs,
    )


def _by_metric(result):
    return {o["metric"]: o for o in result["evidence"]["observations"]}


def test_real_quality_gate_preserves_original_close_from_friday_to_monday():
    from trade_plan_monitor.research.adapter import DataQualitySummary, apply_quality_gate

    supplement = SupplementIn.model_validate(_CASE["supplement"])
    series = _series(_CASE["sessions"])
    friday = _build(series, supplement=supplement, retrieved_at=series.cutoff)
    result = _build(series, supplement=supplement)
    assert "snapshotId" not in result and "snapshotId" not in result["evidence"]
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    quality = result["quality"]
    expected = _CASE["expected"]
    assert len(quality["requiredMetrics"]) == 8
    assert quality["coverageRatio"] == expected["coverage"]
    assert quality["freshnessRatio"] == expected["freshness"]
    assert not quality["directionalConclusionAllowed"]
    from pydantic.alias_generators import to_snake

    checked = DataQualitySummary.model_validate({to_snake(k): v for k, v in quality.items()})
    assert apply_quality_gate("BUY", 90, checked)[:2] == (
        expected["decision"],
        expected["confidence"],
    )
    observations = _by_metric(result)
    for key in (
        "quote.price",
        "ohlcv.latest_bar",
        "indicator.rsi.value",
        "indicator.moving_averages.trend",
        "indicator.ma20",
    ):
        assert observations[key]["asOf"] == _CASE["lastClose"]
        assert observations[key]["retrievedAt"] == _CASE["retrievedAt"]
        assert observations[key]["evidenceId"] == _by_metric(friday)[key]["evidenceId"]
    assert observations["indicator.moving_averages.trend"]["value"] == "upward"
    assert Decimal(observations["quote.price"]["value"]) == Decimal("9.6")
    assert Decimal(observations["indicator.ma20"]["value"]) == Decimal("9.505")
    assert Decimal(result["indicators"]["VOLUME_RATIO5"]) == 3
    volume = [o for key, o in observations.items() if key.startswith("structure.prior_volume.")]
    assert [o["asOf"][:10] for o in volume] == [
        bar.trade_date.isoformat() for bar in series.bars[-6:-1]
    ]
    assert all(o["value"] == "100" and o["unit"] == "shares" for o in volume)


def test_levels_exclude_anchor_deduplicate_extrema_and_preserve_basis():
    result = _build(_series())
    assert len(result["levels"]) == 2
    assert {level["priceYuan"] for level in result["levels"]} == {"13.50123", "5.5045"}
    ids = {o["evidenceId"] for o in result["evidence"]["observations"]}
    for level in result["levels"]:
        assert level["windows"] == [20, 60]
        assert level["tradeDate"] < "2026-11-06" and level["basisId"] == _CASE["basis"]
        assert len(level["evidenceRefs"]) == 1 and level["evidenceRefs"][0] in ids
        groups = {x["name"]: x["evidenceClass"] for x in level["supportingEvidence"]}
        assert groups["MA20"] == groups["BOLL_MIDDLE"]
        assert all(x["evidenceId"] in ids for x in level["supportingEvidence"])
    assert [item["sessions"] for item in result["ranges"]] == [20, 60]


@pytest.mark.parametrize(
    "count,windows", [(1, []), (20, []), (21, [20]), (60, [20]), (61, [20, 60])]
)
def test_incomplete_history_and_zero_volume_do_not_create_values(count, windows):
    result = _build(_series(count, volume=0))
    assert [item["sessions"] for item in result["ranges"]] == windows
    assert result["indicators"]["VOLUME_RATIO5"] is None
    if count < 60:
        assert result["indicators"]["MA60"] is None
        assert "indicator.moving_averages.trend" in result["gaps"]
    if count < 15:
        assert result["indicators"]["RSI14"] is None
        assert "indicator.rsi.value" not in _by_metric(result)
    assert "company.name" in result["gaps"]


def test_reuse_precomputed_indicators_preserves_numerical_evidence(monkeypatch):
    series = _series()
    prepared = calculate_daily_ta_v2(series)
    expected = _build(series)
    monkeypatch.setattr(
        "trade_plan_monitor.research.evidence.calculate_daily_ta_v2",
        lambda *_: pytest.fail("cache hit must avoid recomputation"),
    )
    assert _build(series, indicators=prepared) == expected
    with pytest.raises(SupplementError, match="RESEARCH_INDICATORS_INVALID"):
        _build(series, indicators=prepared[:-1])
    invalid = (*prepared[:-1], {**prepared[-1], "RSI14": Decimal("NaN")})
    with pytest.raises(SupplementError, match="RESEARCH_INDICATORS_INVALID"):
        _build(series, indicators=invalid)


def test_complete_supplement_reaches_eight_metrics_and_undated_identity_stays_unscored():
    series = _series()
    identity = {"name": "示例股份", "board": "深市主板", "source": "fixture", "exchange": "SZSE"}
    supplement = SupplementIn.model_validate_json((_FIXTURES / "supplement.json").read_bytes())
    result = _build(series, identity=identity, supplement=supplement)
    assert result["quality"]["coverageRatio"] == 1
    assert result["identity"]["board"] == "深市主板"
    assert _by_metric(result)["revenue_growth"]["period"] == "2026Q3_YTD"
    assert "company.name" not in _by_metric(_build(series, identity=identity))
    with pytest.raises(SupplementError, match="RESEARCH_TIME_INVALID"):
        _build(series, retrieved_at=_FRIDAY - timedelta(minutes=1))


def test_imported_board_conflict_blocks_and_unknown_board_stays_a_gap():
    series = _series()

    def company(board):
        return SupplementIn.model_validate(
            {
                "schemaVersion": "research-supplement-v1",
                "symbol": series.symbol,
                "company": {
                    "name": "示例股份",
                    "board": board,
                    "source": "fixture",
                    "asOf": "2025-01-02",
                },
            }
        )

    expected = BOARD_LABELS[resolve_board_reference(series.symbol).board]
    wrong = "科创板" if expected != "科创板" else "深市主板"
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        _build(series, supplement=company(wrong))
    unknown = _build(series, supplement=company("新三板"))
    assert "board" not in unknown["identity"] and "identity.board" in unknown["gaps"]
    assert {"field": "company.board", "code": "BOARD_UNVERIFIED"} in unknown["diagnostics"]
    matched = _build(series, supplement=company(expected))
    assert matched["identity"]["board"] == expected and "identity.board" not in matched["gaps"]


def test_conflicting_financials_are_omitted_but_still_count_for_the_quality_gate():
    source = json.loads((_FIXTURES / "supplement.json").read_text(encoding="utf-8"))
    source["financials"] += [
        {**item, "value": "11", "source": "other"} for item in source["financials"]
    ]
    result = _build(
        _series(),
        supplement=SupplementIn.model_validate(source),
        retrieved_at=_FRIDAY + timedelta(hours=1),
    )
    assert result["financials"] == []
    assert result["quality"]["conflictRatio"] == 3 / 8
    assert not result["quality"]["directionalConclusionAllowed"]


def test_date_only_news_keeps_disclosure_date_distinct_from_next_day_availability():
    supplement = SupplementIn.model_validate(
        {
            **_CASE["supplement"],
            "news": [
                {
                    "title": "合成资料",
                    "assetRelevance": "material",
                    "source": "fixture",
                    "symbol": _CASE["symbol"],
                    "publishedOn": "2026-11-05",
                }
            ],
        }
    )
    result = _build(_series(), supplement=supplement)
    observation = _by_metric(result)["news.0"]
    assert observation["value"]["publishedOn"] == "2026-11-05"
    assert observation["asOf"] == "2026-11-06T00:00:00+08:00"
    assert observation["retrievedAt"] == _CASE["retrievedAt"]
    assert result["newsStatus"] == result["quality"]["newsStatus"] == "headline_only"
