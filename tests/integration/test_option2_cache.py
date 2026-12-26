"""M5-03. Replay the same real HTTP resources across cold, hot and corrected SQLite reads."""

import json
import socket
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from functools import partial
from hashlib import sha256
from threading import Barrier, Event
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest
from research_proposal_fixture import (
    OfflineModel,
    configure,
    confirm,
    pending,
    read,
    submit_proposal,
    transfer,
)
from research_report_fixture import report_client
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from test_chart_series import read as chart
from test_research_snapshots import API, DAY, SYMBOL, snapshot, submit, wait_job
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.cache import Namespace
from trade_plan_monitor.cache.memory import MemoryStore
from trade_plan_monitor.config import CacheConfiguration, ChartConfiguration
from trade_plan_monitor.market_data.tushare import TushareMarketDataProvider
from trade_plan_monitor.research.imports import ProposalImports
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline
from trade_plan_monitor.runtime.recovery import RecoveryAdmissionChangedError
from trade_plan_monitor.state.research_models import MarketSeriesHead
from trade_plan_monitor.state.research_repository import ResearchRepository
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork


@pytest.fixture
def history(runtime, tmp_path):
    runtime.chart_configuration = ChartConfiguration(enhanced_enabled=True)
    model = OfflineModel()
    path = configure(runtime, tmp_path)
    with report_client(runtime, path, model) as client:
        plan = pending(client)
        job = wait_job(client, submit_proposal(client, confirm(client, plan)))
        proposal = read(client, job)
        assert proposal["importable"]
        assert len(model.calls) == runtime.calls == 1

    def reopen():
        return report_client(runtime, path, model)

    return reopen, proposal


def _readers(client, proposal):
    return {
        "chart": lambda: chart(client),
        "report": lambda: client.get(f"{API}/reports/{proposal['reportId']}"),
        "proposal": lambda: client.get(f"{API}/proposals/{proposal['proposalId']}"),
    }


def _measure(client, engine, kind, fetch):
    """Count loads of the requested resource only. Dependent authority stays uncached."""
    cache = client.app.state.cache_manager
    namespace = Namespace.SERIES if kind == "chart" else Namespace.DOCUMENT
    before = cache.stats(namespace).loads
    indicators = cache.stats(Namespace.INDICATORS).loads
    checks = 0

    def count_revision(_conn, _cursor, statement, *_args):
        nonlocal checks
        if kind == "chart":
            checks += int("FROM market_series_heads" in statement)
        else:
            checks += int(statement.startswith("SELECT research_documents.content_hash"))

    durations, hashes = [], set()
    event.listen(engine, "before_cursor_execute", count_revision)
    tracing = tracemalloc.is_tracing()
    if not tracing:
        tracemalloc.start()
    try:
        baseline = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        for _ in range(20):
            start = perf_counter_ns()
            response = fetch()
            durations.append((perf_counter_ns() - start) / 1_000_000)
            assert response.status_code == 200, response.text
            hashes.add(sha256(response.content).hexdigest())
        peak = tracemalloc.get_traced_memory()[1] - baseline
    finally:
        if not tracing:
            tracemalloc.stop()
        event.remove(engine, "before_cursor_execute", count_revision)
    loads = cache.stats(namespace).loads - before
    assert len(hashes) == 1 and checks >= 40
    assert loads == (1 if cache.enabled else 20)
    if kind == "chart":
        assert cache.stats(Namespace.INDICATORS).loads - indicators == loads
    if kind == "proposal":
        assert response.json()["importable"]
    return {
        "resource": kind,
        "cache": cache.enabled,
        "reads": 20,
        "loads": loads,
        "checks": checks,
        "sha256": hashes.pop(),
        "cold_ms": round(durations[0], 3),
        "p95_ms": round(sorted(durations)[18], 3),
        "peak_bytes": peak,
    }


def test_same_chart_report_and_proposal_bodies_off_and_on(runtime, history):
    reopen, proposal = history
    with runtime.research_sessions() as session:
        engine = session.get_bind()
    results = []
    for enabled in (False, True):
        runtime.cache_configuration = CacheConfiguration(enabled=enabled)
        with (
            reopen() as client,
            patch.object(socket.socket, "connect", side_effect=AssertionError) as connect,
            patch.object(OfflineModel, "__call__", side_effect=AssertionError) as model,
        ):
            results.append(
                [
                    _measure(client, engine, kind, fetch)
                    for kind, fetch in _readers(client, proposal).items()
                ]
            )
            assert connect.call_count == model.call_count == 0
            assert runtime.calls == 1
    for cold, hot in zip(*results, strict=True):
        assert cold["sha256"] == hot["sha256"]
    print(json.dumps({"external": 0, "measurements": results}))


