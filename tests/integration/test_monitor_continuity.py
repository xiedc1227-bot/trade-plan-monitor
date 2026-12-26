"""Verify read-only continuity audits against synthetic temporary databases."""

import json
import shutil
import sqlite3
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from scripts import audit_monitor_continuity as audit
from tests.integration import test_completed_close_restart as restart

from trade_plan_monitor.state.database import create_session_factory, create_sqlite_engine
from trade_plan_monitor.state.runtime_liveness import RuntimeLivenessRepository
from trade_plan_monitor.web import monitor_composition

chain = restart.chain
CLOSE = restart.CLOSE
DUE = CLOSE + timedelta(minutes=5)
GAP_DAY = CLOSE.date().isoformat()
AUDIT = "trade_plan_monitor.runtime.close_coverage.audit_closes"


@contextmanager
def sessions(chain):
    engine = create_sqlite_engine(chain.database)
    try:
        yield engine, create_session_factory(engine)
    finally:
        engine.dispose()


def prepare(chain, *, beat, evaluated=False):
    """Run one offline lifespan, then store an exact last heartbeat."""
    with chain.client:
        restart.activate(chain)
        if evaluated:
            chain.evaluate_close()
    with sessions(chain) as (_, factory):
        liveness = RuntimeLivenessRepository(factory)
        liveness.touch(beat, expected_revision=liveness.load().revision)


@contextmanager
def held_open(database):
    """Keep WAL sidecars present, as a running service would."""
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        yield


@contextmanager
def runtime(chain, monkeypatch, now):
    log = Mock()
    monkeypatch.setattr(monitor_composition, "_LOGGER", log)
    with sessions(chain) as (engine, factory):
        clock = SimpleNamespace(value=now)
        clock.now = lambda: clock.value
        state = monitor_composition._ProductionRuntimeState(
            config_path=Path("unused.toml"), database_path=Path(chain.database),
            engine=engine, session_factory=factory, clock=clock, request_controller=None,
        )
        state._admit_sync()

        def beat(when):
            clock.value = when
            state._heartbeat_sync()

        yield state, beat, lambda: [
            call.args[0] % call.args[1:] for call in log.warning.call_args_list
        ]


@pytest.mark.parametrize("extra, state, status", [
    (0, "RECENT", "CLEAR"), (1, "STALE", "ATTENTION"),
])
def test_heartbeat_is_stale_only_beyond_ninety_seconds(chain, extra, state, status):
    beat = DUE + timedelta(minutes=1)
    prepare(chain, beat=beat, evaluated=True)
    with held_open(chain.database):
        result = audit.audit_database(
            Path(chain.database), beat + timedelta(seconds=90, microseconds=extra))
    assert (result["heartbeat"]["state"], result["status"]) == (state, status), result
    json.dumps(result)


def test_gap_needs_attention_despite_recent_heartbeat_and_files_stay_unchanged(chain):
    prepare(chain, beat=DUE)
    database = Path(chain.database)
    files = [database, Path(f"{database}-wal")]
    with held_open(database):
        names = sorted(p.name for p in database.parent.iterdir())
        before = [path.read_bytes() for path in files]
        result = audit.audit_database(database, DUE)
        assert [path.read_bytes() for path in files] == before
        assert sorted(p.name for p in database.parent.iterdir()) == names
    assert result["heartbeat"]["state"] == "RECENT"
    assert (result["status"], result["reason"]) == ("ATTENTION", "CLOSE_GAPS")
    coverage, = result["coverage"].values()
    assert coverage["missing"] == [GAP_DAY]


def test_live_audit_preserves_business_ledger(chain):
    with chain.client:
        restart.activate(chain)
        before = chain.ledger()
        with held_open(chain.database):
            result = audit.audit_database(Path(chain.database), DUE)
        assert result["heartbeat"] is not None, result
        assert chain.ledger() == before


