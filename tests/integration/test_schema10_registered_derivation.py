"""Registered synthetic replay in disposable SQLite; no provider or ACTUAL admission."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from uuid import UUID

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.integration.test_schema10_preparation_store import (
    lineage_case,
    register,
    response,
    reviewed,
    seed_before,
    unguard,
)
from tests.unit.test_schema10_initial_derivation import _case as initial_case
from tests.unit.test_schema10_preparation_codec import b2_signed, parse

from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionResult
from trade_plan_monitor.ai.source_derivation_replay import expand_update_with_evidence
from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction
from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_models import CollectionPreparationAttempt
from trade_plan_monitor.backtest.schema10_initial_derivation import InitialDerivationVerification
from trade_plan_monitor.backtest.schema10_preparation_store import (
    Schema10PreparationStore,
    Schema10StoreIntegrityError,
    initialize_schema10_store,
)
from trade_plan_monitor.backtest.schema10_update_derivation import UpdateDerivationVerification
from trade_plan_monitor.state.source_coverage_values import CoverageInputs


def initial_record(item, evidence):
    return parse(models.Schema10PreparationRecord, dict(
        schema_version="schema10-preparation-record-v1", preparation_id=evidence.preparation_id,
        revision=2, workflow="SINGLE", evidence_class="SYNTHETIC_CONTRACT", reviewed_base=None,
        items=[item.model_dump(mode="json") | {"status": "CANDIDATE"}], auxiliary_sources=[],
        inputs=[evidence], status="CANDIDATE", review_revision=0, review=None, manifest=None,
        created_at="2026-11-19T09:00:00+08:00", updated_at="2026-11-19T09:00:01+08:00",
    ))


def update_case(prior, source, preparation_id, *, warning=True):
    """Use the existing pure v2 producer steps with the registered owner's exact base."""
    text, mapping = source_mapping(prior.mapping.draft)
    source = parse(type(source), source.model_dump(mode="json") | {"text": text})
    raw = dict(
        schema_version="monitor-loop-update-extraction-v2",
        draft=prior.mapping.draft.model_dump(mode="json"),
        clauses=[row.model_dump(mode="json") for row in mapping.clauses],
        bindings=[row.model_dump(mode="json") for row in mapping.bindings],
        scope="EXPLICIT_CHANGES", scope_clause_ids=[], retain_unmentioned=True, operations=[],
        inheritance_mode="PREDECESSOR_PATCH", assumptions=[],
        warnings=([dict(path="draft", message="Synthetic review required", material=True)]
                  if warning else []),
    )
    document = json.dumps(raw, ensure_ascii=False, indent=1).replace("\n", "\r\n") + "\r\n"
    context = context_from_review(prior.mapping, prior.candidate.candidate_hash)
    output, derivation = expand_update_with_evidence(document, source, context)
    extraction = BuySuspensionPlanUpdateExtractionResult(
        request_id=UUID(int=201), provider_id=UUID(int=202), model="synthetic-only",
        source_text_sha256=source.source_hash, source_id=source.source_id,
        source_binding_hash=source.binding_hash, base_hash=context.base_hash,
        authored_at=source.authored_at, available_at=source.available_at,
        effective_trade_date=source.effective_trade_date, output=output, usage=None,
        evidence_hash=sha256(canonical_json(dict(domain="monitor-loop-update-evidence-v2",
            source_binding_hash=source.binding_hash, context=context, output=output)).encode()
        ).hexdigest(), source_derivation=derivation,
    )
    materialized = materialize_extraction(prior.mapping, context.base_hash, source, extraction)
    candidate = models.Schema10Candidate(
        schema_version="schema10-preparation-candidate-v1", payload_kind="MATERIALIZED_UPDATE",
        payload_json=canonical_json(materialized),
        validation="UNRESOLVED" if materialized.review.issues else "VALID",
        evidence_hash=materialized.review.evidence_hash, issues=materialized.review.issues,
        source_revision=1, source_hash=source.binding_hash, base_hash=context.base_hash,
    )
    attempt = CollectionPreparationAttempt(attempt_id=str(extraction.request_id), source_revision=1,
        source_hash=source.binding_hash, base_hash=context.base_hash, status="SUCCEEDED",
        started_at="2026-11-19T10:00:00+08:00", finished_at="2026-11-19T10:00:01+08:00")
    item = models.Schema10Item(source=source, source_revision=1, candidate_revision=1,
        candidate=candidate, mapping=materialized.review, base_hash=context.base_hash,
        independent=False, attempts=(attempt,))
    evidence = PreparationInputEvidence.build(preparation_id=preparation_id, item_index=1,
        attempt_id=attempt.attempt_id, source_binding_hash=source.binding_hash,
        candidate_hash=candidate.candidate_hash, candidate_json=candidate.payload_json,
        inputs=CoverageInputs.build(source_hash=source.source_hash,
            source_binding_hash=source.binding_hash,
            derivation=materialized.extraction.source_derivation), created_at=attempt.finished_at)
    return item, evidence


