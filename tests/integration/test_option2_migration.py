"""R08 and V16. Exercise post-upgrade writes only on disposable online backup copies."""

import asyncio
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from shutil import copyfile

import pytest
from alembic import command as migrate
from alembic.config import Config
from external_fixture import append_event
from notification_fixture import Scenario
from option2_compat import check_migration_chain, open_both, open_plans, probe_wheel
from research_proposal_fixture import configure
from test_research_import import Model, _client, _draft, _prepare, _wait
from test_research_snapshots import Runtime, client_for, snapshot, submit, wait_job
from tests.integration.test_current_plan_api import post
from tests.integration.test_daily_plan_chain import Chain, activated_chain, ready_chain
from tests.integration.test_daily_simulation import command, inventory

from trade_plan_monitor.config import NotificationConfiguration, ResearchConfiguration
from trade_plan_monitor.state import database
from trade_plan_monitor.state.backup import SQLiteBackupService, verify_sqlite_backup
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.models import DeliveryAttempt
from trade_plan_monitor.state.research_repository import content_hash
from trade_plan_monitor.web import plan_service

PREVIOUS = "0031_official_close_revocation"
RESEARCH = "0032_research"
HEAD = "0033_external_delivery"
EXTERNAL = ("notification_targets", "external_deliveries", "external_delivery_attempts")
BUSINESS = (
    "plan_version",
    "plan_source",
    "plan_version_review",
    "plan_review_provenance",
    "active_plan",
    "plan_activation_state",
    "plan_extraction_review",
    "source_coverage_assessment",
    "source_coverage_input",
    "source_coverage_review",
    "daily_plan_record",
    "simulation_capital_book",
    "simulation_capital_event",
    "position_lot",
    "position_inventory_state",
    "position_inventory_confirmation",
    "position_opening_balance",
    "alert_event",
    "delivery_attempt",
    "request_idempotency",
)
RESEARCH_TABLES = (
    "market_series",
    "market_series_heads",
    "research_imports",
    "research_documents",
    "research_jobs",
)
TRACKED = (*BUSINESS, *RESEARCH_TABLES, *EXTERNAL)


def _migrate(engine, revision, direction=migrate.upgrade):
    # Resolve the installed package as well as the editable checkout.
    config = Config()
    config.set_main_option("script_location", str(Path(database.__file__).with_name("migrations")))
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        direction(config, revision)


def test_refuse_0031_only_legacy_build_before_database_access(tmp_path):
    migrations = tmp_path / "migrations"
    versions = migrations / "versions"
    versions.mkdir(parents=True)
    (versions / "legacy.py").write_text(
        f'revision = "{PREVIOUS}"\ndown_revision = None\n', encoding="utf-8"
    )
    for revision in (RESEARCH, HEAD):
        with pytest.raises(AssertionError, match="incompatible wheel migration head"):
            check_migration_chain(migrations, revision)


def _snapshot(db: Path, tables=BUSINESS, *, backup=False):
    # Include composite primary keys, deduplication receipts and full, ordered row contents.
    uri = db.as_uri() + ("?immutable=1" if backup else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        result = {}
        for name in tables:
            info = conn.execute(f"PRAGMA table_info({name})").fetchall()
            primary = [col[0] for col in sorted(info, key=lambda col: col[5]) if col[5]]
            assert primary, name
            order = ",".join(str(index + 1) for index in primary)
            rows = conn.execute(f"SELECT * FROM {name} ORDER BY {order}").fetchall()
            keys = tuple(tuple(row[index] for index in primary) for row in rows)
            result[name] = len(rows), keys, content_hash(rows)
        return result


def _backup(db, tables):
    receipt = SQLiteBackupService(db, db.parent / "backups").create()
    assert verify_sqlite_backup(receipt.path).integrity_check == "ok"
    assert _snapshot(receipt.path, tables, backup=True) == _snapshot(db, tables)
    return receipt.path


def _version(db):
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]


class _SupplementRuntime(Runtime):
    research_configuration = ResearchConfiguration(
        enabled=True,
        auto_fetch_company_data=True,
        tushare_supplements=("anns_d",),
        supplement_scope="offline-demo-v1",
    )
    collected = 0

    def check_supplement(self, source):
        assert source == "anns_d"

    async def fetch_supplement(self, source, symbol, day):
        self.check_supplement(source)
        self.collected += 1
        return [
            {
                "ts_code": symbol,
                "ann_date": day.strftime("%Y%m%d"),
                "rec_time": "10:30:00",
                "title": "样本公告",
            }
        ]


