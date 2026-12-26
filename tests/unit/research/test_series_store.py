"""Current and pinned reads use the same real database and different authority checks."""

import asyncio
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from trade_plan_monitor.cache import CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.market_data.daily_data import admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.market_data.series_store import (
    SeriesStore,
    _contradicts_committed,
    is_current,
)
from trade_plan_monitor.market_data.verified_history import (
    ResearchMarketError,
    rebuild_verified_history,
)
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.models import ActivePlan, PlanSource, PlanVersion
from trade_plan_monitor.state.repositories import MarketHistoryRepository, MarketReferenceRepository
from trade_plan_monitor.state.research_models import MarketSeries, MarketSeriesHead
from trade_plan_monitor.state.research_repository import _effective_calendar

SYMBOL = "001234.SZ"
SH = ZoneInfo("Asia/Shanghai")
DAYS = tuple(date(2026, 11, day) for day in (2, 3, 4))


def sample(close=1000, middle_factor="1", *, symbol=SYMBOL):
    raw = tuple(
        DailyBar(
            symbol=symbol,
            trade_date=day,
            open_fen=1000,
            high_fen=1100,
            low_fen=950,
            close_fen=close if day == DAYS[1] else 1000,
            volume_shares=1000,
            amount_yuan=Decimal("10000"),
            is_official=True,
            received_at=datetime.combine(DAYS[-1], time(16), SH),
        )
        for day in DAYS
    )
    factors = {day: Decimal(middle_factor if day == DAYS[1] else "1") for day in DAYS}
    cutoff = datetime.combine(DAYS[-1], time(17), SH)
    series = admit_qfq_daily(
        raw_bars=raw,
        factors=factors,
        adjustment_as_of=DAYS[-1],
        quote_basis_factor=Decimal("1"),
        provider="Tushare",
        session_dates=DAYS,
        suspended_dates=(),
        cutoff=cutoff,
    )
    return {
        "symbol": symbol,
        "provider": "Tushare",
        "identity": None,
        "cutoff": cutoff.isoformat(),
        "calendarThrough": DAYS[-1].isoformat(),
        "adjustmentAsOf": DAYS[-1].isoformat(),
        "calendar": [
            TradingDay(
                exchange="SZSE" if symbol.endswith(".SZ") else "SSE",
                cal_date=day,
                is_open=True,
                previous_trade_date=day - timedelta(days=3 if i == 0 else 1),
            ).model_dump(mode="json")
            for i, day in enumerate(DAYS)
        ],
        "series": series.model_dump(mode="json"),
        "raw": [b.model_dump(mode="json") for b in raw],
        "factors": {str(day): str(value) for day, value in factors.items()},
        "quoteBasisFactor": "1",
        "sessionDates": [str(day) for day in DAYS],
        "suspendedDates": [],
    }


@pytest.fixture
def sessions(tmp_path):
    db = create_sqlite_engine(tmp_path / "series.sqlite")
    try:
        upgrade_database(db)
        yield create_session_factory(db)
    finally:
        db.dispose()


def test_rejects_stale_capture_and_keeps_history_pinned(sessions):
    async def scenario():
        cache = CacheManager(CacheConfiguration(enabled=True))
        store = SeriesStore(sessions, cache)
        assert store.revision(SYMBOL) == 0 and await store.current(SYMBOL) is None
        first = store.publish(SYMBOL, 0, sample())
        assert store.revision(SYMBOL) == 1
        assert (await store.current(SYMBOL))["seriesHash"] == first
        assert (await store.current(SYMBOL))["seriesHash"] == first
        assert cache.stats(Namespace.SERIES).hit == 1
        second = store.publish(SYMBOL, 1, sample(1040), expected_hash=first)
        assert cache.stats(Namespace.SERIES).entries == 0
        with pytest.raises(StaleReadError):
            store.publish(SYMBOL, 1, sample(1030))
        assert (await store.current(SYMBOL))["seriesHash"] == second
        assert (await store.pinned(SYMBOL, first))["seriesHash"] == first
        assert await store.pinned("600123.SH", first) is None
        with sessions() as session:
            assert is_current(session, SYMBOL, 2, second)
            assert not is_current(session, SYMBOL, 1, first)
            assert set(session.scalars(select(MarketSeries.series_hash))) == {first, second}
        await cache.aclose()

    asyncio.run(scenario())