@pytest.mark.parametrize("kind", ["chart", "report", "proposal"])
def test_ten_parallel_cold_reads_share_one_load_and_recover_memory_fault(history, kind):
    reopen, proposal = history
    namespace = Namespace.SERIES if kind == "chart" else Namespace.DOCUMENT
    with reopen() as client:
        fetch = _readers(client, proposal)[kind]
        barrier = Barrier(10)

        def concurrent(_):
            barrier.wait(timeout=10)
            response = fetch()
            assert response.status_code == 200
            return response.content

        with ThreadPoolExecutor(max_workers=10) as pool:
            bodies = set(pool.map(concurrent, range(10)))
        assert len(bodies) == 1
        cache = client.app.state.cache_manager
        assert cache.stats(namespace).loads == 1
        with patch.object(MemoryStore, "read", side_effect=RuntimeError("failed L1")):
            assert fetch().content in bodies
        assert cache.stats(namespace).loads == 2
        assert fetch().content in bodies
        assert cache.stats(namespace).loads == 3


def test_cached_proposal_does_not_authorize_transfer_during_sqlite_fault(history):
    reopen, proposal = history
    with reopen() as client:
        fetch = _readers(client, proposal)["proposal"]
        assert fetch().json() == proposal
        with patch.object(ProposalImports, "revision", side_effect=SQLAlchemyError("private")):
            unavailable = fetch()
            assert unavailable.status_code == 503 and "private" not in unavailable.text
        with patch.object(ProposalImports, "_verify", side_effect=SQLAlchemyError("private")):
            assert fetch().status_code == 503
            transfer(client, proposal, status=503)
        assert fetch().json() == proposal


