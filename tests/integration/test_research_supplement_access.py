"""Production v2 snapshot requests with only the Tushare SDK replaced."""

import json
from datetime import date, timedelta
from functools import partial

import pandas as pd
import pytest
import test_production_certification_gate as fixture
from fastapi.testclient import TestClient
from test_research_market_access import research_composition
from test_research_snapshots import API, SYMBOL, URL, snapshot, submit, wait_job

from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.research.providers import SOURCES, queries
from trade_plan_monitor.runtime.request_control import RequestPriority, TushareOperation
from trade_plan_monitor.web.app import create_app

DAY = date(2026, 9, 7)
BARS = ["trade_cal", "daily", "adj_factor"]
ROW = {
    "stock_basic": {
        "name": "当前简称",
        "exchange": "SZSE",
        "market": "主板",
        "list_status": "L",
        "list_date": "20081201",
        "curr_type": "CNY",
    },
    "namechange": {
        "name": "示例股份",
        "start_date": "20260101",
        "end_date": None,
        "ann_date": "20251230",
    },
    "daily_basic": {"trade_date": "20260904", "total_mv": 100000, "pe": 12, "pb": 2},
    "fina_indicator": {
        "ann_date": "20260827",
        "end_date": "20260630",
        "or_yoy": 12.5,
        "roe": 9,
        "current_ratio": 2,
    },
    "income": {
        "ann_date": "20260827",
        "f_ann_date": "20260828",
        "end_date": "20260630",
        "report_type": "1",
        "comp_type": "1",
        "revenue": 1000,
        "n_income": 180,
    },
    "anns_d": {
        "ann_date": "20260907",
        "rec_time": "2026-09-07 14:35:00",
        "title": "示例股份的公告",
    },
}


def _production(
    tmp_path, monkeypatch, *, sources=SOURCES, enabled=True, certified=True, override=None
):
    monkeypatch.setattr(
        fixture,
        "create_monitor_composition",
        partial(fixture.create_monitor_composition, monitor_contract_version=2),
    )
    live, sdk, _ = research_composition(tmp_path, monkeypatch, stock_certification=certified)
    with (tmp_path / "config/app.yaml").open("a", encoding="utf-8") as config:
        config.write(
            f"  auto_fetch_company_data: {str(enabled).lower()}\n"
            f"  tushare_supplements: {json.dumps(sources)}\n"
            "  supplement_scope: account-v1\n"
        )

    def handle(source, **kwargs):
        sdk.calls.append((source, dict(kwargs)))
        if override and source in override:
            value = override[source]
            if isinstance(value, Exception):
                raise value
            return value
        return pd.DataFrame([{"ts_code": SYMBOL, **ROW[source]}])

    for name in SOURCES:
        monkeypatch.setattr(sdk, name, partial(handle, name))

    app = create_app(
        runtime_factory=lambda: live, read_service=live.read_service, monitor_contract_version=2
    )
    client = TestClient(app, base_url=URL, headers={"X-Monitor-Contract-Version": "2"})
    return client, live, sdk


def _prepare(client, *, fetch=True, **kwargs):
    return snapshot(client, wait_job(client, submit(client, allowFetch=fetch, **kwargs)))


def _manual():
    return {
        "schemaVersion": "research-supplement-v1",
        "symbol": SYMBOL,
        "company": {
            "name": "人工资料",
            "board": "深市主板",
            "source": "fixture",
            "asOf": "2026-09-04",
        },
    }