def test_publication_rolls_back_on_failed_final_authority(sessions):
    store = SeriesStore(sessions)
    first = store.publish(SYMBOL, 0, sample())

    def rejected():
        raise RuntimeError("stopped")

    with pytest.raises(RuntimeError, match="stopped"):
        store.publish(SYMBOL, 1, sample(1010), guard=rejected, expected_hash=first)
    with sessions() as session:
        assert is_current(session, SYMBOL, 1, first)
        assert list(session.scalars(select(MarketSeries.series_hash))) == [first]


def test_no_cross_symbol_or_forged_series(sessions):
    store = SeriesStore(sessions)
    with pytest.raises(ValueError):
        store.publish("600123.SH", 0, sample())
    bad = sample()
    bad["factors"][str(DAYS[1])] = "3"
    with pytest.raises(ValueError):
        store.publish(SYMBOL, 0, bad)
    assert store.revision(SYMBOL) == 0


SINCE = date(2026, 1, 1)


def _raw(close=1000, *, minute=0, days=DAYS, symbol=SYMBOL):
    bars = []
    for row in sample(close, symbol=symbol)["raw"]:
        bar = DailyBar.model_validate_json(json.dumps(row))
        if bar.trade_date in days:
            received = bar.received_at + timedelta(minutes=minute)
            bars.append(bar.model_copy(update={"received_at": received}))
    return bars


def _calendar():
    return [TradingDay.model_validate_json(json.dumps(day)) for day in sample()["calendar"]]


def _suspension(
    writer,
    day=DAYS[1],
    *,
    fact_id="fact-suspension",
    kind="FULL_SESSION_SUSPENSION",
    plan="plan-v1",
    **extra,
):
    stamp = datetime.combine(DAYS[-1], time(16, 40), SH).isoformat()
    writer.add(
        DailyRecord(
            id=fact_id,
            kind="FACT",
            symbol=SYMBOL,
            lineage=plan,
            revision=1,
            payload_json=json.dumps(
                {"kind": kind, "plan_version_id": plan, "trade_date": day.isoformat(), **extra}
            ),
            created_at=stamp,
            updated_at=stamp,
        )
    )


def _seed(sessions, *, days=DAYS):
    with sessions.begin() as writer:
        MarketHistoryRepository(writer).upsert_daily_bars(_raw(days=days))
        MarketReferenceRepository(writer).upsert_trading_days(_calendar())


def _correct_bar(writer):
    MarketHistoryRepository(writer).upsert_daily_bars(_raw(1030, minute=30, days=DAYS[1:2]))


def _insert_bar(writer):
    MarketHistoryRepository(writer).upsert_daily_bars(_raw(days=DAYS[1:2]))


def _close_day(writer):
    MarketReferenceRepository(writer).upsert_trading_days(
        [_calendar()[1].model_copy(update={"is_open": False})]
    )


@pytest.mark.parametrize(
    ("seeded", "change"),
    [
        (DAYS, _correct_bar),
        ((DAYS[0], DAYS[2]), _insert_bar),
        (DAYS, _close_day),
        (DAYS, _suspension),
    ],
    ids=["changed-bar", "inserted-bar", "calendar", "suspension"],
)
def test_first_publication_discards_result_raced_by_committed_raw_change(
    sessions, seeded, change
):
    """F03: without a head, a correction has no revision to advance before first publication."""
    _seed(sessions, days=seeded)
    store = SeriesStore(sessions)
    inputs = store.source_inputs(SYMBOL, SINCE)
    assert inputs.revision == 0 and inputs.rows is not None
    with sessions.begin() as writer:
        change(writer)
    assert store.revision(SYMBOL) == 0
    with pytest.raises(StaleReadError):
        store.publish(SYMBOL, inputs.revision, sample(), inputs=inputs)
    assert store.revision(SYMBOL) == 0
    assert asyncio.run(store.current(SYMBOL)) is None
    with sessions() as session:
        assert list(session.scalars(select(MarketSeries.series_hash))) == []


def test_first_publication_after_rejected_race_uses_corrected_bar(sessions):
    _seed(sessions)
    store = SeriesStore(sessions)
    stale = store.source_inputs(SYMBOL, SINCE)
    with sessions.begin() as writer:
        _correct_bar(writer)
    with pytest.raises(StaleReadError):
        store.publish(SYMBOL, 0, sample(), inputs=stale)
    with sessions() as session:
        stored = MarketHistoryRepository(session).list_daily_bars(
            SYMBOL, start=DAYS[1], end=DAYS[1]
        )
        assert [bar.close_fen for bar in stored] == [1030]
    fresh = store.source_inputs(SYMBOL, SINCE)
    digest = store.publish(SYMBOL, fresh.revision, sample(1030), inputs=fresh)
    current = asyncio.run(store.current(SYMBOL))
    assert current["seriesHash"] == digest and store.revision(SYMBOL) == 1
    assert current["raw"][1]["close_fen"] == 1030


