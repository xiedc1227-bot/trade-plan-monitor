"""Server-owned pair registration on isolated, file-backed SQLite stores."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from json import loads

import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from tests.integration.test_schema10_auxiliary_authority import (
    _competing_sqlite_lock,
    _observe_anchor_read,
    _observe_sqlite_read,
    _register_legacy_auxiliary,
)
from tests.integration.test_schema10_auxiliary_authority import (
    paired_source_owners as paired_source_owners,
)
from tests.integration.test_schema10_auxiliary_authority import state as state
from tests.integration.test_source_coverage_authority import _CONFIRMED_AT
from tests.integration.test_source_coverage_authority_save import _NOW

from trade_plan_monitor.backtest import schema10_auxiliary_pairing as pairing
from trade_plan_monitor.backtest.preparation_assurance_store import ASSURANCE_TRIGGERS
from trade_plan_monitor.backtest.preparation_store import PreparationConflictError
from trade_plan_monitor.backtest.schema10_auxiliary_pairing import (
    Schema10AuxiliaryPairing,
    Schema10AuxiliaryPairingError,
)
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore


def _service(state, legacy_path):
    return Schema10AuxiliaryPairing(state.engine.url.database, legacy_path, clock=lambda: _NOW)


@pytest.fixture
def installed_pairing(paired_source_owners):
    state, _, (old, _), _, _ = paired_source_owners
    service = _service(state, old[0])
    try:
        service.install()
        yield service, paired_source_owners
    finally:
        service.close()


def test_pair_registration_reopens_exact_owners_and_keeps_unknown_time(paired_source_owners):
    state, (first, _), (old, _), _, expected_legacy = paired_source_owners
    state_path, legacy_path = state.engine.url.database, old[0]
    service = _service(state, legacy_path)
    try:
        with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_NOT_INSTALLED$"):
            service.reread("pair-1")
        service.install()
        service.install()
        with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_NOT_FOUND$"):
            service.reread("pair-1")
        registered = service.register("pair-1", first[0], old[1].legacy_preparation)
        assert registered.current_plan == first[0]
        assert registered.state_source_id == first[1].source_id
        assert registered.legacy_preparation == old[1].legacy_preparation
        assert registered.legacy_record_revision == expected_legacy["preparation"][1]
        assert registered.legacy_review_revision == expected_legacy["review_revision"]
        assert registered.legacy_review_hash == expected_legacy["review_hash"]
        assert registered.legacy_tail_proof_hash == expected_legacy["tail_proof_hash"]
        assert (registered.legacy_input_item_index, registered.legacy_input_attempt_id) == (
            expected_legacy["input_slot"][1:]
        )
        assert registered.legacy_input_key == expected_legacy["input_key"]
        assert registered.legacy_input_hash == expected_legacy["input_hash"]
        assert registered.legacy_source_binding_hash == expected_legacy["source_binding"]
        assert registered.legacy_authored_at is None
        assert (registered.legacy_available_at, registered.legacy_effective_trade_date) == (
            expected_legacy["source_times"][1:]
        )
        assert service.register("pair-1", first[0], old[1].legacy_preparation) == registered
    finally:
        service.close()
    reopened = _service(state, legacy_path)
    try:
        assert reopened.reread("pair-1") == registered
    finally:
        reopened.close()
    _competing_sqlite_lock(state_path, blocked=False)
    _competing_sqlite_lock(legacy_path, blocked=False)


def test_pair_id_cannot_move_to_another_review_or_exact_same_text_legacy_owner(installed_pairing):
    service, (state, (first, second), (old, other_old), _, _) = installed_pairing
    reference = old[1].legacy_preparation
    registered = service.register("pair-1", first[0], reference)
    assert old[1].source.binding_hash == other_old[1].source.binding_hash
    assert first[1].source_text == second[1].source_text
    for anchor, old_ref in ((second[0], reference), (first[0], other_old[1].legacy_preparation)):
        with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_CONFLICT$"):
            service.register("pair-1", anchor, old_ref)
    assert service.reread("pair-1") == registered
    other_store = _service(state, other_old[0])
    try:
        with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_REQUIRED$"):
            other_store.reread("pair-1")
    finally:
        other_store.close()


def test_pair_rejects_coverage_revision_after_original_review(installed_pairing):
    service, (state, (first, _), (old, _), _, _) = installed_pairing
    service.register("pair-1", first[0], old[1].legacy_preparation)
    with state.work() as work:
        store = SourceCoverageStore(work.daily.session)
        version_id = first[0].plan_version_id
        before = store.latest(version_id)
        store.append(version_id, before.assessment, inputs=before.inputs,
                     expected_revision=before.revision, command_id="pairing-coverage-drift",
                     now=_CONFIRMED_AT + timedelta(seconds=1))
        work.commit()
    with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
        service.reread("pair-1")
    with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
        service.register("pair-1", first[0], old[1].legacy_preparation)


@pytest.mark.parametrize("damage", ["input", "manifest"])
def test_pair_rejects_changed_legacy_input_or_manifest(installed_pairing, damage):
    service, (_, (first, _), (old, _), _, expected_legacy) = installed_pairing
    registered = service.register("pair-1", first[0], old[1].legacy_preparation)
    with closing(sqlite3.connect(old[0])) as connection, connection:
        if damage == "input":
            trigger = "pma_preparation_assurance_update"
            connection.execute(f"DROP TRIGGER {trigger}")
            connection.execute("UPDATE backtest_preparation_assurance "
                "SET payload_json=payload_json || ' ' WHERE evidence_key=?",
                (expected_legacy["input_key"],))
            connection.execute(ASSURANCE_TRIGGERS[trigger])
        else:
            preparation_id = registered.legacy_preparation.preparation_id
            row = connection.execute("SELECT document_json FROM backtest_preparation "
                                     "WHERE preparation_id=?", (preparation_id,)).fetchone()
            document = loads(row[0])
            manifest = loads(document["review"]["manifest_json"])
            manifest["revision"] += 1
            document["review"]["manifest_json"] = canonical(manifest)
            connection.execute("UPDATE backtest_preparation SET document_json=? "
                               "WHERE preparation_id=?", (canonical(document), preparation_id))
    with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_(INTEGRITY|STALE)$"):
        service.reread("pair-1")


@pytest.mark.parametrize("rehash", [False, True], ids=["checksum", "rehash-coordinates"])
def test_pair_registry_is_append_only_and_detects_storage_damage(installed_pairing, rehash):
    service, (state, (first, _), (old, _), _, _) = installed_pairing
    service.register("pair-1", first[0], old[1].legacy_preparation)
    with closing(sqlite3.connect(state.engine.url.database)) as connection, connection:
        connection.execute("PRAGMA recursive_triggers=OFF")
        row = connection.execute("SELECT * FROM schema10_auxiliary_pairing").fetchone()
        for sql, values in (
            ("UPDATE schema10_auxiliary_pairing SET document_json='{}'", ()),
            ("DELETE FROM schema10_auxiliary_pairing", ()),
            ("INSERT OR REPLACE INTO schema10_auxiliary_pairing VALUES (?,?,?)", row),
        ):
            with pytest.raises(sqlite3.IntegrityError, match="pairing is immutable"):
                connection.execute(sql, values)
        trigger = "schema10_auxiliary_pairing_update_immutable"
        sql = connection.execute(
            "SELECT sql FROM sqlite_schema WHERE name=?", (trigger,),
        ).fetchone()[0]
        connection.execute(f"DROP TRIGGER {trigger}")
        document = loads(row[1])
        document["legacy_input_hash"] = "a" * 64
        payload = canonical(document)
        digest = sha256(payload.encode("utf-8")).hexdigest() if rehash else row[2]
        connection.execute("UPDATE schema10_auxiliary_pairing SET document_json=?,evidence_hash=?",
                           (payload, digest))
        connection.execute(sql)
    reason = "PAIRING_STALE" if rehash else "PAIRING_INTEGRITY"
    with pytest.raises(Schema10AuxiliaryPairingError, match=f"^{reason}$"):
        service.reread("pair-1")


def test_pair_holds_both_locks_during_verification_and_legacy_lock_at_commit(
    installed_pairing, monkeypatch,
):
    service, (state, (first, _), (old, _), _, _) = installed_pairing
    state_path, legacy_path = state.engine.url.database, old[0]
    observe = pairing._observe_registration
    commits, statements = [], []

    def verify(work, current, legacy, *args):
        _competing_sqlite_lock(state_path, blocked=True)
        _competing_sqlite_lock(legacy_path, blocked=True)
        with _observe_anchor_read(current), _observe_sqlite_read(legacy):
            return observe(work, current, legacy, *args)

    @event.listens_for(service._engine, "commit")
    def commit(_connection):
        _competing_sqlite_lock(legacy_path, blocked=True)
        commits.append(True)

    @event.listens_for(service._engine, "before_cursor_execute")
    def trace(_connection, _cursor, sql, _parameters, _context, _many):
        statements.append(sql)

    monkeypatch.setattr(pairing, "_observe_registration", verify)
    registered = service.register("pair-1", first[0], old[1].legacy_preparation)
    assert commits == [True] and statements[0] == "BEGIN IMMEDIATE"
    statements.clear()
    assert service.reread("pair-1") == registered
    assert commits == [True] and statements[0] == "BEGIN IMMEDIATE"
    assert all(sql.split(None, 1)[0] in {"SELECT", "PRAGMA"} for sql in statements[1:])
    _competing_sqlite_lock(state_path, blocked=False)
    _competing_sqlite_lock(legacy_path, blocked=False)


def test_pair_failure_to_take_second_lock_leaves_no_registration(installed_pairing, monkeypatch):
    service, (state, (first, _), (old, _), _, _) = installed_pairing
    state_path, legacy_path = state.engine.url.database, old[0]

    def unexpected_observation(*_args):
        pytest.fail("owner verification must wait for both locks")

    monkeypatch.setattr(pairing, "_observe_registration", unexpected_observation)
    with closing(sqlite3.connect(legacy_path, timeout=0)) as contender:
        contender.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError) as error:
            service.register("pair-1", first[0], old[1].legacy_preparation)
        assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        _competing_sqlite_lock(state_path, blocked=False)
    with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_NOT_FOUND$"):
        service.reread("pair-1")


def test_pair_rolls_back_registration_if_state_commit_fails(installed_pairing):
    service, (state, (first, _), (old, _), _, _) = installed_pairing
    state_path, legacy_path = state.engine.url.database, old[0]

    @event.listens_for(service._engine, "commit", once=True)
    def fail_commit(_connection):
        _competing_sqlite_lock(state_path, blocked=True)
        _competing_sqlite_lock(legacy_path, blocked=True)
        raise RuntimeError("fixture commit failure")

    with pytest.raises(RuntimeError, match="^fixture commit failure$"):
        service.register("pair-1", first[0], old[1].legacy_preparation)
    _competing_sqlite_lock(state_path, blocked=False)
    _competing_sqlite_lock(legacy_path, blocked=False)
    with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_NOT_FOUND$"):
        service.reread("pair-1")


def test_pair_requires_existing_databases_even_if_a_file_disappears(state, tmp_path):
    state_path = state.engine.url.database
    missing = tmp_path / "missing.sqlite3"
    with pytest.raises(FileNotFoundError):
        Schema10AuxiliaryPairing(state_path, missing)
    assert not missing.exists()
    missing.touch()
    service = Schema10AuxiliaryPairing(missing, state_path, clock=lambda: _NOW)
    try:
        missing.unlink()
        with pytest.raises(OperationalError, match="unable to open database file"):
            service.install()
        assert not missing.exists()
    finally:
        service.close()


def test_pair_rejects_legacy_owner_without_registered_input(paired_source_owners, tmp_path):
    state, (first, _), _, _, _ = paired_source_owners
    store, _, _, auxiliary, _ = _register_legacy_auxiliary(
        tmp_path / "missing-input-owner.sqlite3", "no-input-owner",
    )
    service = _service(state, store.database_path)
    try:
        service.install()
        with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_REQUIRED$"):
            service.register("pair-1", first[0], auxiliary.legacy_preparation)
        with pytest.raises(Schema10AuxiliaryPairingError, match="^PAIRING_NOT_FOUND$"):
            service.reread("pair-1")
    finally:
        service.close()