def test_explicit_grants_and_background_priority_on_a_warm_day(tmp_path, monkeypatch):
    client, live, sdk = _production(tmp_path, monkeypatch)
    with client:
        sdk.calls.clear()
        local = wait_job(client, submit(client, allowFetch=False))
        assert local["status"] == "FAILED" and not sdk.calls
        first = _prepare(client, supplement=_manual())
        assert [name for name, _ in sdk.calls] == BARS
        assert first["identity"]["name"] == "人工资料"
        sdk.calls.clear()
        missing = _prepare(client, fetch=False)
        assert not sdk.calls
        assert {
            d["field"] for d in missing["diagnostics"] if d["code"] == "SUPPLEMENT_MISSING"
        } == set(SOURCES)

        seen = []
        controller = live.research_market_access.controller
        execute = controller.execute

        async def record(_self, operation, call, **kw):
            seen.append((operation, kw["priority"]))
            return await execute(operation, call, **kw)

        monkeypatch.setattr(type(controller), "execute", record)
        result = _prepare(client)
        assert sdk.calls == [(s, queries(s, SYMBOL, DAY)[s]) for s in SOURCES]
        assert seen == [(TushareOperation(s), RequestPriority.BACKGROUND) for s in SOURCES]
        assert result["seriesHash"] == first["seriesHash"]
        assert result["identity"]["name"] == "示例股份"
        values = {r["metric"]: r["value"] for r in result["financials"]}
        assert values["market_cap"] == "1000000000"
        assert values["revenue_growth"] == "12.5" and values["profit_margin"] == "18"
        assert result["newsStatus"] == "headline_only"
        refs = result["evidence"]["collection"]["supplementSources"]
        assert {r["source"] for r in refs} == set(SOURCES)
        sdk.calls.clear()
        for allowed in (False, True):
            cached = _prepare(client, fetch=allowed)
            assert cached["evidence"]["collection"]["supplementSources"] == refs
            assert cached["financials"] == result["financials"] and not sdk.calls


@pytest.mark.parametrize("total", [100, 101, 102])
def test_repeated_vendor_rows_across_the_combined_limit(tmp_path, monkeypatch, total):
    sources = ("daily_basic", "fina_indicator")
    market = {
        **ROW["daily_basic"],
        "pe": 12 if total > 100 else None,
        "pb": 2 if total > 101 else None,
    }
    repeated = [{"ts_code": SYMBOL, **ROW["fina_indicator"]}] * 33  # 99 mapped metrics
    client, _, sdk = _production(
        tmp_path,
        monkeypatch,
        sources=sources,
        override={
            "daily_basic": pd.DataFrame([{"ts_code": SYMBOL, **market}]),
            "fina_indicator": pd.DataFrame(repeated),
        },
    )
    expected = {
        "market_cap": "1000000000",
        "revenue_growth": "12.5",
        "roe": "9",
        "current_ratio": "2",
        **({"pe_ratio": "12"} if total > 100 else {}),
        **({"pb_ratio": "2"} if total > 101 else {}),
    }
    with client:
        result = _prepare(client)
        assert len(result["financials"]) == len(expected)
        # Vendor frames may widen integers to floats, so compare numerically.
        assert {r["metric"]: float(r["value"]) for r in result["financials"]} == {
            metric: float(value) for metric, value in expected.items()
        }
        duplicated = any(d["code"] == "DUPLICATE" for d in result["diagnostics"])
        assert duplicated == (total == 100)
        refs = result["evidence"]["collection"]["supplementSources"]
        assert {r["source"] for r in refs} == set(sources)
        sdk.calls.clear()
        cached = _prepare(client, fetch=False)
        assert cached["financials"] == result["financials"]
        assert cached["evidence"]["collection"]["supplementSources"] == refs
        assert client.get(f"{API}/snapshots/{result['snapshotId']}").status_code == 200
        assert not sdk.calls


@pytest.mark.parametrize(
    "enabled,sources", [(False, SOURCES), (True, ()), (True, ("daily_basic",))]
)
def test_explicit_market_permission_never_implies_other_grants(
    tmp_path, monkeypatch, enabled, sources
):
    client, live, sdk = _production(tmp_path, monkeypatch, enabled=enabled, sources=sources)
    with client:
        sdk.calls.clear()
        result = _prepare(client)
        with pytest.raises(ResearchMarketError, match="SUPPLEMENT_BLOCKED_PERMISSION"):
            client.portal.call(live.research_market_access.fetch_supplement, "anns_d", SYMBOL, DAY)
        assert [name for name, _ in sdk.calls] == BARS + (list(sources) if enabled else [])
        assert result["newsStatus"] == "not_configured"