def test_first_publication_ignores_rollback_and_unrelated_raw_writes(sessions):
    _seed(sessions)
    store = SeriesStore(sessions)
    inputs = store.source_inputs(SYMBOL, SINCE)
    with sessions() as writer:
        _correct_bar(writer)
        _close_day(writer)
        _suspension(writer)
        writer.flush()
        writer.rollback()
    later = date(2026, 11, 10)
    with sessions.begin() as writer:
        repository = MarketHistoryRepository(writer)
        repository.upsert_daily_bars(_raw(1030, minute=30, symbol="600123.SH"))
        repository.upsert_daily_bars(
            [
                _raw(days=DAYS[-1:])[0].model_copy(
                    update={
                        "trade_date": later,
                        "received_at": datetime.combine(later, time(16), SH),
                    }
                )
            ]
        )
        MarketReferenceRepository(writer).upsert_trading_days(
            [_calendar()[1].model_copy(update={"exchange": "SSE", "is_open": False})]
        )
        _suspension(writer, fact_id="other-fact", kind="MANUAL_NOTE")
        _suspension(writer, later, fact_id="later-suspension")
    digest = store.publish(SYMBOL, inputs.revision, sample(), inputs=inputs)
    assert store.revision(SYMBOL) == 1
    assert asyncio.run(store.current(SYMBOL))["seriesHash"] == digest
    # Once a head exists, raw corrections advance its revision as before.
    assert store.source_inputs(SYMBOL, SINCE).rows is None
    with sessions.begin() as writer:
        _correct_bar(writer)
    assert store.revision(SYMBOL) == 2 and asyncio.run(store.current(SYMBOL)) is None


def _activate(writer, plan="plan-v1"):
    """Bind the FACT plan version as active, as the daily-plan-facts route requires."""
    stamp = datetime.combine(DAYS[0], time(9), SH).isoformat()
    writer.add(
        PlanSource(id="source-1", source_text="plan", source_hash="0" * 64, created_at=stamp)
    )
    writer.add(
        PlanVersion(
            id=plan,
            plan_id="plan",
            version=1,
            symbol=SYMBOL,
            plan_hash="1" * 64,
            status="ACTIVE",
            payload_json="{}",
            source_id="source-1",
            created_at=stamp,
        )
    )
    writer.flush()
    writer.add(ActivePlan(symbol=SYMBOL, plan_version_id=plan, activated_at=stamp))


def _insert_corrected_bar(writer):
    MarketHistoryRepository(writer).upsert_daily_bars(_raw(1030, days=DAYS[1:2]))


@pytest.mark.parametrize(
    ("seeded", "change"),
    [
        (DAYS, _correct_bar),
        ((DAYS[0], DAYS[2]), _insert_corrected_bar),
        (DAYS, _close_day),
        (DAYS, _suspension),
    ],
    ids=["updated-bar", "inserted-bar", "calendar", "suspension"],
)
def test_uncaptured_first_publication_rejects_committed_semantic_change(
    sessions, seeded, change
):
    """F03: the original three-argument publish has no captured rows to compare."""
    _seed(sessions, days=seeded)
    with sessions.begin() as writer:
        _activate(writer)
    store = SeriesStore(sessions)
    revision = store.revision(SYMBOL)
    with sessions.begin() as writer:
        change(writer)
    assert store.revision(SYMBOL) == revision == 0
    with pytest.raises(StaleReadError):
        store.publish(SYMBOL, revision, sample())
    assert store.revision(SYMBOL) == 0
    assert asyncio.run(store.current(SYMBOL)) is None
    with sessions() as session:
        assert list(session.scalars(select(MarketSeries.series_hash))) == []


