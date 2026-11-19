"""Disposable SQLite checks; no ACTUAL admission, provider or user database."""

import json
import sqlite3
from datetime import datetime

import pytest
from tests.unit.test_schema10_preparation_codec import (
    b2_cached,
    b2_human,
    b2_lineage,
    b2_proof,
    b2_review,
    b2_signed,
    h,
    parse,
)

from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.schema10_preparation_store import (
    Schema10PreparationStore,
    Schema10StoreIntegrityError,
    SyntheticPredecessor,
    initialize_schema10_store,
)


def register(store, command, response, *evidence):
    return store.register_synthetic_operation(
        command, response, expected_request_hash=command.request_hash,
        expected_response_hash=response.response_hash, evidence=evidence,
    )


def response(command, record, command_id):
    return parse(models.Schema10OperationResponse, dict(
        schema_version="schema10-preparation-response-v1", operation=command.operation,
        command_id=command_id, request_hash=command.request_hash, record=record,
    ))


@b2_cached
def review_case():
    """Adapt standalone B2 checkpoints to a create->candidate->review history."""
    old_receipt, arguments = b2_review()
    old_human, _ = b2_human("review")
    before_raw = json.loads(canonical_json(arguments["context"]))
    before_raw["items"][0]["candidate_revision"] = 1
    before = parse(models.Schema10PreparationRecord, before_raw)
    command_raw = json.loads(canonical_json(arguments["command"]))
    command_raw["items"][0]["candidate_revision"] = 1
    command = parse(models.Schema10ReviewCommand, command_raw)
    raw = json.loads(canonical_json(arguments["response"].record))
    raw["items"][0]["candidate_revision"] = 1
    raw["manifest"]["items"][0]["candidate_revision"] = 1
    raw["review"]["items"][0]["candidate_revision"] = 1
    after = response(command, raw, arguments["response"].command_id)
    human_raw = old_human.model_dump(mode="json") | dict(
        before_candidate_revision=1, after_candidate_revision=1, original_candidate_revision=1,
        command_json=canonical_json(command), command_request_hash=command.request_hash,
        after_record_hash=after.response_hash,
        final_frozen_hash=after.record.manifest.manifest_hash,
    )
    human_raw["assessment_binding"]["candidate_revision"] = 1
    from trade_plan_monitor.ai.source_assurance_binding import CandidateBinding
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    human_raw["prefix_hash"] = source_prefix_hash(
        (), CandidateBinding.model_validate(human_raw["assessment_binding"])
    )
    human = b2_signed(models.Schema10HumanOperation, human_raw)
    proof = b2_proof(after.record, human_hash=human.evidence_hash)
    receipt = b2_signed(models.Schema10ReviewReceipt, old_receipt.model_dump(mode="json") | dict(
        command_request_hash=command.request_hash, response_hash=after.response_hash,
        original_review_hash=after.record.original_review_hash,
        frozen_manifest_hash=after.record.manifest.manifest_hash, proofs=(proof,),
    ))
    return receipt, human, dict(command=command, response=after, context=before)


@b2_cached
def lineage_case(kind):
    original, arguments = b2_lineage(kind)
    receipt, _, review = review_case()
    owner = review["response"].record
    command_raw = json.loads(canonical_json(original.command()))
    reference = dict(preparation_id=owner.preparation_id,
                     manifest_hash=owner.manifest.manifest_hash)
    if kind == "create":
        command_raw["reviewed_base"] = reference
    else:
        command_raw["plans"] = [reference]
    command = parse(type(original.command()), command_raw)
    raw = json.loads(canonical_json(arguments["response"].record))
    raw["items"][0] = owner.items[0]
    if kind == "create":
        raw["reviewed_base"] = reference
    else:
        raw["manifest"]["items"][0] = owner.manifest.items[0]
    after = response(command, raw, arguments["response"].command_id)
    placement = original.placements[0].model_dump(mode="json") | dict(
        owner_binding=receipt.proofs[0].binding, owner_revision=owner.revision,
        owner_review_hash=receipt.evidence_hash, owner_manifest_hash=owner.manifest.manifest_hash,
        owner_proof_hash=receipt.proofs[0].evidence_hash,
        leaf_owner_binding=receipt.proofs[0].binding,
        leaf_assurance_hash=receipt.proofs[0].evidence_hash,
        leaf_current_review_hash=receipt.evidence_hash,
        leaf_manifest_hash=owner.manifest.manifest_hash,
    )
    lineage = b2_signed(models.Schema10Lineage, original.model_dump(mode="json") | dict(
        command_request_hash=command.request_hash, command_json=canonical_json(command),
        creation_response_hash=after.response_hash, placements=(placement,),
    ))
    return lineage, dict(response=after)


def seed_before(store, before):
    """Build real registered create/candidate history for a B2 local checkpoint."""
    assert before.revision == 2 and len(before.items) == 1
    raw = json.loads(canonical_json(before))
    raw.update(revision=1, status="DRAFT", inputs=[], updated_at=raw["created_at"])
    raw["items"][0].update(
        candidate=None, mapping=None, candidate_revision=0, attempts=[], status="DRAFT"
    )
    command = parse(models.Schema10CreateCommand, dict(
        schema_version="schema10-preparation-create-v1", preparation_id=before.preparation_id,
        source=before.items[0].source, auxiliary_sources=before.auxiliary_sources,
        reviewed_base=None, evidence_class="SYNTHETIC_CONTRACT",
    ))
    created = response(command, raw, "store-create-" + before.preparation_id)
    register(store, command, created)
    item = before.items[0]
    command = parse(models.Schema10CandidateCommand, dict(
        schema_version="schema10-preparation-candidate-command-v1",
        preparation_id=before.preparation_id, expected_revision=1, item_index=0,
        candidate=item.candidate, mapping=item.mapping,
        input=before.inputs[0] if before.inputs else None,
        attempt=item.attempts[-1] if item.attempts else None,
    ))
    candidate = response(command, before, "store-candidate-" + before.preparation_id)
    register(store, command, candidate, *before.inputs)
    return created, candidate