def test_missing_stock_certificate_prevents_every_sdk_call(tmp_path, monkeypatch):
    client, _, sdk = _production(tmp_path, monkeypatch, certified=False)
    with client:
        sdk.calls.clear()
        failed = wait_job(client, submit(client, allowFetch=True))
        assert failed["errorCode"] == "STOCK_SEMANTICS_UNAVAILABLE"
        assert not sdk.calls


def test_denied_endpoint_isolated_from_quotes_and_manual_fallback(tmp_path, monkeypatch, caplog):
    sources = ("anns_d", "daily_basic")
    client, live, sdk = _production(
        tmp_path,
        monkeypatch,
        sources=sources,
        override={"anns_d": RuntimeError("permission denied private-fixture")},
    )
    with client:
        sdk.calls.clear()
        result = _prepare(client)
        assert [name for name, _ in sdk.calls] == BARS + list(sources)
        assert result["newsStatus"] == "fetch_failed"
        assert {"field": "anns_d", "code": "SUPPLEMENT_DENIED"} in result["diagnostics"]
        assert len(result["financials"]) == 3
        assert "private-fixture" not in str(result) + caplog.text
        access = live.research_market_access
        assert access.controller.is_permission_blocked(TushareOperation.ANNS_D)
        assert not access.controller.is_permission_blocked(TushareOperation.DAILY_BASIC)
        sdk.calls.clear()
        assert _prepare(client)["newsStatus"] == "fetch_failed"
        fallback = _prepare(client, supplement=_manual())
        assert fallback["identity"]["name"] == "人工资料" and not sdk.calls
        assert client.get(f"{API}/snapshots/{result['snapshotId']}").status_code == 200
        assert not sdk.calls
        # Prove the independent market-data authority still admits a real SDK round trip.
        series = client.portal.call(access.fetch, SYMBOL)
        assert series["adjustmentAsOf"] == DAY.isoformat()
        assert [name for name, _ in sdk.calls] == BARS


def test_only_explicit_fetch_can_recheck_after_permission_deadline(tmp_path, monkeypatch):
    override = {"anns_d": RuntimeError("permission denied")}
    client, live, sdk = _production(tmp_path, monkeypatch, sources=("anns_d",), override=override)
    operation = TushareOperation.ANNS_D
    with client:
        assert _prepare(client)["newsStatus"] == "fetch_failed"
        controller = live.research_market_access.controller
        due = controller.permission_retry_at(operation)
        assert due > sdk.clock.now()
        rechecks = []
        recheck = controller.recheck_permission

        async def record(_self, op, call, **kw):
            rechecks.append((op, kw["priority"]))
            return await recheck(op, call, **kw)

        monkeypatch.setattr(type(controller), "recheck_permission", record)
        override.clear()
        sdk.calls.clear()
        sdk.clock.current = due - timedelta(seconds=1)
        assert _prepare(client)["newsStatus"] == "fetch_failed"
        sdk.clock.current = due
        assert _prepare(client, fetch=False)["newsStatus"] == "fetch_failed"
        assert not sdk.calls and not rechecks
        assert controller.is_permission_blocked(operation)
        assert _prepare(client)["newsStatus"] == "headline_only"
        assert rechecks == [(operation, RequestPriority.BACKGROUND)]
        assert sdk.calls == [("anns_d", queries("anns_d", SYMBOL, DAY)["anns_d"])]
        assert not controller.is_permission_blocked(operation)
        assert controller.permission_retry_at(operation) is None


@pytest.mark.parametrize("failed", [True, False])
def test_no_matching_announcements_and_vendor_failures_are_distinct(tmp_path, monkeypatch, failed):
    reply = RuntimeError("unavailable private-fixture") if failed else pd.DataFrame()
    client, _, sdk = _production(
        tmp_path, monkeypatch, sources=("anns_d",), override={"anns_d": reply}
    )
    with client:
        sdk.calls.clear()
        result = _prepare(client)
        assert [name for name, _ in sdk.calls] == BARS + ["anns_d"]
        assert result["newsStatus"] == ("fetch_failed" if failed else "no_matches")
        assert (
            {"field": "anns_d", "code": "SUPPLEMENT_FETCH_FAILED"} in result["diagnostics"]
        ) == failed
        assert "private-fixture" not in str(result)