def _historical_sample(sessions):
    runtime = _SupplementRuntime(sessions)
    with client_for(runtime) as client:
        job = wait_job(client, submit(client, allowFetch=True))
        saved = snapshot(client, job)
        (ref,) = saved["evidence"]["collection"]["supplementSources"]
        assert ref["source"] == "anns_d" and ref["fetchedAt"] < ref["expiresAt"]
        assert runtime.collected == 1
        return job, saved


def _new_import(db, sessions):
    runtime, model = Runtime(sessions), Model()
    with _client(runtime, configure(runtime, db.parent), model, database=db) as client:
        request = _prepare(client, model)
        result = _wait(client, post(client, "plan-extractions", request, 202))
        payload = _draft(client, request, result)
        draft = post(client, "plan-drafts", payload, key="save-import")
        assert len(model.requests) == 3 and draft["status"] == "DRAFT"
        return payload, draft


def _assert_import(db, payload, draft):
    with closing(sqlite3.connect(db)) as conn:
        (row,) = conn.execute(
            """SELECT v.status, p.origin, p.extraction_id, i.extraction_id, d.kind,
                      i.original_source_hash, i.submitted_source_hash, s.source_hash,
                      p.source_hash, e.source_hash, s.source_text
               FROM plan_version v
               JOIN plan_review_provenance p ON p.plan_version_id=v.id
               JOIN plan_source s ON s.id=v.source_id
               JOIN research_imports i ON i.plan_version_id=v.id
               JOIN research_documents d ON d.document_id=i.proposal_id
               JOIN plan_extraction_review e ON e.id=i.extraction_id
               WHERE v.id=? AND i.import_id=?""",
            (draft["id"], payload["researchImportId"]),
        ).fetchall()
        extraction = payload["extractionId"]
        digest = sha256(payload["sourceText"].encode()).hexdigest()
        assert row == (
            "DRAFT",
            "AI_EXTRACTION",
            extraction,
            extraction,
            "PROPOSAL",
            digest,
            digest,
            digest,
            digest,
            digest,
            payload["sourceText"],
        )


def _open_with_one_batch_off(db, config, baseline):
    # Configuration changes exercise real process baselines. No producer or sender is started.
    for off in ("cache", "charts", "research", "proposal", "ordinary", "supplement", "external"):
        research = off != "research"
        proposal = research and off != "proposal"
        profile = {
            "cache": {"enabled": off != "cache"},
            "charts": {"enhanced_enabled": off != "charts"},
            "research": {
                "enabled": research,
                "proposal_enabled": proposal,
                "ordinary_rules_enabled": proposal and off != "ordinary",
                "auto_fetch_company_data": research and off != "supplement",
                "tushare_supplements": ("stock_basic", "daily_basic", "anns_d"),
                "supplement_scope": "offline-demo-v1",
            },
            "notifications": {"external_enabled": off != "external"},
        }
        config.write_text(json.dumps(profile), encoding="utf-8")
        settings = asyncio.run(open_both(db, config))
        for name, section in profile.items():
            for key, value in section.items():
                assert getattr(getattr(settings, name), key) == value
        assert _snapshot(db, TRACKED) == baseline, off
        _backup(db, TRACKED)
    config.write_text("{}", encoding="utf-8")
    asyncio.run(open_both(db, config))
    assert _snapshot(db, TRACKED) == baseline


def _insert_receipt(chain, event_id):
    with chain.plans._unit_of_work() as work:
        work.daily.session.add(
            DeliveryAttempt(
                id="m1-receipt",
                event_id=event_id,
                channel="IN_APP",
                attempt=1,
                status="SENT",
                delivered_at=chain.now.isoformat(),
            )
        )
        work.commit()


