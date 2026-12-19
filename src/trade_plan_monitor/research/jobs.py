"""Prepare a local research snapshot independently of plan activation or model dispatch."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Protocol
from uuid import uuid4

from anyio import to_thread
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import ResearchConfiguration
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2
from trade_plan_monitor.market_data.series_store import SeriesStore, is_current
from trade_plan_monitor.market_data.verified_history import (
    ResearchMarketError,
    history_is_current,
    rebuild_verified_history,
)
from trade_plan_monitor.research.evidence import build_evidence
from trade_plan_monitor.research.job_store import SCHEMA, SnapshotJobs
from trade_plan_monitor.research.levels import official_close
from trade_plan_monitor.research.supplements import SupplementError, SupplementIn
from trade_plan_monitor.state.research_models import ResearchJob
from trade_plan_monitor.state.research_repository import canonical_json, content_hash

_LOG = logging.getLogger(__name__)
_FORMULA = "daily-ta-v2"


class MarketAccess(Protocol):
    def now(self) -> datetime: ...
    def ensure_current(self) -> None: ...
    def ensure_local_current(self) -> None: ...
    async def fetch(self, symbol: str) -> dict: ...


class ResearchService:
    """Single-process durable queue, sharing the active monitor's supervised market access."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        config: ResearchConfiguration,
        cache: CacheManager,
        access: Callable[[], MarketAccess | None],
    ) -> None:
        self._sessions = sessions
        self._config = config
        self._cache = cache
        self._access = access
        self._store = SeriesStore(sessions, cache)
        self._jobs = SnapshotJobs(sessions)
        self._changed = asyncio.Event()
        self._running: set[asyncio.Task] = set()
        self._supervisor: asyncio.Task | None = None
        self._stopping = False

    async def start(self) -> None:
        if not self._config.enabled:
            return
        await to_thread.run_sync(self._jobs.recover)
        self._changed.set()
        self._supervisor = asyncio.create_task(self._schedule(), name="research-snapshots")

    async def stop(self) -> None:
        self._stopping = True
        tasks = list(self._running)
        if self._supervisor:
            tasks.append(self._supervisor)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._supervisor = None

    async def submit(self, key: str, request_id: str, command: dict) -> str:
        if not self._supervisor or self._stopping:
            raise ResearchMarketError("RESEARCH_DISABLED")
        if command.get("supplement") and not self._config.allow_supplement_import:
            raise ResearchMarketError("RESEARCH_IMPORT_DISABLED")
        job_id = await to_thread.run_sync(self._jobs.submit, key, request_id, command)
        self._changed.set()
        return job_id

    async def job(self, identifier: str) -> dict | None:
        return await to_thread.run_sync(self._jobs.job, identifier)

    async def snapshot(self, identifier: str) -> dict | None:
        return await to_thread.run_sync(self._jobs.snapshot, identifier)

    async def _schedule(self) -> None:
        """Keep the backlog in SQLite. Only active jobs receive in-memory tasks."""
        while not self._stopping:
            await self._changed.wait()
            self._changed.clear()
            while len(self._running) < self._config.max_concurrent_jobs:
                try:
                    job = await to_thread.run_sync(self._jobs.claim)
                except SQLAlchemyError:
                    _LOG.warning("Research queue unavailable")
                    await asyncio.sleep(1)
                    continue
                if not job or self._stopping:
                    break
                task = asyncio.create_task(self._execute(job))
                self._running.add(task)
                task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task) -> None:
        self._running.discard(task)
        if not task.cancelled() and task.exception() is not None:
            _LOG.error("Research job state could not be persisted")
        self._changed.set()

    async def _execute(self, job: ResearchJob) -> None:
        try:
            await self._prepare(job)
            return
        except (ResearchMarketError, SupplementError) as exc:
            code = exc.code
        except StaleReadError:
            code = "RESEARCH_SOURCE_CHANGED"
        except SQLAlchemyError:
            code = "RESEARCH_STORAGE_UNAVAILABLE"
        except ValueError, KeyError, TypeError:
            code = "RESEARCH_EVIDENCE_INVALID"
        except Exception:
            code = "RESEARCH_PREPARATION_FAILED"
        _LOG.warning("Research preparation failed job=%s code=%s", job.job_id, code)
        # Retry the conditional terminal write only. Preparation may already have fetched.
        delay = 0.1
        while not self._stopping:
            try:
                await to_thread.run_sync(self._jobs.fail, job.job_id, code)
                return
            except SQLAlchemyError:
                await asyncio.sleep(delay)
                delay = min(delay * 2, 5.0)

    async def _prepare(self, job: ResearchJob) -> None:
        request = json.loads(job.request_json)
        if content_hash(request) != job.request_hash:
            raise ResearchMarketError("RESEARCH_REQUEST_CHANGED")
        symbol = request["symbol"]
        supplement = None
        if request.get("supplement") is not None:
            if not self._config.allow_supplement_import:
                raise ResearchMarketError("RESEARCH_IMPORT_DISABLED")
            supplement = SupplementIn.model_validate(request["supplement"])
            supplement.require_symbol(symbol)
        access = self._access()
        if access is None:
            raise ResearchMarketError("MARKET_ADMISSION_CHANGED")
        revision = await to_thread.run_sync(self._store.revision, symbol)
        history = await self._store.current(symbol)
        previous_hash = history["seriesHash"] if history else None
        fetched = False

        def guard() -> None:
            if self._stopping:
                raise StaleReadError("application stopping")
            # This guard runs again with the SQLite writer lock acquired. A request
            # may have crossed a market close or midnight while waiting for the lock.
            if history is not None and not history_is_current(history, access.now()):
                raise StaleReadError("session changed during preparation")
            if fetched:
                access.ensure_current()
            else:
                access.ensure_local_current()

        if history is None or not history_is_current(history, access.now()):
            history = None
            pending = await to_thread.run_sync(self._store.pending, symbol)
            if pending and history_is_current(pending, access.now()):
                try:
                    history = await to_thread.run_sync(rebuild_verified_history, pending)
                except ResearchMarketError:
                    # A corrected anchor needs independent confirmation of the new basis.
                    if request["allowFetch"] is not True:
                        raise
            if history is None:
                if request["allowFetch"] is not True:
                    raise ResearchMarketError(
                        "RESEARCH_HISTORY_STALE" if revision else "RESEARCH_HISTORY_MISSING"
                    )
                fetched = True
                guard()
                await to_thread.run_sync(self._jobs.mark_fetch, job.job_id)
                guard()
                history = await access.fetch(symbol)
            guard()
            digest = await to_thread.run_sync(
                partial(
                    self._store.publish,
                    symbol,
                    revision,
                    history,
                    guard=guard,
                    expected_hash=previous_hash,
                )
            )
            history = {**history, "seriesHash": digest}
            revision = await to_thread.run_sync(self._store.revision, symbol)

        series = DailySeries.model_validate_json(canonical_json(history["series"]))
        if series.symbol != symbol:
            raise ResearchMarketError("RESEARCH_IDENTITY_CONFLICT")
        digest = history["seriesHash"]
        indicators = await self._indicators(series, revision, digest)
        retrieved = access.now()
        data = await to_thread.run_sync(
            partial(
                build_evidence,
                series,
                retrieved_at=retrieved,
                supplement=supplement,
                identity=history.get("identity") or {},
                indicators=indicators,
            )
        )
        body = {
            "snapshotId": str(uuid4()),
            "schemaVersion": SCHEMA,
            "symbol": symbol,
            "asOf": official_close(series.bars[-1].trade_date).isoformat(),
            "tradeDate": series.bars[-1].trade_date.isoformat(),
            "retrievedAt": retrieved.isoformat(),
            "sourceRevision": revision,
            "seriesHash": digest,
            "basisId": series.basis_id,
            "formulaVersion": _FORMULA,
            **data,
        }
        guard()
        await to_thread.run_sync(self._jobs.complete, job.job_id, body, guard)

    async def _indicators(self, series: DailySeries, revision: int, digest: str) -> tuple:
        def verify() -> bool:
            with self._sessions() as session:
                return is_current(session, series.symbol, revision, digest)

        async def calculate() -> tuple:
            return await to_thread.run_sync(calculate_daily_ta_v2, series)

        key = CacheKey(
            Namespace.INDICATORS,
            series.symbol,
            revision=revision,
            source=series.provider,
            interval="DAILY",
            cutoff=series.cutoff.isoformat(),
            basis_id=series.basis_id,
            series_hash=digest,
            formula_version=_FORMULA,
            warmup_start=series.bars[0].trade_date.isoformat(),
            parameters=(("parameters", content_hash(PARAMETERS)),),
        )
        return await self._cache.get_or_load(key, calculate, verify=verify)
