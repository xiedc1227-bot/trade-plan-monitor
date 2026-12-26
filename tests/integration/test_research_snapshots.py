"""End-to-end snapshot jobs with a real SQLite store and no external services."""

import asyncio
import json
import time
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from tests.integration.cache_market_fixture import daily_bar

from trade_plan_monitor.config import CacheConfiguration, ResearchConfiguration
from trade_plan_monitor.market_data.daily_data import admit_qfq_daily
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.research.job_store import SnapshotJobs
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import ResearchRepository, content_hash
from trade_plan_monitor.web.app import create_app

API = "/api/v1/research"
SYMBOL = "001234.SZ"
URL = "http://127.0.0.1:8765"
DAY = date(2026, 11, 2)


def payload(now, basis=Decimal("1")):
    days = tuple(
        DAY - timedelta(days=n)
        for n in reversed(range(100))
        if (DAY - timedelta(days=n)).weekday() < 5
    )
    calendar = []
    previous = DAY - timedelta(days=101)
    for offset in range(99, -1, -1):
        day = DAY - timedelta(days=offset)
        calendar.append(
            {
                "exchange": "SZSE",
                "cal_date": day.isoformat(),
                "is_open": day in days,
                "previous_trade_date": previous.isoformat(),
            }
        )
        if day in days:
            previous = day
    # A flat series has no RSI. Preserve the last two closes and the price bounds.
    raw = tuple(daily_bar(day, close=1019 if day == days[-3] else 1020) for day in days)
    factors = dict.fromkeys(days, Decimal("1"))
    factors[DAY] = basis
    series = admit_qfq_daily(
        raw_bars=raw,
        factors=factors,
        adjustment_as_of=DAY,
        quote_basis_factor=basis,
        provider="Tushare",
        session_dates=days,
        suspended_dates=(),
        cutoff=now,
    )
    return {
        "symbol": SYMBOL,
        "provider": "Tushare",
        "series": series.model_dump(mode="json"),
        "calendar": calendar,
        "identity": None,
        "raw": [bar.model_dump(mode="json") for bar in raw],
        "sessionDates": [day.isoformat() for day in days],
        "suspendedDates": [],
        "factors": {day.isoformat(): str(factors[day]) for day in days},
        "calendarThrough": now.date().isoformat(),
        "adjustmentAsOf": DAY.isoformat(),
        "cutoff": now.isoformat(),
        "quoteBasisFactor": str(basis),
    }


class Runtime:
    research_configuration = ResearchConfiguration(enabled=True)
    cache_configuration = CacheConfiguration(enabled=True)

    def __init__(self, sessions):
        self.research_sessions = sessions
        self.research_market_access = self
        self.instant = datetime(2026, 11, 2, 16, 30, tzinfo=SHANGHAI)
        self.calls = 0
        self.basis = Decimal("1")
        self.wait = False
        self.revoked = False

    async def start(self):
        return "READY"

    async def stop(self):
        pass

    def now(self):
        return self.instant

    def ensure_current(self):
        if self.revoked:
            from trade_plan_monitor.market_data.verified_history import ResearchMarketError

            raise ResearchMarketError("RESEARCH_GENERATION_CHANGED")

    ensure_local_current = ensure_current

    async def fetch(self, symbol):
        self.calls += 1
        if self.wait:
            await asyncio.Event().wait()
        return payload(self.instant, self.basis)


@pytest.fixture
def runtime(tmp_path):
    engine = create_sqlite_engine(tmp_path / "monitor.db")
    upgrade_database(engine)
    try:
        yield Runtime(create_session_factory(engine))
    finally:
        engine.dispose()


def client_for(runtime):
    return TestClient(create_app(runtime_factory=lambda: runtime), base_url=URL)


def submit(client, *, key=None, status=202, **fields):
    response = client.post(
        f"{API}/snapshots",
        json={"symbol": SYMBOL, **fields},
        headers={"Idempotency-Key": key or uuid4().hex},
    )
    assert response.status_code == status, response.text
    return response.json()


def wait_job(client, receipt):
    until = time.monotonic() + 12
    while time.monotonic() < until:
        response = client.get(f"{API}/jobs/{receipt['jobId']}")
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] not in {"QUEUED", "RUNNING"}:
            return job
        time.sleep(0.02)
    pytest.fail(f"Job did not settle: {job}")


def snapshot(client, job):
    assert job["status"] == "SUCCEEDED", job
    response = client.get(f"{API}/snapshots/{job['resultId']}")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["snapshotId"] == job["resultId"]
    assert data.pop("snapshotHash") == content_hash(data)
    return data


def test_default_off_rejects_mutations(runtime):
    runtime.research_configuration = ResearchConfiguration()
    with client_for(runtime) as client:
        submit(client, status=503, allowFetch=True)
    assert runtime.calls == 0