def reviewed(store, snapshot=None):
    receipt, human, arguments = review_case()
    if snapshot is None:
        seed_before(store, arguments["context"])
        register(store, arguments["command"], arguments["response"], human, receipt)
    else:
        # Test-only SQLite backup of a publicly registered disposable fixture.
        # Each corruption experiment receives an independent connection/image.
        store._connection.rollback()
        snapshot.backup(store._connection)
        store._connection.execute("BEGIN IMMEDIATE")
    return receipt, human, arguments


@pytest.fixture
def connection():
    with sqlite3.connect(":memory:") as value:
        initialize_schema10_store(value)
        value.execute("BEGIN IMMEDIATE")
        yield value


@pytest.fixture(scope="module")
def registered_snapshot():
    with sqlite3.connect(":memory:") as value:
        initialize_schema10_store(value)
        value.execute("BEGIN IMMEDIATE")
        reviewed(Schema10PreparationStore(value))
        value.commit()
        yield value


def test_synthetic_predecessor_returns_exact_own_review_from_one_snapshot(
    connection, registered_snapshot, monkeypatch,
):
    store = Schema10PreparationStore(connection)
    receipt, _, arguments = reviewed(store, registered_snapshot)
    owner = arguments["response"].record
    reference = models.ReviewedPlanReference(
        preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash,
    )
    snapshots = []
    original = store._snapshot

    def capture(*args, **kwargs):
        value = original(*args, **kwargs)
        snapshots.append(value)
        return value

    monkeypatch.setattr(store, "_snapshot", capture)
    changes = connection.total_changes
    selected = store.reread_synthetic_predecessor(reference)
    assert type(selected) is SyntheticPredecessor
    assert selected.record == owner
    assert selected.review == receipt
    assert selected.creation_lineage is None
    assert (selected.review_command, selected.review_response) == (
        arguments["command"], arguments["response"],
    )
    assert len(snapshots) == 1
    assert selected.record is snapshots[0].records[owner.preparation_id]
    assert selected.record == selected.review_response.record
    assert connection.total_changes == changes


@pytest.mark.parametrize("selection", ["foreign", "stale"])
def test_synthetic_predecessor_rejects_wrong_exact_reference(
    connection, registered_snapshot, selection,
):
    store = Schema10PreparationStore(connection)
    _, _, arguments = reviewed(store, registered_snapshot)
    owner = arguments["response"].record
    reference = models.ReviewedPlanReference(
        preparation_id="foreign" if selection == "foreign" else owner.preparation_id,
        manifest_hash=owner.manifest.manifest_hash if selection == "foreign" else "0" * 64,
    )
    with pytest.raises(Schema10StoreIntegrityError, match="selected"):
        store.reread_synthetic_predecessor(reference)


def test_synthetic_predecessor_requires_transaction_and_valid_reference(connection):
    store = Schema10PreparationStore(connection)
    reference = models.ReviewedPlanReference(preparation_id="missing", manifest_hash="0" * 64)
    connection.commit()
    with pytest.raises(ValueError, match="caller-owned transaction"):
        store.reread_synthetic_predecessor(reference)
    connection.execute("BEGIN")
    with pytest.raises(ValueError, match="exact ReviewedPlanReference"):
        store.reread_synthetic_predecessor(reference.model_dump())
    invalid = models.ReviewedPlanReference.model_construct(
        preparation_id="missing", manifest_hash="invalid",
    )
    with pytest.raises(ValueError):
        store.reread_synthetic_predecessor(invalid)


@pytest.mark.parametrize("damage", ["missing-review", "rehashed-review", "original-operation"])
def test_synthetic_predecessor_rejects_damaged_own_review_or_operation(
    connection, registered_snapshot, damage,
):
    store = Schema10PreparationStore(connection)
    receipt, _, arguments = reviewed(store, registered_snapshot)
    owner = arguments["response"].record
    table = "schema10_preparation_idempotency" if damage == "original-operation" else (
        "schema10_preparation_evidence"
    )
    guards = unguard(connection, table)
    if damage == "original-operation":
        connection.execute(f"DELETE FROM {table} WHERE command_id=?", (receipt.command_id,))
    elif damage == "missing-review":
        connection.execute(f"DELETE FROM {table} WHERE evidence_key=?", (receipt.evidence_key,))
    else:
        changed = b2_signed(type(receipt), receipt.model_dump(mode="json") | dict(
            response_hash="a" * 64,
        ))
        connection.execute(f"UPDATE {table} SET payload_json=?,evidence_hash=? "
                           "WHERE evidence_key=?", (
                               canonical_json(changed), changed.evidence_hash, receipt.evidence_key,
                           ))
    for _, sql in guards:
        connection.execute(sql)
    with pytest.raises(Schema10StoreIntegrityError):
        store.reread_synthetic_predecessor(models.ReviewedPlanReference(
            preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash,
        ))


