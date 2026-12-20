"""Explicit supplement collection and immutable SQLite evidence with absolute expiry."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import uuid4

from anyio import to_thread

from trade_plan_monitor.cache import CacheKey, Namespace, StaleReadError
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.state.research_models import ResearchDocument
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

from .providers import normalize
from .supplements import SupplementError, SupplementIn


def _namespace(source):
    if source == "anns_d":
        return Namespace.NEWS
    if source in ("namechange", "stock_basic"):
        return Namespace.COMPANY
    return Namespace.FINANCIAL


def _scope(config, source):
    # The operator rotates a non-secret revision on grant or account changes.
    if not config or not config.auto_fetch_company_data or source not in config.tushare_supplements:
        raise StaleReadError("supplement disabled")
    return content_hash(["tushare", config.supplement_scope, source])


def _fresh(row, scope, now):
    return (
        row is not None
        and row.scope == scope
        and datetime.fromisoformat(row.fetched) <= now < datetime.fromisoformat(row.expires)
    )


def _reference(source, digest, fetched, expires):
    return {"source": source, "digest": digest, "fetchedAt": fetched, "expiresAt": expires}


def verify_sources(session, snapshot, config, access):
    """Check the current rights, absolute lifetime and newest source revision on every use."""
    refs = snapshot["evidence"]["collection"].get("supplementSources", [])
    repo = ResearchRepository(session)
    for ref in refs:
        source = ref["source"]
        scope = _scope(config, source)
        access.check_supplement(source)
        row = repo.latest_supplement(snapshot["symbol"], snapshot["tradeDate"], source)
        if not _fresh(row, scope, access.now()) or ref != _reference(
            source, row.content_hash, row.fetched, row.expires
        ):
            raise StaleReadError("supplement changed or expired")


@dataclass
class SupplementBatch:
    """Stage each response until the owning snapshot holds the SQLite writer."""

    samples: dict[str, SupplementIn] = field(default_factory=dict)
    refs: list[dict] = field(default_factory=list)
    diagnostics: list[dict[str, str]] = field(default_factory=list)
    pending: list[tuple[str, str | None, ResearchDocument]] = field(default_factory=list)

    def publish(self, session, snapshot, config, access):
        repo = ResearchRepository(session)
        for source, expected, document in self.pending:
            row = repo.latest_supplement(document.symbol, document.as_of, source)
            if (row.content_hash if row else None) != expected:
                raise StaleReadError("late supplement")
            repo.append_document(document)
        verify_sources(session, snapshot, config, access)

    def add(self, source, symbol, day, rows, when, scope, previous, lifetime):
        sample = normalize(source, symbol, day, rows, fetched_at=when)
        disclosures = content_hash(
            [
                (item.period, item.published_on, item.published_at, item.as_of)
                for item in sample.financials
            ]
            + [(item.published_on, item.published_at) for item in sample.news]
        )
        fetched = when.isoformat()
        expires = (when + timedelta(seconds=lifetime)).isoformat()
        body = {
            "source": source,
            "symbol": symbol,
            "tradeDate": day.isoformat(),
            "disclosures": disclosures,
            "accessScope": scope,
            "fetchedAt": fetched,
            "expiresAt": expires,
            "sample": sample.model_dump(mode="json", by_alias=True, exclude_unset=True),
        }
        document = ResearchDocument(
            document_id=str(uuid4()),
            kind="SNAPSHOT",
            as_of=day.isoformat(),
            symbol=symbol,
            schema_version=f"tushare-{source}-v1",
            payload=canonical_json(body),
            content_hash=content_hash(body),
            created_at=fetched,
        )
        self.pending.append((source, previous, document))
        self.samples[source] = sample
        self.refs.append(_reference(source, document.content_hash, fetched, expires))


class SupplementStore:
    def __init__(self, sessions, config, cache):
        self.sessions = sessions
        self.config = config
        self.cache = cache

    def _latest(self, symbol, day, source):
        with self.sessions() as session:
            return ResearchRepository(session).latest_supplement(symbol, day, source)

    def _load(self, row, symbol, source):
        with self.sessions() as session:
            document = ResearchRepository(session).get_document(row.document_id)
            if not document or document.content_hash != row.content_hash:
                raise StaleReadError("missing supplement")
            body = json.loads(document.payload)
            if body["source"] != source or body["symbol"] != symbol:
                raise StaleReadError("wrong supplement")
            return SupplementIn.model_validate(body["sample"])

    async def _cached(self, row, symbol, day, source):
        async def load():
            return await to_thread.run_sync(self._load, row, symbol, source)

        key = CacheKey(
            _namespace(source),
            symbol,
            source=source,
            revision=row.content_hash,
            period=day,
            disclosed_at=row.disclosures,
            access_scope=row.scope,
        )
        return await self.cache.get_or_load(
            key,
            load,
            fetched_at=datetime.fromisoformat(row.fetched).timestamp(),
            expires_at=datetime.fromisoformat(row.expires).timestamp(),
        )

    async def collect(self, symbol, day, access, before_fetch=None):
        batch = SupplementBatch()
        for source in self.config.tushare_supplements:
            scope = _scope(self.config, source)
            try:
                recheck = False
                try:
                    await to_thread.run_sync(access.check_supplement, source)
                except ResearchMarketError as exc:
                    if (
                        before_fetch is None
                        or exc.code != "SUPPLEMENT_BLOCKED_PERMISSION"
                        or not access.supplement_recheck_due(source)
                    ):
                        raise
                    recheck = True
                row = await to_thread.run_sync(self._latest, symbol, day.isoformat(), source)
                if not recheck and _fresh(row, scope, access.now()):
                    batch.samples[source] = await self._cached(row, symbol, day.isoformat(), source)
                    batch.refs.append(
                        _reference(source, row.content_hash, row.fetched, row.expires)
                    )
                    continue
                if before_fetch is None:
                    reason = (
                        "SUPPLEMENT_EXPIRED" if row and row.scope == scope else "SUPPLEMENT_MISSING"
                    )
                    batch.diagnostics.append({"field": source, "code": reason})
                    continue
                await before_fetch()
                rows = await access.fetch_supplement(source, symbol, day)
                await to_thread.run_sync(access.check_supplement, source)
                batch.add(
                    source,
                    symbol,
                    day,
                    rows,
                    access.now(),
                    scope,
                    row.content_hash if row else None,
                    self.cache.supplement_ttl(_namespace(source)),
                )
            except (ResearchMarketError, SupplementError) as exc:
                if exc.code in {"MARKET_ADMISSION_CHANGED", "RESEARCH_GENERATION_CHANGED"}:
                    raise
                code = (
                    "SUPPLEMENT_DENIED"
                    if exc.code.endswith("BLOCKED_PERMISSION")
                    else "SUPPLEMENT_FETCH_FAILED"
                )
                batch.diagnostics.append({"field": source, "code": code})
        return batch
