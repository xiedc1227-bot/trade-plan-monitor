"""Read both chart profiles from local SQLite, including immutable research history."""

import json
import socket
import tracemalloc
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, insert, select
from sqlalchemy.exc import SQLAlchemyError
from test_research_snapshots import (
    DAY,
    SYMBOL,
    URL,
    Runtime,
    client_for,
    payload,
    snapshot,
    submit,
    wait_job,
)

from trade_plan_monitor.cache import Namespace
from trade_plan_monitor.cache.memory import MemoryStore
from trade_plan_monitor.config import CacheConfiguration, ChartConfiguration, ResearchConfiguration
from trade_plan_monitor.market_data.models import MinuteBar
from trade_plan_monitor.market_data.series_store import SeriesStore
from trade_plan_monitor.market_data.sessions import expected_minute_ends
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.models import FiveMinuteBar
from trade_plan_monitor.state.repositories import MarketHistoryRepository
from trade_plan_monitor.state.research_models import ResearchJob
from trade_plan_monitor.state.research_repository import ResearchRepository
from trade_plan_monitor.web.app import create_app

CAPABILITIES = "/api/v1/charts/capabilities"
QUERY = {
    "startAt": "2026-08-01T00:00:00+08:00",
    "endAt": "2026-11-02T16:30:00+08:00",
    "interval": "DAILY",
}


@pytest.fixture
def runtime(tmp_path):
    engine = create_sqlite_engine(tmp_path / "charts.db")
    upgrade_database(engine)
    instance = Runtime(create_session_factory(engine))
    instance.chart_configuration = ChartConfiguration(enhanced_enabled=True)
    instance.research_configuration = ResearchConfiguration()
    try:
        yield instance
    finally:
        engine.dispose()


def read(client, symbol=SYMBOL, **params):
    return client.get(f"/api/v1/symbols/{symbol}/chart-series", params={**QUERY, **params})


def test_feature_off_and_missing_series_never_prepare(runtime):
    runtime.chart_configuration = ChartConfiguration()
    with client_for(runtime) as client:
        assert client.get(CAPABILITIES).json() == {"enhancedEnabled": False, "canPrepare": False}
        assert read(client).status_code == 503
    runtime.chart_configuration = ChartConfiguration(enhanced_enabled=True)
    with client_for(runtime) as client:
        assert client.get(CAPABILITIES).json() == {"enhancedEnabled": True, "canPrepare": False}
        empty = read(client).json()
        assert empty["items"] == [] and empty["seriesHash"] is None
        assert "NO_VERIFIED_DAILY" in {gap["code"] for gap in empty["gaps"]}
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ResearchJob)) == 0
    assert runtime.calls == 0


@pytest.mark.parametrize(
    "params",
    [
        {"interval": "WEEKLY"},
        {"symbol": "bad"},
        {"symbol": "001234.BJ"},
        {"startAt": QUERY["endAt"].replace("16:", "17:")},
        {"startAt": "2026-11-01T10:00:00Z"},
        {"snapshotId": "not-an-id"},
        {"snapshotId": str(uuid4()), "interval": "FIVE_MINUTES"},
        {"allowFetch": "true"},
    ],
)
def test_invalid_range_identity_or_unsupported_query(runtime, params):
    with client_for(runtime) as client:
        assert read(client, **params).status_code == 422
        assert runtime.calls == 0


@pytest.mark.parametrize("cache_enabled", [True, False])
def test_pinned_chart_survives_correction_and_research_shutdown(runtime, cache_enabled):
    runtime.cache_configuration = CacheConfiguration(enabled=cache_enabled)
    runtime.research_configuration = ResearchConfiguration(enabled=True)
    with client_for(runtime) as client:
        assert client.get(CAPABILITIES).json()["canPrepare"]
        old = snapshot(client, wait_job(client, submit(client, allowFetch=True)))
        params = {"snapshotId": old["snapshotId"]}
        assert read(client, "600000.SH", **params).status_code == 404
        assert read(client, snapshotId=str(uuid4())).status_code == 404
        fixed = read(client, **params).json()
        current = read(client).json()
        assert fixed["items"] == current["items"]
        assert fixed["seriesHash"] == old["seriesHash"]
        assert fixed["basisId"] == old["basisId"]
        assert fixed["formulaVersion"] == old["formulaVersion"] == "daily-ta-v2"
        last = fixed["items"][-1]
        assert last["time"] == old["asOf"]
        assert last["indicators"]["MA20"] == old["indicators"]["MA20"]
        assert Decimal(last["closeYuan"]) == Decimal("10.20")
        assert read(client, startAt=last["time"]).json()["items"] == [last]
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(
                SYMBOL, factors={DAY - timedelta(days=4): Decimal("1.1")}
            )
        dirty = read(client).json()
        assert not dirty["items"]
        assert "SERIES_REFRESH_PENDING" in {gap["code"] for gap in dirty["gaps"]}
        assert read(client, **params).json() == fixed
        new = snapshot(client, wait_job(client, submit(client)))
        assert new["seriesHash"] != old["seriesHash"]
    runtime.research_configuration = ResearchConfiguration()
    with client_for(runtime) as client:
        assert not client.get(CAPABILITIES).json()["canPrepare"]
        assert read(client, **params).json() == fixed
        changed = read(client).json()
        assert changed["seriesHash"] == new["seriesHash"]
        assert changed["items"][-1]["indicators"]["MA20"] != last["indicators"]["MA20"]
    assert runtime.calls == 1


