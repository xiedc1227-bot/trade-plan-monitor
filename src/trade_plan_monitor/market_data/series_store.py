"""Versioned QFQ history. Only the SQLite head grants current-read authority."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException

from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.market_data.verified_history import rebuild_verified_history
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import ActivePlan, TradingCalendar
from trade_plan_monitor.state.models import DailyBar as DailyBarRow
from trade_plan_monitor.state.research_models import MarketSeries, MarketSeriesHead
from trade_plan_monitor.state.research_repository import (
    canonical_json,
    check_public_data,
    content_hash,
)


def _identity(symbol: str) -> tuple[str, str, str]:
    return symbol, "DAILY", "Tushare"


@dataclass(frozen=True, slots=True)
class SourceInputs:
    """The source revision, plus committed raw rows while no head can fence a first fetch.

    ``stage_market_changes`` and ``stage_suspension_change`` only advance existing
    heads. Before the first publication a concurrent correction has nothing to
    increment, so publication rechecks these rows under the writer lock instead.
    """

    revision: int
    since: date
    rows: dict | None = None


def _source_rows(session: Session, symbol: str, since: date) -> dict:
    """Committed official bars, exchange calendar and suspension facts, keyed by identity."""
    exchange = "SSE" if symbol.endswith(".SH") else "SZSE"
    rows: dict[tuple[str, str], tuple[str | None, object]] = {}
    bars = select(DailyBarRow).where(
        DailyBarRow.symbol == symbol,
        DailyBarRow.is_official.is_(True),
        DailyBarRow.trade_date >= since,
    )
    for bar in session.scalars(bars.execution_options(populate_existing=True)):
        stamp = bar.trade_date.isoformat()
        rows["bar", stamp] = (
            stamp,
            (
                bar.open_fen,
                bar.high_fen,
                bar.low_fen,
                bar.close_fen,
                bar.volume_shares,
                bar.amount_yuan,
                bar.received_at,
            ),
        )
    days = select(TradingCalendar).where(
        TradingCalendar.exchange == exchange,
        TradingCalendar.cal_date >= since,
    )
    for day in session.scalars(days.execution_options(populate_existing=True)):
        stamp = day.cal_date.isoformat()
        previous = day.previous_trade_date
        rows["calendar", stamp] = (
            stamp,
            (bool(day.is_open), previous.isoformat() if previous else None),
        )
    facts = select(DailyRecord).where(DailyRecord.symbol == symbol, DailyRecord.kind == "FACT")
    for record in session.scalars(facts.execution_options(populate_existing=True)):
        try:
            payload = json.loads(record.payload_json)
        except ValueError:
            payload = None
        if isinstance(payload, dict) and payload.get("kind") != "FULL_SESSION_SUSPENSION":
            continue
        stamp = payload.get("trade_date") if isinstance(payload, dict) else None
        # An unreadable or undated fact is compared regardless of the series range.
        rows["suspension", record.id] = (
            stamp if isinstance(stamp, str) else None,
            (record.revision, record.payload_json),
        )
    return rows


def _within(rows: dict, first: str, last: str) -> dict:
    return {
        key: value
        for key, (stamp, value) in rows.items()
        if stamp is None or first <= stamp <= last
    }


def _bar_values(row) -> tuple:
    return (
        row["open_fen"],
        row["high_fen"],
        row["low_fen"],
        row["close_fen"],
        row["volume_shares"],
        Decimal(str(row["amount_yuan"])),
    )


def _same_factor(old: object, new: object) -> bool:
    """Numeric equality regardless of scale; anything unreadable counts as a change."""
    if old is None or new is None:
        return False
    try:
        return Decimal(str(old)) == Decimal(str(new))
    except DecimalException:
        return False


def _contradicts_committed(session: Session, symbol: str, body: dict) -> bool:
    """Semantically compare an uncaptured first publication with committed raw evidence.

    Rows the payload agrees with, including same-value rewrites, never conflict. Only
    official bars, the exchange calendar and the active plan's valid full-session
    suspension facts inside the published range are read.
    """
    first = date.fromisoformat(body["calendar"][0]["cal_date"])
    last = date.fromisoformat(body["calendarThrough"])
    sessions = set(body["sessionDates"])
    raw = {row["trade_date"]: _bar_values(row) for row in body["raw"]}
    # Dates for which a committed official bar or exchange calendar row exists.
    committed_days = set()
    bars = select(DailyBarRow).where(
        DailyBarRow.symbol == symbol,
        DailyBarRow.is_official.is_(True),
        DailyBarRow.trade_date >= first,
        DailyBarRow.trade_date <= last,
    )
    for bar in session.scalars(bars.execution_options(populate_existing=True)):
        stamp = bar.trade_date.isoformat()
        committed_days.add(stamp)
        if stamp in raw:
            committed = (
                bar.open_fen,
                bar.high_fen,
                bar.low_fen,
                bar.close_fen,
                bar.volume_shares,
                Decimal(bar.amount_yuan),
            )
            if raw[stamp] != committed:
                return True
        elif stamp in sessions:
            # The payload treats this session as suspended, yet an official bar exists.
            return True
    calendar = {
        row["cal_date"]: (bool(row["is_open"]), row["previous_trade_date"])
        for row in body["calendar"]
    }
    days = select(TradingCalendar).where(
        TradingCalendar.exchange == ("SSE" if symbol.endswith(".SH") else "SZSE"),
        TradingCalendar.cal_date >= first,
        TradingCalendar.cal_date <= last,
    )
    for day in session.scalars(days.execution_options(populate_existing=True)):
        previous = day.previous_trade_date
        value = (bool(day.is_open), previous.isoformat() if previous else None)
        committed_days.add(day.cal_date.isoformat())
        if calendar.get(day.cal_date.isoformat()) != value:
            return True
    # Mirror the fetch: only the active plan's unreviewed FULL_SESSION_SUSPENSION facts count.
    suspended = set()
    active = session.get(ActivePlan, symbol, populate_existing=True)
    if active is not None:
        facts = select(DailyRecord).where(
            DailyRecord.symbol == symbol, DailyRecord.kind == "FACT"
        )
        for record in session.scalars(facts.execution_options(populate_existing=True)):
            try:
                payload = json.loads(record.payload_json)
            except ValueError:
                continue
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "FULL_SESSION_SUSPENSION"
                and payload.get("plan_version_id") == active.plan_version_id
                and "reviewed_fact_target" not in payload
                and payload.get("trade_date") in sessions
            ):
                suspended.add(payload["trade_date"])
    # Every committed plan fact must be claimed. Any other claimed day must carry the
    # fetch's own official suspend_d provenance; without it the sets must be equal.
    claimed = set(body["suspendedDates"])
    if not suspended <= claimed:
        return True
    unproven = claimed - suspended - set(body.get("providerSuspendedDates", ()))
    if not unproven:
        return False
    # Legacy compatibility: a pre-F10 verified history, already rebuilt from its own
    # raw proof, carries no provenance field. Without an active plan whose facts could
    # be compared, it only conflicts when committed bars or calendar rows cover an
    # unproven day, which would expose that day as an unexplained local gap. An explicit
    # providerSuspendedDates field, or an active plan, always takes the strict path.
    legacy = active is None and "providerSuspendedDates" not in body
    return not legacy or bool(unproven & committed_days)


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

    def source_inputs(self, symbol: str, since: date) -> SourceInputs:
        """Capture the revision, and the raw rows a missing head cannot fence, before fetching."""
        with self._sessions() as session:
            head = session.get(MarketSeriesHead, _identity(symbol))
            if head is not None:
                return SourceInputs(head.source_revision, since)
            return SourceInputs(0, since, _source_rows(session, symbol, since))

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
        corrections = updates.get("factors", {})
        previous = dict(body["factors"])
        body["factors"].update(corrections)
        evidence = body.get("factorDuplicateEvidence")
        if isinstance(evidence, dict):
            # Only a true value change supersedes a date's duplicate evidence, in this new
            # revision only; the stored series is an immutable copy and keeps its own.
            for stamp, value in corrections.items():
                if not _same_factor(previous.get(stamp), value):
                    evidence.pop(stamp, None)
            if not evidence:
                body.pop("factorDuplicateEvidence")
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
        inputs: SourceInputs | None = None,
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
            if head is None and inputs is not None and inputs.rows is not None:
                # No head existed to increment, so compare committed raw inputs directly.
                # Reads here follow the writer lock, so no correction can commit in between.
                first = max(body["calendar"][0]["cal_date"], inputs.since.isoformat())
                last = body["calendarThrough"]
                current = _source_rows(session, symbol, inputs.since)
                if _within(inputs.rows, first, last) != _within(current, first, last):
                    raise StaleReadError("market source changed")
            elif head is None and _contradicts_committed(session, symbol, body):
                # Without a captured fence, a correction committed after the caller's
                # revision read is only visible as a semantic difference from raw rows.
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
