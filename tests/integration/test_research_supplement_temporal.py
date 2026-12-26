"""P6 offline boundaries using a synthetic clock, isolated SQLite and no transport."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest
from test_research_supplement_access import DAY, ROW, SYMBOL

from trade_plan_monitor.cache import CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration, ResearchConfiguration
from trade_plan_monitor.research.providers import normalize, queries
from trade_plan_monitor.research.supplement_store import SupplementStore, verify_sources
from trade_plan_monitor.research.supplements import (
    SupplementError,
    admit_supplement,
    combine_sources,
)
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.research_repository import ResearchRepository

SH = ZoneInfo("Asia/Shanghai")
CLOSE = datetime.combine(DAY, time(15), tzinfo=SH)
START = CLOSE + timedelta(hours=1)

REQUESTS = {
    "stock_basic": dict(
        fields="ts_code,name,exchange,market,list_status,list_date,curr_type", list_status="L"
    ),
    "namechange": dict(fields="ts_code,name,start_date,end_date,ann_date"),
    "daily_basic": dict(
        fields="ts_code,trade_date,total_mv,pe,pb", start_date="20260828", end_date="20260906"
    ),
    "fina_indicator": dict(
        fields="ts_code,end_date,ann_date,or_yoy,roe,current_ratio",
        start_date="20250803",
        end_date="20260906",
    ),
    "income": dict(
        fields="ts_code,end_date,ann_date,f_ann_date,report_type,comp_type,revenue,n_income",
        start_date="20250803",
        end_date="20260906",
        report_type="1",
        comp_type="1",
    ),
    "anns_d": dict(
        fields="ts_code,ann_date,title,rec_time", start_date="20260901", end_date="20260907"
    ),
}
SIX = tuple(REQUESTS)


@pytest.mark.parametrize("source", SIX)
def test_exact_wire_parameters(source):
    assert queries(source, SYMBOL, DAY) == {source: {"ts_code": "001234.SZ", **REQUESTS[source]}}


def sample(source, *changes, day=DAY, fetched=START):
    rows = [{"ts_code": SYMBOL, **ROW[source], **d} for d in changes]
    return normalize(source, SYMBOL, day, rows, fetched_at=fetched)


def admitted(item, day=DAY):
    return admit_supplement(
        item, symbol=SYMBOL, identity={}, cutoff=datetime.combine(day, time(15), SH)
    )


def test_directory_observation_and_effective_name():
    before = sample("stock_basic", {"list_date": "20260907"}, fetched=CLOSE)
    assert admitted(before).identity["name"] == "当前简称"
    assert not sample("stock_basic", {"list_date": "20260908"}, fetched=CLOSE).company
    late = sample("stock_basic", {}, fetched=CLOSE + timedelta(seconds=1))
    result = admitted(late)
    assert not result.company and "name" not in result.identity
    assert {"field": "company.asOf", "code": "FUTURE_OBSERVATION"} in result.diagnostics
    valid = dict(start_date="20260905", ann_date="20260906", end_date="20260907")
    dated = sample(
        "namechange",
        valid,
        dict(name="X", start_date="20260907"),
        dict(name="Y", ann_date="20260907"),
        dict(name="Z", end_date="20260906"),
    )
    for order in [
        {"stock_basic": before, "namechange": dated},
        {"namechange": dated, "stock_basic": before},
    ]:
        identity = admitted(combine_sources(SYMBOL, order)).identity
        assert (identity["name"], identity["asOf"]) == ("示例股份", "2026-09-06")
    with pytest.raises(SupplementError, match="RESEARCH_PROVIDER_INVALID"):
        sample("namechange", valid, {**valid, "name": "另一个名字"})


def test_valuation_edges_units_and_selection():
    oldest = dict(trade_date="20260828", total_mv="123.4567", pe="-2.1", pb="1.17")
    ignored = [dict(trade_date=d, total_mv=999) for d in ("20260827", "20260907")]
    assert not admitted(sample("daily_basic", *ignored)).financials
    result = admitted(sample("daily_basic", *ignored, oldest))
    assert {r["metric"]: (Decimal(r["value"]), r["unit"]) for r in result.financials} == {
        "market_cap": (Decimal("1234567"), "CNY"),
        "pe_ratio": (Decimal("-2.1"), "multiple"),
        "pb_ratio": (Decimal("1.17"), "multiple"),
    }
    newer = dict(trade_date="20260904", total_mv="0.0025")
    for rows in [(oldest, newer), (newer, oldest)]:
        r = admitted(sample("daily_basic", *rows, *ignored))
        assert Decimal(r.fundamental["market_cap"]) == 25
        assert {v["asOf"] for v in r.financials} == {"2026-09-04"}


@pytest.mark.parametrize("source", ["fina_indicator", "income"])
def test_statement_400_day_limit_and_publication(source):
    d = date(2026, 8, 4)
    assert d - date(2025, 6, 30) == timedelta(days=400)

    def read(day=d, **changes):
        row = dict(end_date="20250630", ann_date="20250630")
        if source == "income":
            row.update(f_ann_date="20260803", n_income="-1", revenue="8")
        return admitted(
            sample(
                source,
                {**row, **changes},
                day=day,
                fetched=datetime.combine(day, time(16), SH),
            ),
            day,
        ).financials

    assert not read(day=d + timedelta(days=1))
    assert not read(ann_date="20260804")
    if source == "income":
        assert not read(f_ann_date="20260804")
        assert not read(f_ann_date=None)
        assert not read(comp_type="2")
        assert not read(revenue=0)
        assert not read(ann_date="20250628", f_ann_date="20250629")
        [r] = read()
        assert (r["metric"], r["publishedOn"], r["period"], r["unit"], Decimal(r["value"])) == (
            "profit_margin",
            "2026-08-03",
            "2025Q2_YTD",
            "percent",
            Decimal("-12.5"),
        )
        [reverse] = read(ann_date="20260803", f_ann_date="20250630")
        assert reverse == r
    else:
        assert not read(ann_date="20250629")
        assert {r["metric"]: (r["value"], r["unit"], r["period"]) for r in read()} == {
            "revenue_growth": ("12.5", "percent", "2025Q2_YTD"),
            "roe": ("9", "percent", "2025Q2_YTD"),
            "current_ratio": ("2", "multiple", "2025Q2"),
        }


@pytest.mark.parametrize("hour", [14, 16])
def test_news_uses_earlier_cutoff_shanghai_and_next_midnight(hour):
    fetched = CLOSE.replace(hour=hour)
    cutoff = min(hour, 15)
    visible = dict(title="cut", rec_time=f"2026-09-07T{cutoff - 8:02d}:00:00+00:00")
    result = admitted(
        sample(
            "anns_d",
            visible,
            visible,
            dict(title="late", rec_time=f"{cutoff}:00:01"),
            dict(title="foreign", ts_code="600001.SH", rec_time="12:00:00"),
            dict(title="unknown", rec_time=None),
            dict(title="midnight", rec_time="00:00:00"),
            dict(title="prior", ann_date="20260906", rec_time="00:00:00"),
            dict(title="first", ann_date="20260901", rec_time=None),
            dict(title="outside", ann_date="20260831", rec_time="12:00:00"),
            fetched=fetched,
        )
    )
    assert len(result.news) == 3 and result.news_status == "headline_only"
    assert {r["title"]: r["published_at"] for r in result.news} == {
        "cut": f"2026-09-07T{cutoff}:00:00+08:00",
        "prior": "2026-09-07T00:00:00+08:00",
        "first": "2026-09-02T00:00:00+08:00",
    }
    assert all(r["summary"] is None for r in result.news)


def test_single_source_limit_is_distinct_from_automatic_combination():
    combined = combine_sources(
        SYMBOL,
        {
            "fina_indicator": sample("fina_indicator", *([{}] * 33)),
            "daily_basic": sample("daily_basic", {}),
        },
    )
    assert len(admitted(combined).financials) == 6
    with pytest.raises(SupplementError, match="RESEARCH_PROVIDER_INVALID"):
        sample("fina_indicator", *([{}] * 34))


class SyntheticFeed:
    def __init__(self):
        self.seconds = 0
        self.calls = []
        self.admissions = 0

    def now(self):
        return START + timedelta(seconds=self.seconds)

    def check_supplement(self, name):
        assert name in SIX

    async def mark(self):
        self.admissions += 1

    async def fetch_supplement(self, name, symbol, day):
        assert (symbol, day) == (SYMBOL, DAY)
        self.calls.append(name)
        assert len(self.calls) == self.admissions
        return [{"ts_code": SYMBOL, **ROW[name]}]


CFG = ResearchConfiguration(
    enabled=True,
    auto_fetch_company_data=True,
    tushare_supplements=SIX,
    supplement_scope="temporal-v1",
)
ROTATED = CFG.model_copy(update={"supplement_scope": "temporal-v2"})


@asynccontextmanager
async def reopened(path, feed, enabled, *, initialize=False, short=False):
    engine = create_sqlite_engine(path)
    policy = dict(news_ttl_seconds=300, company_ttl_seconds=300, financial_ttl_seconds=300)
    cache = CacheManager(
        CacheConfiguration(enabled=enabled, **(policy if short else {})),
        clock=lambda: feed.now().timestamp(),
    )
    try:
        if initialize:
            upgrade_database(engine)
        yield SupplementStore(create_session_factory(engine), CFG, cache)
    finally:
        await cache.aclose()
        engine.dispose()


def snapshot(refs):
    return dict(
        symbol=SYMBOL,
        tradeDate=DAY.isoformat(),
        evidence={"collection": {"supplementSources": refs}},
    )


def verify(store, refs, feed, config=CFG):
    with store.sessions() as session:
        verify_sources(session, snapshot(refs), config, feed, store.cache)


async def seed(store, feed, *, ttl=None):
    previous = len(feed.calls)
    batch = await store.collect(SYMBOL, DAY, feed, feed.mark)
    assert feed.calls[previous:] == list(SIX)
    assert not batch.diagnostics and len(batch.pending) == 6
    assert [r["source"] for r in batch.refs] == list(SIX)
    assert len({r["digest"] for r in batch.refs}) == 6
    for ref in batch.refs:
        seconds = ttl or (900 if ref["source"] == "anns_d" else 86400)
        assert ref["fetchedAt"] == feed.now().isoformat()
        assert ref["expiresAt"] == (feed.now() + timedelta(seconds=seconds)).isoformat()
    with store.sessions.begin() as session:
        batch.publish(session, snapshot(batch.refs), CFG, feed)
    verify(store, batch.refs, feed)
    return batch.refs


def history(store, refs, ids=None):
    with store.sessions() as session:
        repo = ResearchRepository(session)
        if ids is None:
            ids = {s: repo.latest_supplement(SYMBOL, DAY.isoformat(), s).document_id for s in SIX}
        for ref in refs:
            doc = repo.get_document(ids[ref["source"]])
            assert sha256(doc.payload.encode()).hexdigest() == ref["digest"] == doc.content_hash
            body = json.loads(doc.payload)
            assert body["symbol"] == SYMBOL and body["tradeDate"] == DAY.isoformat()
            assert all(body[k] == ref[k] for k in ("source", "fetchedAt", "expiresAt"))
        return ids


async def local(store, feed, refs, expired=()):
    previous = (list(feed.calls), feed.admissions)
    batch = await store.collect(SYMBOL, DAY, feed)
    available = [r for r in refs if r["source"] not in expired]
    assert batch.refs == available and not batch.pending
    assert list(batch.samples) == [r["source"] for r in available]
    assert batch.diagnostics == [dict(field=s, code="SUPPLEMENT_EXPIRED") for s in expired]
    verify(store, available, feed)
    for r in refs:
        if r["source"] in expired:
            with pytest.raises(StaleReadError):
                verify(store, [r], feed)
    if expired:
        with pytest.raises(StaleReadError):
            verify(store, refs, feed)
    if available:
        result = admitted(combine_sources(SYMBOL, batch.samples))
        assert result.identity["name"] == "示例股份" and len(result.financials) == 7
        assert result.news_status == ("not_configured" if expired else "headline_only")
    assert (feed.calls, feed.admissions) == previous


@pytest.mark.parametrize("enabled", [False, True])
def test_combined_new_engine_at_899_scope_and_expiry(tmp_path, enabled):
    path = tmp_path / "combined.sqlite"
    feed = SyntheticFeed()

    async def run():
        async with reopened(path, feed, enabled, initialize=True) as store:
            refs = await seed(store, feed)
            ids = history(store, refs)
            await local(store, feed, refs)
        feed.seconds = 899
        async with reopened(path, feed, enabled) as store:
            await local(store, feed, refs)
            await local(store, feed, refs)
            for ns, count in [
                (Namespace.NEWS, 1),
                (Namespace.COMPANY, 2),
                (Namespace.FINANCIAL, 3),
            ]:
                stats = store.cache.stats(ns)
                assert stats.hit == (count if enabled else 0)
                assert stats.loads == (count if enabled else 2 * count)
            other = SupplementStore(store.sessions, ROTATED, store.cache)
            for source_store, sym, day in (
                (other, SYMBOL, DAY),
                (store, "600001.SH", DAY),
                (store, SYMBOL, DAY - timedelta(days=3)),
            ):
                missing = await source_store.collect(sym, day, feed)
                assert not missing.refs and not missing.samples and not missing.pending
                assert missing.diagnostics == [
                    dict(field=s, code="SUPPLEMENT_MISSING") for s in SIX
                ]
            for ref in refs:
                with pytest.raises(StaleReadError):
                    verify(store, [ref], feed, ROTATED)
            await local(store, feed, refs)
            for feed.seconds in (900, 86399):
                await local(store, feed, refs, ("anns_d",))
            feed.seconds = 86400
            await local(store, feed, refs, SIX)
            history(store, refs, ids)
            assert feed.calls == list(SIX) and feed.admissions == 6

    asyncio.run(run())


@pytest.mark.parametrize("enabled", [False, True])
def test_shortened_policy_newer_evidence_and_persisted_limit(tmp_path, enabled):
    path = tmp_path / "short.sqlite"
    feed = SyntheticFeed()

    async def run():
        async with reopened(path, feed, enabled, initialize=True) as store:
            original = await seed(store, feed)
            ids = history(store, original)
        feed.seconds = 299
        async with reopened(path, feed, enabled, short=True) as store:
            await local(store, feed, original)
            for feed.seconds in (300, 301):
                await local(store, feed, original, SIX)
            assert feed.calls == list(SIX)
            refreshed = await seed(store, feed, ttl=300)
            assert {r["digest"] for r in original}.isdisjoint(r["digest"] for r in refreshed)
            history(store, original, ids)
        feed.seconds = 600
        async with reopened(path, feed, enabled) as store:
            # Original timestamps would still be valid under default TTLs. Revisions changed.
            for ref in original:
                with pytest.raises(StaleReadError):
                    verify(store, [ref], feed)
            await local(store, feed, refreshed)
            feed.seconds = 601
            await local(store, feed, refreshed, SIX)
            history(store, original, ids)
            history(store, refreshed)
            assert feed.calls == list(SIX) * 2 and feed.admissions == 12

    asyncio.run(run())