@pytest.mark.parametrize("version", [1, 2])
def test_both_profiles_keep_one_minute_raw_and_show_gaps(runtime, version):
    class Reader:
        monitor_contract_version = 2

    with runtime.research_sessions.begin() as session:
        times = expected_minute_ends(DAY, is_open=True)
        MarketHistoryRepository(session).upsert_minutes(
            [
                MinuteBar(
                    symbol=SYMBOL,
                    bar_end=stamp,
                    open_fen=1001,
                    close_fen=1002,
                    high_fen=1010,
                    low_fen=998,
                    volume_shares=1234,
                    amount_yuan=Decimal("12345"),
                    received_at=stamp,
                )
                for stamp in (times[0], times[2])
            ]
        )
    app = create_app(
        runtime_factory=lambda: runtime, read_service=Reader(), monitor_contract_version=version
    )
    with TestClient(app, base_url=URL) as client:
        data = read(client, interval="ONE_MINUTE").json()
        assert data["basisId"] == "RAW" and data["formulaVersion"] is None
        assert [item["time"] for item in data["items"]] == [
            times[0].isoformat(),
            times[2].isoformat(),
        ]
        candle = data["items"][0]
        assert [candle[x + "Yuan"] for x in ("open", "close", "low", "high")] == [
            "10.01",
            "10.02",
            "9.98",
            "10.1",
        ]
        assert candle["volumeShares"] == 1234 and candle["indicators"] == {}
        assert "MISSING_BAR" in {g["code"] for g in data["gaps"]}
    assert runtime.calls == 0


def test_full_warmup_limit_after_formula_filter(runtime):
    first = date(2025, 1, 1)
    stamps = []
    for n in range(300):
        stamps.extend(expected_minute_ends(first + timedelta(days=n), is_open=True)[4::5])
    rows = [
        dict(
            symbol=SYMBOL,
            bar_end=stamp.isoformat(),
            formula_version="ta-v1",
            open_fen=1001,
            close_fen=1002,
            high_fen=1010,
            low_fen=998,
            volume_shares=1234,
            amount_yuan="12345",
        )
        for stamp in stamps[:10001]
    ]
    with runtime.research_sessions.begin() as session:
        session.execute(
            insert(FiveMinuteBar),
            [
                *rows,
                {**rows[9999], "formula_version": "obsolete", "close_fen": 1004},
            ],
        )
    with client_for(runtime) as client:
        params = dict(interval="FIVE_MINUTES", startAt=stamps[9999].isoformat())
        accepted = read(client, endAt=stamps[9999].isoformat(), **params)
        assert accepted.status_code == 200, accepted.text[:300]
        body = accepted.json()
        assert body["formulaVersion"] == "ta-v1" and len(body["items"]) == 1
        assert body["items"][0]["closeYuan"] == "10.02"
        assert Decimal(body["items"][0]["indicators"]["MA200"]) == Decimal("10.02")
        denied = read(client, endAt=stamps[10000].isoformat(), **params)
        assert denied.status_code == 422
        assert denied.json()["error"]["details"][0]["code"] == "CHART_WINDOW_TOO_LARGE"
    assert runtime.calls == 0


