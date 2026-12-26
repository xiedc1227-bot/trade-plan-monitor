"""Research documents are append-only. The service owns the enclosing transaction."""

import json
from datetime import date
from decimal import Decimal
from hashlib import sha256
from uuid import UUID

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from trade_plan_monitor.state.models import ActivePlan
from trade_plan_monitor.state.research_models import (
    MarketSeries,
    MarketSeriesHead,
    ResearchDocument,
)


def _wire(value: object) -> str:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("non-finite decimal")
        if not value:
            return "0"
        number = format(value, "f")
        return number.rstrip("0").rstrip(".") if "." in number else number
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError("unsupported research value")


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        default=_wire,
    )


def content_hash(value: object) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def check_public_data(value: object) -> None:
    """Reject credential-bearing fields even when nested in provider metadata."""
    if isinstance(value, dict):
        for key, nested in value.items():
            if key.casefold().replace("_", "").replace("-", "") in {
                "apikey",
                "token",
                "accesstoken",
                "authorization",
                "password",
                "secret",
                "credential",
                "tusharetoken",
            }:
                raise ValueError("research data contains a credential field")
            check_public_data(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            check_public_data(nested)


class ResearchRepository:
    def __init__(self, session: Session):
        self.session = session

    def correct_inputs(
        self,
        symbol: str,
        *,
        factors: dict[date, Decimal] | None = None,
        suspended_dates: tuple[date, ...] | None = None,
    ) -> None:
        """Stage a factor patch or replacement suspension set in the caller's transaction."""
        head = self.session.get(MarketSeriesHead, (symbol, "DAILY", "Tushare"))
        if head is None or (not factors and suspended_dates is None):
            raise ValueError("published series and corrections required")
        changes = json.loads(head.changes_json)
        for day, factor in (factors or {}).items():
            if not head.first_date <= day.isoformat() <= head.last_date:
                raise ValueError("factor outside series")
            if not factor.is_finite() or factor <= 0:
                raise ValueError("invalid factor")
            changes.setdefault("factors", {})[day.isoformat()] = _wire(factor)
        if suspended_dates is not None:
            if any(not head.first_date <= d.isoformat() <= head.last_date for d in suspended_dates):
                raise ValueError("suspension outside series")
            changes["suspendedDates"] = sorted({day.isoformat() for day in suspended_dates})
        _mark_dirty(head, changes)
        self.session.flush()

    def _validate(self, document: ResearchDocument) -> None:
        body = json.loads(document.payload)
        if not isinstance(body, dict) or content_hash(body) != document.content_hash:
            raise ValueError("research document hash mismatch")
        check_public_data(body)
        if body.get("symbol", document.symbol) != document.symbol:
            raise ValueError("research document symbol mismatch")
        if body.get("seriesHash", document.series_hash) != document.series_hash:
            raise ValueError("research document series mismatch")
        if document.series_hash is not None:
            symbol = self.session.scalar(
                select(MarketSeries.symbol).where(MarketSeries.series_hash == document.series_hash)
            )
            if symbol != document.symbol:
                raise ValueError("series does not belong to document symbol")

    def append_document(self, document: ResearchDocument) -> None:
        if document.series_hash is None:
            body = json.loads(document.payload)
            if isinstance(body, dict):
                document.series_hash = body.get("seriesHash")
        self._validate(document)
        parent = None
        if document.parent_id is not None:
            parent = self.get_document(document.parent_id)
            if parent is None or parent.symbol != document.symbol:
                raise ValueError("missing or mismatched parent")
        if document.kind == "CONFIRMED_INPUT":
            if parent is None or parent.kind not in {"PLAN_INPUT", "CONFIRMED_INPUT"}:
                raise ValueError("confirmation requires a plan input")
            # The unique partial index also fences concurrent attempts.
            child = self.session.scalar(
                select(ResearchDocument.document_id).where(
                    ResearchDocument.parent_id == parent.document_id,
                    ResearchDocument.kind == "CONFIRMED_INPUT",
                )
            )
            if child is not None:
                raise ValueError("superseded input")
        self.session.add(document)
        self.session.flush()

    def latest_supplement(self, symbol: str, trade_date: str, source: str):
        """Read the last committed sample header without loading the evidence body."""
        doc = ResearchDocument
        return self.session.execute(
            select(
                doc.document_id,
                doc.content_hash,
                func.json_extract(doc.payload, "$.accessScope").label("scope"),
                func.json_extract(doc.payload, "$.fetchedAt").label("fetched"),
                func.json_extract(doc.payload, "$.expiresAt").label("expires"),
                func.json_extract(doc.payload, "$.disclosures").label("disclosures"),
            )
            .where(
                doc.kind == "SNAPSHOT",
                doc.symbol == symbol,
                doc.as_of == trade_date,
                doc.schema_version == f"tushare-{source}-v1",
            )
            .order_by(literal_column("rowid").desc())
            .limit(1)
        ).first()

    def current_input(self, identifier: str, digest: str) -> dict:
        """A new position, cap or selection supersedes earlier inputs for that symbol.

        The documents are append-only. SQLite insertion order also orders two
        confirmations in the same clock tick. Call after reserving the writer on
        mutations so the current-leaf check and child append are indivisible.
        """
        row = ResearchDocument
        document = self.get_document(identifier)
        kinds = ("PLAN_INPUT", "CONFIRMED_INPUT")
        if not document or document.kind not in kinds or document.content_hash != digest:
            raise ValueError("unknown input revision")
        latest = self.session.scalar(
            select(row.document_id)
            .where(row.symbol == document.symbol, row.kind.in_(kinds))
            .order_by(literal_column("rowid").desc())
            .limit(1)
        )
        payload = json.loads(document.payload)
        if (
            latest != identifier
            or payload.get("inputId") != identifier
            or document.schema_version != "plan-input-v1"
            or document.parent_id != payload.get("parentInputId", payload.get("reportId"))
            or (payload.get("status") == "CONFIRMED") != (document.kind == "CONFIRMED_INPUT")
        ):
            raise ValueError("superseded input")
        return payload

    def report_page(self, symbol: str, limit: int, cursor: str | None) -> list[ResearchDocument]:
        """Use a stable keyset so an intervening insertion cannot shift the next page."""
        row = ResearchDocument
        query = select(row).where(row.kind == "REPORT", row.symbol == symbol)
        if cursor is not None:
            pivot = self.session.get(row, cursor)
            if not pivot or pivot.kind != "REPORT" or pivot.symbol != symbol:
                raise ValueError("invalid report cursor")
            query = query.where(
                (row.created_at < pivot.created_at)
                | ((row.created_at == pivot.created_at) & (row.document_id < cursor))
            )
        query = query.order_by(row.created_at.desc(), row.document_id.desc()).limit(limit + 1)
        page = list(self.session.scalars(query))
        for document in page:
            self._validate(document)
        return page

    def get_document(self, document_id: str) -> ResearchDocument | None:
        document = self.session.get(ResearchDocument, document_id)
        if document is not None:
            self._validate(document)
        return document


def _mark_dirty(head: MarketSeriesHead, changes: dict) -> None:
    head.source_revision += 1
    head.dirty = True
    head.changes_json = canonical_json(changes)


def stage_suspension_change(
    session: Session,
    symbol: str,
    before: str | None,
    payload: dict,
) -> None:
    """A manual fact change requires renewed full-session proof on the next preparation."""

    def suspension(fact):
        if fact.get("kind") == "FULL_SESSION_SUSPENSION" and "reviewed_fact_target" not in fact:
            return fact["plan_version_id"], fact["trade_date"]
        return None

    old = suspension(json.loads(before)) if before else None
    new = suspension(payload)
    if old == new:
        return
    head = session.get(MarketSeriesHead, (symbol, "DAILY", "Tushare"))
    if not head:
        return
    active = session.get(ActivePlan, symbol)
    if active and any(
        item and item[0] == active.plan_version_id and head.first_date <= item[1] <= head.last_date
        for item in (old, new)
    ):
        # Never copy manual proof or use it to infer a bar on a previously suspended date.
        _mark_dirty(head, {**json.loads(head.changes_json), "refreshRequired": True})
        session.flush()


def _observed_factor_patch(session: Session, symbol: str, factors) -> tuple | None:
    """Compare a verified Tushare factor receipt with the effective published basis.

    Only dates that the published same-source series actually carries are
    comparable. Absent observations never imply a change, and an unreadable
    series is left to the read path, which already refuses to serve it.
    """
    head = session.get(MarketSeriesHead, (symbol, "DAILY", "Tushare"), populate_existing=True)
    if head is None or not factors:
        return None
    row = session.get(MarketSeries, head.series_hash)
    if row is None or row.symbol != symbol or row.source != "Tushare":
        return None
    try:
        body = json.loads(row.payload)
        changes = json.loads(head.changes_json)
    except ValueError:
        return None
    if (
        not isinstance(body, dict)
        or not isinstance(changes, dict)
        or content_hash(body) != head.series_hash
        or body.get("symbol") != symbol
        or body.get("provider") != "Tushare"
        or not isinstance(body.get("factors"), dict)
    ):
        return None
    published = body["factors"]
    effective = {**published, **changes.get("factors", {})}
    patch = {}
    for day, factor in factors.items():
        if not isinstance(day, date) or not isinstance(factor, Decimal):
            continue
        stamp = day.isoformat()
        if stamp not in published or not head.first_date <= stamp <= head.last_date:
            continue
        if not factor.is_finite() or factor <= 0:
            continue
        if Decimal(str(effective[stamp])) != factor:
            patch[stamp] = _wire(factor)
    return (head, changes, patch) if patch else None


def observed_factors_changed(session: Session, symbol: str, factors) -> bool:
    """Read-only probe so unchanged receipts never take the writer lock."""
    return _observed_factor_patch(session, symbol, factors) is not None


def stage_observed_factors(session: Session, symbol: str, factors) -> bool:
    """Fence a verified factor change in the caller's write transaction.

    Call after acquiring the writer lock. Equal values (including a differently
    scaled decimal) are not a change and do not advance the source revision.
    """
    found = _observed_factor_patch(session, symbol, factors)
    if found is None:
        return False
    head, changes, patch = found
    changes.setdefault("factors", {}).update(patch)
    _mark_dirty(head, changes)
    session.flush()
    return True


def _calendar_semantics(row) -> tuple | None:
    """Reduce a serialized trading day to the facts a verified history depends on."""
    if not isinstance(row, dict) or "is_open" not in row:
        return None
    return bool(row["is_open"]), row.get("previous_trade_date")


def _effective_calendar(session: Session, head: MarketSeriesHead, updates: dict) -> dict | None:
    """The calendar the head currently stands for: its sealed payload plus staged changes.

    Returns ``None`` when the sealed series cannot be verified, so callers fall back
    to treating every in-range row as a change.
    """
    row = session.get(MarketSeries, head.series_hash)
    if row is None or row.symbol != head.symbol or row.source != head.source:
        return None
    try:
        body = json.loads(row.payload)
    except ValueError:
        return None
    if (
        not isinstance(body, dict)
        or content_hash(body) != head.series_hash
        or body.get("symbol") != head.symbol
        or not isinstance(body.get("calendar"), list)
    ):
        return None
    effective = {}
    for day in body["calendar"]:
        if isinstance(day, dict) and isinstance(day.get("cal_date"), str):
            effective[day["cal_date"]] = _calendar_semantics(day)
    staged = updates.get("calendar", {})
    if isinstance(staged, dict):
        for stamp, day in staged.items():
            effective[stamp] = _calendar_semantics(day)
    return effective


def stage_market_changes(session: Session, *, bars=(), days=()) -> None:
    """Fence changed daily source rows and calendar evidence in the original write transaction.

    A calendar row only advances a head when it differs from the calendar that head
    already stands for. A first table write, or an overlapping batch, that repeats the
    sealed (or already staged) value is not a correction.
    """
    by_symbol: dict[str, dict] = {}
    by_exchange: dict[str, dict] = {}
    for bar in bars:
        if bar.is_official:
            by_symbol.setdefault(bar.symbol, {})[bar.trade_date.isoformat()] = bar
    for day in days:
        by_exchange.setdefault(day.exchange, {})[day.cal_date.isoformat()] = day
    if not by_symbol and not by_exchange:
        return
    query = select(MarketSeriesHead).where(
        MarketSeriesHead.interval == "DAILY",
        MarketSeriesHead.source == "Tushare",
    )
    if not by_exchange:
        query = query.where(MarketSeriesHead.symbol.in_(by_symbol))
    for head in session.scalars(query):
        exchange = "SSE" if head.symbol.endswith(".SH") else "SZSE"
        updates = json.loads(head.changes_json)
        changed = False
        effective = None
        loaded = False
        for field, rows in (
            ("raw", by_symbol.get(head.symbol, {})),
            ("calendar", by_exchange.get(exchange, {})),
        ):
            for stamp, row in rows.items():
                if not head.first_date <= stamp <= head.last_date:
                    continue
                value = row.model_dump(mode="json")
                if field == "calendar":
                    if not loaded:
                        effective = _effective_calendar(session, head, updates)
                        loaded = True
                    if (
                        effective is not None
                        and stamp in effective
                        and effective[stamp] is not None
                        and effective[stamp] == _calendar_semantics(value)
                    ):
                        continue
                    if effective is not None:
                        effective[stamp] = _calendar_semantics(value)
                updates.setdefault(field, {})[stamp] = value
                changed = True
        if changed:
            _mark_dirty(head, updates)
    session.flush()