def test_local_missing_replay_conflict_and_public_errors(runtime):
    with client_for(runtime) as client:
        key = uuid4().hex
        response = client.post(f"{API}/snapshots", json={"symbol": SYMBOL})
        assert response.status_code == 422
        for invalid in [
            {"symbol": "001234.BJ"},
            {"allowFetch": "true"},
            {"costFen": 100},
            {"allow_fetch": True},
        ]:
            submit(client, status=422, **invalid)
        submit(
            client,
            status=422,
            supplement={
                "schemaVersion": "research-supplement-v1",
                "symbol": "600000.SH",
            },
        )
        receipt = submit(client, key=key)
        job = wait_job(client, receipt)
        assert job["status"] == "FAILED" and job["errorCode"] == "RESEARCH_HISTORY_MISSING"
        assert submit(client, key=key, allowFetch=False) == receipt
        submit(client, key=key, status=409, allowFetch=True)
        for resource in ["snapshots", "jobs"]:
            assert client.get(f"{API}/{resource}/{uuid4()}").status_code == 404
        assert runtime.calls == 0


def test_immutable_evidence_and_idempotency_survive_restart(runtime):
    data = Path(__file__).parents[1] / "fixtures/research/supplement.json"
    supplement = json.loads(data.read_text(encoding="utf8"))
    key = uuid4().hex
    with client_for(runtime) as client:
        receipt = submit(client, key=key, allowFetch=True, supplement=supplement)
        job = wait_job(client, receipt)
        original = snapshot(client, job)
        assert original["evidence"]["observations"] and original["levels"]
        assert original["tradeDate"] == DAY.isoformat()
        assert original["formulaVersion"] == "daily-ta-v2"
        assert original["symbol"] == SYMBOL
        assert original["sourceRevision"] == 1
        assert runtime.calls == 1
    runtime.instant += timedelta(minutes=30)
    with client_for(runtime) as client:
        assert submit(client, key=key, allowFetch=True, supplement=supplement) == receipt
        latest = snapshot(client, wait_job(client, submit(client)))
        assert latest["seriesHash"] == original["seriesHash"]
        assert latest["snapshotId"] != original["snapshotId"]
        assert latest["retrievedAt"] != original["retrievedAt"]
        assert snapshot(client, job) == original
        assert runtime.calls == 1
    with runtime.research_sessions() as session:
        assert session.scalar(select(func.count()).select_from(ResearchJob)) == 2
        assert session.scalar(select(func.count()).select_from(ResearchDocument)) == 2


def test_shutdown_does_not_repeat_an_interrupted_fetch(runtime):
    runtime.wait = True
    with client_for(runtime) as client:
        receipt = submit(client, allowFetch=True)
        until = time.monotonic() + 5
        while not runtime.calls and time.monotonic() < until:
            time.sleep(0.01)
        assert runtime.calls == 1
    with client_for(runtime) as client:
        assert wait_job(client, receipt)["status"] == "UNKNOWN"
        assert runtime.calls == 1


def test_revoked_generation_cannot_publish(runtime):
    runtime.revoked = True
    with client_for(runtime) as client:
        job = wait_job(client, submit(client, allowFetch=True))
        assert job["status"] == "FAILED"
        assert job["errorCode"] == "RESEARCH_GENERATION_CHANGED"
        assert wait_job(client, submit(client))["errorCode"] == "RESEARCH_HISTORY_MISSING"


def test_news_presence_survives_queue_and_affects_idempotency(runtime):
    supplement = {"schemaVersion": "research-supplement-v1", "symbol": SYMBOL}
    key = uuid4().hex
    with client_for(runtime) as client:
        receipt = submit(client, key=key, allowFetch=True, supplement=supplement)
        job = wait_job(client, receipt)
        original = snapshot(client, job)
        assert original["newsStatus"] == "not_configured"
        supplement["news"] = []
        submit(client, key=key, status=409, allowFetch=True, supplement=supplement)
        empty = snapshot(client, wait_job(client, submit(client, supplement=supplement)))
        assert empty["newsStatus"] == "no_matches"
        runtime.revoked = True
        assert wait_job(client, submit(client))["errorCode"] == "RESEARCH_GENERATION_CHANGED"
        assert snapshot(client, job) == original
        assert runtime.calls == 1


def test_disabled_import_fails_before_fetch(runtime):
    runtime.research_configuration = ResearchConfiguration(
        enabled=True, allow_supplement_import=False
    )
    with client_for(runtime) as client:
        submit(
            client,
            status=403,
            allowFetch=True,
            supplement={
                "symbol": SYMBOL,
                "schemaVersion": "research-supplement-v1",
            },
        )
        assert runtime.calls == 0


def test_capabilities_publish_the_supplement_import_switch(runtime):
    with client_for(runtime) as client:
        allowed = client.get(f"{API}/capabilities").json()
        assert allowed["enabled"] is True
        assert allowed["allowSupplementImport"] is True
    runtime.research_configuration = ResearchConfiguration(
        enabled=True, allow_supplement_import=False
    )
    with client_for(runtime) as client:
        denied = client.get(f"{API}/capabilities").json()
        assert denied["enabled"] is True
        assert denied["allowSupplementImport"] is False
        body = submit(
            client,
            status=403,
            supplement={"symbol": SYMBOL, "schemaVersion": "research-supplement-v1"},
        )
        assert body["error"]["code"] == "FORBIDDEN"
        assert [d["code"] for d in body["error"]["details"]] == ["RESEARCH_IMPORT_DISABLED"]
        # Ordinary preparation remains available when only import is switched off.
        job = wait_job(client, submit(client))
        assert job["errorCode"] == "RESEARCH_HISTORY_MISSING"
        assert runtime.calls == 0
    runtime.research_configuration = ResearchConfiguration()
    with client_for(runtime) as client:
        closed = client.get(f"{API}/capabilities").json()
        assert closed["enabled"] is False
        assert closed["allowSupplementImport"] is False