def test_explicit_fresh_exact_schema_and_no_read_time_initialization():
    with sqlite3.connect(":memory:") as connection:
        before = connection.total_changes
        with pytest.raises(Schema10StoreIntegrityError):
            Schema10PreparationStore(connection)
        assert connection.total_changes == before
        assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []
        initialize_schema10_store(connection)
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table'"
        )}
        assert tables == {
            "schema10_preparation_metadata", "schema10_preparation",
            "schema10_preparation_idempotency", "schema10_preparation_evidence",
        }
        assert connection.execute("SELECT * FROM schema10_preparation_metadata").fetchall() == [
            (1, "schema10-preparation-store-v1", 1)
        ]
        assert [row[1] for row in connection.execute(
            "PRAGMA table_info(schema10_preparation_idempotency)"
        )] == ["command_id", "request_hash", "command_json", "response_json"]
        assert [row[1] for row in connection.execute(
            "PRAGMA table_info(schema10_preparation_evidence)"
        )] == ["evidence_key", "preparation_id", "kind", "payload_json", "evidence_hash"]
        with pytest.raises(Schema10StoreIntegrityError):
            initialize_schema10_store(connection)
        with pytest.raises(ValueError, match="transaction"):
            Schema10PreparationStore(connection).read_schema10_lineage("absent")


@pytest.mark.parametrize("autocommit", [True, sqlite3.LEGACY_TRANSACTION_CONTROL])
def test_initializer_closes_its_transaction_and_persists_tag(tmp_path, autocommit):
    path = tmp_path / "explicit-init.sqlite"
    connection = sqlite3.connect(path, autocommit=autocommit)
    try:
        initialize_schema10_store(connection)
        assert not connection.in_transaction
        with sqlite3.connect(path) as reader:
            reader.execute("BEGIN")
            assert Schema10PreparationStore(reader).read_schema10_lineage("absent") is None
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        assert store.read_schema10_lineage("absent") is None
        connection.execute("ROLLBACK")
        before = connection.execute("SELECT * FROM main.sqlite_schema").fetchall()
        with pytest.raises(Schema10StoreIntegrityError):
            initialize_schema10_store(connection)
        assert not connection.in_transaction
        assert connection.execute("SELECT * FROM main.sqlite_schema").fetchall() == before
    finally:
        connection.close()


@pytest.mark.parametrize("damage", ["foreign", "partial", "tag", "guard"])
def test_foreign_partial_or_damaged_stores_fail_without_ddl(connection, damage):
    if damage == "foreign":
        connection.execute("CREATE TABLE foreign_data(value TEXT)")
    elif damage == "partial":
        connection.execute("DROP TABLE schema10_preparation_evidence")
    elif damage == "tag":
        connection.execute("DROP TRIGGER schema10_preparation_metadata_update_immutable")
        connection.execute("UPDATE schema10_preparation_metadata SET domain='foreign'")
    else:
        connection.execute("DROP TRIGGER schema10_preparation_evidence_insert_immutable")
    schema = connection.execute("SELECT * FROM sqlite_schema").fetchall()
    with pytest.raises(Schema10StoreIntegrityError):
        Schema10PreparationStore(connection)
    assert connection.execute("SELECT * FROM sqlite_schema").fetchall() == schema


def test_durable_lifecycle_six_reads_and_historic_replay(tmp_path):
    path = tmp_path / "schema10.sqlite"
    with sqlite3.connect(path) as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        receipt, human, arguments = reviewed(store)
        owner = arguments["response"].record
        created_command, created_response = store.read_schema10_operation(
            "store-create-" + owner.preparation_id
        )
        assert register(store, created_command, created_response) == created_response
        assert store.read_schema10_record(owner.preparation_id) == owner
        assert store.read_schema10_review(owner.preparation_id, 1) == receipt
        assert store.read_schema10_human(owner.preparation_id, 0, owner.revision) == human
        assert store.read_schema10_input(owner.preparation_id, 0, "missing-attempt") is None
        assert store.read_schema10_lineage(owner.preparation_id) is None
        lineage, linked = lineage_case("create")
        register(store, lineage.command(), linked["response"], lineage)
        composition, linked_composition = lineage_case("compose")
        register(store, composition.command(), linked_composition["response"], composition)
        assert store.read_schema10_lineage(lineage.preparation_id) == lineage
        assert store.read_schema10_review(composition.preparation_id, 1) is None
        for identifier, manifest_hash in (
            (lineage.preparation_id, "0" * 64),
            (composition.preparation_id,
             linked_composition["response"].record.manifest.manifest_hash),
        ):
            with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
                store.reread_synthetic_predecessor(models.ReviewedPlanReference(
                    preparation_id=identifier, manifest_hash=manifest_hash,
                ))
        connection.commit()
    with sqlite3.connect(path) as connection:
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        assert store.read_schema10_record(owner.preparation_id) == owner
        assert store.read_schema10_operation(arguments["response"].command_id) == (
            arguments["command"], arguments["response"]
        )
        assert store.read_schema10_lineage(composition.preparation_id) == composition
        assert register(store, created_command, created_response) == created_response
        assert connection.execute("SELECT COUNT(*) FROM schema10_preparation").fetchone() == (3,)


def test_registered_observed_input_and_human_correction(connection):
    store = Schema10PreparationStore(connection)
    human, arguments = b2_human(present=True)
    seed_before(store, arguments["context"])
    register(store, human.command(), arguments["response"], human)
    entry = arguments["context"].inputs[0]
    assert store.read_schema10_input(
        entry.preparation_id, entry.item_index, entry.attempt_id
    ) == entry
    assert store.read_schema10_human(human.preparation_id, 0, human.after_revision) == human


