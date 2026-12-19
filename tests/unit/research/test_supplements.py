import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from trade_plan_monitor.research.supplements import (
    SupplementError,
    SupplementIn,
    admit_supplement,
)

_FILE = Path(__file__).parents[2] / "fixtures" / "research" / "supplement.json"
_CUTOFF = datetime.fromisoformat("2026-11-06T15:00:00+08:00")


@pytest.fixture
def source():
    return json.loads(_FILE.read_text(encoding="utf-8"))


def _load(source, identity=None):
    return admit_supplement(
        SupplementIn.model_validate(source) if source else None,
        symbol="001234.SZ",
        cutoff=_CUTOFF,
        identity=identity or {},
    )


def test_planned_supplement_contract_loads_before_market_preparation(source):
    supplement = SupplementIn.model_validate_json(_FILE.read_text(encoding="utf-8"))
    assert supplement.symbol == "001234.SZ"
    assert supplement.model_dump(mode="json", exclude_none=True) == source
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        supplement.require_symbol("600001.SH")
    admitted = _load(source)
    assert not admitted.diagnostics
    assert admitted.company["name"] == "示例股份"
    assert admitted.identity["exchange"] == "SZSE"
    assert admitted.fundamental["profit_margin"] == "18.0"
    meta = admitted.fundamental["field_metadata"]
    assert meta["profit_margin"]["period_type"] == "2026Q3_YTD"
    assert meta["market_cap"]["currency"] == "CNY"
    assert admitted.news_status == "no_matches"
    assert _load(None).news_status == "not_configured"


@pytest.mark.parametrize(
    "key,value",
    [
        ("extra", "key"),
        ("symbol", "001234"),
        ("schemaVersion", "other"),
        ("financials", [{"metric": "roe", "value": 30, "unit": "percent", "source": "bad"}]),
        ("company", {"name": {"cost": 900}, "board": "A", "source": "fixture"}),
        (
            "news",
            [{"title": "nested", "summary": {"token": "x"}, "symbol": "001234.SZ", "source": "x"}],
        ),
    ],
)
def test_rejects_bad_wire_shape_without_bars(source, key, value):
    with pytest.raises(ValidationError):
        SupplementIn.model_validate({**source, key: value})


@pytest.mark.parametrize("symbol,wrong", [("001234.SZ", "SSE"), ("600001.SH", "SZSE")])
def test_exchange_is_checked_against_suffix_before_fetch(source, symbol, wrong):
    source["symbol"] = symbol
    source["company"]["exchange"] = wrong
    supplement = SupplementIn.model_validate(source)
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        supplement.require_symbol(symbol)


@pytest.mark.parametrize("field", ["company", "financials", "news"])
@pytest.mark.parametrize(
    "marker",
    [
        "https://fixture.invalid/data?apiKey=private-fixture",
        "https://user:private-fixture@fixture.invalid/data",
        "https://fixture.invalid/data#token=private-fixture",
        "access_token=private-fixture",
        "Bearer private-fixture",
    ],
)
def test_rejected_source_is_not_echoed(source, field, marker):
    source["news"] = [{"title": "示例", "symbol": source["symbol"], "source": "fixture"}]
    row = source[field] if field == "company" else source[field][0]
    row["source"] = marker
    with pytest.raises(ValidationError) as error:
        SupplementIn.model_validate(source)
    assert error.value.errors()[0]["loc"][-1] == "source"
    assert "private-fixture" not in str(error.value)


def test_public_issuer_labels_and_plain_urls_remain_usable(source):
    source["company"]["source"] = "交易所 公告（示例）"
    source["financials"][0]["source"] = "https://fixture.invalid/2026/reports"
    result = _load(source)
    assert result.company["source"] == source["company"]["source"]
    assert result.financials[0]["source"] == source["financials"][0]["source"]


@pytest.mark.parametrize(
    "identity",
    [
        {"name": "别的公司"},
        {"board": "别的板块"},
        {"exchange": "SSE"},
        {"symbol": "600001.SH"},
    ],
)
def test_verified_identity_is_never_overwritten(source, identity):
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        _load(source, identity)


def test_company_conflict_is_rejected_even_if_missing_date(source):
    del source["company"]["asOf"]
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        _load(source, {"name": "别的公司"})


