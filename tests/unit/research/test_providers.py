"""Tushare-only offline contracts with a fixed Shanghai close and later collection."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from trade_plan_monitor.research.providers import SOURCES, normalize, queries
from trade_plan_monitor.research.supplements import SupplementError, admit_supplement

SYMBOL = "001234.SZ"
DAY = date(2026, 11, 6)
CLOSE = datetime.fromisoformat("2026-11-06T15:00:00+08:00")
FETCHED = datetime.fromisoformat("2026-11-09T09:00:00+08:00")
DIRECTORY = {
    "ts_code": SYMBOL,
    "name": "示例股份",
    "exchange": "SZSE",
    "market": "主板",
    "list_status": "L",
    "curr_type": "CNY",
    "list_date": "20160120",
}
NAME = {
    "ts_code": SYMBOL,
    "name": "示例股份",
    "start_date": "20260101",
    "ann_date": "20251230",
    "end_date": None,
}
MARKET = {
    "ts_code": SYMBOL,
    "trade_date": "20261105",
    "total_mv": "123456.0789",
    "pe": 11,
    "pb": 1.23,
}
REPORT = {"ts_code": SYMBOL, "end_date": "20260930", "ann_date": "20261028"}
INDICATORS = {**REPORT, "or_yoy": 12.5, "roe": "-1.1", "current_ratio": 2}
INCOME = {
    **REPORT,
    "f_ann_date": "20261029",
    "report_type": "1",
    "comp_type": "1",
    "revenue": 1000,
    "n_income": 180,
}
ANN = {
    "ts_code": SYMBOL,
    "ann_date": "20261106",
    "title": "示例股份半年报公告",
    "rec_time": "2026-11-06 13:30:00",
}


def _read(source, *rows, symbol=SYMBOL):
    supplement = normalize(source, symbol, DAY, list(rows), fetched_at=FETCHED)
    return admit_supplement(supplement, symbol=symbol, cutoff=CLOSE, identity={})


@pytest.mark.parametrize(
    "source,row",
    [
        ("stock_basic", DIRECTORY),
        ("namechange", NAME),
        ("daily_basic", MARKET),
        ("fina_indicator", INDICATORS),
        ("income", INCOME),
        ("anns_d", ANN),
    ],
)
def test_each_endpoint_has_an_independent_field_allowlist(source, row):
    plan = queries(source, SYMBOL, DAY)
    assert list(plan) == [source]
    assert plan[source]["ts_code"] == SYMBOL
    assert set(plan[source]["fields"].split(",")) == set(row)
    assert set(SOURCES) == {
        "stock_basic",
        "namechange",
        "daily_basic",
        "fina_indicator",
        "income",
        "anns_d",
    }
    if source in ("income", "fina_indicator", "daily_basic"):
        assert plan[source]["end_date"] == "20261105"
    elif source == "anns_d":
        assert (plan[source]["start_date"], plan[source]["end_date"]) == ("20261031", "20261106")


@pytest.mark.parametrize(
    "source,symbol",
    [
        ("news", SYMBOL),
        ("income", "301033.BJ"),
        ("stock_basic", "000001.SH"),
        ("fina_indicator", "600000.SH,600001.SH"),
        ("daily_basic", "300123"),
    ],
)
def test_rejects_unsupported_apis_markets_and_batch_inputs(source, symbol):
    with pytest.raises(SupplementError, match="RESEARCH_PROVIDER_INVALID"):
        queries(source, symbol, DAY)


def test_live_directory_is_never_backdated_to_listing_or_close():
    result = normalize("stock_basic", SYMBOL, DAY, [DIRECTORY], fetched_at=FETCHED)
    assert result.company.as_of == FETCHED.isoformat()
    assert not _read("stock_basic", DIRECTORY).company
    with pytest.raises(SupplementError):
        normalize("stock_basic", SYMBOL, DAY, [DIRECTORY], fetched_at=FETCHED.replace(tzinfo=None))


@pytest.mark.parametrize(
    "symbol,market,exchange,board",
    [
        ("600519.SH", "主板", "SSE", "沪市主板"),
        ("688001.SH", "科创板", "SSE", "科创板"),
        ("300001.SZ", "创业板", "SZSE", "创业板"),
        (SYMBOL, "主板", "SZSE", "深市主板"),
    ],
)
def test_company_identity_retains_board_and_history(symbol, market, exchange, board):
    record = {**DIRECTORY, "ts_code": symbol, "market": market, "exchange": exchange}
    result = normalize("stock_basic", symbol, DAY, [record], fetched_at=FETCHED)
    assert (result.company.exchange, result.company.board) == (exchange, board)
    history = _read("namechange", {**NAME, "ts_code": symbol}, symbol=symbol)
    assert history.company["name"] == "示例股份" and history.identity["board"] == board
    assert history.identity["asOf"] == "2026-01-01"


@pytest.mark.parametrize(
    "field,value",
    [
        ("ts_code", "600519.SH"),
        ("exchange", "SSE"),
        ("market", "创业板"),
        ("curr_type", "USD"),
        ("list_status", "D"),
    ],
)
def test_directory_rejects_wrong_stock_or_status(field, value):
    with pytest.raises(SupplementError):
        _read("stock_basic", {**DIRECTORY, field: value})


def test_name_requires_disclosure_and_effective_interval():
    rows = [
        {**NAME, "name": "旧名", "end_date": "20261031"},
        {**NAME, "name": "缺少公告", "ann_date": None},
        {**NAME, "name": "更名", "start_date": "20261109"},
        {**NAME, "name": "仅日期", "ann_date": "20261106"},
    ]
    assert not _read("namechange", *rows).company
    history = _read("namechange", *rows, {**NAME, "ann_date": "20261105"})
    assert history.identity["asOf"] == "2026-11-05"
    with pytest.raises(SupplementError):
        _read("namechange", NAME, {**NAME, "name": "冲突名称"})


def test_latest_prior_raw_valuation_converts_ten_thousand_cny_only_once():
    result = _read(
        "daily_basic",
        {**MARKET, "trade_date": "20261106", "total_mv": 888},
        MARKET,
        {**MARKET, "trade_date": "20261104", "total_mv": 777},
    )
    data = result.fundamental
    assert Decimal(data["market_cap"]) == Decimal("1234560789")
    assert data["pe_ratio"] == "11" and data["pb_ratio"] == "1.23"
    meta = data["field_metadata"]["market_cap"]
    assert meta["currency"] == meta["unit"] == "CNY"
    assert result.financials[0]["asOf"] == "2026-11-05"
    assert not _read("daily_basic", {**MARKET, "trade_date": "20261025"}).financials


def test_disclosure_period_and_percentage_points_are_distinct_from_sampling():
    data = _read("fina_indicator", INDICATORS)
    assert data.fundamental["revenue_growth"] == "12.5"
    assert data.fundamental["roe"] == "-1.1"
    assert data.fundamental["current_ratio"] == "2"
    meta = data.fundamental["field_metadata"]
    assert meta["revenue_growth"]["period_type"] == "2026Q3_YTD"
    assert meta["revenue_growth"]["unit"] == "percent"
    assert meta["current_ratio"]["period_type"] == "2026Q3"
    assert meta["current_ratio"]["unit"] == "multiple"
    annual = {**INDICATORS, "end_date": "20251231", "ann_date": "20260320"}
    assert _read("fina_indicator", annual).financials[0]["period"] == "2025FY"
    empty = {**INDICATORS, "or_yoy": float("nan"), "roe": None}
    assert len(_read("fina_indicator", empty).financials) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("ann_date", None),
        ("ann_date", "20261106"),
        ("f_ann_date", "20261107"),
        ("f_ann_date", None),
        ("end_date", "20221231"),
        ("report_type", "2"),
        ("comp_type", "2"),
        ("revenue", 0),
        ("revenue", -10),
        ("n_income", None),
    ],
)
def test_unsupported_or_undated_statements_do_not_create_a_margin(field, value):
    assert not _read("income", {**INCOME, field: value}).financials


def test_same_consolidated_release_and_no_false_zero():
    result = _read("income", INCOME)
    assert result.fundamental["profit_margin"] == "18"
    assert result.financials[0]["publishedOn"] == "2026-10-29"
    assert result.financials[0]["period"] == "2026Q3_YTD"
    loss = _read("income", {**INCOME, "n_income": -1, "revenue": 3})
    assert loss.fundamental["profit_margin"] == "-33.333333333333333333"
    assert _read("income", {**INCOME, "n_income": 0}).fundamental["profit_margin"] == "0"


def test_announcements_are_symbol_bound_headlines_with_real_disclosure_times():
    raw = {**ANN, "url": "https://example.invalid/?token=private", "content": "sensitive body"}
    rows = [
        raw,
        raw,
        {**ANN, "ts_code": "600001.SH"},
        {**ANN, "rec_time": "00:00:00"},
        {**ANN, "rec_time": "15:00:01"},
        {**ANN, "ann_date": "20261107"},
        {**ANN, "ann_date": "20261030"},
    ]
    result = _read("anns_d", *rows)
    assert result.news_status == "headline_only" and len(result.news) == 1
    assert result.news[0]["published_at"] == "2026-11-06T13:30:00+08:00"
    assert result.news[0]["asset_relevance"] == "direct"
    assert result.news[0]["summary"] is None
    assert "sensitive" not in str(result.news) and "private" not in str(result.news)
    dated = {**ANN, "ann_date": "20261105", "rec_time": "2026-11-05 00:00:00"}
    supplement = normalize("anns_d", SYMBOL, DAY, [dated], fetched_at=FETCHED)
    assert supplement.news[0].published_at is None
    assert supplement.news[0].published_on == "2026-11-05"


def test_no_news_is_distinct_from_unavailable_or_invalid_data():
    assert _read("anns_d").news_status == "no_matches"
    assert _read("income").news_status == "not_configured"
    for rows in (
        None,
        {"msg": "permission denied"},
        [{"msg": "fixture-secret"}],
        [{**ANN, "rec_time": "2026-11-07 12:00:00"}],
    ):
        with pytest.raises(SupplementError) as caught:
            normalize("anns_d", SYMBOL, DAY, rows, fetched_at=FETCHED)
        assert str(caught.value) == "RESEARCH_PROVIDER_INVALID"


def test_announcement_limit_is_applied_deterministically_after_deduplication():
    rows = [{**ANN, "title": f"公告 {i:03d}"} for i in range(102)]
    result = _read("anns_d", *rows, *rows)
    assert len(result.news) == 100
    assert result.news == _read("anns_d", *reversed(rows)).news


@pytest.mark.parametrize("bad", [float("inf"), "-Infinity", True, {}, "1e+1000000"])
def test_malformed_numeric_field_is_a_redacted_error(bad):
    with pytest.raises(SupplementError, match="RESEARCH_PROVIDER_INVALID"):
        _read("fina_indicator", {**INDICATORS, "or_yoy": bad})