def test_missing_sidecar_rolls_back_all_writes_preserving_outer_transaction(connection):
    store = Schema10PreparationStore(connection)
    receipt, human, arguments = review_case()
    seed_before(store, arguments["context"])
    old = connection.execute("SELECT * FROM schema10_preparation").fetchall()
    counts = tuple(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in (
        "schema10_preparation_idempotency", "schema10_preparation_evidence"
    ))
    statements = []
    connection.set_trace_callback(statements.append)
    with pytest.raises(Schema10StoreIntegrityError):
        register(store, arguments["command"], arguments["response"], receipt)
    connection.set_trace_callback(None)
    assert any("INSERT INTO schema10_preparation_evidence" in sql for sql in statements)
    assert connection.in_transaction
    assert connection.execute("SELECT * FROM schema10_preparation").fetchall() == old
    assert tuple(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in (
        "schema10_preparation_idempotency", "schema10_preparation_evidence"
    )) == counts
    register(store, arguments["command"], arguments["response"], human, receipt)


@pytest.mark.parametrize("table,key", [
    ("schema10_preparation_idempotency", "command_id"),
    ("schema10_preparation_evidence", "evidence_key"),
    ("schema10_preparation_metadata", "singleton"),
])
@pytest.mark.parametrize("action", ["UPDATE", "DELETE", "REPLACE"])
def test_immutable_slots_block_replace_with_recursive_triggers_off(
    connection, registered_snapshot, table, key, action,
):
    store = Schema10PreparationStore(connection)
    reviewed(store, registered_snapshot)
    assert connection.execute("PRAGMA recursive_triggers").fetchone() == (0,)
    before = connection.execute(f"SELECT * FROM {table}").fetchall()
    if action == "UPDATE":
        sql = f"UPDATE {table} SET {key}={key}"
    elif action == "DELETE":
        sql = f"DELETE FROM {table}"
    else:
        sql = f"INSERT OR REPLACE INTO {table} SELECT * FROM {table}"
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        connection.execute(sql)
    assert connection.execute(f"SELECT * FROM {table}").fetchall() == before


@pytest.mark.parametrize("table", [
    "schema10_preparation_idempotency", "schema10_preparation_evidence",
])
def test_immutable_text_key_tables_have_no_hidden_rowid_replacement(
    connection, registered_snapshot, table,
):
    store = Schema10PreparationStore(connection)
    reviewed(store, registered_snapshot)
    before = connection.execute(f"SELECT * FROM {table}").fetchall()
    assert connection.execute("PRAGMA recursive_triggers").fetchone() == (0,)
    with pytest.raises(sqlite3.OperationalError, match="rowid"):
        connection.execute(f"INSERT OR REPLACE INTO {table}(rowid) VALUES (1)")
    assert connection.execute(f"SELECT * FROM {table}").fetchall() == before


def unguard(connection, table):
    rows = connection.execute("SELECT name,sql FROM sqlite_schema WHERE type='trigger'").fetchall()
    guards = [(name, sql) for name, sql in rows if name.startswith(table + "_")]
    for name, _ in guards:
        connection.execute(f"DROP TRIGGER {name}")
    return guards


@pytest.mark.parametrize("damage", [
    "record", "malformed", "noncanonical", "operation-key", "operation-hash",
    "evidence-key", "evidence-hash", "evidence-kind", "missing-human", "orphan-input",
    "rehashed-human", "rehashed-review",
])
def test_reread_rejects_corrupt_sql_and_rehashed_local_relationships(
    connection, registered_snapshot, damage,
):
    store = Schema10PreparationStore(connection)
    receipt, human, arguments = reviewed(store, registered_snapshot)
    guards = []
    if damage in {"record", "malformed", "noncanonical"}:
        raw = canonical_json(arguments["response"].record)
        if damage == "record":
            raw = raw.replace('"revision":3', '"revision":4', 1)
        elif damage == "malformed":
            raw = '{"schema_version":'
        else:
            raw += "\n"
        connection.execute("UPDATE schema10_preparation SET document_json=?", (raw,))
    elif damage.startswith("operation"):
        guards = unguard(connection, "schema10_preparation_idempotency")
        field = "command_id" if damage.endswith("key") else "request_hash"
        connection.execute(f"UPDATE schema10_preparation_idempotency SET {field}='foreign' "
                           "WHERE command_id=?", (arguments["response"].command_id,))
    else:
        guards = unguard(connection, "schema10_preparation_evidence")
        if damage.startswith("evidence"):
            field = {"evidence-key": "evidence_key", "evidence-hash": "evidence_hash",
                     "evidence-kind": "kind"}[damage]
            connection.execute(f"UPDATE schema10_preparation_evidence SET {field}='foreign' "
                               "WHERE evidence_key=?", (receipt.evidence_key,))
        elif damage == "missing-human":
            connection.execute("DELETE FROM schema10_preparation_evidence WHERE evidence_key=?",
                               (human.evidence_key,))
        elif damage == "orphan-input":
            _, other = b2_human(present=True)
            entry = other["context"].inputs[0]
            entry = b2_signed(type(entry), entry.model_dump(mode="json") | dict(
                preparation_id=human.preparation_id
            ))
            connection.execute("INSERT INTO schema10_preparation_evidence VALUES (?,?,?,?,?)", (
                entry.evidence_key, entry.preparation_id, entry.kind,
                canonical_json(entry), entry.evidence_hash,
            ))
        else:
            value = human if damage.endswith("human") else receipt
            field = "after_record_hash" if damage.endswith("human") else "response_hash"
            changed = b2_signed(type(value), value.model_dump(mode="json") | {field: "a" * 64})
            connection.execute("UPDATE schema10_preparation_evidence SET payload_json=?,"
                               "evidence_hash=? WHERE evidence_key=?", (
                                   canonical_json(changed), changed.evidence_hash,
                                   value.evidence_key,
                               ))
    for _, sql in guards:
        connection.execute(sql)
    with pytest.raises(Schema10StoreIntegrityError):
        store.read_schema10_record(arguments["response"].record.preparation_id)
    with pytest.raises(Schema10StoreIntegrityError):
        store.read_schema10_operation(arguments["response"].command_id)