@pytest.mark.parametrize("batch", [RESEARCH, HEAD])
def test_upgrade_and_compatible_restarts_preserve_simulation_drafts_and_receipts(
    tmp_path,
    monkeypatch,
    batch,
):
    original = tmp_path / "daily.sqlite"
    with monkeypatch.context() as setup:
        # Build a real 0031 database using the original public business commands.
        setup.setattr(plan_service, "upgrade_database", lambda engine: _migrate(engine, PREVIOUS))
        with activated_chain(tmp_path) as old:
            old.now = old.now.replace(hour=16)
            _, ready = ready_chain(old)
            signal = ready.snapshot["signals"][0]
            assert len(ready.event_ids) == 1
            action = command(old, signal)
            assert _version(original) == PREVIOUS
            before = _snapshot(original)
            backup = _backup(original, BUSINESS)
    isolated = tmp_path / "isolated"
    isolated.mkdir()
    config = isolated / "compat.yaml"
    config.write_text("{}", encoding="utf-8")
    db = isolated / "daily.sqlite"
    copyfile(backup, db)
    engine = create_sqlite_engine(db)
    try:
        _migrate(engine, RESEARCH)
        assert _version(db) == RESEARCH and _snapshot(db) == before
        _backup(db, (*BUSINESS, *RESEARCH_TABLES))
    finally:
        engine.dispose()
    upgraded = Chain(isolated)
    upgraded.now = old.now
    with monkeypatch.context() as setup:
        if batch == RESEARCH:
            # Limit only the initial fixture to the packaged 0032 scripts.
            setup.setattr(
                plan_service, "upgrade_database", lambda engine: _migrate(engine, RESEARCH)
            )
        with upgraded.client:
            assert _version(db) == batch and _snapshot(db) == before
            receipt = upgraded.post("simulated-trades", action, key="once")
            assert receipt["quantity"] == 100 and inventory(upgraded)["totalQty"] == 200
            draft = upgraded.activate(version=2, activation_revision=1, review=False)
            assert draft["status"] == "DRAFT"
            _insert_receipt(upgraded, ready.event_ids[0])
            _backup(db, BUSINESS)
        tables = (*BUSINESS, *RESEARCH_TABLES)
        first = _snapshot(db, tables)
        if batch == RESEARCH:
            # Restart the same fixture with the release switches off before
            # running the archived build against these post-upgrade rows.
            asyncio.run(open_plans(db, config))
            assert _version(db) == RESEARCH and _snapshot(db, tables) == first
    assert first["plan_version"][0] == before["plan_version"][0] + 1
    assert first["delivery_attempt"][0] == before["delivery_attempt"][0] + 1
    if batch == RESEARCH:
        # A release rehearsal can pin the exact archived 0032 wheel before advancing.
        if os.environ.get("TPM_COMPAT_0032_WHEEL"):
            probe_wheel(db, config, RESEARCH)
            assert _version(db) == RESEARCH and _snapshot(db, tables) == first
        asyncio.run(open_both(db, config))
        assert _version(db) == HEAD and _snapshot(db, tables) == first
    else:
        engine = create_sqlite_engine(db)
        try:
            sessions = create_session_factory(engine)
            payload, imported = _new_import(db, sessions)
            _assert_import(db, payload, imported)
            saved_job, saved_sample = _historical_sample(sessions)
            scenario = Scenario(sessions, monkeypatch)
            job = scenario.enqueue()
            asyncio.run(scenario.worker.dispatch(job))
            assert len(scenario.calls) == 1
            assert scenario.store.delivery(job.delivery_id).status == "SENT"
            scenario.toggle(False)
            scenario.restart()
            assert scenario.worker.prepare() == []
            disabled = scenario.store.target(job.target_id)
            assert not disabled.active
            skipped = append_event(sessions, now=scenario.now)
            assert scenario.worker.prepare() == []
            post_write = _snapshot(db, TRACKED)
            assert post_write["plan_version"][0] == before["plan_version"][0] + 2
            assert post_write["research_imports"][0] == 1
            assert all(post_write[name][0] == 1 for name in EXTERNAL)
            _backup(db, TRACKED)
        finally:
            engine.dispose()
        _open_with_one_batch_off(db, config, post_write)
        probe_wheel(db, config, HEAD)
        assert _version(db) == HEAD and _snapshot(db, TRACKED) == post_write
        engine = create_sqlite_engine(db)
        try:
            with pytest.raises(RuntimeError, match="refuses to discard"):
                _migrate(engine, PREVIOUS, migrate.downgrade)
            upgrade_database(engine)
            assert _version(db) == HEAD and _snapshot(db, TRACKED) == post_write
            _assert_import(db, payload, imported)
            # Re-enabling intentionally advances only the target cursor and revision.
            runtime = Runtime(create_session_factory(engine))
            with client_for(runtime) as client:
                assert snapshot(client, saved_job) == saved_sample and runtime.calls == 0
            resumed = Scenario(create_session_factory(engine), monkeypatch)
            assert resumed.worker.prepare() == []
            assert resumed.worker.prepare() == []
            assert resumed.store.target(job.target_id) == replace(
                disabled, active=True, revision=disabled.revision + 1, cursor=skipped.sequence
            )
            assert resumed.calls == [] and len(scenario.calls) == 1
            assert [a.status for a in resumed.store.attempts(job.delivery_id)] == ["SENT"]
        finally:
            engine.dispose()
        tables = tuple(t for t in TRACKED if t != "notification_targets")
        first = {name: post_write[name] for name in tables}
    reopened = Chain(isolated)
    reopened.now = upgraded.now
    with reopened.client:
        assert reopened.post("simulated-trades", action, key="once") == receipt
        assert inventory(reopened)["totalQty"] == 200
        if batch == HEAD:
            assert reopened.post("plan-drafts", payload, key="save-import") == imported
    assert _snapshot(db, tables) == first
    assert _version(original) == PREVIOUS and _snapshot(original) == before