@pytest.mark.parametrize("enabled", [False, True])
def test_delayed_proposal_cannot_revive_dirty_or_revised_inputs(runtime, history, enabled):
    reopen, proposal = history
    runtime.cache_configuration = CacheConfiguration(enabled=enabled)
    with reopen() as client:
        readers = _readers(client, proposal)
        report = readers["report"]().json()
        original = readers["chart"]().json()
        assert proposal["seriesHash"] == original["seriesHash"] == report["seriesHash"]
        correction = {DAY - timedelta(days=4): Decimal("1.1")}
        with runtime.research_sessions() as session:
            ResearchRepository(session).correct_inputs(SYMBOL, factors=correction)
            session.rollback()
        assert readers["chart"]().json() == original
        entered, release = Event(), Event()
        load = ProposalImports.document

        def delayed(*args):
            body = load(*args)
            entered.set()
            assert release.wait(timeout=10)
            return body

        with (
            patch.object(ProposalImports, "document", delayed),
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            pending_read = pool.submit(readers["proposal"])
            try:
                assert entered.wait(timeout=10)
                with runtime.research_sessions.begin() as session:
                    ResearchRepository(session).correct_inputs(SYMBOL, factors=correction)
            finally:
                release.set()
            late = pending_read.result(timeout=10).json()
        assert not late["importable"] and late["sectionA"] == proposal["sectionA"]
        assert "RESEARCH_INPUT_CHANGED" in late["reasonCodes"]
        transfer(client, proposal, status=409)
        dirty = readers["chart"]().json()
        assert not dirty["items"] and "SERIES_REFRESH_PENDING" in {g["code"] for g in dirty["gaps"]}
        new = snapshot(client, wait_job(client, submit(client)))
        assert new["seriesHash"] != original["seriesHash"]
        current = readers["chart"]().json()
        assert len(current["items"]) == len(original["items"])
        assert current["items"][-1]["time"] == original["items"][-1]["time"]
        assert (
            current["items"][-1]["indicators"]["MA20"]
            != original["items"][-1]["indicators"]["MA20"]
        )
        assert readers["report"]().json() == report
        assert readers["proposal"]().json() == late
        assert chart(client, snapshotId=report["snapshotId"]).json()["items"] == original["items"]

    with reopen() as restarted:
        readers = _readers(restarted, proposal)
        assert readers["chart"]().json() == current
        assert readers["report"]().json() == report
        assert readers["proposal"]().json() == late
        transfer(restarted, proposal, status=409)
    assert runtime.calls == 1


OBSERVED = tuple(DAY - timedelta(days=n) for n in (5, 4, 3))


class FactorSDK:
    """Only the SDK response is simulated; normalization stays in the real adapter."""

    factors = ("1", "1", "1")

    def __init__(self):
        self.calls = 0

    def adj_factor(self, **kwargs):
        self.calls += 1
        assert kwargs["ts_code"] == SYMBOL
        return pd.DataFrame(
            [
                {"ts_code": SYMBOL, "trade_date": day.strftime("%Y%m%d"), "adj_factor": value}
                for day, value in zip(OBSERVED, self.factors, strict=True)
            ]
        )


def _production_observer(runtime, current=lambda: True):
    """Real Tushare adapter wired to the production pipeline's factor observer."""
    sdk = FactorSDK()
    owner = SimpleNamespace(
        _decision_commit_current=current,
        _work=lambda: SqlAlchemyUnitOfWork(runtime.research_sessions),
    )
    provider = TushareMarketDataProvider(
        sdk,
        now=runtime.now,
        is_open_on=lambda _: True,
        adjustment_observer=partial(
            ProductionMonitorPipeline._accept_suspension_factors, owner
        ),
    )

    def observe(*factors):
        sdk.factors = factors
        return provider.daily_adjustment_factors(SYMBOL, OBSERVED[0], OBSERVED[-1])

    return observe, sdk


def _head(runtime):
    with runtime.research_sessions() as session:
        head = session.get(MarketSeriesHead, (SYMBOL, "DAILY", "Tushare"))
        return head.source_revision, head.published_revision, head.dirty, head.series_hash


@pytest.mark.parametrize("enabled", [False, True])
def test_production_factor_observation_invalidates_research_series(runtime, history, enabled):
    """F04: a verified [1,1,1] -> [1,2,1] receipt must fence the published series."""
    reopen, proposal = history
    runtime.cache_configuration = CacheConfiguration(enabled=enabled)
    with reopen() as client:
        readers = _readers(client, proposal)
        report = readers["report"]().json()
        original = readers["chart"]().json()
        published = _head(runtime)
        assert published[2] is False and published[0] == published[1]

        # Same values, differently scaled, are not a change and take no revision.
        observe, sdk = _production_observer(runtime)
        factors, _ = observe("1.000", "1", "1.0")
        assert set(factors.values()) == {Decimal("1")}
        assert _head(runtime) == published
        assert readers["chart"]().json() == original
        assert readers["proposal"]().json()["importable"]

        # A source fence lost before commit rolls the staged invalidation back.
        answers = iter((True, False))
        stale, _ = _production_observer(runtime, current=lambda: next(answers))
        with pytest.raises(RecoveryAdmissionChangedError):
            stale("1", "2", "1")
        assert _head(runtime) == published
        assert readers["chart"]().json() == original

        # The verified change is staged in the observer's own write transaction.
        factors, _ = observe("1", "2", "1")
        assert factors[OBSERVED[1]] == Decimal("2") and sdk.calls == 2
        revision, current_revision, dirty, digest = _head(runtime)
        assert dirty and revision == published[0] + 1
        assert current_revision == published[1] and digest == published[3]

        # Rebuild pending: no current chart and the old proposal cannot be carried over.
        dirty_chart = readers["chart"]().json()
        assert not dirty_chart["items"]
        assert "SERIES_REFRESH_PENDING" in {gap["code"] for gap in dirty_chart["gaps"]}
        late = readers["proposal"]().json()
        assert not late["importable"] and late["sectionA"] == proposal["sectionA"]
        assert "RESEARCH_INPUT_CHANGED" in late["reasonCodes"]
        transfer(client, proposal, status=409)

        # Repeating the same receipt while dirty does not advance the revision again.
        observe("1", "2", "1")
        assert _head(runtime)[0] == revision

        # Local rebuild from the corrected factors, without another market fetch.
        new = snapshot(client, wait_job(client, submit(client)))
        assert new["seriesHash"] != original["seriesHash"]
        assert new["sourceRevision"] == revision
        current = readers["chart"]().json()
        assert len(current["items"]) == len(original["items"])
        assert current["items"][-1]["time"] == original["items"][-1]["time"]
        assert (
            current["items"][-1]["indicators"]["MA20"]
            != original["items"][-1]["indicators"]["MA20"]
        )
        rebuilt = _head(runtime)
        assert rebuilt[2] is False and rebuilt[0] == rebuilt[1] == revision

        # The rebuilt basis already carries the observation; it is now the same data.
        observe("1", "2", "1")
        assert _head(runtime) == rebuilt

        # History keeps its pinned values; the old proposal stays non-importable.
        assert readers["report"]().json() == report
        assert chart(client, snapshotId=report["snapshotId"]).json()["items"] == original["items"]
        assert readers["proposal"]().json() == late
        transfer(client, proposal, status=409)
    assert runtime.calls == 1