def test_lineage_requires_registered_current_selected_owner_and_own_review(
    connection, registered_snapshot,
):
    store = Schema10PreparationStore(connection)
    lineage, arguments = lineage_case("compose")
    with pytest.raises(Schema10StoreIntegrityError):
        register(store, lineage.command(), arguments["response"], lineage)
    assert connection.execute("SELECT COUNT(*) FROM schema10_preparation").fetchone() == (0,)
    reviewed(store, registered_snapshot)
    register(store, lineage.command(), arguments["response"], lineage)
    guards = unguard(connection, "schema10_preparation_evidence")
    connection.execute("DELETE FROM schema10_preparation_evidence WHERE kind='REVIEW'")
    for _, sql in guards:
        connection.execute(sql)
    with pytest.raises(Schema10StoreIntegrityError):
        store.read_schema10_lineage(lineage.preparation_id)


def test_stale_revision_replay_conflicts_and_actual_admission_rejected(connection):
    store = Schema10PreparationStore(connection)
    human, arguments = b2_human(present=True)
    seed_before(store, arguments["context"])
    register(store, human.command(), arguments["response"], human)
    changed = parse(models.Schema10OperationResponse, arguments["response"].model_dump(mode="json")
                    | dict(command_id="different-command"))
    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        register(store, human.command(), changed, human)
    command = parse(models.Schema10CorrectCommand, human.command().model_dump(mode="json")
                    | dict(evidence="Another explicit declaration"))
    changed = parse(models.Schema10OperationResponse, arguments["response"].model_dump(mode="json")
                    | dict(request_hash=command.request_hash))
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        register(store, command, changed)
    raw = json.loads(canonical_json(arguments["context"]))
    raw.update(preparation_id="actual-forbidden", evidence_class="ACTUAL_SOURCE", revision=1,
               status="DRAFT", inputs=[])
    raw["items"][0].update(candidate=None, mapping=None, candidate_revision=0, status="DRAFT")
    create = parse(models.Schema10CreateCommand, dict(
        schema_version="schema10-preparation-create-v1", preparation_id="actual-forbidden",
        source=raw["items"][0]["source"], auxiliary_sources=raw["auxiliary_sources"],
        reviewed_base=None, evidence_class="ACTUAL_SOURCE",
    ))
    with pytest.raises(ValueError, match="ACTUAL_SOURCE"):
        register(store, create, response(create, raw, "actual-create"))


def test_legacy_decoder_does_not_promote_new_records(connection, registered_snapshot):
    from trade_plan_monitor.backtest.preparation_models import decode_preparation_record_json

    store = Schema10PreparationStore(connection)
    _, _, arguments = reviewed(store, registered_snapshot)
    with pytest.raises(ValueError):
        decode_preparation_record_json(canonical_json(arguments["response"].record))


def test_unrelated_corrupt_documents_do_not_enter_reachable_snapshot(
    connection, registered_snapshot,
):
    store = Schema10PreparationStore(connection)
    _, _, arguments = reviewed(store, registered_snapshot)
    owner = arguments["response"].record
    connection.execute("INSERT INTO schema10_preparation VALUES ('unrelated','broken-json')")
    connection.execute("INSERT INTO schema10_preparation_idempotency VALUES (?,?,?,?)", (
        "unrelated-command", "0" * 64, "broken-command", "broken-response"
    ))
    connection.execute("INSERT INTO schema10_preparation_evidence VALUES (?,?,?,?,?)", (
        "0" * 64, "unrelated", "INPUT", "broken-evidence", "0" * 64
    ))
    assert store.read_schema10_record(owner.preparation_id) == owner
    assert store.read_schema10_operation(arguments["response"].command_id)[1].record == owner
    with pytest.raises(Schema10StoreIntegrityError):
        store.read_schema10_record("unrelated")
    with pytest.raises(Schema10StoreIntegrityError):
        store.read_schema10_operation("unrelated-command")


@pytest.mark.parametrize("kind,name", [
    ("TABLE", "schema10_preparation"),
    ("TABLE", "SCHEMA10_PREPARATION"),
    ("VIEW", "Schema10_Preparation"),
])
def test_temp_shadows_reject_before_store_reads_or_writes(
    connection, registered_snapshot, kind, name,
):
    store = Schema10PreparationStore(connection)
    _, _, arguments = reviewed(store, registered_snapshot)
    original = connection.execute("SELECT * FROM main.schema10_preparation").fetchall()
    connection.execute(f"CREATE TEMP {kind} {name} AS SELECT * FROM main.schema10_preparation")
    with pytest.raises(Schema10StoreIntegrityError, match="shadows"):
        store.read_schema10_record(arguments["response"].record.preparation_id)
    with pytest.raises(Schema10StoreIntegrityError, match="shadows"):
        register(store, arguments["command"], arguments["response"])
    assert connection.execute("SELECT * FROM main.schema10_preparation").fetchall() == original


