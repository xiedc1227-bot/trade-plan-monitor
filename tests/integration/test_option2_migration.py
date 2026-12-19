"""V16 verifies the current package's feature-off path. Never stamp a revision."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path
from shutil import copyfile

import pytest
from tests.integration.external_fixture import append_event, save_target
from tests.integration.test_daily_plan_chain import Chain, activated_chain, ready_chain
from tests.integration.test_daily_simulation import command, inventory
from tests.integration.test_live_pipeline_acceptance import NOW, _write_configuration_and_evidence
from tests.integration.test_sqlite_repositories import _downgrade_to, _upgrade_to

from trade_plan_monitor.state.backup import SQLiteBackupService, verify_sqlite_backup
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.external_delivery_repository import ExternalStore
from trade_plan_monitor.state.models import DeliveryAttempt
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchImport
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)
from trade_plan_monitor.web import plan_service
from trade_plan_monitor.web.monitor_composition import create_monitor_composition

PREVIOUS = "0031_official_close_revocation"
RESEARCH = "0032_research"
HEAD = "0033_external_delivery"
EXTERNAL = ("notification_targets", "external_deliveries", "external_delivery_attempts")
BUSINESS = ("plan_version", "plan_source", "daily_plan_record", "alert_event", "delivery_attempt")


def _snapshot(db: Path, tables=BUSINESS):
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        return {
            name: (len(rows), content_hash(rows))
            for name in tables
            for rows in [connection.execute(f"SELECT * FROM {name} ORDER BY 1,2").fetchall()]
        }


def _version(db):
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]


async def _open_both_with_disabled_features(db, config):
    plans = plan_service.PersistentPlanWebLifecycle(database_path=db)
    await plans.start()
    await plans.stop()
    monitor = create_monitor_composition(config_path=config, database_path=db)
    owner = monitor._runtime._liveness_owner
    await owner.validate_configuration()
    assert not monitor.research_configuration.enabled
    await owner.open_database()
    await owner.close_database()


def test_upgrade_and_compatible_restarts_preserve_simulation_drafts_and_receipts(
    tmp_path,
    monkeypatch,
):
    original = tmp_path / "daily.sqlite"
    with monkeypatch.context() as setup:
        # Open an actual 0031 schema with the original public business commands.
        setup.setattr(
            plan_service, "upgrade_database", lambda engine: _upgrade_to(engine, PREVIOUS)
        )
        with activated_chain(tmp_path) as old:
            old.now = old.now.replace(hour=16)
            _, ready = ready_chain(old)
            signal = ready.snapshot["signals"][0]
            assert len(ready.event_ids) == 1
            action = command(old, signal)
            assert _version(original) == PREVIOUS
            before = _snapshot(original)
            backup = SQLiteBackupService(original, tmp_path / "backups").create()
    assert verify_sqlite_backup(backup.path).integrity_check == "ok"
    isolated = tmp_path / "isolated"
    isolated.mkdir()
    db = isolated / "daily.sqlite"
    copyfile(backup.path, db)
    engine = create_sqlite_engine(db)
    try:
        _upgrade_to(engine, RESEARCH)
        assert _version(db) == RESEARCH
        assert _snapshot(db) == before
        intermediate = SQLiteBackupService(db, isolated / "backups").create()
        assert verify_sqlite_backup(intermediate.path).integrity_check == "ok"
    finally:
        engine.dispose()
    upgraded = Chain(isolated)
    upgraded.now = old.now
    with upgraded.client:
        assert _version(db) == HEAD
        assert _snapshot(db) == before
        receipt = upgraded.post("simulated-trades", action, key="once")
        assert receipt["quantity"] == 100 and inventory(upgraded)["totalQty"] == 200
        draft = upgraded.activate(version=2, activation_revision=1, review=False)
        with upgraded.plans._unit_of_work() as work:
            session = work.daily.session
            session.add(
                DeliveryAttempt(
                    id="m1-receipt",
                    event_id=ready.event_ids[0],
                    channel="IN_APP",
                    attempt=1,
                    status="SENT",
                    delivered_at=old.now.isoformat(),
                )
            )
            body = {"symbol": upgraded.plan.symbol, "sectionA": "offline"}
            ResearchRepository(session).append_document(
                ResearchDocument(
                    document_id="proposal",
                    kind="PROPOSAL",
                    symbol=upgraded.plan.symbol,
                    as_of=old.now.isoformat(),
                    schema_version="v1",
                    content_hash=content_hash(body),
                    payload=canonical_json(body),
                    created_at=old.now.isoformat(),
                )
            )
            session.add(
                ResearchImport(
                    import_id="import",
                    proposal_id="proposal",
                    provider_id="offline",
                    model_binding_hash="a" * 64,
                    original_source_hash="b" * 64,
                    plan_version_id=draft["id"],
                )
            )
            work.commit()
    engine = create_sqlite_engine(db)
    try:
        # Simulate a positive receipt for an independent committed event. Switch
        # off before capturing the baseline, with no actual transport configured.
        sessions = create_session_factory(engine)
        store = ExternalStore(sessions)
        target = save_target(store, now=old.now)
        event = append_event(sessions, now=old.now)
        assert store.scan(target, old.now) == 1
        (job,) = store.due(old.now)
        assert job.event_id == str(event.event_id)
        started = store.start(store.claim(job, old.now), old.now)
        sent = store.finish(started, old.now, "SENT", "ACCEPTED")
        store.reconcile(target, old.now, active=False)
    finally:
        engine.dispose()
    tracked = (*BUSINESS, "research_imports", "research_documents", *EXTERNAL)
    after = _snapshot(db, tracked)
    assert after["plan_version"][0] == before["plan_version"][0] + 1
    assert after["delivery_attempt"][0] == before["delivery_attempt"][0] + 1
    assert after["research_imports"][0] == 1
    assert all(after[name][0] == 1 for name in EXTERNAL)
    config = _write_configuration_and_evidence(isolated, observed_at=NOW, include_index=False)
    for _ in range(2):
        asyncio.run(_open_both_with_disabled_features(db, config))
        assert _snapshot(db, tracked) == after
    engine = create_sqlite_engine(db)
    try:
        with pytest.raises(RuntimeError, match="refuses to discard"):
            _downgrade_to(engine, PREVIOUS)
        upgrade_database(engine)
        assert _version(db) == HEAD and _snapshot(db, tracked) == after
        store = ExternalStore(create_session_factory(engine))
        assert store.recover(old.now, startup=True) == 0
        assert store.due(old.now) == []
        assert store.delivery(sent.delivery_id) == sent
        assert [a.status for a in store.attempts(sent.delivery_id)] == ["SENT"]
    finally:
        engine.dispose()
    reopened = Chain(isolated)
    reopened.now = upgraded.now
    with reopened.client:
        assert reopened.post("simulated-trades", action, key="once") == receipt
        assert inventory(reopened)["totalQty"] == 200
    assert _snapshot(db, tracked) == after
    assert _version(original) == PREVIOUS and _snapshot(original) == before
