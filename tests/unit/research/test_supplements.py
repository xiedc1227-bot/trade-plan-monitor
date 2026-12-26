import json
from datetime import datetime
from functools import partial
from pathlib import Path

import pytest
from pydantic import ValidationError

from trade_plan_monitor.research.supplements import (
    SupplementError,
    SupplementIn,
    admit_supplement,
    combine_sources,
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


def _combine(first, second):
    samples = {
        name: SupplementIn.model_validate(
            {
                "schemaVersion": "research-supplement-v1",
                "symbol": "001234.SZ",
                "financials": rows,
            }
        )
        for name, rows in (("daily_basic", first), ("fina_indicator", second))
    }
    return samples, combine_sources("001234.SZ", samples)


def _admit(supplement):
    return admit_supplement(supplement, symbol="001234.SZ", cutoff=_CUTOFF, identity={})


def test_combined_duplicates_within_the_limit_keep_their_diagnostics(source):
    row = source["financials"][-1]
    samples, combined = _combine([row] * 50, [row] * 50)
    assert combined.financials == samples["daily_basic"].financials * 2
    assert [d["code"] for d in _admit(combined).diagnostics] == ["DUPLICATE"] * 99


def test_combined_overflow_folds_only_exact_rows_and_preserves_conflicts(source):
    row = source["financials"][-1]
    variants = [
        {**row, "value": "30"},
        {**row, "source": "other"},
        {**row, "publishedOn": "2026-11-04"},
        {**row, "asOf": "2026-11-04"},
        {**row, "value": "18.00"},
    ]
    samples, combined = _combine([row] * 60, variants + [row] * 40 + variants)
    assert combined.financials == (
        samples["daily_basic"].financials[0],
        *samples["fina_indicator"].financials[:5],
    )
    result = _admit(combined)
    assert "profit_margin" not in result.fundamental
    assert any(d["code"] == "CONFLICTING_VALUES" for d in result.diagnostics)


@pytest.mark.parametrize("repeats", [0, 20])
def test_combined_distinct_rows_over_the_limit_stay_invalid(source, repeats):
    rows = [{**source["financials"][-1], "source": f"fixture {i}"} for i in range(101)]
    with pytest.raises(ValidationError) as error:
        _combine(rows[:60], rows[60:] + rows[:repeats])
    (detail,) = error.value.errors()
    assert detail["type"] == "too_long" and detail["loc"] == ("financials",)


# F13: one stock per closed board in board-index-map-v1.
_BOARD_SYMBOLS = {
    "沪市主板": "600519.SH",
    "深市主板": "001234.SZ",
    "创业板": "300001.SZ",
    "科创板": "688001.SH",
}
_BOARD_PAIRS = [(label, symbol) for label in _BOARD_SYMBOLS for symbol in _BOARD_SYMBOLS.values()]


def _company_only(symbol, board, as_of="2026-11-05"):
    company = {"name": "示例股份", "board": board, "source": "fixture"}
    if as_of:
        company["asOf"] = as_of
    return admit_supplement(
        SupplementIn.model_validate(
            {"schemaVersion": "research-supplement-v1", "symbol": symbol, "company": company}
        ),
        symbol=symbol,
        cutoff=_CUTOFF,
        identity={},
    )


@pytest.mark.parametrize(("label", "symbol"), _BOARD_PAIRS)
def test_imported_board_must_match_the_code_mapping_for_every_pair(label, symbol):
    if _BOARD_SYMBOLS[label] == symbol:
        result = _company_only(symbol, label)
        assert result.identity["board"] == result.company["board"] == label
        assert not result.diagnostics
    else:
        with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
            _company_only(symbol, label)
        # A contradiction is never deferred just because the record is undated.
        with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
            _company_only(symbol, label, as_of=None)


def test_shenzhen_main_board_marked_star_market_is_rejected():
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        _company_only("001234.SZ", "科创板")


@pytest.mark.parametrize(
    ("symbol", "alias", "canonical"),
    [
        ("600519.SH", "主板", "沪市主板"),
        ("600519.SH", "上交所主板", "沪市主板"),
        ("600519.SH", "上海证券交易所主板", "沪市主板"),
        ("600519.SH", "SSE_MAIN", "沪市主板"),
        ("001234.SZ", "主板", "深市主板"),
        ("001234.SZ", "深交所主板", "深市主板"),
        ("001234.SZ", "深圳 主板", "深市主板"),
        ("001234.SZ", "szse_main", "深市主板"),
        ("300001.SZ", "深交所创业板", "创业板"),
        ("300001.SZ", "CHINEXT", "创业板"),
        ("688001.SH", "上交所科创板", "科创板"),
        ("688001.SH", "STAR_MARKET", "科创板"),
    ],
)
def test_board_aliases_are_normalized_to_the_mapped_display_name(symbol, alias, canonical):
    result = _company_only(symbol, alias)
    assert result.identity["board"] == result.company["board"] == canonical


@pytest.mark.parametrize(
    ("symbol", "alias"),
    [
        ("688001.SH", "主板"),
        ("300001.SZ", "主板"),
        ("600519.SH", "深交所主板"),
        ("001234.SZ", "上交所主板"),
        ("001234.SZ", "STAR_MARKET"),
        ("001234.SZ", "上交所科创板"),
        ("600519.SH", "深交所创业板"),
        ("001234.SZ", "北交所"),
    ],
)
def test_board_aliases_that_contradict_the_code_are_rejected(symbol, alias):
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        _company_only(symbol, alias)


@pytest.mark.parametrize("symbol", list(_BOARD_SYMBOLS.values()))
@pytest.mark.parametrize("unknown", ["新三板", "别的板块", "A"])
def test_unknown_board_is_reported_as_a_gap_and_never_displayed(symbol, unknown):
    result = _company_only(symbol, unknown)
    assert "board" not in result.identity and "board" not in result.company
    assert result.identity["name"] == "示例股份"
    assert result.diagnostics == [{"field": "company.board", "code": "BOARD_UNVERIFIED"}]


@pytest.mark.parametrize(("label", "symbol"), _BOARD_PAIRS)
def test_supplied_identity_board_is_checked_against_the_code(label, symbol):
    load = partial(admit_supplement, None, symbol=symbol, cutoff=_CUTOFF)
    if _BOARD_SYMBOLS[label] == symbol:
        assert load(identity={"board": label}).identity["board"] == label
    else:
        with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
            load(identity={"board": label})


def test_supplied_identity_alias_matches_an_imported_canonical_board():
    result = admit_supplement(
        SupplementIn.model_validate(
            {
                "schemaVersion": "research-supplement-v1",
                "symbol": "001234.SZ",
                "company": {
                    "name": "示例股份",
                    "board": "深市主板",
                    "source": "fixture",
                    "asOf": "2026-11-05",
                },
            }
        ),
        symbol="001234.SZ",
        cutoff=_CUTOFF,
        identity={"board": "主板"},
    )
    assert result.identity["board"] == "深市主板"
    with pytest.raises(SupplementError, match="RESEARCH_IDENTITY_CONFLICT"):
        admit_supplement(None, symbol="001234.SZ", cutoff=_CUTOFF, identity={"board": "新三板"})