@pytest.mark.parametrize("previous_link", ["correct", "omitted", "replaced"])
def test_later_human_uses_actual_registered_previous_checkpoint(connection, previous_link):
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    original, arguments = b2_human()
    before_raw = json.loads(canonical_json(arguments["context"]))
    before_raw["items"][0]["candidate_revision"] = 1
    before = parse(models.Schema10PreparationRecord, before_raw)
    command_raw = json.loads(original.command_json)
    command_raw["binding"]["candidate_revision"] = 1
    command = parse(models.Schema10CorrectCommand, command_raw)
    after_raw = json.loads(canonical_json(arguments["response"].record))
    after_raw["items"][0]["candidate_revision"] = 2
    after = response(command, after_raw, arguments["response"].command_id)
    human_raw = original.model_dump(mode="json") | dict(
        before_candidate_revision=1, after_candidate_revision=2, original_candidate_revision=1,
        command_json=canonical_json(command), command_request_hash=command.request_hash,
        after_record_hash=after.response_hash,
    )
    human_raw["assessment_binding"]["candidate_revision"] = 2
    binding = models.CandidateBinding.model_validate(human_raw["assessment_binding"])
    human_raw["prefix_hash"] = source_prefix_hash((), binding)
    previous = b2_signed(models.Schema10HumanOperation, human_raw)
    store = Schema10PreparationStore(connection)
    seed_before(store, before)
    register(store, command, after, previous)
    next_command = parse(models.Schema10CorrectCommand, command.model_dump(mode="json") | dict(
        expected_revision=after.record.revision,
        binding=models.item_review_binding(after.record.items[0]),
    ))
    next_raw = json.loads(canonical_json(after.record))
    next_raw["revision"] += 1
    next_raw["items"][0]["candidate_revision"] += 1
    next_response = response(next_command, next_raw, "store-next-human")
    next_human_raw = previous.model_dump(mode="json") | dict(
        before_revision=after.record.revision, after_revision=next_response.record.revision,
        before_candidate_revision=2, after_candidate_revision=3,
        before_candidate_hash=previous.after_candidate_hash,
        before_evidence_hash=previous.after_evidence_hash,
        command_json=canonical_json(next_command), command_id=next_response.command_id,
        command_request_hash=next_command.request_hash,
        after_record_hash=next_response.response_hash,
        previous_human_ref=previous.evidence_hash,
    )
    next_human_raw["assessment_binding"]["candidate_revision"] = 3
    binding = models.CandidateBinding.model_validate(next_human_raw["assessment_binding"])
    next_human_raw["prefix_hash"] = source_prefix_hash((), binding)
    if previous_link == "omitted":
        # A self-consistent reset can look like a first MISSING-input operation.
        next_human_raw.update(previous_human_ref=None, original_candidate_revision=2,
                              original_candidate=after.record.items[0].candidate)
    elif previous_link == "replaced":
        next_human_raw["previous_human_ref"] = "a" * 64
    next_human = b2_signed(models.Schema10HumanOperation, next_human_raw)
    if previous_link == "correct":
        register(store, next_command, next_response, next_human)
        assert store.read_schema10_human(previous.preparation_id, 0, 4) == next_human
    else:
        with pytest.raises(Schema10StoreIntegrityError, match="previous checkpoint"):
            register(store, next_command, next_response, next_human)
        assert store.read_schema10_record(previous.preparation_id) == after.record


@pytest.mark.parametrize("damage", ["none", "account", "continuity"])
def test_dependent_manifest_retains_exact_parent_facts(damage):
    from trade_plan_monitor.backtest.schema10_preparation_store import _preserve_parent_manifest

    _, _, arguments = review_case()
    parent = arguments["response"].record.manifest
    raw = json.loads(canonical_json(parent))
    if damage == "continuity":
        raw["continuity"] = []
    elif damage == "account":
        raw.update(account=dict(
            snapshot_at="2026-09-30T09:30:00+08:00", inventory_known=False,
            cash=dict(kind="UNKNOWN"), lots=[], opening_mark=None,
            evidence="Synthetic newly substituted account",
        ), account_origin="HUMAN_REVIEW")
    child = parse(models.Schema10PreparationManifest, raw)
    if damage == "none":
        _preserve_parent_manifest(parent, child)
    else:
        with pytest.raises(Schema10StoreIntegrityError, match="parent"):
            _preserve_parent_manifest(parent, child)