def test_chart_cache_measurement_and_authority(runtime):
    """V15. Count SQLite revision reads separately from full body and formula loads."""
    sessions = runtime.research_sessions
    SeriesStore(sessions).publish(SYMBOL, 0, payload(runtime.instant))
    with sessions() as session:
        engine = session.get_bind()
    report = []
    hashes = set()
    for enabled in (False, True):
        runtime.cache_configuration = CacheConfiguration(enabled=enabled)
        checks = 0
        durations = []

        def count_head(_conn, _cursor, statement, *_args):
            nonlocal checks
            if "FROM market_series_heads" in statement:
                checks += 1

        with (
            client_for(runtime) as client,
            patch.object(
                socket.socket, "connect", side_effect=AssertionError("unexpected network")
            ),
        ):
            manager = client.app.state.cache_manager
            event.listen(engine, "before_cursor_execute", count_head)
            tracemalloc.start()
            try:
                for _ in range(20):
                    start = perf_counter_ns()
                    response = read(client)
                    durations.append((perf_counter_ns() - start) / 1_000_000)
                    assert response.status_code == 200
                    hashes.add(sha256(response.content).hexdigest())
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
                event.remove(engine, "before_cursor_execute", count_head)
            series = manager.stats(Namespace.SERIES)
            indicators = manager.stats(Namespace.INDICATORS)
            assert series.loads == indicators.loads == (1 if enabled else 20)
            assert checks >= 40 and runtime.calls == 0
            report.append(
                {
                    "enabled": enabled,
                    "checks": checks,
                    "series": series.loads,
                    "indicators": indicators.loads,
                    "p95_ms": round(sorted(durations)[18], 3),
                    "peak_bytes": peak,
                    "provider_calls": runtime.calls,
                }
            )
    assert len(hashes) == 1
    print(json.dumps({"chart": report, "sha256": hashes.pop()}))


def test_broken_memory_falls_back_but_missing_sqlite_authority_blocks(runtime, monkeypatch):
    SeriesStore(runtime.research_sessions).publish(SYMBOL, 0, payload(runtime.instant))
    with client_for(runtime) as client:
        original = read(client)
        assert original.status_code == 200
        with patch.object(MemoryStore, "read", side_effect=RuntimeError("memory error")):
            assert read(client).json() == original.json()

        def unavailable(*args):
            raise SQLAlchemyError("private connection data")

        monkeypatch.setattr("trade_plan_monitor.market_data.series_store.is_current", unavailable)
        denied = read(client)
        assert denied.status_code == 503
        assert "private connection data" not in denied.text and "items" not in denied.json()
        assert runtime.calls == 0


def test_production_empty_database_prepares_only_when_explicitly_authorized(tmp_path, monkeypatch):
    from test_research_market_access import research_composition

    live, sdk, _ = research_composition(tmp_path, monkeypatch)
    config = tmp_path / "config/app.yaml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write("charts:\n  enhanced_enabled: true\n")
    with client_for(live) as client:
        sdk.calls.clear()
        assert client.get(CAPABILITIES).json() == {"enhancedEnabled": True, "canPrepare": True}
        assert read(client).json()["items"] == []
        assert sdk.calls == []
        stored = snapshot(client, wait_job(client, submit(client, allowFetch=True)))
        sdk.calls.clear()
        result = read(client, snapshotId=stored["snapshotId"]).json()
        assert result["items"][-1]["time"] == stored["asOf"]
        assert result["seriesHash"] == stored["seriesHash"]
        assert sdk.calls == []


def chart_reference_for_browser(instance):
    """Same local calculation consumed by the legacy stock detail Playwright test."""
    symbol = "003043.SZ"
    rows = []
    for n in range(8):
        day = date(2026, 8, 17) + timedelta(days=n)
        for stamp in expected_minute_ends(day, is_open=True)[4::5]:
            if stamp.isoformat() > "2026-08-24T10:05:00+08:00":
                break
            price = 1000 + len(rows) % 37
            rows.append(
                dict(
                    symbol=symbol,
                    bar_end=stamp.isoformat(),
                    formula_version="ta-v1",
                    open_fen=price,
                    close_fen=price + 2,
                    high_fen=price + 7,
                    low_fen=price - 3,
                    volume_shares=2000 + len(rows),
                    amount_yuan="23000",
                )
            )
    with instance.research_sessions.begin() as session:
        session.execute(insert(FiveMinuteBar), rows)
    with client_for(instance) as client:
        response = read(
            client,
            symbol,
            interval="FIVE_MINUTES",
            startAt="2026-08-24T00:00:00.000000+08:00",
            endAt="2026-08-24T10:05:05.000000+08:00",
        )
        assert response.status_code == 200
        return response.json()


def test_browser_fixture_matches_actual_chart_api(runtime):
    path = Path(__file__).parents[2] / "web/tests/fixtures/chartSeries.json"
    body = chart_reference_for_browser(runtime)
    assert body == json.loads(path.read_text(encoding="utf-8"))
    assert len(body["items"]) == 7
    assert all(v is not None for v in body["items"][-1]["indicators"].values())
    assert runtime.calls == 0
