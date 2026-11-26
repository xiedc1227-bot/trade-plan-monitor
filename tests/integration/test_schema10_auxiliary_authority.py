"""Current legacy auxiliary evidence must resolve at the actual preparation store."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import timedelta
from itertools import pairwise
from uuid import uuid4

import pytest
from sqlalchemy import delete, event, update
from tests.integration.test_plan_preparation_review import collection_review_command
from tests.integration.test_preparation_human_assurance import _NOW, _finish_item, _nullable_case
from tests.integration.test_source_coverage_authority import _CONFIRMED_AT, _confirm, _save
from tests.integration.test_source_coverage_authority_save import _NOW as _STATE_NOW
from tests.integration.test_source_coverage_authority_save import _ai_result
from tests.integration.test_source_coverage_authority_save import _baseline as _extracted_baseline
from tests.integration.test_source_coverage_authority_save import _save as _save_extracted
from tests.integration.test_source_coverage_authority_save import state as state
from tests.unit.test_schema10_initial_derivation import _case as _schema10_initial_case

from trade_plan_monitor.backtest.plan_library import create_single_preparation
from trade_plan_monitor.backtest.preparation_assurance_store import (
    ASSURANCE_TRIGGERS,
    PreparationInputEvidence,
    input_evidence,
)
from trade_plan_monitor.backtest.preparation_human_assurance_store import human_operation
from trade_plan_monitor.backtest.preparation_models import SingleSourcePreparationInput
from trade_plan_monitor.backtest.preparation_review import (
    CollectionItemCorrectionCommand,
    collection_item_binding,
    frozen_preparation,
)
from trade_plan_monitor.backtest.preparation_review_assurance_store import review_assurance
from trade_plan_monitor.backtest.preparation_store import PreparationConflictError, PreparationStore
from trade_plan_monitor.backtest.schema10_preparation_authority import (
    resolve_current_plan_anchor,
    resolve_current_plan_extraction_input,
    resolve_current_plan_source_identity,
    resolve_legacy_auxiliary_input,
    resolve_legacy_auxiliary_source,
)
from trade_plan_monitor.backtest.schema10_preparation_models import (
    ReviewedPlanReference,
    Schema10AuxiliarySource,
    Schema10CurrentPlanAnchor,
)
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.database import _SOURCE_ADMISSION_WRITER
from trade_plan_monitor.state.models import PlanVersion, StoredPlanExtractionReview
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
from trade_plan_monitor.state.source_coverage_models import (
    COVERAGE_TRIGGER_SQL,
    CoverageInputRow,
    CoverageReviewRow,
)
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore
from trade_plan_monitor.state.source_coverage_values import CoverageInputs


@pytest.fixture
def owner(tmp_path):
    return _register_legacy_auxiliary(tmp_path / "auxiliary-owner.sqlite3", "reviewed-auxiliary")


def _register_legacy_auxiliary(
    database_path, preparation_id, *, source_value=None, with_inputs=False,
):
    source, result, inputs, draft, mapping = _nullable_case(
        uuid4(), with_inputs=with_inputs, source_value=source_value,
    )
    store = PreparationStore(database_path, clock=lambda: _NOW)
    record = create_single_preparation(
        store,
        SingleSourcePreparationInput(
            preparation_id=preparation_id,
            source=source,
        ),
        idempotency_key="create",
    )
    ready = _finish_item(store, record, 0, result, inputs)
    corrected = store.correct_collection_item(
        ready.preparation_id,
        command=CollectionItemCorrectionCommand(
            expected_revision=ready.revision,
            binding=collection_item_binding(ready.items[0]),
            confirmed=True,
            draft=draft,
            mapping=mapping,
            evidence="Explicit scoped parameter confirmation.",
        ),
        idempotency_key="correct",
    )
    reviewed = store.review_and_freeze(
        corrected.preparation_id,
        command=collection_review_command(corrected),
        idempotency_key="review",
    )
    manifest = frozen_preparation(reviewed)
    fields = manifest.items[0].mapping.bindings
    literal = next(f for f in fields if f.clauses and f.binding.origin == "SOURCE")
    supplied = next(f for f in fields if f.supplement is not None)
    with closing(sqlite3.connect(store.database_path)) as connection:
        operation = human_operation(
            connection, reviewed.preparation_id, 0, reviewed.items[0].candidate_revision
        )
    auxiliary = Schema10AuxiliarySource(
        source=source,
        role="HISTORICAL_CONTEXT",
        documents=(literal.clauses[0].excerpt, operation.command_json),
        legacy_preparation=ReviewedPlanReference(
            preparation_id=reviewed.preparation_id, manifest_hash=manifest.manifest_hash
        ),
        current_plan=None,
    )
    return store, reviewed, manifest, auxiliary, (literal, supplied)


@pytest.mark.parametrize("with_documents", [True, False], ids=["exact", "field-only"])
def test_auxiliary_resolves_exact_quote_and_registered_human_operation(owner, with_documents):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, reviewed, manifest, auxiliary, fields = owner
    if not with_documents:
        auxiliary = auxiliary.model_copy(update={"documents": ()})
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        connection.execute("SAVEPOINT caller_read")
        resolved = resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        assert resolved.record == reviewed and resolved.manifest == manifest
        assert resolved.review.proofs[0].coverage_complete
        assert resolved.fields == fields and connection.total_changes == 0
        connection.execute("RELEASE caller_read")
        assert connection.in_transaction


@pytest.mark.parametrize("case", ["one-character", "missing-tail", "missing-head"])
def test_auxiliary_rejects_truncated_literal_quote(owner, case):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, _, _, auxiliary, fields = owner
    literal, command = auxiliary.documents
    truncated = {
        "one-character": literal[:1],
        "missing-tail": literal[:-1],
        "missing-head": literal[1:],
    }[case]
    auxiliary = auxiliary.model_copy(update={"documents": (truncated, command)})
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        connection.execute("SAVEPOINT caller_read")
        with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_REQUIRED$"):
            resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        connection.execute("RELEASE caller_read")
        assert connection.in_transaction and connection.total_changes == 0


def test_auxiliary_rejects_quote_across_unproved_gap(owner):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, _, manifest, auxiliary, fields = owner
    text = auxiliary.source.text
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        resolved = resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        proved_paths = {row.path for row in resolved.review.proofs[0].owners if row.obligation_ids}
        spans = sorted({
            (clause.start, clause.end)
            for field in manifest.items[0].mapping.bindings
            if field.path in proved_paths
            for clause in field.clauses
        })
        (left_start, left_end), (right_start, right_end) = next(
            (left, right) for left, right in pairwise(spans)
            if "\n" in text[left[1]:right[0]]
        )
        exact = auxiliary.model_copy(update={
            "documents": (text[left_start:left_end], text[right_start:right_end]),
        })
        resolved = resolve_legacy_auxiliary_source(connection, exact, inherited_fields=fields)
        assert resolved.fields == fields
        joined = auxiliary.model_copy(update={"documents": (text[left_start:right_end],)})
        with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_REQUIRED$"):
            resolve_legacy_auxiliary_source(connection, joined, inherited_fields=fields)
        assert connection.in_transaction and connection.total_changes == 0


@pytest.mark.parametrize(
    ("spans", "accepted"),
    [
        pytest.param(((0, 3), (3, 6)), True, id="adjacent"),
        pytest.param(((0, 4), (2, 6)), True, id="overlapping"),
        pytest.param(((0, 2), (3, 6)), False, id="gap"),
        pytest.param(((0, 10), (5, 6)), False, id="only-start-clause-crosses-end"),
        pytest.param(((0, 2), (1, 10), (5, 6)), False, id="only-bridge-crosses-end"),
        pytest.param(((0, 2), (0, 10), (2, 6)), True, id="whole-cover-beside-crossing-clause"),
    ],
)
def test_literal_quote_uses_only_complete_clause_spans(spans, accepted):
    from trade_plan_monitor.backtest.schema10_preparation_authority import _matches_complete_quote

    assert _matches_complete_quote("0123456789", "012345", spans) is accepted


def test_literal_quote_preserves_original_unicode_and_line_endings():
    from trade_plan_monitor.backtest.schema10_preparation_authority import _matches_complete_quote

    source = "é\r\n乙"
    spans = ((0, 3), (3, 4))
    assert _matches_complete_quote(source, source, spans)
    assert not _matches_complete_quote(source, "é\n乙", spans)
    assert not _matches_complete_quote(source, "e\u0301\r\n乙", spans)


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ("source", "SOURCE_COVERAGE_STALE"),
        ("manifest", "SOURCE_COVERAGE_STALE"),
        ("quote", "SOURCE_COVERAGE_REQUIRED"),
        ("confirmation", "SOURCE_COVERAGE_REQUIRED"),
        ("field", "SOURCE_COVERAGE_STALE"),
        ("missing_review", "SOURCE_COVERAGE_REQUIRED"),
        ("no_reference", "SOURCE_COVERAGE_REQUIRED"),
    ],
)
def test_auxiliary_rejects_unbound_evidence(owner, changed, reason):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, _, _, auxiliary, fields = owner
    with closing(sqlite3.connect(store.database_path)) as connection, connection:
        if changed == "source":
            auxiliary = auxiliary.model_copy(
                update={
                    "source": auxiliary.source.model_copy(
                        update={"text": auxiliary.source.text.replace("\n", "\r\n")},
                    )
                }
            )
        elif changed == "manifest":
            auxiliary = auxiliary.model_copy(
                update={
                    "legacy_preparation": auxiliary.legacy_preparation.model_copy(
                        update={"manifest_hash": "a" * 64},
                    )
                }
            )
        elif changed == "quote":
            auxiliary = auxiliary.model_copy(
                update={"documents": ("Independent missing quote", auxiliary.documents[1])}
            )
        elif changed == "confirmation":
            auxiliary = auxiliary.model_copy(
                update={"documents": (auxiliary.documents[0], auxiliary.documents[1] + " ")}
            )
        elif changed == "field":
            fields = (fields[0], fields[1].model_copy(update={"path": "position.other_limit"}))
        elif changed == "no_reference":
            auxiliary = auxiliary.model_copy(update={"legacy_preparation": None})
        else:
            from trade_plan_monitor.backtest.preparation_assurance_store import ASSURANCE_TRIGGERS

            connection.execute("DROP TRIGGER pma_preparation_assurance_delete")
            connection.execute("DELETE FROM backtest_preparation_assurance WHERE kind='REVIEW'")
            connection.execute(ASSURANCE_TRIGGERS["pma_preparation_assurance_delete"])
            connection.commit()
        connection.execute("BEGIN")
        changes = connection.total_changes
        with pytest.raises(PreparationConflictError, match=reason):
            resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        assert connection.in_transaction and connection.total_changes == changes


def test_auxiliary_requires_an_active_transaction(owner):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, _, _, auxiliary, fields = owner
    with closing(sqlite3.connect(store.database_path)) as connection:
        with pytest.raises(ValueError, match="caller-owned transaction required"):
            resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        assert not connection.in_transaction and connection.total_changes == 0


def test_legacy_auxiliary_source_requires_exact_original_id_and_times(owner):
    from trade_plan_monitor.backtest.schema10_preparation_authority import (
        resolve_legacy_auxiliary_source,
    )

    store, _, _, auxiliary, fields = owner
    source = auxiliary.source
    assert source.authored_at is None
    replacements = {
        "source_id": "different-original-source",
        "authored_at": source.available_at - timedelta(minutes=1),
        "available_at": source.available_at + timedelta(minutes=1),
        "effective_trade_date": source.effective_trade_date + timedelta(days=1),
    }
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        connection.execute("SAVEPOINT caller_legacy_source")
        resolved = resolve_legacy_auxiliary_source(connection, auxiliary, inherited_fields=fields)
        assert resolved.manifest.items[-1].source == source
        assert resolved.fields == fields
        for field, value in replacements.items():
            substituted = source.model_copy(update={field: value})
            assert substituted.text == source.text and substituted.source_hash == source.source_hash
            assert substituted.binding_hash != source.binding_hash
            wrong = auxiliary.model_copy(update={"source": substituted})
            with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_STALE$"):
                resolve_legacy_auxiliary_source(connection, wrong, inherited_fields=fields)
        connection.execute("RELEASE caller_legacy_source")
        assert connection.in_transaction and connection.total_changes == 0


@pytest.mark.parametrize("with_inputs", [True, False], ids=["present", "missing"])
def test_legacy_original_input_requires_registered_tail(tmp_path, with_inputs):
    store, record, manifest, auxiliary, fields = _register_legacy_auxiliary(
        tmp_path / "original-input.sqlite3", "reviewed-original-input", with_inputs=with_inputs,
    )
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        attempt = record.items[-1].attempts[-1].attempt_id
        registered = input_evidence(connection, record.preparation_id, attempt)
        operation = human_operation(connection, record.preparation_id, 0,
                                    record.items[-1].candidate_revision)
        if with_inputs:
            result, evidence = resolve_legacy_auxiliary_input(connection, auxiliary)
            binding = result.review.proofs[-1].binding
            assert result.record == record and result.manifest == manifest
            assert evidence == registered and binding.inputs_hash == evidence.inputs.evidence_hash
            assert operation.original_input_state == "PRESENT"
            assert (evidence.evidence_key, evidence.evidence_hash) == (
                operation.original_input_key, operation.original_input_hash,
            )
        else:
            assert registered is None and operation.original_input_state == "MISSING"
            assert resolve_legacy_auxiliary_source(connection, auxiliary,
                                                  inherited_fields=fields).record == record
            with pytest.raises(PreparationConflictError, match="^SOURCE_COVERAGE_REQUIRED$"):
                resolve_legacy_auxiliary_input(connection, auxiliary)
        assert manifest.items[-1].source.authored_at is None
        assert connection.in_transaction and connection.total_changes == 0


def test_legacy_original_input_rejects_rehashed_envelope(tmp_path):
    store, record, _, auxiliary, _ = _register_legacy_auxiliary(
        tmp_path / "original-input-rehashed.sqlite3", "reviewed-original-input", with_inputs=True,
    )
    with closing(sqlite3.connect(store.database_path)) as connection:
        connection.execute("BEGIN")
        attempt = record.items[-1].attempts[-1].attempt_id
        original = input_evidence(connection, record.preparation_id, attempt)
        changed = PreparationInputEvidence.build(**(
            {name: getattr(original, name) for name in PreparationInputEvidence.model_fields
             if name not in {"evidence_key", "evidence_hash", "created_at"}}
            | {"created_at": original.created_at - timedelta(seconds=1)}
        ))
        assert changed.evidence_key == original.evidence_key
        assert changed.evidence_hash != original.evidence_hash and changed.inputs == original.inputs
        trigger = "pma_preparation_assurance_update"
        connection.execute(f"DROP TRIGGER {trigger}")
        connection.execute("UPDATE backtest_preparation_assurance "
                           "SET payload_json=?, evidence_hash=?, created_at=? WHERE evidence_key=?",
                           (canonical(changed.model_dump(mode="json")), changed.evidence_hash,
                            changed.created_at.isoformat(), changed.evidence_key))
        connection.execute(ASSURANCE_TRIGGERS[trigger])
        assert input_evidence(connection, record.preparation_id, attempt) == changed
        with _observe_sqlite_read(connection), pytest.raises(
            PreparationConflictError, match="^SOURCE_COVERAGE_STALE$",
        ):
            resolve_legacy_auxiliary_input(connection, auxiliary)


def _reviewed_state_evidence(work, identity):
    details = work.plans.get_version_details(identity)
    store = SourceCoverageStore(work.daily.session)
    coverage = store.latest(identity)
    receipt = store.receipt(details.review_id)
    anchor = Schema10CurrentPlanAnchor(
        plan_version_id=identity, review_id=details.review_id,
        review_revision=details.review_revision, coverage_revision=coverage.revision,
        coverage_bundle_hash=coverage.evidence_hash,
        coverage_evidence_hash=coverage.assessment.evidence_hash,
        receipt_hash=receipt.evidence_hash,
    )
    return anchor, details, coverage, receipt


@pytest.fixture
def current_plan_owner(state):
    identity, _ = _save(state)
    _confirm(state, identity)
    with state.work() as work:
        return state, *_reviewed_state_evidence(work, identity)


@pytest.fixture
def native_source_owners(state):
    item, evidence, _ = _schema10_initial_case()
    result = item.candidate.decoded_payload().model_copy(update={
        "coverage": evidence.inputs.initial_coverage,
        "normalization_trace": evidence.inputs.normalization,
    })
    assert result.draft.schema_version == 10
    source, mapping = item.source, result.daily_mapping
    draft = result.draft
    assigned = draft.model_copy(update={"version": draft.version + 1})
    first = _save_extracted(state, draft, source.text, mapping, extraction=result)
    second = _save_extracted(
        state, assigned, source.text, mapping, extraction=result, recorded=True,
    )
    _confirm(state, first)
    _confirm(state, second)
    with state.work() as work:
        return state, source, str(result.request_id), (
            _reviewed_state_evidence(work, first), _reviewed_state_evidence(work, second),
        )


@contextmanager
def _observe_anchor_read(connection):
    with _observe_sqlite_read(connection.connection.driver_connection):
        yield


@contextmanager
def _observe_sqlite_read(driver):
    statements = []
    changes = driver.total_changes
    native = driver.in_transaction
    driver.set_trace_callback(statements.append)
    try:
        yield
    finally:
        driver.set_trace_callback(None)
        assert driver.in_transaction is native and driver.total_changes == changes
        assert all(sql.lstrip().split(None, 1)[0].upper() in {"SELECT", "PRAGMA"}
                   for sql in statements), statements


def test_current_plan_anchor_resolves_exact_owner_in_caller_snapshot(current_plan_owner):
    state, anchor, details, coverage, receipt = current_plan_owner
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        connection.exec_driver_sql("SAVEPOINT caller_anchor")
        transaction = session.get_transaction()
        with _observe_anchor_read(connection):
            result = resolve_current_plan_anchor(work, anchor, connection=connection)
        assert (result.details, result.coverage, result.receipt) == (details, coverage, receipt)
        assert session.get_transaction() is transaction and session.autoflush
        connection.exec_driver_sql("RELEASE caller_anchor")
        assert connection.in_transaction()


@pytest.mark.parametrize(
    ("field", "replacement", "reason"),
    [
        ("plan_version_id", "10000000-0000-0000-0000-000000000000", "SOURCE_COVERAGE_REQUIRED"),
        ("review_id", "10000000-0000-0000-0000-000000000000", "SOURCE_COVERAGE_STALE"),
        ("review_revision", 2, "SOURCE_COVERAGE_STALE"),
        ("coverage_revision", 2, "SOURCE_COVERAGE_STALE"),
        ("coverage_bundle_hash", "f" * 64, "SOURCE_COVERAGE_STALE"),
        ("coverage_evidence_hash", "f" * 64, "SOURCE_COVERAGE_STALE"),
        ("receipt_hash", "f" * 64, "SOURCE_COVERAGE_STALE"),
    ],
)
def test_current_plan_anchor_rejects_each_mismatch(current_plan_owner, field, replacement, reason):
    state, anchor, _, _, _ = current_plan_owner
    wrong = anchor.model_copy(update={field: replacement})
    with state.work() as work:
        connection = work.daily.session.connection()
        with _observe_anchor_read(connection), pytest.raises(SourceCoverageAuthorityError) as error:
            resolve_current_plan_anchor(work, wrong, connection=connection)
        assert error.value.reason == reason


@pytest.mark.parametrize("damage", ["missing-receipt", "missing-coverage", "stale-coverage"])
def test_current_plan_anchor_requires_current_review_receipt(current_plan_owner, damage):
    state, anchor, _, coverage, _ = current_plan_owner
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        if damage.startswith("missing-"):
            table, key, identity = (
                ("source_coverage_review", "review_id", anchor.review_id)
                if damage == "missing-receipt" else
                ("source_coverage_assessment", "plan_version_id", anchor.plan_version_id)
            )
            trigger = f"pma_seal_{table}_delete"
            connection.exec_driver_sql(f"DROP TRIGGER {trigger}")
            connection.exec_driver_sql(f"DELETE FROM {table} WHERE {key}=?", (identity,))
            connection.exec_driver_sql(COVERAGE_TRIGGER_SQL[trigger])
            reason = "SOURCE_COVERAGE_REQUIRED"
        else:
            latest = SourceCoverageStore(session).append(
                anchor.plan_version_id, coverage.assessment, inputs=coverage.inputs,
                expected_revision=coverage.revision, command_id="new-synthetic-coverage",
                now=_CONFIRMED_AT + timedelta(minutes=1),
            )
            anchor = anchor.model_copy(update={
                "coverage_revision": latest.revision, "coverage_bundle_hash": latest.evidence_hash,
            })
            reason = "SOURCE_COVERAGE_STALE"
        with _observe_anchor_read(connection), pytest.raises(SourceCoverageAuthorityError) as error:
            resolve_current_plan_anchor(work, anchor, connection=connection)
        assert error.value.reason == reason


def test_current_plan_anchor_rejects_unreviewed_version(state):
    identity, _ = _save(state)
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        coverage = SourceCoverageStore(session).latest(identity)
        anchor = Schema10CurrentPlanAnchor(
            plan_version_id=identity, review_id=str(uuid4()), review_revision=1,
            coverage_revision=coverage.revision, coverage_bundle_hash=coverage.evidence_hash,
            coverage_evidence_hash=coverage.assessment.evidence_hash, receipt_hash="f" * 64,
        )
        with _observe_anchor_read(connection), pytest.raises(
            SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_REQUIRED$",
        ):
            resolve_current_plan_anchor(work, anchor, connection=connection)


@pytest.mark.parametrize("pending", ["plan", "receipt"])
def test_current_plan_anchor_rejects_pending_owner_changes(current_plan_owner, pending):
    state, anchor, _, _, _ = current_plan_owner
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        if pending == "plan":
            row = session.get(PlanVersion, anchor.plan_version_id)
            row.revision += 1
        else:
            row = session.get(CoverageReviewRow, anchor.review_id)
            row.evidence_hash = "f" * 64
        with _observe_anchor_read(connection), pytest.raises(SourceCoverageAuthorityError) as error:
            resolve_current_plan_anchor(work, anchor, connection=connection)
        assert error.value.reason == "SOURCE_COVERAGE_INTEGRITY"
        assert row in session.dirty and session.autoflush


@pytest.mark.parametrize(
    "state_of_transaction", ["orm-only", "native-ended", "unpaired", "lazy-savepoint"],
)
def test_current_plan_anchor_rejects_without_paired_native_snapshot(
    current_plan_owner, state_of_transaction,
):
    state, anchor, _, _, _ = current_plan_owner
    with state.work() as work, state.engine.connect() as separate:
        session = work.daily.session
        if state_of_transaction in {"native-ended", "lazy-savepoint"}:
            connection = session.connection()
            if state_of_transaction == "native-ended":
                connection.connection.driver_connection.rollback()
            else:
                session.begin_nested()
        else:
            connection = separate
            if state_of_transaction == "unpaired":
                separate.begin()
        begins = []

        def record_begin(connection):
            begins.append(connection)

        assert session.in_transaction()
        event.listen(state.engine, "begin", record_begin)
        try:
            with _observe_anchor_read(connection), pytest.raises(
                ValueError, match="caller-owned SQLite transaction required",
            ):
                resolve_current_plan_anchor(work, anchor, connection=connection)
        finally:
            event.remove(state.engine, "begin", record_begin)
        assert not begins and session.in_transaction()


def test_current_plan_anchor_rejects_split_binds(current_plan_owner):
    state, anchor, _, _, _ = current_plan_owner
    with state.work() as work, state.engine.connect() as separate:
        session = work.daily.session
        connection = session.connection()
        session.bind_mapper(PlanVersion, separate)
        with _observe_anchor_read(connection), _observe_anchor_read(separate), pytest.raises(
            ValueError, match="current plan anchor requires one state-store bind",
        ):
            resolve_current_plan_anchor(work, anchor, connection=connection)
        assert not separate.in_transaction()


def test_current_plan_source_identity_resolves_native_source_rows(native_source_owners):
    state, original, extraction_id, owners = native_source_owners
    expected_bytes = original.text.encode("utf-8")
    assert owners[0][1].source_id != owners[1][1].source_id
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        connection.exec_driver_sql("SAVEPOINT caller_source_identity")
        transaction = session.get_transaction()
        inputs = SourceCoverageStore(session).input(extraction_id)
        assert inputs.source_binding_hash is None
        recorded = work.daily.get("extraction-" + extraction_id)
        assert recorded["kind"] == "EXTRACTION"
        assert {
            "source_id", "source_binding_hash", "authored_at", "available_at",
            "effective_trade_date",
        }.isdisjoint(recorded["payload"])
        with _observe_anchor_read(connection):
            for anchor, details, coverage, receipt in owners:
                assert details.extraction_id == extraction_id
                assert details.source_id not in {extraction_id, original.source_id}
                assert details.source_hash == receipt.source_hash == original.source_hash
                assert coverage.inputs.source_binding_hash is None
                result = resolve_current_plan_source_identity(
                    work, anchor, connection=connection, expected_state_source_id=details.source_id,
                    expected_source_bytes=expected_bytes,
                )
                assert (result.details, result.coverage, result.receipt) == (
                    details, coverage, receipt,
                )
        assert session.get_transaction() is transaction
        connection.exec_driver_sql("RELEASE caller_source_identity")
        assert connection.in_transaction()


def test_current_plan_source_identity_rejects_substituted_owner_and_bytes(native_source_owners):
    state, original, extraction_id, (first, second) = native_source_owners
    anchor, details, _, _ = first
    other_anchor, other_details, _, _ = second
    raw = original.text.encode("utf-8")
    changed_byte = raw.replace(b"=", b":", 1)
    changed_line_ends = raw.replace(b"\n", b"\r\n")
    assert changed_byte != raw and changed_line_ends != raw
    assert other_details.source_text.encode("utf-8") == raw
    assert other_details.source_hash == details.source_hash
    cases = (
        (anchor, other_details.source_id, raw),
        (anchor, extraction_id, raw),
        (anchor, original.source_id, raw),
        (anchor, details.source_id, changed_byte),
        (anchor, details.source_id, changed_line_ends),
        (anchor.model_copy(update={"plan_version_id": other_anchor.plan_version_id}),
         other_details.source_id, raw),
    )
    with state.work() as work:
        connection = work.daily.session.connection()
        with _observe_anchor_read(connection):
            for reference, source_id, source_bytes in cases:
                with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
                    resolve_current_plan_source_identity(
                        work, reference, connection=connection, expected_state_source_id=source_id,
                        expected_source_bytes=source_bytes,
                    )


def test_current_plan_source_identity_preserves_transaction_guard(current_plan_owner):
    state, anchor, details, _, _ = current_plan_owner
    with state.work() as work, state.engine.connect() as connection:
        with _observe_anchor_read(connection), pytest.raises(
            ValueError, match="caller-owned SQLite transaction required",
        ):
            resolve_current_plan_source_identity(
                work, anchor, connection=connection, expected_state_source_id=details.source_id,
                expected_source_bytes=details.source_text.encode("utf-8"),
            )
        assert not connection.in_transaction()


def test_current_plan_source_identity_requires_explicit_id_and_bytes(current_plan_owner):
    state, anchor, details, _, _ = current_plan_owner
    raw = details.source_text.encode("utf-8")
    with state.work() as work:
        connection = work.daily.session.connection()
        with _observe_anchor_read(connection):
            for source_id, source_bytes in (
                (None, raw), ("", raw), (details.source_id, details.source_text),
                (details.source_id, bytearray(raw)),
            ):
                with pytest.raises(ValueError, match="exact state source ID and UTF-8 bytes"):
                    resolve_current_plan_source_identity(
                        work, anchor, connection=connection, expected_state_source_id=source_id,
                        expected_source_bytes=source_bytes,
                    )


def test_current_plan_extraction_input_resolves_registered_native_and_rebased_inputs(
    native_source_owners,
):
    state, source, extraction_id, (first, second) = native_source_owners
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        original = SourceCoverageStore(session).input(extraction_id)
        assert first[2].inputs == original
        assert second[2].inputs != original
        connection.exec_driver_sql("SAVEPOINT caller_extraction_input")
        with _observe_anchor_read(connection):
            for anchor, details, coverage, receipt in (first, second):
                verified, registered = resolve_current_plan_extraction_input(
                    work, anchor, connection=connection,
                )
                assert (verified.details, verified.coverage, verified.receipt) == (
                    details, coverage, receipt,
                )
                assert registered == original
                assert registered.source_hash == source.source_hash
                assert registered.source_binding_hash is coverage.inputs.source_binding_hash is None
        connection.exec_driver_sql("RELEASE caller_extraction_input")
        assert connection.in_transaction() and session.autoflush


def test_current_plan_extraction_input_accepts_ordinary_native_result(state):
    draft, text, mapping = _extracted_baseline()
    result = _ai_result(draft, text, mapping)
    version_id = _save_extracted(state, draft, text, mapping, extraction=result)
    _confirm(state, version_id)
    with state.work() as work:
        connection = work.daily.session.connection()
        anchor, _, coverage, _ = _reviewed_state_evidence(work, version_id)
        with _observe_anchor_read(connection):
            _, registered = resolve_current_plan_extraction_input(
                work, anchor, connection=connection,
            )
        assert registered == coverage.inputs and registered.source_binding_hash is None


@pytest.mark.parametrize(
    "damage", ["missing-input", "missing-record", "request", "source", "symbol", "format",
               "model", "lineage"],
)
def test_current_plan_extraction_input_rejects_unbound_registration(native_source_owners, damage):
    state, _, extraction_id, (first, _) = native_source_owners
    row_id = "extraction-" + extraction_id
    records = DailyRecord.__table__
    with state.work() as work:
        connection = work.daily.session.connection()
        if damage == "missing-input":
            trigger = "pma_seal_source_coverage_input_delete"
            connection.exec_driver_sql(f"DROP TRIGGER {trigger}")
            connection.exec_driver_sql("DELETE FROM source_coverage_input WHERE extraction_id=?",
                                       (extraction_id,))
            connection.exec_driver_sql(COVERAGE_TRIGGER_SQL[trigger])
        elif damage == "missing-record":
            connection.execute(delete(records).where(records.c.id == row_id))
        elif damage == "symbol":
            connection.execute(update(records).where(records.c.id == row_id).values(
                symbol="600001.SH",
            ))
        elif damage == "lineage":
            connection.execute(update(records).where(records.c.id == row_id).values(
                lineage="different-plan-lineage",
            ))
        else:
            payload = work.daily.get(row_id)["payload"]
            if damage == "request":
                payload["request_id"] = str(uuid4())
            elif damage == "source":
                payload["source_text_sha256"] = "f" * 64
            elif damage == "model":
                payload["model"] = "different-registered-model"
            else:
                payload["prompt_version"] = "plan-extract-v12"
            connection.execute(update(records).where(records.c.id == row_id).values(
                payload_json=canonical(payload),
            ))
        reason = {
            "missing-input": "SOURCE_COVERAGE_REQUIRED",
            "missing-record": "SOURCE_COVERAGE_REQUIRED",
            "format": "SOURCE_COVERAGE_INTEGRITY",
        }.get(damage, "SOURCE_COVERAGE_STALE")
        with _observe_anchor_read(connection), pytest.raises(SourceCoverageAuthorityError) as error:
            resolve_current_plan_extraction_input(work, first[0], connection=connection)
        assert error.value.reason == reason


def test_current_plan_extraction_input_requires_fresh_registration(native_source_owners):
    state, _, extraction_id, (first, _) = native_source_owners
    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        cached = session.get(StoredPlanExtractionReview, extraction_id)
        assert cached is not None
        connection.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
        projection = StoredPlanExtractionReview.__table__
        connection.execute(delete(projection).where(projection.c.id == extraction_id))
        assert session.get(StoredPlanExtractionReview, extraction_id) is cached
        with _observe_anchor_read(connection), pytest.raises(
            SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_REQUIRED$",
        ):
            resolve_current_plan_extraction_input(work, first[0], connection=connection)


@pytest.mark.parametrize("pending", ["record", "input"])
def test_current_plan_extraction_input_preserves_transaction_and_pending_guards(
    native_source_owners, pending,
):
    state, _, extraction_id, (first, _) = native_source_owners
    with state.work() as work, state.engine.connect() as other:
        session = work.daily.session
        connection = session.connection()
        with _observe_anchor_read(other), pytest.raises(
            ValueError, match="caller-owned SQLite transaction required",
        ):
            resolve_current_plan_extraction_input(work, first[0], connection=other)
        if pending == "record":
            row = session.get(DailyRecord, "extraction-" + extraction_id)
            row.symbol = "600001.SH"
        else:
            row = session.get(CoverageInputRow, extraction_id)
            row.evidence_hash = "f" * 64
        with _observe_anchor_read(connection), pytest.raises(
            SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_INTEGRITY$",
        ):
            resolve_current_plan_extraction_input(work, first[0], connection=connection)
        assert row in session.dirty and session.autoflush


def test_current_plan_extraction_input_rejects_receipted_detached_legacy_hash(
    state, tmp_path,
):
    first_store, _, _, first_auxiliary, _ = _register_legacy_auxiliary(
        tmp_path / "legacy-owner.sqlite3", "reviewed-auxiliary", source_value=300,
    )
    second_store, _, _, second_auxiliary, _ = _register_legacy_auxiliary(
        tmp_path / "other-legacy-owner.sqlite3", "other-reviewed-auxiliary", source_value=300,
    )
    source, captured, _, _, _ = _nullable_case(uuid4(), with_inputs=False, source_value=300)
    assert source == first_auxiliary.source == second_auxiliary.source
    assert source.authored_at is None
    result = _ai_result(captured.draft, source.text, captured.daily_mapping)
    extraction_id = str(result.request_id)
    version_id = _save_extracted(
        state, result.draft, source.text, result.daily_mapping, extraction=result,
    )
    with state.work() as work:
        store = SourceCoverageStore(work.daily.session)
        before = store.latest(version_id)
        assert before.assessment.coverage_complete and before.inputs.source_binding_hash is None
        detached = CoverageInputs.build(
            source_hash=before.inputs.source_hash, source_binding_hash=source.binding_hash,
            initial_coverage=before.inputs.initial_coverage,
            normalization=before.inputs.normalization,
            derivation=before.inputs.derivation, derivation_issues=before.inputs.derivation_issues,
        )
        store.append(
            version_id, before.assessment, inputs=detached, expected_revision=before.revision,
            command_id="synthetic-detached-binding", now=_STATE_NOW + timedelta(seconds=1),
        )
        work.commit()
    _confirm(state, version_id)

    legacy_owners = []
    for old_store, auxiliary in ((first_store, first_auxiliary), (second_store, second_auxiliary)):
        with closing(sqlite3.connect(old_store.database_path)) as connection:
            connection.execute("BEGIN")
            legacy = resolve_legacy_auxiliary_source(connection, auxiliary)
            original = legacy.manifest.items[-1].source
            assert original.binding_hash == detached.source_binding_hash
            assert original.authored_at is None
            assert connection.in_transaction and connection.total_changes == 0
            legacy_owners.append((legacy.record.preparation_id, legacy.manifest.manifest_hash,
                                  legacy.review.evidence_hash))
    assert all(a != b for a, b in zip(*legacy_owners, strict=True))

    with state.work() as work:
        session = work.daily.session
        connection = session.connection()
        anchor, details, _, _ = _reviewed_state_evidence(work, version_id)
        assert details.extraction_id == extraction_id
        assert SourceCoverageStore(session).input(extraction_id).source_binding_hash is None
        with _observe_anchor_read(connection):
            verified = resolve_current_plan_anchor(work, anchor, connection=connection)
            assert verified.coverage.inputs == detached
            assert verified.receipt.coverage_bundle_hash == verified.coverage.evidence_hash
            with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
                resolve_current_plan_extraction_input(work, anchor, connection=connection)

        trigger = "pma_seal_source_coverage_input_update"
        connection.exec_driver_sql(f"DROP TRIGGER {trigger}")
        connection.exec_driver_sql(
            "UPDATE source_coverage_input SET payload_json=?, evidence_hash=? "
            "WHERE extraction_id=?",
            (canonical(detached.model_dump(mode="json")), detached.evidence_hash, extraction_id),
        )
        connection.exec_driver_sql(COVERAGE_TRIGGER_SQL[trigger])
        original_payload = work.daily.get("extraction-" + extraction_id)["payload"]
        assert {"authored_at", "available_at", "effective_trade_date"}.isdisjoint(original_payload)
        with _observe_anchor_read(connection):
            verified = resolve_current_plan_anchor(work, anchor, connection=connection)
            registered = SourceCoverageStore(session).input(extraction_id)
            assert registered.source_binding_hash == verified.coverage.inputs.source_binding_hash
            assert registered.source_binding_hash == source.binding_hash
            assert verified.receipt.coverage_bundle_hash == verified.coverage.evidence_hash
            with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
                resolve_current_plan_extraction_input(work, anchor, connection=connection)


def _legacy_pair_coordinates(record, manifest, receipt, registered):
    source = manifest.items[-1].source
    tail = receipt.proofs[-1]
    return {
        "preparation": (record.preparation_id, record.revision, manifest.manifest_hash),
        "review_revision": receipt.review_revision,
        "review_hash": receipt.evidence_hash,
        "tail_proof_hash": tail.evidence_hash,
        "input_slot": (registered.preparation_id, registered.item_index, registered.attempt_id),
        "input_key": registered.evidence_key,
        "input_hash": registered.evidence_hash,
        "coverage_input_hash": registered.inputs.evidence_hash,
        "source_binding": source.binding_hash,
        "source_times": (source.authored_at, source.available_at, source.effective_trade_date),
    }


@pytest.fixture
def paired_source_owners(state, tmp_path):
    source, captured, _, _, _ = _nullable_case(uuid4(), with_inputs=False, source_value=300)
    result = _ai_result(captured.draft, source.text, captured.daily_mapping)
    assigned = result.draft.model_copy(update={"version": result.draft.version + 1})
    versions = (
        _save_extracted(state, result.draft, source.text, result.daily_mapping, extraction=result),
        _save_extracted(state, assigned, source.text, result.daily_mapping,
                        extraction=result, recorded=True),
    )
    for version_id in versions:
        _confirm(state, version_id)
    with state.work() as work:
        current = tuple(_reviewed_state_evidence(work, identity) for identity in versions)
    source_bytes = source.text.encode("utf-8")
    assert all(details.source_text.encode("utf-8") == source_bytes for _, details, _, _ in current)

    legacy = []
    for identity in ("paired-legacy-owner", "unpaired-legacy-owner"):
        store, record, manifest, auxiliary, _ = _register_legacy_auxiliary(
            tmp_path / (identity + ".sqlite3"), identity, source_value=300, with_inputs=True,
        )
        assert auxiliary.source == source and source.authored_at is None
        with closing(sqlite3.connect(store.database_path)) as connection:
            connection.execute("BEGIN")
            # Capture the committed fixture registration before opening verification snapshots.
            review = review_assurance(connection, record.preparation_id, record.review_revision)
            attempt = record.items[-1].attempts[-1].attempt_id
            registered = input_evidence(connection, record.preparation_id, attempt)
            coordinates = _legacy_pair_coordinates(record, manifest, review, registered)
        legacy.append((store.database_path, auxiliary, coordinates, review.proofs[-1].content_hash))

    anchor, details, _, receipt = current[0]
    expected_current = (anchor, details.id, details.source_id, receipt.evidence_hash)
    return state, current, legacy, expected_current, legacy[0][2]


@contextmanager
def _isolated_paired_read_window(state, legacy_path):
    with state.work() as work:
        current = work.daily.session.connection(execution_options={_SOURCE_ADMISSION_WRITER: True})
        with closing(sqlite3.connect(legacy_path, timeout=0)) as legacy:
            legacy.execute("BEGIN IMMEDIATE")
            try:
                yield work, current, legacy
            finally:
                legacy.rollback()


def _competing_sqlite_lock(path, *, blocked):
    with closing(sqlite3.connect(path, timeout=0)) as contender:
        if blocked:
            with pytest.raises(sqlite3.OperationalError) as error:
                contender.execute("BEGIN IMMEDIATE")
            assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        else:
            contender.execute("BEGIN IMMEDIATE")
            contender.rollback()


def _check_test_pair(work, current, legacy, anchor, auxiliary, expected_current, expected_legacy):
    state_evidence, native_input = resolve_current_plan_extraction_input(
        work, anchor, connection=current,
    )
    old_evidence, registered = resolve_legacy_auxiliary_input(legacy, auxiliary)
    assert (
        anchor, state_evidence.details.id, state_evidence.details.source_id,
        state_evidence.receipt.evidence_hash,
    ) == expected_current, "current owner differs from fixture registration"
    assert _legacy_pair_coordinates(
        old_evidence.record, old_evidence.manifest, old_evidence.review, registered,
    ) == expected_legacy, "legacy owner differs from fixture registration"
    assert native_input.source_binding_hash is None
    assert old_evidence.manifest.items[-1].source.authored_at is None


def test_isolated_pair_checks_pinned_owners_inside_both_write_fences(paired_source_owners):
    state, (first, second), (old, other_old), expected_current, expected_legacy = (
        paired_source_owners
    )
    state_path = state.engine.url.database
    legacy_path, auxiliary, _, content_hash = old
    assert other_old[1].source.binding_hash == auxiliary.source.binding_hash
    assert other_old[3] == content_hash
    assert other_old[2] != expected_legacy

    with _isolated_paired_read_window(state, legacy_path) as (work, current, legacy):
        _competing_sqlite_lock(state_path, blocked=True)
        _competing_sqlite_lock(legacy_path, blocked=True)
        with _observe_anchor_read(current), _observe_sqlite_read(legacy):
            _check_test_pair(work, current, legacy, first[0], auxiliary,
                             expected_current, expected_legacy)
            with pytest.raises(AssertionError, match="current owner differs"):
                _check_test_pair(work, current, legacy, second[0], auxiliary,
                                 expected_current, expected_legacy)
            for field, value in (
                ("receipt_hash", expected_legacy["review_hash"]),
                ("review_id", second[0].review_id),
            ):
                replaced = first[0].model_copy(update={field: value})
                with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
                    _check_test_pair(work, current, legacy, replaced, auxiliary,
                                     expected_current, expected_legacy)
        _competing_sqlite_lock(state_path, blocked=True)
        _competing_sqlite_lock(legacy_path, blocked=True)
    _competing_sqlite_lock(state_path, blocked=False)
    _competing_sqlite_lock(legacy_path, blocked=False)

    with _isolated_paired_read_window(state, other_old[0]) as (work, current, legacy):
        with (_observe_anchor_read(current), _observe_sqlite_read(legacy),
              pytest.raises(AssertionError, match="legacy owner differs")):
            _check_test_pair(work, current, legacy, first[0], other_old[1],
                             expected_current, expected_legacy)


def test_isolated_pair_requires_both_write_fences_and_releases_first_on_failure(
    paired_source_owners,
):
    state, _, (old, _), _, _ = paired_source_owners
    state_path, legacy_path = state.engine.url.database, old[0]
    with state.work() as work, closing(sqlite3.connect(legacy_path)) as legacy:
        current = work.daily.session.connection()
        legacy.execute("BEGIN")
        assert current.connection.driver_connection.in_transaction and legacy.in_transaction
        current.exec_driver_sql("SELECT count(*) FROM plan_version").scalar_one()
        legacy.execute("SELECT count(*) FROM backtest_preparation").fetchone()
        _competing_sqlite_lock(state_path, blocked=False)
        _competing_sqlite_lock(legacy_path, blocked=False)

    with closing(sqlite3.connect(legacy_path, timeout=0)) as contender:
        contender.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError) as error:
            with _isolated_paired_read_window(state, legacy_path):
                pytest.fail("cannot verify a pair without acquiring the second write fence")
        assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
        _competing_sqlite_lock(state_path, blocked=False)
    _competing_sqlite_lock(legacy_path, blocked=False)


def test_isolated_pair_fresh_window_detects_coverage_drift_hidden_by_deferred_reads(
    paired_source_owners,
):
    state, (first, _), (old, _), expected_current, expected_legacy = paired_source_owners
    legacy_path, auxiliary, _, _ = old
    anchor, details, _, receipt = first
    with state.work() as earlier:
        current = earlier.daily.session.connection()
        seen = resolve_current_plan_anchor(earlier, anchor, connection=current)
        assert seen.receipt == receipt
        with state.work() as concurrent:
            store = SourceCoverageStore(concurrent.daily.session)
            old_bundle = store.latest(details.id)
            new_bundle = store.append(
                details.id, old_bundle.assessment, inputs=old_bundle.inputs,
                expected_revision=old_bundle.revision, command_id="fixture-coverage-drift",
                now=_CONFIRMED_AT + timedelta(seconds=1),
            )
            assert new_bundle.assessment == old_bundle.assessment
            assert new_bundle.evidence_hash != receipt.coverage_bundle_hash
            concurrent.commit()
        with closing(sqlite3.connect(legacy_path)) as legacy:
            legacy.execute("BEGIN")
            with _observe_anchor_read(current), _observe_sqlite_read(legacy):
                _check_test_pair(earlier, current, legacy, anchor, auxiliary,
                                 expected_current, expected_legacy)

    with _isolated_paired_read_window(state, legacy_path) as (work, current, legacy):
        with (_observe_anchor_read(current), _observe_sqlite_read(legacy),
              pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$")):
            _check_test_pair(work, current, legacy, anchor, auxiliary,
                             expected_current, expected_legacy)