@pytest.mark.parametrize("damage", [
    "none", "owner", "proof", "review", "manifest", "lineage", "native-source-proof",
])
def test_copied_prefix_proof_retains_registered_creation_placement(damage):
    from trade_plan_monitor.ai.source_candidate_models import (
        SourceCandidateAssurance,
        source_prefix_hash,
    )
    from trade_plan_monitor.backtest.schema10_preparation_store import _verify_prefix_aliases
    from trade_plan_monitor.domain.daily_hash import daily_hash

    receipt, _, _ = review_case()
    lineage, _ = lineage_case("create")
    original = receipt.proofs[0]
    raw = original.model_dump(mode="json")
    raw["binding"]["preparation_id"] = lineage.preparation_id
    raw["prefix_hash"] = source_prefix_hash(
        (), models.CandidateBinding.model_validate(raw["binding"])
    )
    alias = dict(
        original_owner_binding=original.binding.model_dump(mode="json"),
        original_assurance_hash=original.evidence_hash,
        original_current_review_hash=receipt.evidence_hash,
        original_manifest_hash=lineage.placements[0].owner_manifest_hash,
        lineage_hash=lineage.evidence_hash,
    )
    fields = dict(proof="original_assurance_hash", review="original_current_review_hash",
                  manifest="original_manifest_hash", lineage="lineage_hash")
    if damage == "owner":
        alias["original_owner_binding"]["preparation_id"] = "substituted-original-owner"
    elif damage in fields:
        alias[fields[damage]] = "a" * 64
    elif damage == "native-source-proof":
        raw["source_refs"][-1]["proof_kind"] = "CHANGE"
    raw["reuse_ref"] = alias
    raw.pop("evidence_hash")
    raw["evidence_hash"] = daily_hash(raw["version"], raw)
    copied = parse(SourceCandidateAssurance, raw)
    # This helper checks the copied prefix. Full tail proof regeneration is a
    # separate future authority slice; the second native proof is not admitted.
    if damage == "none":
        _verify_prefix_aliases((copied, original), lineage, receipt,
                              lineage.placements[0].owner_manifest_hash)
    else:
        with pytest.raises(Schema10StoreIntegrityError, match="creation leaf|native proof"):
            _verify_prefix_aliases((copied, original), lineage, receipt,
                                  lineage.placements[0].owner_manifest_hash)


def test_historical_dependent_review_checks_its_own_manifest_against_registered_parent(
    connection, registered_snapshot,
):
    from trade_plan_monitor.backtest.schema10_preparation_store import _Snapshot

    store = Schema10PreparationStore(connection)
    _, _, arguments = reviewed(store, registered_snapshot)
    owner = arguments["response"].record
    lineage, _ = lineage_case("create")
    raw = json.loads(canonical_json(arguments["response"].record))
    raw["manifest"]["continuity"] = []
    historical = response(arguments["command"], raw, "historical-dependent-review")
    snapshot = _Snapshot(connection, owner.preparation_id)
    snapshot.history[("historical-dependent", historical.record.revision)] = historical
    # Test-only typed history index: this does not register a complete dependent
    # workflow or admit its proofs. The current record still retains continuity.
    assert snapshot.records[owner.preparation_id].manifest.continuity
    with pytest.raises(Schema10StoreIntegrityError, match="parent continuity"):
        snapshot._dependent_review(
            snapshot.history[("historical-dependent", historical.record.revision)],
            review_case()[0], lineage,
        )