def test_equal_release_time_does_not_implicitly_mix_quarterly_and_cumulative_data(source):
    revenue = source["financials"][1]
    source["financials"].append({**revenue, "period": "2026Q3", "value": "4"})
    for values in (source["financials"], list(reversed(source["financials"]))):
        result = _load({**source, "financials": values})
        assert len([r for r in result.financials if r["metric"] == "revenue_growth"]) == 2
        assert "revenue_growth" not in result.fundamental
        assert any(d["code"] == "AMBIGUOUS_PERIOD" for d in result.diagnostics)


def test_unusable_fields_are_diagnosed_individually_and_omitted(source):
    source["company"]["asOf"] = "2026-11-07"
    source["financials"][0]["unit"] = "percent"
    source["financials"][1]["publishedOn"] = "2026-11-06"
    source["financials"][2]["publishedOn"] = "2026-11-09"
    result = _load(source)
    assert not result.company and "name" not in result.identity
    assert [d["field"] for d in result.diagnostics] == [
        "company.asOf",
        "financials[0].unit",
        "financials[1].publishedOn",
        "financials[2].publishedOn",
    ]
    assert all(
        key not in result.fundamental
        for key in (
            "market_cap",
            "revenue_growth",
            "profit_margin",
        )
    )
    assert result.news == []


def test_distinct_periods_are_preserved_and_same_period_conflicts_block_selection(source):
    original = source["financials"][-1]
    source["financials"] += [
        dict(original),
        {**original, "period": "2026Q3", "value": "20", "publishedOn": "2026-10-28"},
        {**original, "period": "2026Q3_TTM", "value": "21", "publishedOn": "2026-10-27"},
        {**original, "period": "2025FY", "value": "22", "publishedOn": "2026-04-06"},
    ]
    result = _load(source)
    rows = [row for row in result.financials if row["metric"] == "profit_margin"]
    assert {row["period"] for row in rows} == {"2026Q3", "2026Q3_YTD", "2026Q3_TTM", "2025FY"}
    assert len(rows) == 4 and result.fundamental["profit_margin"] == "18.0"
    assert result.diagnostics[0]["code"] == "DUPLICATE"
    source["financials"].append({**original, "source": "other", "value": "30"})
    conflict = _load(source)
    assert "profit_margin" not in conflict.fundamental
    assert any(d["code"] == "CONFLICTING_VALUES" for d in conflict.diagnostics)


@pytest.mark.parametrize(
    "update",
    [
        {"publishedOn": None},
        {"period": "2026Q4_YTD"},
        {"period": "2026Q3_UNDEFINED"},
        {"value": None},
        {"publishedAt": "2026-11-07T09:00:00+08:00"},
        {"asOf": "2026-11-09"},
    ],
)
def test_unknown_or_conflicting_report_basis_never_contributes(source, update):
    source["financials"][-1].update(update)
    result = _load(source)
    assert result.diagnostics
    assert "profit_margin" not in result.fundamental


def test_news_relevance_dates_and_duplicate_handling(source):
    article = {
        "symbol": "001234.SZ",
        "assetRelevance": "direct",
        "source": "fixture",
        "title": "示例标题",
        "publishedAt": "2026-11-06T06:00:00+00:00",
    }
    source["news"] = [
        article,
        dict(article),
        {**article, "symbol": "600001.SH"},
        {**article, "publishedAt": "2026-11-06T15:01:00+08:00"},
        {**article, "assetRelevance": "general"},
    ]
    result = _load(source)
    assert len(result.news) == 1
    assert result.news[0]["published_at"] == "2026-11-06T14:00:00+08:00"
    assert result.news[0]["summary"] is None
    assert result.news_status == "headline_only"
    assert [d["code"] for d in result.diagnostics] == [
        "DUPLICATE",
        "FOREIGN_SYMBOL",
        "FUTURE_OBSERVATION",
        "UNRELATED_NEWS",
    ]


def test_array_limits_are_reflected_in_the_public_contract(source):
    schema = SupplementIn.model_json_schema()["properties"]
    assert schema["news"]["maxItems"] == schema["financials"]["maxItems"] == 100
    source["financials"] = [source["financials"][0]] * 101
    with pytest.raises(ValidationError):
        SupplementIn.model_validate(source)