@pytest.mark.parametrize("channel", ["TELEGRAM", "DISCORD"])
def test_turn_off_only_chat_extension_without_replaying_it(tmp_path, monkeypatch, channel):
    """Exercise a second-batch channel and a baseline webhook on one committed stream."""
    database_path = tmp_path / "notifications.sqlite"
    engine = create_sqlite_engine(database_path)
    try:
        upgrade_database(engine)
        scenario = Scenario(create_session_factory(engine), monkeypatch)

        async def capture(destination, message):
            scenario.calls.append((destination.alias, message))
            return scenario.result

        # The common fixture records a webhook URL. Chat credentials have no URL field.
        scenario.send = capture
        scenario.restart()
        desk = scenario.subscribe()
        original = scenario.config
        settings = original.model_dump()
        settings["destinations"]["extra"] = {
            "channel": channel,
            "destination_id": "extra",
            "destination_revision": 1,
            "credential_ref": "notifications/extra",
        }
        fields = (
            {"chat_id": "-10009", "token": "888:offline"}
            if channel == "TELEGRAM"
            else {"webhook_id": "888", "token": "offline"}
        )
        monkeypatch.setenv("TPM_NOTIFICATION_EXTRA", json.dumps(fields))
        expanded = NotificationConfiguration.model_validate(settings)
        scenario.config = expanded
        extra = scenario.subscribe("extra", channel=channel)
        first = append_event(scenario.store.sessions, now=scenario.now)
        due = scenario.worker.prepare()
        assert {job.target_id for job in due} == {desk.target_id, extra.target_id}
        for job in due:
            asyncio.run(scenario.worker.dispatch(job))
        assert len(scenario.calls) == 2
        receipts = scenario.store.deliveries(str(first.event_id))
        assert [item.status for item in receipts] == ["SENT", "SENT"]
        _backup(database_path, TRACKED)

        scenario.config = original
        scenario.restart()
        assert scenario.worker.prepare() == []
        assert not scenario.store.target(extra.target_id).active
        assert scenario.store.target(desk.target_id).active
        skipped = append_event(scenario.store.sessions, now=scenario.now)
        (desk_only,) = scenario.worker.prepare()
        assert desk_only.target_id == desk.target_id
        asyncio.run(scenario.worker.dispatch(desk_only))

        scenario.config = expanded
        scenario.restart()
        assert scenario.worker.prepare() == []
        assert scenario.store.target(extra.target_id).cursor == skipped.sequence
        assert scenario.store.deliveries(str(first.event_id)) == receipts
        assert len(scenario.store.deliveries(str(skipped.event_id))) == 1
        assert sorted(alias for alias, _ in scenario.calls) == ["desk", "desk", "extra"]
        _backup(database_path, TRACKED)
    finally:
        engine.dispose()
