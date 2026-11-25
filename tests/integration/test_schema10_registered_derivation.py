"""Registered synthetic replay in disposable SQLite; no provider or ACTUAL admission."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.integration.test_schema10_preparation_store import (
    lineage_case,
    register,
    response,
    review_case,
    reviewed,
    seed_before,
    unguard,
)
from tests.unit.test_schema10_initial_derivation import (
    _case as initial_case,
)
from tests.unit.test_schema10_initial_derivation import (
    _resign_derivation,
    _resign_input,
)
from tests.unit.test_schema10_preparation_codec import b2_human, b2_proof, b2_signed, h, parse

from trade_plan_monitor.ai.daily_review import semantic_values
from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionResult
from trade_plan_monitor.ai.source_candidate_models import (
    SourceCandidateAssurance,
    source_prefix_hash,
)
from trade_plan_monitor.ai.source_coverage_models import CoverageIssue
from trade_plan_monitor.ai.source_derivation_replay import expand_update_with_evidence
from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction
from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.plan_schedule import LoopAccountContext
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_models import CollectionPreparationAttempt
from trade_plan_monitor.backtest.schema10_initial_derivation import InitialDerivationVerification
from trade_plan_monitor.backtest.schema10_preparation_store import (
    Schema10PreparationStore,
    Schema10StoreIntegrityError,
    initialize_schema10_store,
)
from trade_plan_monitor.backtest.schema10_update_derivation import UpdateDerivationVerification
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.plan_hash import plan_sha256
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


def rehash_proof_without_owner(proof):
    values = {
        name: getattr(proof, name)
        for name in type(proof).model_fields
        if name not in {"status", "evidence_hash"}
    }
    values["owners"] = proof.owners[1:]
    changed = SourceCandidateAssurance.build(**values)
    assert changed.coverage_complete and changed.evidence_hash != proof.evidence_hash
    return changed


@pytest.fixture(scope="module")
def synthetic_initial_review(request):
    """Register a reviewed initial plan without the historical specimen files."""
    mode = getattr(request, "param", "exact")
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        item, evidence, _ = initial_case()
        before = initial_record(item, evidence)
        if mode == "auxiliary":
            before = parse(models.Schema10PreparationRecord, before.model_dump(mode="json") | {
                "auxiliary_sources": [{
                    "source": item.source.model_copy(update={"source_id": "synthetic-context"}),
                    "role": "HISTORICAL_CONTEXT", "documents": [],
                    "legacy_preparation": None, "current_plan": None,
                }],
            })
        seed_before(store, before)
        proof = store.regenerate_synthetic_initial_assurance(before.preparation_id)
        assert proof.coverage_complete and not proof.authority_granted
        reviewed_at = before.updated_at + timedelta(minutes=1)
        revision = before.revision + 1
        command = parse(models.Schema10ReviewCommand, dict(
            schema_version="schema10-preparation-review-command-v1",
            preparation_id=before.preparation_id, expected_revision=before.revision,
            items=[models.item_review_binding(before.items[0])], confirmed=True,
            evidence="Synthetic initial review and freeze", account=None,
            account_origin="ABSENT", opening_evidence=None, continuity=[],
        ))
        source = item.source
        hashes = tuple(dict.fromkeys(
            (source.binding_hash, *(field.source_hash for field in item.mapping.bindings))
        ))
        plan = item.mapping.draft.to_executable()
        account = item.mapping.account_context
        context = None if account is None else LoopAccountContext(
            core_qty=account.core_qty.value if account.core_qty else None,
            tactical_qty=account.tactical_qty.value if account.tactical_qty else None,
            dependent_rule_ids=account.dependent_rule_ids, evidence=canonical_json(account),
        )
        version = parse(models.Schema10PreparedVersion, dict(
            version_id="schema10-prepared-" + h("schema10-prepared-version-id-v1", dict(
                source_id=source.source_id, source_binding_hash=source.binding_hash,
                candidate_hash=item.candidate.candidate_hash, reviewed_at=reviewed_at,
            )),
            plan_hash=plan_sha256(plan), snapshot=plan, source_hashes=hashes,
            evidence_hash=item.mapping.evidence_hash, authored_at=source.authored_at,
            authored_date=source.authored_at.date() if source.authored_at else None,
            available_at=source.execution_available_at, information_cutoff=reviewed_at,
            account_context=context,
            review=dict(
                content_hash=daily_draft_content_sha256(item.mapping.draft),
                reviewed_at=reviewed_at, confirmed=True, evidence=command.evidence,
                source_hashes=hashes, evidence_hash=item.mapping.evidence_hash,
            ),
        ))
        manifest = parse(models.Schema10PreparationManifest, dict(
            schema_version="schema10-preparation-manifest-v1", evidence_class="SYNTHETIC_CONTRACT",
            preparation_id=before.preparation_id, revision=revision,
            items=[item.model_dump(mode="json") | {"version": version}],
            auxiliary_sources=before.auxiliary_sources, inputs=before.inputs,
            schedule=[dict(effective_trade_date=source.effective_trade_date, item_index=0,
                           version_hash=version.version_hash)],
            account=None, account_origin="ABSENT", opening_evidence=None, continuity=[],
            reviewed_at=reviewed_at, authority_granted=False,
        ))
        reviewed = response(command, before.model_dump(mode="json") | dict(
            revision=revision, status="REVIEWED", review_revision=1, updated_at=reviewed_at,
            review=dict(items=command.items, confirmed=True, evidence=command.evidence,
                        reviewed_at=reviewed_at), manifest=manifest,
        ), "synthetic-initial-review")
        stored = rehash_proof_without_owner(proof) if mode == "rehashed" else proof
        receipt = b2_signed(models.Schema10ReviewReceipt, dict(
            version="schema10-preparation-review-v1", kind="REVIEW",
            preparation_id=before.preparation_id, command_id=reviewed.command_id,
            command_request_hash=reviewed.request_hash, response_hash=reviewed.response_hash,
            previous_revision=before.revision, reviewed_revision=revision, review_revision=1,
            original_review_hash=reviewed.record.original_review_hash,
            frozen_manifest_hash=manifest.manifest_hash, proofs=(stored,),
            created_at=reviewed_at, authority_granted=False,
        ))
        register(store, command, reviewed, receipt)
        connection.commit()
        yield mode, connection, reviewed.record, receipt


@pytest.mark.parametrize(
    "synthetic_initial_review", ["exact", "rehashed", "auxiliary"], indirect=True,
)
def test_semantic_reread_initial_review_uses_one_snapshot_without_writes(
    synthetic_initial_review, monkeypatch,
):
    mode, source, record, receipt = synthetic_initial_review
    with cloned((source,)) as connection:
        store = Schema10PreparationStore(connection)
        reference = models.ReviewedPlanReference(
            preparation_id=record.preparation_id, manifest_hash=record.manifest.manifest_hash,
        )
        structural = store.reread_synthetic_predecessor(reference)
        assert structural.review == receipt
        original = store._snapshot
        snapshots = []

        def capture(*args, **kwargs):
            snapshot = original(*args, **kwargs)
            snapshots.append(snapshot)
            return snapshot

        monkeypatch.setattr(store, "_snapshot", capture)
        connection.execute("PRAGMA query_only=ON")
        before = tuple(connection.iterdump())
        changes = connection.total_changes
        if mode == "exact":
            result = store.reread_synthetic_initial_review(reference)
            assert result == structural
            assert result.record.manifest.authority_granted is False
            assert all(not proof.authority_granted for proof in result.review.proofs)
        else:
            with pytest.raises(Schema10StoreIntegrityError, match=(
                "regenerated source proofs differ" if mode == "rehashed" else "auxiliary"
            )):
                store.reread_synthetic_initial_review(reference)
        assert len(snapshots) == 1 and connection.in_transaction
        if mode == "exact":
            wrong_hash = reference.model_copy(update={"manifest_hash": "0" * 64})
            for reread in (
                store.reread_synthetic_predecessor, store.reread_synthetic_initial_review,
            ):
                with pytest.raises(Schema10StoreIntegrityError, match="current manifest"):
                    reread(wrong_hash)
        assert connection.total_changes == changes
        assert tuple(connection.iterdump()) == before


def test_semantic_reread_initial_review_requires_current_owners_exact_manifest_and_transaction(
    initial_snapshot,
):
    source, record, _ = initial_snapshot
    with cloned((source,)) as connection:
        store = Schema10PreparationStore(connection)
        reference = models.ReviewedPlanReference(
            preparation_id=record.preparation_id, manifest_hash="0" * 64,
        )
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
            store.reread_synthetic_initial_review(reference)
        with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
            store.reread_synthetic_initial_review(
                reference.model_copy(update={"preparation_id": "absent-owner"})
            )
        assert connection.in_transaction and connection.total_changes == changes
        connection.rollback()
        with pytest.raises(ValueError, match="caller-owned transaction required"):
            store.reread_synthetic_initial_review(reference)
        assert not connection.in_transaction and connection.total_changes == changes


@pytest.mark.parametrize("damage", ["actual", "foreign-review"])
def test_semantic_reread_initial_review_rejects_actual_or_wrong_review_owner(
    synthetic_initial_review, damage,
):
    _, source, record, receipt = synthetic_initial_review
    with cloned((source,)) as connection:
        if damage == "actual":
            raw = record.model_dump(mode="json")
            raw["evidence_class"] = raw["manifest"]["evidence_class"] = "ACTUAL_SOURCE"
            actual = parse(models.Schema10PreparationRecord, raw)
            connection.execute("UPDATE schema10_preparation SET document_json=? "
                               "WHERE preparation_id=?", (
                canonical_json(actual), record.preparation_id,
            ))
        else:
            table = "schema10_preparation_evidence"
            guards = unguard(connection, table)
            connection.execute("UPDATE schema10_preparation_evidence SET preparation_id=? "
                               "WHERE evidence_key=?", ("foreign-owner", receipt.evidence_key))
            for _, sql in guards:
                connection.execute(sql)
        manifest = actual.manifest if damage == "actual" else record.manifest
        reference = models.ReviewedPlanReference(
            preparation_id=record.preparation_id, manifest_hash=manifest.manifest_hash,
        )
        store = Schema10PreparationStore(connection)
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        for reread in (store.reread_synthetic_predecessor, store.reread_synthetic_initial_review):
            with pytest.raises(Schema10StoreIntegrityError):
                reread(reference)
        assert connection.in_transaction and connection.total_changes == changes


def initial_selection_lineage(command, created, owner, review):
    proof = review.proofs[0]
    return b2_signed(models.Schema10Lineage, dict(
        version="schema10-preparation-lineage-v1", kind="LINEAGE", operation=command.operation,
        preparation_id=command.preparation_id, command_id=created.command_id,
        command_request_hash=command.request_hash, command_json=canonical_json(command),
        created_revision=1, creation_response_hash=created.response_hash,
        selection_order=[0], placements=[dict(
            consumer_item_index=0, owner_binding=proof.binding, owner_revision=owner.revision,
            owner_review_revision=owner.review_revision, owner_review_hash=review.evidence_hash,
            owner_manifest_hash=owner.manifest.manifest_hash, owner_proof_hash=proof.evidence_hash,
            leaf_owner_binding=proof.binding, leaf_assurance_hash=proof.evidence_hash,
            leaf_current_review_hash=review.evidence_hash,
            leaf_manifest_hash=owner.manifest.manifest_hash,
        )], created_at=created.record.created_at, authority_granted=False,
    ))


def test_semantic_reread_initial_review_rejects_registered_composition(synthetic_initial_review):
    _, source, owner, review = synthetic_initial_review
    with cloned((source,)) as connection:
        store = Schema10PreparationStore(connection)
        identifier = "synthetic-composition"
        at = owner.updated_at + timedelta(minutes=1)
        command = parse(models.Schema10ComposeCommand, dict(
            schema_version="schema10-preparation-compose-v1", preparation_id=identifier,
            plans=[dict(preparation_id=owner.preparation_id,
                        manifest_hash=owner.manifest.manifest_hash)],
            evidence_class="SYNTHETIC_CONTRACT",
        ))
        manifest = owner.manifest.model_dump(mode="json") | dict(
            preparation_id=identifier, revision=1, reviewed_at=at,
        )
        composed = response(command, owner.model_dump(mode="json") | dict(
            preparation_id=identifier, revision=1, workflow="COMPOSITION",
            review_revision=0, review=None, manifest=manifest, created_at=at, updated_at=at,
        ), "synthetic-compose")
        lineage = initial_selection_lineage(command, composed, owner, review)
        register(store, command, composed, lineage)
        reference = models.ReviewedPlanReference(
            preparation_id=identifier, manifest_hash=composed.record.manifest.manifest_hash,
        )
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        for reread in (store.reread_synthetic_predecessor, store.reread_synthetic_initial_review):
            with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
                reread(reference)
        assert connection.in_transaction and connection.total_changes == changes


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


@pytest.fixture(scope="module", params=["missing", "missing-attempt", "present"])
def native_correction_snapshot(request):
    human, arguments = b2_human(present=request.param == "present")
    before_raw = arguments["context"].model_dump(mode="json")
    before_raw["items"][0]["candidate_revision"] = 1
    if request.param == "missing-attempt":
        before_raw["items"][0]["attempts"] = [
            dict(
                attempt_id="native-missing-original-attempt",
                source_revision=human.source_revision,
                source_hash=human.source.binding_hash,
                base_hash=None,
                status="SUCCEEDED",
                started_at="2026-11-17T11:30:00+08:00",
                finished_at="2026-11-17T11:31:00+08:00",
            )
        ]
    before = parse(models.Schema10PreparationRecord, before_raw)
    command_raw = human.command().model_dump(mode="json")
    command_raw["binding"]["candidate_revision"] = 1
    command = parse(models.Schema10CorrectCommand, command_raw)
    after_raw = arguments["response"].record.model_dump(mode="json")
    after_raw["items"][0]["candidate_revision"] = 2
    after_raw["items"][0]["attempts"] = before_raw["items"][0]["attempts"]
    after = response(command, after_raw, arguments["response"].command_id)
    raw = human.model_dump(mode="json") | dict(
        before_candidate_revision=1,
        after_candidate_revision=2,
        original_candidate_revision=1,
        command_json=canonical_json(command),
        command_request_hash=command.request_hash,
        after_record_hash=after.response_hash,
    )
    raw["assessment_binding"]["candidate_revision"] = 2
    if request.param == "missing-attempt":
        raw["attempt_id"] = raw["assessment_binding"]["attempt_id"] = (
            "native-missing-original-attempt"
        )
    from trade_plan_monitor.ai.source_candidate_models import CandidateBinding

    raw["prefix_hash"] = source_prefix_hash(
        (), CandidateBinding.model_validate(raw["assessment_binding"])
    )
    human = b2_signed(models.Schema10HumanOperation, raw)
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        seed_before(store, before)
        register(store, command, after, human)
        connection.commit()
        yield connection, after.record, human


@pytest.fixture(scope="module")
def native_review_snapshot(native_correction_snapshot):
    with cloned(native_correction_snapshot) as connection:
        _, before, correction = native_correction_snapshot
        receipt_template, human_template, arguments = review_case()
        store = Schema10PreparationStore(connection)
        # The first receipt owns the later HUMAN operation. Only then can a
        # second review select the original correction without an orphan sidecar.
        for review_revision in (1, 2):
            command = parse(
                models.Schema10ReviewCommand,
                arguments["command"].model_dump(mode="json")
                | dict(
                    preparation_id=before.preparation_id,
                    expected_revision=before.revision,
                    items=[models.item_review_binding(before.items[0])],
                ),
            )
            reviewed_at = before.updated_at + timedelta(minutes=1)
            raw = arguments["response"].record.model_dump(mode="json")
            raw.update(
                preparation_id=before.preparation_id,
                revision=before.revision + 1,
                items=before.items,
                inputs=before.inputs,
                updated_at=reviewed_at,
                review_revision=review_revision,
            )
            manifest = raw["manifest"]
            manifest.update(
                preparation_id=before.preparation_id,
                revision=raw["revision"],
                inputs=before.inputs,
                reviewed_at=reviewed_at,
            )
            item = before.items[0]
            manifest["items"][0].update(item.model_dump(mode="json", exclude={"status"}))
            raw["review"].update(items=command.items, reviewed_at=reviewed_at)
            version = manifest["items"][0]["version"]
            version["review"]["reviewed_at"] = reviewed_at
            version["information_cutoff"] = reviewed_at
            version["version_id"] = "schema10-prepared-" + h(
                "schema10-prepared-version-id-v1",
                dict(
                    source_id=item.source.source_id,
                    source_binding_hash=item.source.binding_hash,
                    candidate_hash=item.candidate.candidate_hash,
                    reviewed_at=reviewed_at,
                ),
            )
            manifest["schedule"][0]["version_hash"] = parse(
                models.Schema10PreparedVersion,
                version,
            ).version_hash
            after = response(command, raw, f"native-review-after-correction-{review_revision}")
            sidecars = ()
            owner = correction
            if review_revision == 1:
                human = b2_signed(
                    models.Schema10HumanOperation,
                    human_template.model_dump(mode="json")
                    | dict(
                        preparation_id=before.preparation_id,
                        before_revision=before.revision,
                        after_revision=after.record.revision,
                        before_candidate_revision=2,
                        after_candidate_revision=2,
                        original_candidate=correction.original_candidate,
                        original_candidate_revision=correction.original_candidate_revision,
                        attempt_id=correction.attempt_id,
                        original_input_state=correction.original_input_state,
                        original_input_key=correction.original_input_key,
                        original_input_hash=correction.original_input_hash,
                        assessment_binding=correction.assessment_binding,
                        prefix_hash=correction.prefix_hash,
                        previous_human_ref=correction.evidence_hash,
                        command_id=after.command_id,
                        command_json=canonical_json(command),
                        command_request_hash=command.request_hash,
                        after_record_hash=after.response_hash,
                        final_frozen_hash=after.record.manifest.manifest_hash,
                        created_at=reviewed_at,
                    ),
                )
                owner = human
                sidecars = (human,)
            proof = b2_proof(after.record, human_hash=owner.evidence_hash)
            proof = SourceCandidateAssurance.build(
                **(
                    {
                        name: getattr(proof, name)
                        for name in type(proof).model_fields
                        if name not in {"evidence_hash", "status"}
                    }
                    | dict(binding=owner.assessment_binding, prefix_hash=owner.prefix_hash)
                )
            )
            receipt = b2_signed(
                models.Schema10ReviewReceipt,
                receipt_template.model_dump(mode="json")
                | dict(
                    preparation_id=before.preparation_id,
                    command_id=after.command_id,
                    command_request_hash=command.request_hash,
                    response_hash=after.response_hash,
                    previous_revision=before.revision,
                    reviewed_revision=after.record.revision,
                    review_revision=review_revision,
                    original_review_hash=after.record.original_review_hash,
                    frozen_manifest_hash=after.record.manifest.manifest_hash,
                    proofs=(proof,),
                    created_at=reviewed_at,
                ),
            )
            register(store, command, after, *sidecars, receipt)
            before = after.record
        connection.commit()
        yield connection, before, correction, human, receipt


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


def test_registered_initial_proof_uses_one_snapshot_and_exact_original_owners(
    initial_snapshot, monkeypatch,
):
    with cloned(initial_snapshot) as connection:
        store = Schema10PreparationStore(connection)
        connection.execute("PRAGMA query_only=ON")
        snapshots = []
        original = store._snapshot

        def capture(*args, **kwargs):
            value = original(*args, **kwargs)
            snapshots.append(value)
            return value

        monkeypatch.setattr(store, "_snapshot", capture)
        _, record, evidence = initial_snapshot
        changes = connection.total_changes
        proof = store.regenerate_synthetic_initial_assurance(record.preparation_id)
        assert len(snapshots) == 1 and connection.in_transaction
        assert connection.total_changes == changes
        assert type(proof) is SourceCandidateAssurance and not proof.authority_granted
        assert proof == SourceCandidateAssurance.model_validate_json(proof.model_dump_json())
        item = record.items[0]
        assert proof.binding.model_dump(exclude={"rules_version"}) == dict(
            preparation_id=record.preparation_id, item_index=0, source_id=item.source.source_id,
            source_revision=item.source_revision, source_binding_hash=item.source.binding_hash,
            candidate_revision=item.candidate_revision,
            candidate_hash=item.candidate.candidate_hash,
            review_evidence_hash=item.mapping.evidence_hash,
            attempt_id=item.attempts[-1].attempt_id, inputs_hash=evidence.inputs.evidence_hash,
            independent=True,
        )
        assert proof.binding.inputs_hash != evidence.evidence_hash
        assert proof.prefix == () and proof.parent_hash is None
        assert proof.prefix_hash == source_prefix_hash((), proof.binding)
        assert proof.reuse_ref is None
        assert proof.source_assessment == evidence.inputs.initial_coverage
        assert {owner.path for owner in proof.owners} == semantic_values(item.mapping.draft).keys()
        bindings = {bound.path: bound for bound in item.mapping.bindings}
        obligations = proof.source_assessment.obligations
        for owner in proof.owners:
            bound = bindings[owner.path]
            assert (owner.source_id, owner.source_hash, owner.source_binding_hash,
                    owner.proof_hash, owner.original_path) == (
                item.source.source_id, item.source.source_hash, item.source.binding_hash,
                proof.source_assessment.evidence_hash, bound.original_path,
            )
            assert owner.obligation_ids == tuple(row.obligation_id for row in obligations if any(
                owner.path == path or owner.path.startswith(path + ".")
                or owner.path.startswith(path + "[") for path in row.paths
            ))
        assert proof.status == "COMPLETE" and proof.current_automatic_fidelity_verified


def test_registered_native_correction_regenerates_human_initial_proof(
    native_correction_snapshot,
    monkeypatch,
):
    with cloned(native_correction_snapshot) as connection:
        _, record, human = native_correction_snapshot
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
        proof = store.regenerate_synthetic_initial_assurance(record.preparation_id)
        assert len(snapshots) == 1 and connection.total_changes == changes
        assert connection.in_transaction and proof.binding == human.assessment_binding
        assert proof == SourceCandidateAssurance.model_validate_json(proof.model_dump_json())
        assert proof.source_assessment.origin == "HUMAN"
        assert proof.status == "COMPLETE" and not proof.current_automatic_fidelity_verified
        assert not proof.authority_granted and proof.source_assessment.normalization_hash is None
        assert proof.prefix == () and proof.parent_hash is None
        assert all(
            owner.human_receipt_hash == human.evidence_hash
            for owner in proof.owners
            if owner.origin != "PRODUCT_CONTRACT"
        )
        if human.original_input_state == "PRESENT":
            (evidence,) = record.inputs
            assert human.original_input_key == evidence.evidence_key
            assert human.original_input_hash == evidence.evidence_hash
            assert proof.binding.inputs_hash == evidence.inputs.evidence_hash
            assert proof.binding.candidate_hash != evidence.candidate_hash
            assert human.original_candidate.payload_json == evidence.candidate_json
        else:
            assert not record.inputs
            assert proof.binding.inputs_hash is None
            assert proof.binding.attempt_id == human.attempt_id


def test_native_human_candidate_requires_its_own_current_producing_correction(
    native_correction_snapshot,
):
    with cloned(native_correction_snapshot) as connection:
        _, before, _ = native_correction_snapshot
        item = before.items[0]
        command = parse(
            models.Schema10CandidateCommand,
            dict(
                schema_version="schema10-preparation-candidate-command-v1",
                preparation_id=before.preparation_id,
                expected_revision=before.revision,
                item_index=0,
                candidate=item.candidate,
                mapping=item.mapping,
                input=None,
                attempt=None,
            ),
        )
        raw = before.model_dump(mode="json")
        raw["revision"] += 1
        raw["items"][0]["candidate_revision"] += 1
        after = response(command, raw, "human-shaped-put-without-correction")
        store = Schema10PreparationStore(connection)
        register(store, command, after)
        with pytest.raises(Schema10StoreIntegrityError, match="producing correction"):
            store.regenerate_synthetic_initial_assurance(before.preparation_id)


@pytest.mark.parametrize("native_correction_snapshot", ["present"], indirect=True)
@pytest.mark.parametrize("damage", ["missing", "replacement", "wrong-owner"])
def test_native_human_proof_rejects_damaged_retained_original_input(
    native_correction_snapshot,
    damage,
):
    with cloned(native_correction_snapshot) as connection:
        _, record, human = native_correction_snapshot
        (evidence,) = record.inputs
        assert evidence.evidence_key == human.original_input_key
        table = "schema10_preparation_evidence"
        guards = unguard(connection, table)
        if damage == "missing":
            connection.execute(
                f"DELETE FROM {table} WHERE evidence_key=?", (evidence.evidence_key,)
            )
        else:
            raw = {
                name: getattr(evidence, name)
                for name in type(evidence).model_fields
                if name not in {"evidence_hash", "evidence_key"}
            }
            if damage == "wrong-owner":
                raw["preparation_id"] = "another-native-owner"
            else:
                raw["created_at"] = datetime.fromisoformat("2026-11-17T11:59:00+08:00")
            changed = PreparationInputEvidence.build(**raw)
            connection.execute(
                f"UPDATE {table} SET payload_json=?,evidence_hash=? WHERE evidence_key=?",
                (canonical_json(changed), changed.evidence_hash, evidence.evidence_key),
            )
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError):
            Schema10PreparationStore(connection).regenerate_synthetic_initial_assurance(
                record.preparation_id
            )


def test_native_review_uses_explicit_receipt_owner_even_when_later_human_operation_matches(
    native_review_snapshot,
):
    with cloned(native_review_snapshot) as connection:
        _, record, correction, later, _ = native_review_snapshot
        assert later.after_revision > correction.after_revision
        assert later.assessment_binding == correction.assessment_binding
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        proof = Schema10PreparationStore(connection).regenerate_synthetic_initial_assurance(
            record.preparation_id
        )
        assert connection.total_changes == changes and connection.in_transaction
        assert proof.binding == correction.assessment_binding
        hashes = {owner.human_receipt_hash for owner in proof.owners if owner.origin == "HUMAN"}
        assert hashes == {correction.evidence_hash} and later.evidence_hash not in hashes
        assert proof.source_assessment.origin == "HUMAN"
        assert not proof.current_automatic_fidelity_verified and not proof.authority_granted


def test_native_review_missing_explicit_owner_cannot_fall_back_to_later_operation(
    native_review_snapshot,
):
    with cloned(native_review_snapshot) as connection:
        _, record, correction, _, _ = native_review_snapshot
        table = "schema10_preparation_evidence"
        guards = unguard(connection, table)
        connection.execute(f"DELETE FROM {table} WHERE evidence_key=?", (correction.evidence_key,))
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError):
            Schema10PreparationStore(connection).regenerate_synthetic_initial_assurance(
                record.preparation_id
            )


@pytest.mark.parametrize("mode", ["defaults", "numeric", "exclusion", "retained-blocker"])
def test_registered_initial_proof_preserves_normalization_exclusions_and_blockers(mode):
    item, evidence, _ = initial_case(**({mode: True} if mode != "retained-blocker" else {}))
    if mode == "retained-blocker":
        evidence = _resign_input(evidence, derivation_issues=(CoverageIssue(
            code="SOURCE_COVERAGE_REQUIRED", path="source",
            message="Synthetic observed derivation retains an unresolved source obligation."),))
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        record = initial_record(item, evidence)
        seed_before(store, record)
        proof = store.regenerate_synthetic_initial_assurance(record.preparation_id)
        assert proof.source_assessment == evidence.inputs.initial_coverage
        assert proof.issues == evidence.inputs.derivation_issues
        assert not proof.authority_granted
        if mode == "retained-blocker":
            assert proof.status == "BLOCKED" and not proof.current_automatic_fidelity_verified
        elif mode in {"defaults", "numeric"}:
            assert evidence.inputs.normalization.changes
        else:
            assert item.candidate.decoded_payload().daily_mapping.clauses[-1].exclusions


@pytest.mark.parametrize("damage", ["derivation", "normalization", "raw", "floating"])
def test_registered_initial_proof_rejects_missing_or_noncorresponding_observed_protocol(damage):
    item, evidence, _ = initial_case(**({"floating": True} if damage == "floating" else {}))
    if damage in {"derivation", "normalization"}:
        evidence = _resign_input(evidence, **{damage: None})
    elif damage == "raw":
        raw = json.loads(evidence.inputs.derivation.raw_json)
        raw["assumptions"][0]["message"] = "Substituted raw observed value"
        evidence = _resign_derivation(evidence, raw_json=canonical_json(raw))
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        record = initial_record(item, evidence)
        seed_before(store, record)
        with pytest.raises(ValueError):
            store.regenerate_synthetic_initial_assurance(record.preparation_id)


@pytest.mark.parametrize("damage", ["missing", "replacement", "wrong-owner"])
@pytest.mark.parametrize("method", ["replay_synthetic_derivation",
                                    "regenerate_synthetic_initial_assurance"])
def test_replay_rejects_damaged_registered_input(initial_snapshot, damage, method):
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
            getattr(Schema10PreparationStore(connection), method)(record.preparation_id)


@pytest.mark.parametrize("method", ["replay_synthetic_derivation",
                                    "regenerate_synthetic_initial_assurance"])
def test_replay_requires_active_transaction_and_own_current_record(initial_snapshot, method):
    with cloned(initial_snapshot) as connection:
        store = Schema10PreparationStore(connection)
        connection.rollback()
        with pytest.raises(ValueError, match="caller-owned transaction"):
            getattr(store, method)(initial_snapshot[1].preparation_id)
        connection.execute("BEGIN")
        with pytest.raises(KeyError):
            getattr(store, method)("missing")
        with pytest.raises(TypeError):
            getattr(store, method)(initial_snapshot[1].preparation_id, checkpoint=object())


def test_current_human_tail_rejects_semantic_replay():
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN")
        store = Schema10PreparationStore(connection)
        _, _, arguments = reviewed(store)
        with pytest.raises(Schema10StoreIntegrityError, match="automatic"):
            store.replay_synthetic_derivation(arguments["response"].record.preparation_id)


def test_initial_proof_refuses_registered_dependent_update(update_snapshot):
    with cloned(update_snapshot) as connection:
        with pytest.raises(Schema10StoreIntegrityError, match="independent index zero"):
            Schema10PreparationStore(connection).regenerate_synthetic_initial_assurance(
                update_snapshot[1].preparation_id)


@pytest.mark.parametrize("retain_input", [True, False])
@pytest.mark.parametrize("method", ["replay_synthetic_derivation",
                                    "regenerate_synthetic_initial_assurance"])
def test_current_put_must_bind_input_even_when_identical_historical_input_exists(
    initial_snapshot, retain_input, method,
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
            outcome = getattr(store, method)(before.preparation_id)
            if method == "replay_synthetic_derivation":
                assert outcome.semantic_verified
                assert outcome.input_evidence_key == evidence.evidence_key
            else:
                assert outcome.binding.candidate_revision == tail.candidate_revision + 1
                assert outcome.binding.inputs_hash == evidence.inputs.evidence_hash
        else:
            with pytest.raises(Schema10StoreIntegrityError, match="exact owned"):
                getattr(store, method)(before.preparation_id)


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