def test_recovery_outage_does_not_interrupt_monitor(runtime, monkeypatch, caplog):
    def broken(_self):
        raise SQLAlchemyError("private request text")

    monkeypatch.setattr(SnapshotJobs, "recover", broken)
    with client_for(runtime) as client:
        submit(client, status=503)
        assert client.get("/openapi.json").status_code == 200
    assert "private request text" not in caplog.text


def test_restart_unmarked_claim_and_retry_only_terminal_write(runtime, monkeypatch):
    store = SnapshotJobs(runtime.research_sessions)
    identifier = store.submit(uuid4().hex, uuid4().hex, {"symbol": SYMBOL, "allowFetch": False})
    assert store.claim().job_id == identifier
    original = SnapshotJobs.fail
    writes = []

    def retry(self, job_id, code):
        writes.append(job_id)
        if len(writes) == 1:
            raise SQLAlchemyError("busy")
        original(self, job_id, code)

    monkeypatch.setattr(SnapshotJobs, "fail", retry)
    with client_for(runtime) as client:
        job = wait_job(client, {"jobId": identifier})
        assert job["errorCode"] == "RESEARCH_HISTORY_MISSING"
        assert writes == [identifier, identifier]
        assert runtime.calls == 0


def test_corrupt_snapshot_is_not_served(runtime, monkeypatch):
    with client_for(runtime) as client:
        job = wait_job(client, submit(client, allowFetch=True))
        identifier = job["resultId"]
        monkeypatch.setattr(
            "trade_plan_monitor.state.research_repository.content_hash", lambda _: "0" * 64
        )
        assert client.get(f"{API}/snapshots/{identifier}").status_code == 503


def test_correction_rebuilds_without_fetch_and_retains_prior_snapshot(runtime):
    with client_for(runtime) as client:
        first = wait_job(client, submit(client, allowFetch=True))
        old = snapshot(client, first)
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(
                SYMBOL, factors={DAY - timedelta(days=4): Decimal("1.1")}
            )
        current = snapshot(client, wait_job(client, submit(client)))
        assert current["sourceRevision"] == old["sourceRevision"] + 1
        assert current["seriesHash"] != old["seriesHash"]
        assert current["indicators"]["MA20"] != old["indicators"]["MA20"]
        assert snapshot(client, first) == old
        assert runtime.calls == 1


def test_unverified_new_basis_requires_explicit_fresh_proof(runtime):
    with client_for(runtime) as client:
        first = wait_job(client, submit(client, allowFetch=True))
        old = snapshot(client, first)
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(SYMBOL, factors={DAY: Decimal("2")})
        blocked = wait_job(client, submit(client))
        assert blocked["status"] == "FAILED" and not blocked["resultId"]
        assert runtime.calls == 1

        runtime.instant += timedelta(minutes=1)
        runtime.basis = Decimal("2")
        refreshed = snapshot(client, wait_job(client, submit(client, allowFetch=True)))
        assert refreshed["sourceRevision"] == old["sourceRevision"] + 1
        assert refreshed["basisId"] != old["basisId"]
        assert runtime.calls == 2
        assert snapshot(client, first) == old


def test_change_after_calculation_rolls_back_document(runtime, monkeypatch):
    original = SnapshotJobs.complete

    def race(store, job_id, body, guard):
        with runtime.research_sessions.begin() as session:
            ResearchRepository(session).correct_inputs(
                SYMBOL, factors={DAY - timedelta(days=4): Decimal("1.1")}
            )
        return original(store, job_id, body, guard)

    monkeypatch.setattr(SnapshotJobs, "complete", race)
    with client_for(runtime) as client:
        job = wait_job(client, submit(client, allowFetch=True))
        assert job["errorCode"] == "RESEARCH_SOURCE_CHANGED"
        assert job["resultId"] is None
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ResearchDocument)) == 0


def test_calendar_change_while_waiting_for_commit_cannot_publish(runtime, monkeypatch):
    original = SnapshotJobs.complete

    def roll_day(store, job_id, body, guard):
        runtime.instant += timedelta(days=1)
        return original(store, job_id, body, guard)

    monkeypatch.setattr(SnapshotJobs, "complete", roll_day)
    with client_for(runtime) as client:
        job = wait_job(client, submit(client, allowFetch=True))
        assert job["errorCode"] == "RESEARCH_SOURCE_CHANGED"
        assert job["resultId"] is None
        with runtime.research_sessions() as session:
            assert session.scalar(select(func.count()).select_from(ResearchDocument)) == 0
