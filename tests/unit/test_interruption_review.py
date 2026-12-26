"""Synthetic SQLite coverage for the long-downtime review gate."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select, update

from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.interruption_review import (
    ReviewConflict,
    admit_startup,
    confirm_review,
    preview_review,
)
from trade_plan_monitor.state.models import (
    ActivePlan,
    AuditLog,
    PlanActivationState,
    PlanSource,
    PlanVersion,
    PositionInventoryState,
    RuntimeLiveness,
)

NOW = datetime(2026, 12, 26, 10, tzinfo=ZoneInfo("Asia/Shanghai"))
LAST = NOW - timedelta(hours=121)
SYMBOL = "600000.SH"


@pytest.fixture
def open_db(tmp_path):
    engines = []

    def open_factory():
        engine = create_sqlite_engine(tmp_path / "state.db")
        engines.append(engine)
        upgrade_database(engine)
        return create_session_factory(engine)

    yield open_factory
    for engine in engines:
        engine.dispose()


def seed(factory, *symbols, last=LAST):
    stamp = LAST.isoformat()
    with factory.begin() as db:
        db.add(RuntimeLiveness(id=1, schema_version=1, revision=3, last_alive_at=last.isoformat()))
        db.add(PlanSource(id="source", source_text="x", source_hash="a" * 64, created_at=stamp))
        db.flush()
        for symbol in symbols:
            db.add(PlanVersion(
                id=f"v-{symbol}", plan_id=symbol, version=1, symbol=symbol, plan_hash="b" * 64,
                status="ACTIVE", payload_json="{}", source_id="source", created_at=stamp,
            ))
            db.flush()
            db.add(ActivePlan(symbol=symbol, plan_version_id=f"v-{symbol}", activated_at=stamp))
            db.add(PlanActivationState(
                symbol=symbol, plan_version_id=f"v-{symbol}", revision=0, changed_at=stamp,
            ))


def heartbeat(factory):
    with factory() as db:
        row = db.get(RuntimeLiveness, 1)
        return row.revision, row.last_alive_at


def audit_count(factory):
    with factory() as db:
        return db.scalar(select(func.count()).select_from(AuditLog))


def test_blocked_until_confirmed_and_confirmation_survives_restart(open_db):
    factory = open_db()
    seed(factory, "600001.SH", SYMBOL)
    with factory.begin() as db:
        assert admit_startup(db, NOW, 3) is None
    with factory.begin() as db:
        review = preview_review(db, NOW)
        assert [p.symbol for p in review.plans] == [SYMBOL, "600001.SH"]
        assert len(review.fingerprint) == 64 and not review.confirmed
    with factory.begin() as db:
        confirm_review(db, NOW, review.fingerprint)
    assert heartbeat(factory) == (3, LAST.isoformat())

    restarted = open_db()
    later = NOW + timedelta(minutes=1)
    with restarted.begin() as db:
        assert preview_review(db, later).confirmed
        assert not preview_review(db, NOW - timedelta(minutes=1)).confirmed
        assert not preview_review(db, NOW + timedelta(days=1)).confirmed
    with pytest.raises(ReviewConflict), restarted.begin() as db:
        admit_startup(db, later, 2)
    with restarted.begin() as db:
        assert admit_startup(db, later, 3).revision == 4
    assert heartbeat(restarted) == (4, later.isoformat())


def test_duplicate_and_rollback(open_db):
    factory = open_db()
    seed(factory, SYMBOL)
    with factory() as db:
        fingerprint = preview_review(db, NOW).fingerprint
        db.rollback()
        confirm_review(db, NOW, fingerprint)
        db.rollback()
    assert audit_count(factory) == 0
    with factory.begin() as db:
        confirm_review(db, NOW, fingerprint)
    with pytest.raises(ReviewConflict), factory.begin() as db:
        confirm_review(db, NOW, fingerprint)
    assert audit_count(factory) == 1
    with factory() as db:
        assert admit_startup(db, NOW, 3).revision == 4
        db.rollback()
    assert heartbeat(factory) == (3, LAST.isoformat())


@pytest.mark.parametrize(
    "change", ["inventory", "simulation", "activation", "version", "heartbeat"],
)
def test_changed_evidence_invalidates_review(open_db, change):
    factory = open_db()
    seed(factory, SYMBOL)
    with factory.begin() as db:
        fingerprint = preview_review(db, NOW).fingerprint
    with factory.begin() as db:
        confirm_review(db, NOW, fingerprint)
    with factory.begin() as db:
        if change == "inventory":
            db.add(PositionInventoryState(symbol=SYMBOL, revision=1))
        elif change == "version":
            db.execute(update(PlanVersion).values(revision=1))
        elif change == "heartbeat":
            stamp = (LAST - timedelta(minutes=1)).isoformat()
            db.execute(update(RuntimeLiveness).values(last_alive_at=stamp))
        elif change == "simulation":
            db.add(DailyRecord(
                id=f"simulation-position-{SYMBOL}", kind="POSITION", symbol=SYMBOL, lineage="x",
                revision=0, payload_json="{}", created_at="x", updated_at="x",
            ))
        else:
            db.execute(update(ActivePlan).values(revision=1))
            db.execute(update(PlanActivationState).values(revision=1))
    with pytest.raises(ReviewConflict), factory.begin() as db:
        confirm_review(db, NOW, fingerprint)
    with factory.begin() as db:
        assert admit_startup(db, NOW, 3) is None


def test_empty_plans_admit_without_review(open_db):
    factory = open_db()
    seed(factory)
    with factory.begin() as db:
        fingerprint = preview_review(db, NOW).fingerprint
    with pytest.raises(ReviewConflict), factory.begin() as db:
        confirm_review(db, NOW, fingerprint)
    with factory.begin() as db:
        assert admit_startup(db, NOW, 3).last_alive_at == NOW


@pytest.mark.parametrize("last", [None, NOW - timedelta(hours=120), NOW + timedelta(seconds=1)])
def test_missing_unexpired_or_future_heartbeat_conflicts(open_db, last):
    factory = open_db()
    if last is not None:
        seed(factory, last=last)
    with pytest.raises(ReviewConflict), factory.begin() as db:
        preview_review(db, NOW)
    if last == NOW - timedelta(hours=120):
        with factory.begin() as db:
            assert admit_startup(db, NOW, 3).revision == 4
    else:
        with pytest.raises(ReviewConflict), factory.begin() as db:
            admit_startup(db, NOW, 3)


@pytest.mark.parametrize("values", [{"status": "SUPERSEDED"}, {"symbol": "600009.SH"}])
def test_invalid_plan_identity_conflicts(open_db, values):
    factory = open_db()
    seed(factory, SYMBOL)
    with factory.begin() as db:
        db.execute(update(PlanVersion).values(**values))
    with pytest.raises(ReviewConflict), factory.begin() as db:
        preview_review(db, NOW)


def test_more_than_ten_plans_conflicts(open_db):
    factory = open_db()
    seed(factory, *(f"6000{i:02}.SH" for i in range(11)))
    with pytest.raises(ReviewConflict), factory.begin() as db:
        preview_review(db, NOW)


@pytest.mark.parametrize("missing", [ActivePlan, PlanActivationState])
def test_orphan_active_version_cannot_be_admitted_as_empty(open_db, missing):
    factory = open_db()
    seed(factory, SYMBOL)
    with factory.begin() as db:
        db.query(missing).delete()
    with pytest.raises(ReviewConflict), factory.begin() as db:
        admit_startup(db, NOW, 3)
    assert heartbeat(factory) == (3, LAST.isoformat())


def test_clock_adjustment_cannot_clear_a_recorded_pause(open_db):
    factory = open_db()
    seed(factory, SYMBOL)
    corrected = LAST + timedelta(hours=120)
    for at in (NOW, corrected, corrected):
        with factory.begin() as db:
            assert admit_startup(db, at, 3) is None
    assert audit_count(factory) == 1
    with factory.begin() as db:
        confirm_review(db, corrected, preview_review(db, corrected).fingerprint)
    with factory.begin() as db:
        assert admit_startup(db, corrected, 3).revision == 4
    assert audit_count(factory) == 2


def test_two_concurrent_confirmations_record_only_one_decision(open_db):
    factory = open_db()
    seed(factory, SYMBOL)
    with factory() as db:
        fingerprint = preview_review(db, NOW).fingerprint
    ready = Barrier(2, timeout=5)

    def attempt():
        ready.wait()
        try:
            with factory.begin() as db:
                confirm_review(db, NOW, fingerprint)
        except ReviewConflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [False, True]
    assert audit_count(factory) == 1
    assert heartbeat(factory) == (3, LAST.isoformat())