@pytest.fixture(scope="module")
def initial_snapshot():
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        item, evidence, _ = initial_case()
        record = initial_record(item, evidence)
        seed_before(Schema10PreparationStore(connection), record)
        connection.commit()
        yield connection, record, evidence


@pytest.fixture(scope="module")
def update_snapshot():
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        _, _, review = reviewed(store)
        owner = review["response"].record
        lineage, arguments = lineage_case("create")
        old_created = arguments["response"]
        item, evidence = update_case(owner.items[-1], old_created.record.items[-1].source,
                                     old_created.record.preparation_id)
        command = parse(models.Schema10CreateCommand,
            lineage.command().model_dump(mode="json") | {"source": item.source})
        raw = old_created.record.model_dump(mode="json")
        raw["items"][-1]["source"] = item.source
        created = response(command, raw, old_created.command_id)
        lineage = b2_signed(models.Schema10Lineage, lineage.model_dump(mode="json") | dict(
            command_json=canonical_json(command), command_request_hash=command.request_hash,
            creation_response_hash=created.response_hash))
        register(store, command, created, lineage)
        command = parse(models.Schema10CandidateCommand, dict(
            schema_version="schema10-preparation-candidate-command-v1",
            preparation_id=created.record.preparation_id, expected_revision=1, item_index=1,
            candidate=item.candidate, mapping=item.mapping, input=evidence,
            attempt=item.attempts[-1]))
        raw.update(revision=2, status="CANDIDATE", updated_at=evidence.created_at,
                   inputs=[*created.record.inputs, evidence])
        raw["items"][-1] = item.model_dump(mode="json") | {"status": "CANDIDATE"}
        candidate = response(command, raw, "registered-v2-candidate")
        register(store, command, candidate, evidence)
        connection.commit()
        yield connection, candidate.record, evidence


@contextmanager
def cloned(snapshot):
    connection = sqlite3.connect(":memory:")
    try:
        snapshot[0].backup(connection)
        connection.execute("BEGIN")
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize("kind", ["initial", "update"])
def test_registered_replay_uses_one_snapshot_without_writes_or_authority(
    initial_snapshot, update_snapshot, monkeypatch, kind,
):
    snapshot = initial_snapshot if kind == "initial" else update_snapshot
    with cloned(snapshot) as connection:
        store = Schema10PreparationStore(connection)
        connection.execute("PRAGMA query_only=ON")
        snapshots = []
        original = store._snapshot

        def capture(*args, **kwargs):
            value = original(*args, **kwargs)
            snapshots.append(value)
            return value

        monkeypatch.setattr(store, "_snapshot", capture)
        changes = connection.total_changes
        record, evidence = snapshot[1:]
        outcome = store.replay_synthetic_derivation(record.preparation_id)
        assert len(snapshots) == 1 and connection.in_transaction
        assert connection.total_changes == changes
        assert type(outcome) is (InitialDerivationVerification if kind == "initial"
                                 else UpdateDerivationVerification)
        assert outcome.semantic_verified and outcome.attempt_id == evidence.attempt_id
        assert outcome.input_evidence_key == evidence.evidence_key
        assert outcome.item_index == len(record.items) - 1
        assert not hasattr(outcome, "authority_granted")
        assert not hasattr(outcome, "coverage_complete")
        if kind == "update":
            assert record.items[-2].candidate.payload_kind == "HUMAN_REVIEW"
            assert outcome.review_issues == record.items[-1].mapping.issues
            assert "UPDATE_ASSUMPTIONS_REQUIRE_REVIEW" in outcome.review_issues