@pytest.mark.parametrize("damage", [None, "missing-review", "rehashed-review"])
def test_correction_then_rereview_preserves_immutable_review_history(
    connection, registered_snapshot, tmp_path, damage,
):
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    store = Schema10PreparationStore(connection)
    old_receipt, previous, arguments = reviewed(store, registered_snapshot)
    before = arguments["response"].record
    template, _ = b2_human()
    command = parse(models.Schema10CorrectCommand, template.command().model_dump(mode="json")
                    | dict(expected_revision=before.revision,
                           binding=models.item_review_binding(before.items[0])))
    raw = json.loads(canonical_json(before))
    raw.update(revision=4, status="CANDIDATE", review_revision=0, review=None, manifest=None,
               updated_at="2026-11-17T12:01:00+08:00")
    raw["items"][0]["candidate_revision"] = 2
    corrected = response(command, raw, "store-correct-reviewed")
    human_raw = template.model_dump(mode="json") | dict(
        before_revision=3, after_revision=4, before_candidate_revision=1,
        after_candidate_revision=2, original_candidate_revision=1,
        command_json=canonical_json(command), command_id=corrected.command_id,
        command_request_hash=command.request_hash, after_record_hash=corrected.response_hash,
        previous_human_ref=previous.evidence_hash, created_at=corrected.record.updated_at,
    )
    human_raw["assessment_binding"]["candidate_revision"] = 2
    human_raw["prefix_hash"] = source_prefix_hash(
        (), models.CandidateBinding.model_validate(human_raw["assessment_binding"])
    )
    human = b2_signed(models.Schema10HumanOperation, human_raw)
    register(store, command, corrected, human)
    old_reference = models.ReviewedPlanReference(
        preparation_id=before.preparation_id, manifest_hash=before.manifest.manifest_hash,
    )
    if damage is None:
        # Its historic own receipt remains registered, but correction removes
        # current selection eligibility even within the same caller transaction.
        assert store.read_schema10_review(before.preparation_id, 1) == old_receipt
        with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
            store.reread_synthetic_predecessor(old_reference)
    review_command = parse(models.Schema10ReviewCommand,
                           arguments["command"].model_dump(mode="json") | dict(
                               expected_revision=4,
                               items=(models.item_review_binding(corrected.record.items[0]),),
                           ))
    raw = json.loads(canonical_json(before))
    reviewed_at = "2026-11-17T12:02:00+08:00"
    raw.update(revision=5, updated_at=reviewed_at)
    raw["items"][0]["candidate_revision"] = 2
    raw["review"].update(items=review_command.items, reviewed_at=reviewed_at)
    manifest = raw["manifest"]
    manifest.update(revision=5, reviewed_at=reviewed_at)
    manifest["items"][0]["candidate_revision"] = 2
    version = manifest["items"][0]["version"]
    version["review"]["reviewed_at"] = reviewed_at
    version["information_cutoff"] = reviewed_at
    item = corrected.record.items[0]
    version["version_id"] = "schema10-prepared-" + h(
        "schema10-prepared-version-id-v1", dict(
            source_id=item.source.source_id, source_binding_hash=item.source.binding_hash,
            candidate_hash=item.candidate.candidate_hash,
            reviewed_at=datetime.fromisoformat(reviewed_at),
        ),
    )
    manifest["schedule"][0]["version_hash"] = parse(
        models.Schema10PreparedVersion, version,
    ).version_hash
    rereviewed = response(review_command, raw, "store-rereview-after-correction")
    new_receipt = b2_signed(models.Schema10ReviewReceipt,
                           old_receipt.model_dump(mode="json") | dict(
        command_id=rereviewed.command_id, command_request_hash=review_command.request_hash,
        response_hash=rereviewed.response_hash, previous_revision=4, reviewed_revision=5,
        original_review_hash=rereviewed.record.original_review_hash,
        frozen_manifest_hash=rereviewed.record.manifest.manifest_hash,
        proofs=(b2_proof(rereviewed.record, human_hash=human.evidence_hash),),
        created_at=rereviewed.record.updated_at,
    ))
    assert new_receipt.review_revision == 1
    assert new_receipt.evidence_key == old_receipt.evidence_key
    if damage is not None:
        guards = unguard(connection, "schema10_preparation_evidence")
        if damage == "missing-review":
            connection.execute("DELETE FROM schema10_preparation_evidence WHERE evidence_key=?",
                               (old_receipt.evidence_key,))
        else:
            changed = b2_signed(type(old_receipt), old_receipt.model_dump(mode="json") | dict(
                response_hash="a" * 64,
            ))
            connection.execute("UPDATE schema10_preparation_evidence SET payload_json=?,"
                               "evidence_hash=? WHERE evidence_key=?", (
                                   canonical_json(changed), changed.evidence_hash,
                                   old_receipt.evidence_key,
                               ))
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError):
            register(store, review_command, rereviewed, new_receipt)
        with pytest.raises(Schema10StoreIntegrityError):
            store.read_schema10_record(before.preparation_id)
        return
    with pytest.raises(ValueError, match="reviewed revision"):
        register(store, review_command, rereviewed, new_receipt)
    assert store.read_schema10_review(before.preparation_id, 1) == old_receipt
    assert store.read_schema10_record(before.preparation_id) == corrected.record
    with pytest.raises(KeyError):
        store.read_schema10_operation(rereviewed.command_id)
    raw["review_revision"] = 3
    skipped = response(review_command, raw, rereviewed.command_id)
    with pytest.raises(ValueError, match="reviewed revision"):
        register(store, review_command, skipped)
    raw["review_revision"] = 2
    rereviewed = response(review_command, raw, rereviewed.command_id)
    review_human = b2_signed(models.Schema10HumanOperation,
                            previous.model_dump(mode="json") | dict(
        before_revision=4, after_revision=5, before_candidate_revision=2,
        after_candidate_revision=2, assessment_binding=human.assessment_binding,
        prefix_hash=human.prefix_hash, previous_human_ref=human.evidence_hash,
        command_json=canonical_json(review_command), command_id=rereviewed.command_id,
        command_request_hash=review_command.request_hash,
        after_record_hash=rereviewed.response_hash,
        final_frozen_hash=rereviewed.record.manifest.manifest_hash,
        created_at=rereviewed.record.updated_at,
    ))
    new_receipt = b2_signed(models.Schema10ReviewReceipt,
                           new_receipt.model_dump(mode="json") | dict(
        review_revision=2, response_hash=rereviewed.response_hash,
        proofs=(b2_proof(rereviewed.record, human_hash=review_human.evidence_hash),),
    ))
    assert new_receipt.evidence_key != old_receipt.evidence_key
    assert register(store, review_command, rereviewed, review_human, new_receipt) == rereviewed
    assert store.read_schema10_review(before.preparation_id, 1) == old_receipt
    assert store.read_schema10_review(before.preparation_id, 2) == new_receipt
    assert store.read_schema10_record(before.preparation_id) == rereviewed.record
    assert store.read_schema10_operation(rereviewed.command_id) == (review_command, rereviewed)
    assert store.read_schema10_human(before.preparation_id, 0, 5) == review_human
    with pytest.raises(Schema10StoreIntegrityError, match="current manifest"):
        store.reread_synthetic_predecessor(old_reference)
    selected = store.reread_synthetic_predecessor(models.ReviewedPlanReference(
        preparation_id=before.preparation_id,
        manifest_hash=rereviewed.record.manifest.manifest_hash,
    ))
    assert selected.record == rereviewed.record
    assert selected.review == new_receipt
    assert selected.review.review_revision == 2
    assert selected.review_response == rereviewed
    assert selected.review_command == review_command
    assert register(store, arguments["command"], arguments["response"], previous, old_receipt) == (
        arguments["response"]
    )
    connection.commit()
    path = tmp_path / "review-revision.db"
    with sqlite3.connect(path) as durable:
        connection.backup(durable)
    with sqlite3.connect(path) as reopened:
        reopened.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(reopened)
        assert store.read_schema10_record(before.preparation_id) == rereviewed.record
        assert store.read_schema10_review(before.preparation_id, 1) == old_receipt
        assert store.read_schema10_review(before.preparation_id, 2) == new_receipt
        assert store.read_schema10_operation(arguments["response"].command_id) == (
            arguments["command"], arguments["response"],
        )
        replayed = register(
            store, arguments["command"], arguments["response"], previous, old_receipt,
        )
        assert replayed == arguments["response"]
        assert register(store, review_command, rereviewed, review_human, new_receipt) == rereviewed
