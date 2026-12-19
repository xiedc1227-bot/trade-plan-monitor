"""Versioned QFQ history. Only the SQLite head grants current-read authority."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime

from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.market_data.verified_history import rebuild_verified_history
from trade_plan_monitor.state.research_models import MarketSeries, MarketSeriesHead
from trade_plan_monitor.state.research_repository import (
    canonical_json,
    check_public_data,
    content_hash,
)


def _identity(symbol: str) -> tuple[str, str, str]:
    return symbol, "DAILY", "Tushare"


def is_current(session: Session, symbol: str, revision: int, series_hash: str) -> bool:
    head = session.get(MarketSeriesHead, _identity(symbol), populate_existing=True)
    return bool(
        head
        and not head.dirty
        and head.series_hash == series_hash
        and head.source_revision == head.published_revision == revision
    )


def _key(session: Session, head: MarketSeriesHead) -> CacheKey:
    basis, cutoff = session.execute(
        select(MarketSeries.basis_id, MarketSeries.cutoff).where(
            MarketSeries.series_hash == head.series_hash,
            MarketSeries.symbol == head.symbol,
            MarketSeries.interval == head.interval,
            MarketSeries.source == head.source,
        )
    ).one()
    return CacheKey(
        Namespace.SERIES,
        head.symbol,
        revision=head.published_revision,
        source=head.source,
        interval=head.interval,
        cutoff=cutoff,
        basis_id=basis,
        series_hash=head.series_hash,
    )


def _read(session: Session, symbol: str, digest: str) -> dict:
    row = session.get(MarketSeries, digest)
    if row is None or row.symbol != symbol:
        raise StaleReadError("unavailable market series")
    body = json.loads(row.payload)
    if content_hash(body) != digest or body.get("symbol") != symbol:
        raise StaleReadError("market series integrity check failed")
    return body


class SeriesStore:
    def __init__(self, sessions: sessionmaker[Session], cache: CacheManager | None = None):
        self._sessions = sessions
        self._cache = cache
        self._loop = None

    def revision(self, symbol: str) -> int:
        with self._sessions() as session:
            head = session.get(MarketSeriesHead, _identity(symbol))
            return head.source_revision if head else 0

    def pending(self, symbol: str) -> dict | None:
        """Overlay committed corrections without mutating a pinned report or its basis."""
        with self._sessions() as session:
            head = session.get(MarketSeriesHead, _identity(symbol))
            if not head or not head.dirty:
                return None
            updates = json.loads(head.changes_json)
            if updates.get("refreshRequired"):
                return None
            body = _read(session, symbol, head.series_hash)
        body.pop("series")
        for field, date_key in (("raw", "trade_date"), ("calendar", "cal_date")):
            if field in updates:
                indexed = {row[date_key]: row for row in body[field]}
                for stamp, update in updates[field].items():
                    if field == "raw" and stamp in indexed:
                        previous = datetime.fromisoformat(indexed[stamp]["received_at"])
                        if datetime.fromisoformat(update["received_at"]) < previous:
                            continue
                    indexed[stamp] = update
                body[field] = [indexed[day] for day in sorted(indexed)]
        body["factors"].update(updates.get("factors", {}))
        if "suspendedDates" in updates:
            body["suspendedDates"] = updates["suspendedDates"]
        closed = {day["cal_date"] for day in body["calendar"] if not day["is_open"]}
        closed.update(body["suspendedDates"])
        body["raw"] = [row for row in body["raw"] if row["trade_date"] not in closed]
        body["cutoff"] = max(
            [body["cutoff"], *(bar["received_at"] for bar in body["raw"])],
            key=datetime.fromisoformat,
        )
        return body

    def publish(
        self,
        symbol: str,
        revision: int,
        payload: dict,
        *,
        guard: Callable[[], None] | None = None,
        expected_hash: str | None = None,
    ) -> str:
        """Validate outside the write transaction, then fence against a lost rebuild."""
        if payload.get("symbol") != symbol:
            raise ValueError("series symbol mismatch")
        body = dict(payload)
        body.pop("seriesHash", None)
        check_public_data(body)
        if body != rebuild_verified_history(body):
            raise ValueError("series differs from underlying evidence")
        encoded = canonical_json(body)
        digest = content_hash(body)
        identity = _identity(symbol)
        old_key = None
        with self._sessions.begin() as session:
            # This first write acquires the SQLite writer lock before checking the head.
            # Losing the revision comparison rolls the immutable insert back too.
            session.execute(
                insert(MarketSeries)
                .values(
                    series_hash=digest,
                    symbol=symbol,
                    interval=identity[1],
                    source=identity[2],
                    basis_id=body["series"]["basis_id"],
                    cutoff=body["cutoff"],
                    payload=encoded,
                    created_at=datetime.now(UTC).isoformat(),
                )
                .on_conflict_do_nothing(index_elements=[MarketSeries.series_hash])
            )
            head = session.get(MarketSeriesHead, identity)
            if revision != (head.source_revision if head else 0):
                raise StaleReadError("market source changed")
            if head is None:
                head = MarketSeriesHead(symbol=symbol, interval=identity[1], source=identity[2])
                session.add(head)
            elif head.dirty or head.series_hash != digest:
                # A competing rebuild can clean the same revision without changing
                # its number. Only a fetch that observed this clean hash can replace it.
                if not head.dirty and expected_hash != head.series_hash:
                    raise StaleReadError("market series already published")
                old_key = _key(session, head)
            # An explicit fresh fetch changes a clean head. A raw correction already
            # incremented the dirty source revision in its own transaction.
            if not head.dirty and head.series_hash != digest:
                revision += 1
            head.source_revision = head.published_revision = revision
            head.dirty = False
            head.changes_json = "{}"
            head.series_hash = digest
            head.first_date = body["calendar"][0]["cal_date"]
            head.last_date = body["calendarThrough"]
            session.flush()
            if guard is not None:
                guard()
        if self._cache and old_key:
            self._invalidate(old_key)
        return digest

    def _invalidate(self, key: CacheKey):
        # Publishing may run on a worker thread. Keep mutations on the cache owner.
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if self._loop is None or self._loop is running:
            self._cache.invalidate(key)
        elif self._loop.is_running():
            self._loop.call_soon_threadsafe(self._cache.invalidate, key)

    async def current(self, symbol: str) -> dict | None:
        self._loop = asyncio.get_running_loop()
        with self._sessions() as session:
            head = session.get(MarketSeriesHead, _identity(symbol))
            if not head or head.dirty or head.source_revision != head.published_revision:
                return None
            key = _key(session, head)

        def verify():
            with self._sessions() as session:
                return is_current(session, symbol, key.revision, key.series_hash)

        return await self._load(key, verify)

    async def pinned(self, symbol: str, series_hash: str) -> dict | None:
        with self._sessions() as session:
            owner = session.scalar(
                select(MarketSeries.symbol).where(MarketSeries.series_hash == series_hash)
            )
            if owner != symbol:
                return None
        key = CacheKey(
            Namespace.DOCUMENT,
            symbol,
            revision=series_hash,
            series_hash=series_hash,
            document_type="MARKET_SERIES",
        )
        return await self._load(key, None)

    async def _load(self, key: CacheKey, verify):
        def read_body():
            with self._sessions() as session:
                body = _read(session, key.identity, key.series_hash)
            return {**body, "seriesHash": key.series_hash}

        async def loader():
            # JSON parsing and hashing hundreds of bars must not block the monitor loop.
            return await to_thread.run_sync(read_body)

        if self._cache:
            self._loop = asyncio.get_running_loop()
            return await self._cache.get_or_load(key, loader, verify=verify)
        value = await loader()
        if verify and not verify():
            raise StaleReadError("market source changed")
        return value