@pytest.mark.parametrize("damage", ["missing", "replacement", "wrong-owner"])
def test_replay_rejects_damaged_registered_input(initial_snapshot, damage):
    with cloned(initial_snapshot) as connection:
        _, record, evidence = initial_snapshot
        table = "schema10_preparation_evidence"
        guards = unguard(connection, table)
        if damage == "missing":
            connection.execute(f"DELETE FROM {table} WHERE evidence_key=?",
                               (evidence.evidence_key,))
        else:
            raw = {name: getattr(evidence, name) for name in type(evidence).model_fields
                   if name not in {"evidence_hash", "evidence_key"}}
            if damage == "wrong-owner":
                raw["preparation_id"] = "another-owner"
            else:
                raw["created_at"] = datetime.fromisoformat("2026-11-19T09:00:02+08:00")
            changed = PreparationInputEvidence.build(**raw)
            connection.execute(f"UPDATE {table} SET payload_json=?,evidence_hash=? "
                               "WHERE evidence_key=?", (canonical_json(changed),
                                changed.evidence_hash, evidence.evidence_key))
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError):
            Schema10PreparationStore(connection).replay_synthetic_derivation(record.preparation_id)


def test_replay_requires_active_transaction_and_own_current_record(initial_snapshot):
    with cloned(initial_snapshot) as connection:
        store = Schema10PreparationStore(connection)
        connection.rollback()
        with pytest.raises(ValueError, match="caller-owned transaction"):
            store.replay_synthetic_derivation(initial_snapshot[1].preparation_id)
        connection.execute("BEGIN")
        with pytest.raises(KeyError):
            store.replay_synthetic_derivation("missing")
        with pytest.raises(TypeError):
            store.replay_synthetic_derivation(initial_snapshot[1].preparation_id,
                                               checkpoint=object())


def test_current_human_tail_rejects_semantic_replay():
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        _, _, arguments = reviewed(store)
        with pytest.raises(Schema10StoreIntegrityError, match="automatic"):
            store.replay_synthetic_derivation(arguments["response"].record.preparation_id)


@pytest.mark.parametrize("retain_input", [True, False])
def test_current_put_must_bind_input_even_when_identical_historical_input_exists(
    initial_snapshot, retain_input,
):
    with cloned(initial_snapshot) as connection:
        store = Schema10PreparationStore(connection)
        _, before, evidence = initial_snapshot
        tail = before.items[-1]
        command = parse(models.Schema10CandidateCommand, dict(
            schema_version="schema10-preparation-candidate-command-v1",
            preparation_id=before.preparation_id, expected_revision=before.revision, item_index=0,
            candidate=tail.candidate, mapping=tail.mapping,
            input=evidence if retain_input else None, attempt=None))
        raw = before.model_dump(mode="json")
        raw["revision"] += 1
        raw["items"][0]["candidate_revision"] += 1
        after = response(command, raw, "registered-retained-attempt")
        register(store, command, after)
        if retain_input:
            outcome = store.replay_synthetic_derivation(before.preparation_id)
            assert outcome.semantic_verified and outcome.input_evidence_key == evidence.evidence_key
        else:
            with pytest.raises(Schema10StoreIntegrityError, match="exact owned"):
                store.replay_synthetic_derivation(before.preparation_id)


def test_update_replay_requires_selected_parent_own_registered_review(update_snapshot):
    with cloned(update_snapshot) as connection:
        _, record, _ = update_snapshot
        table = "schema10_preparation_evidence"
        guards = unguard(connection, table)
        connection.execute(f"DELETE FROM {table} WHERE preparation_id=? AND kind='REVIEW'",
                           (record.reviewed_base.preparation_id,))
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError, match="review"):
            Schema10PreparationStore(connection).replay_synthetic_derivation(record.preparation_id)