def test_uncaptured_first_publication_ignores_rollback_same_values_and_other_facts(sessions):
    _seed(sessions)
    with sessions.begin() as writer:
        _activate(writer)
    store = SeriesStore(sessions)
    revision = store.revision(SYMBOL)
    with sessions() as writer:
        _correct_bar(writer)
        _close_day(writer)
        _suspension(writer)
        writer.flush()
        writer.rollback()
    with sessions.begin() as writer:
        # Same values with a later receipt, and an identical calendar rewrite.
        MarketHistoryRepository(writer).upsert_daily_bars(_raw(minute=30))
        MarketReferenceRepository(writer).upsert_trading_days(_calendar())
        _suspension(writer, fact_id="note", kind="MANUAL_NOTE")
        _suspension(writer, fact_id="old-plan", plan="plan-v0")
        target = {"plan_version_id": "plan-v1"}
        _suspension(writer, fact_id="reviewed", reviewed_fact_target=target)
        _suspension(writer, date(2026, 11, 10), fact_id="later")
    digest = store.publish(SYMBOL, revision, sample())
    assert store.revision(SYMBOL) == 1
    assert asyncio.run(store.current(SYMBOL))["seriesHash"] == digest


def test_uncaptured_first_publication_accepts_matching_suspension(sessions):
    _seed(sessions, days=(DAYS[0], DAYS[2]))
    with sessions.begin() as writer:
        _activate(writer)
        _suspension(writer)
    payload = sample()
    payload["raw"].pop(1)
    payload["suspendedDates"] = [str(DAYS[1])]
    store = SeriesStore(sessions)
    digest = store.publish(SYMBOL, store.revision(SYMBOL), rebuild_verified_history(payload))
    assert asyncio.run(store.current(SYMBOL))["suspendedDates"] == [str(DAYS[1])]
    assert store.revision(SYMBOL) == 1 and digest


@pytest.mark.parametrize("provenance", (True, False), ids=["suspend_d", "unlabelled"])
def test_uncaptured_first_publication_without_plan_needs_provider_provenance(
    sessions, provenance,
):
    """F10: a no-plan suspension claim must carry the fetch's own suspend_d provenance."""
    _seed(sessions, days=(DAYS[0], DAYS[2]))
    payload = sample()
    payload["raw"].pop(1)
    payload["suspendedDates"] = [str(DAYS[1])]
    if provenance:
        payload["providerSuspendedDates"] = [str(DAYS[1])]
    store = SeriesStore(sessions)
    rebuilt = rebuild_verified_history(payload)
    if provenance:
        digest = store.publish(SYMBOL, store.revision(SYMBOL), rebuilt)
        current = asyncio.run(store.current(SYMBOL))
        assert current["seriesHash"] == digest
        assert current["providerSuspendedDates"] == [str(DAYS[1])]
    else:
        with pytest.raises(StaleReadError):
            store.publish(SYMBOL, store.revision(SYMBOL), rebuilt)
        assert asyncio.run(store.current(SYMBOL)) is None


def test_provider_provenance_never_hides_an_unclaimed_plan_fact(sessions):
    _seed(sessions, days=(DAYS[0], DAYS[2]))
    with sessions.begin() as writer:
        _activate(writer)
        _suspension(writer, DAYS[0], fact_id="plan-day")
    payload = sample()
    payload["raw"].pop(1)
    payload["suspendedDates"] = [str(DAYS[1])]
    payload["providerSuspendedDates"] = [str(DAYS[1])]
    store = SeriesStore(sessions)
    with pytest.raises(StaleReadError):
        store.publish(SYMBOL, store.revision(SYMBOL), rebuild_verified_history(payload))


def _legacy_suspended():
    """A pre-F10 verified history: a claimed suspension without provenance labels."""
    payload = sample()
    payload["raw"].pop(1)
    payload["suspendedDates"] = [str(DAYS[1])]
    return rebuild_verified_history(payload)


def _committed_calendar(writer):
    MarketReferenceRepository(writer).upsert_trading_days(_calendar())


def _committed_bar_on_claimed_day(writer):
    _insert_bar(writer)


@pytest.mark.parametrize(
    "evidence",
    [None, _committed_calendar, _committed_bar_on_claimed_day, _activate],
    ids=["no-evidence", "calendar-open", "official-bar", "active-plan"],
)
def test_uncaptured_legacy_history_without_plan_publishes_unless_contradicted(
    sessions, evidence
):
    """F10 compatibility: legacy three-argument publish of a verified no-plan history."""
    if evidence is not None:
        with sessions.begin() as writer:
            evidence(writer)
    store = SeriesStore(sessions)
    body = _legacy_suspended()
    assert "providerSuspendedDates" not in body
    if evidence is None:
        digest = store.publish(SYMBOL, 0, body)
        current = asyncio.run(store.current(SYMBOL))
        assert current["seriesHash"] == digest
        assert current["suspendedDates"] == [str(DAYS[1])]
        assert store.revision(SYMBOL) == 1
        return
    with pytest.raises(StaleReadError):
        store.publish(SYMBOL, 0, body)
    assert store.revision(SYMBOL) == 0
    assert asyncio.run(store.current(SYMBOL)) is None
    with sessions() as session:
        assert list(session.scalars(select(MarketSeries.series_hash))) == []