def test_missing_and_malformed_files_are_unknown_without_creation(tmp_path, capsys):
    path = tmp_path / "absent.db"
    assert audit.main(["--database", str(path)]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "DATABASE_MISSING"
    assert list(tmp_path.iterdir()) == []
    path.write_bytes(b"private content")
    assert audit.main(["--database", str(path)]) == 2
    output = capsys.readouterr().out
    assert json.loads(output)["reason"] == "DATABASE_MALFORMED"
    assert "private" not in output and str(tmp_path) not in output
    assert list(tmp_path.iterdir()) == [path]


def test_wal_copy_requires_explicit_offline_mode_without_sidecars(chain, tmp_path):
    prepare(chain, beat=DUE)
    with closing(sqlite3.connect(chain.database)) as connection:
        assert connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
    directory = tmp_path / "offline-copy"
    directory.mkdir()
    copy = directory / "copy.db"
    shutil.copyfile(chain.database, copy)
    assert copy.read_bytes()[18:20] == b"\x02\x02"
    assert audit.audit_database(copy, DUE)["reason"] == "WAL_SIDECARS_INCONSISTENT"
    assert audit.audit_database(copy, DUE, offline_copy=True)["reason"] == "CLOSE_GAPS"
    assert list(directory.iterdir()) == [copy]
    Path(f"{copy}-wal").write_bytes(b"pending")
    for offline_copy in (False, True):
        result = audit.audit_database(copy, DUE, offline_copy=offline_copy)
        assert result["status"] == "UNKNOWN"


def test_runtime_warns_about_real_gap_without_identifiers(chain, monkeypatch):
    prepare(chain, beat=CLOSE)
    with runtime(chain, monkeypatch, DUE) as (_, beat, messages):
        beat(DUE)
        beat(DUE + timedelta(seconds=30))
        warning, = [m for m in messages() if "OFFICIAL_CLOSE_GAP" in m]
        assert f"missing=1[{GAP_DAY}]" in warning
        assert restart.SYMBOL not in warning and str(chain.version["id"]) not in warning


def test_runtime_audits_once_when_the_due_day_advances(chain, monkeypatch):
    prepare(chain, beat=CLOSE)
    calls = []

    def fake_audit(work, now):
        calls.append(now)
        missing = (CLOSE.date(),) if now >= DUE else ()
        return {restart.SYMBOL: SimpleNamespace(
            expected=missing, missing=missing, incomplete=(), late=(), unknown_calendar=())}

    monkeypatch.setattr(AUDIT, fake_audit)
    first = DUE - timedelta(minutes=1)
    with runtime(chain, monkeypatch, first) as (_, beat, messages):
        for when in (first, DUE - timedelta(microseconds=1), DUE,
                     DUE + timedelta(seconds=30), DUE + timedelta(hours=8)):
            beat(when)
        assert calls == [first, DUE]
        assert sum("OFFICIAL_CLOSE_GAP" in m for m in messages()) == 1


def test_audit_failure_is_sanitized_retried_and_isolated(chain, monkeypatch):
    prepare(chain, beat=CLOSE)
    failing = Mock(side_effect=RuntimeError("private detail"))
    monkeypatch.setattr(AUDIT, failing)
    with runtime(chain, monkeypatch, DUE) as (state, beat, messages):
        revision = state._liveness_revision
        state._alert_sweep_target = 1
        beat(DUE)
        assert state._liveness_revision != revision
        assert state._alert_sweep_cursor == 1
        beat(DUE + timedelta(minutes=5, microseconds=-1))
        assert failing.call_count == 1
        beat(DUE + timedelta(minutes=5))
        assert failing.call_count == 2
        assert sum("CLOSE_AUDIT_FAILED" in m for m in messages()) == 2
        assert "private" not in "".join(messages())


@pytest.mark.parametrize("extra, warned", [(0, False), (1, True)])
def test_startup_reports_only_a_stale_previous_heartbeat(chain, monkeypatch, extra, warned):
    prepare(chain, beat=CLOSE)
    now = CLOSE + timedelta(seconds=90, microseconds=extra)
    with runtime(chain, monkeypatch, now) as (state, _, messages):
        assert any("PREVIOUS_HEARTBEAT_STALE" in m for m in messages()) is warned
        assert state._liveness_revision is not None