def test_legacy_compatibility_never_admits_an_unknown_gap(sessions):
    store = SeriesStore(sessions)
    payload = sample()
    payload["raw"].pop(1)
    with pytest.raises(ResearchMarketError, match="DAILY_SESSION_OR_SUSPENSION_UNVERIFIED"):
        store.publish(SYMBOL, 0, payload)
    assert store.revision(SYMBOL) == 0


def test_explicit_provider_field_keeps_strict_check_without_committed_rows(sessions):
    """A labelled payload cannot fall back to legacy tolerance for its unproven days."""
    labelled = {**_legacy_suspended(), "providerSuspendedDates": []}
    with sessions() as session:
        assert not _contradicts_committed(session, SYMBOL, _legacy_suspended())
        assert _contradicts_committed(session, SYMBOL, labelled)
    # The publish path rejects the same labelled body before writing anything.
    store = SeriesStore(sessions)
    with pytest.raises(ResearchMarketError):
        store.publish(SYMBOL, 0, labelled)
    assert store.revision(SYMBOL) == 0


SECOND_SZ = "002345.SZ"
SH_SYMBOL = "600123.SH"


def _publish_market(sessions):
    store = SeriesStore(sessions)
    hashes = {
        symbol: store.publish(symbol, 0, sample(symbol=symbol))
        for symbol in (SYMBOL, SECOND_SZ, SH_SYMBOL)
    }
    assert all(store.revision(symbol) == 1 for symbol in hashes)
    return store, hashes


def _head(session, symbol):
    return session.get(MarketSeriesHead, (symbol, "DAILY", "Tushare"), populate_existing=True)


def test_first_calendar_write_equal_to_sealed_series_keeps_same_market_heads_current(sessions):
    """F19: a first table write that repeats the sealed calendar is not a correction."""
    store, hashes = _publish_market(sessions)
    with sessions() as session:
        assert MarketReferenceRepository(session).list_trading_days("SZSE", DAYS[0], DAYS[-1]) == ()
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days(_calendar()[1:2])
    # An overlapping batch that repeats the stored and sealed rows changes nothing either.
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days(_calendar())
    for symbol, digest in hashes.items():
        assert store.revision(symbol) == 1
        assert store.pending(symbol) is None
        assert asyncio.run(store.current(symbol))["seriesHash"] == digest
    with sessions() as session:
        for symbol in hashes:
            head = _head(session, symbol)
            assert not head.dirty and head.changes_json == "{}"


def test_first_calendar_write_correction_dirties_only_affected_heads_in_same_transaction(
    sessions,
):
    """F19: a real correction still fences every covering head inside its own commit."""
    store, hashes = _publish_market(sessions)
    closed = _calendar()[1].model_copy(update={"is_open": False})
    outside = _calendar()[1].model_copy(
        update={"cal_date": date(2026, 11, 20), "is_open": False}
    )
    with sessions() as writer:
        MarketReferenceRepository(writer).upsert_trading_days([closed, outside])
        writer.flush()
        assert _head(writer, SYMBOL).dirty and _head(writer, SECOND_SZ).dirty
        assert not _head(writer, SH_SYMBOL).dirty
        writer.rollback()
    assert all(store.revision(symbol) == 1 for symbol in hashes)
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days([closed, outside])
    for symbol in (SYMBOL, SECOND_SZ):
        assert store.revision(symbol) == 2
        assert asyncio.run(store.current(symbol)) is None
        with sessions() as session:
            staged = json.loads(_head(session, symbol).changes_json)["calendar"]
        # Only the in-range date is staged. The out-of-range date never touches the head.
        assert set(staged) == {str(DAYS[1])} and staged[str(DAYS[1])]["is_open"] is False
    assert store.revision(SH_SYMBOL) == 1
    assert asyncio.run(store.current(SH_SYMBOL))["seriesHash"] == hashes[SH_SYMBOL]
    # Repeating the already staged correction is an overlap, not another revision.
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days([closed])
    assert store.revision(SYMBOL) == store.revision(SECOND_SZ) == 2
    # Restoring the sealed value is a further real change relative to the staged one.
    with sessions.begin() as writer:
        MarketReferenceRepository(writer).upsert_trading_days(_calendar()[1:2])
    assert store.revision(SYMBOL) == store.revision(SECOND_SZ) == 3
    assert store.revision(SH_SYMBOL) == 1


def test_unverifiable_sealed_calendar_falls_back_to_treating_rows_as_changed(sessions):
    """F19: without a verifiable sealed calendar, a covering write keeps the old fence."""
    _, hashes = _publish_market(sessions)
    with sessions() as session:
        sealed = _head(session, SYMBOL)
        assert _effective_calendar(session, sealed, {})[str(DAYS[1])] == (True, str(DAYS[0]))
        missing = MarketSeriesHead(
            symbol=SYMBOL, interval="DAILY", source="Tushare", series_hash="0" * 64
        )
        assert _effective_calendar(session, missing, {}) is None
        foreign = MarketSeriesHead(
            symbol=SECOND_SZ, interval="DAILY", source="Tushare", series_hash=hashes[SYMBOL]
        )
        assert _effective_calendar(session, foreign, {}) is None


def _with_duplicates():
    payload = sample()
    payload["factorDuplicateEvidence"] = {
        str(DAYS[0]): ["1.0", "1", "01"],
        str(DAYS[1]): ["1.00", "1"],
    }
    return rebuild_verified_history(payload)


def test_pending_factor_correction_clears_only_superseded_duplicate_evidence(sessions):
    store = SeriesStore(sessions)
    body = _with_duplicates()
    first = store.publish(SYMBOL, 0, body)
    with sessions.begin() as writer:
        head = _head(writer, SYMBOL)
        head.dirty = True
        head.source_revision += 1
        head.changes_json = json.dumps({"factors": {str(DAYS[1]): "2"}})
    pending = store.pending(SYMBOL)
    assert pending["factors"][str(DAYS[1])] == "2"
    assert pending["factorDuplicateEvidence"] == {str(DAYS[0]): ["1.0", "1", "01"]}
    rebuilt = rebuild_verified_history(pending)
    assert rebuilt["factorDuplicateEvidence"] == {str(DAYS[0]): ["1.0", "1", "01"]}
    # The prior revision stays immutable, including its duplicate evidence.
    pinned = asyncio.run(store.pinned(SYMBOL, first))
    assert pinned["factorDuplicateEvidence"] == body["factorDuplicateEvidence"]
    assert pinned["factors"][str(DAYS[1])] == "1"


def test_pending_correction_of_every_duplicate_date_omits_the_evidence(sessions):
    store = SeriesStore(sessions)
    store.publish(SYMBOL, 0, _with_duplicates())
    with sessions.begin() as writer:
        head = _head(writer, SYMBOL)
        head.dirty = True
        head.source_revision += 1
        head.changes_json = json.dumps(
            {"factors": {str(DAYS[0]): "3", str(DAYS[1]): "1.5"}}
        )
    pending = store.pending(SYMBOL)
    assert "factorDuplicateEvidence" not in pending
    assert "factorDuplicateEvidence" not in rebuild_verified_history(pending)


def test_pending_same_value_reobservation_keeps_duplicate_evidence(sessions):
    store = SeriesStore(sessions)
    body = _with_duplicates()
    store.publish(SYMBOL, 0, body)
    with sessions.begin() as writer:
        head = _head(writer, SYMBOL)
        head.dirty = True
        head.source_revision += 1
        # Same number at another scale for DAYS[0]; a true change for DAYS[1].
        head.changes_json = json.dumps(
            {"factors": {str(DAYS[0]): "1.000", str(DAYS[1]): "2"}}
        )
    pending = store.pending(SYMBOL)
    assert pending["factorDuplicateEvidence"] == {str(DAYS[0]): ["1.0", "1", "01"]}
    rebuilt = rebuild_verified_history(pending)
    assert rebuilt["factorDuplicateEvidence"] == {str(DAYS[0]): ["1.0", "1", "01"]}


def test_publish_rejects_stale_conflicting_duplicate_evidence(sessions):
    store = SeriesStore(sessions)
    stale = _with_duplicates()
    stale["factors"][str(DAYS[1])] = "2"
    with pytest.raises(ResearchMarketError, match="PRICE_BASIS_UNVERIFIED"):
        store.publish(SYMBOL, 0, stale)
    assert store.revision(SYMBOL) == 0
