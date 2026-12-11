"""Registered synthetic replay in disposable SQLite; no provider or ACTUAL admission."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import replace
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
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_schema10_initial_derivation import (
    _case as initial_case,
)
from tests.unit.test_schema10_initial_derivation import (
    _resign_derivation,
    _resign_input,
)
from tests.unit.test_schema10_preparation_codec import (
    b1_compact_manifest_specimen,
    b2_human,
    b2_proof,
    b2_signed,
    h,
    parse,
)

from trade_plan_monitor.ai.daily_review import semantic_values
from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionResult
from trade_plan_monitor.ai.source_candidate_models import (
    PrefixAssuranceRef,
    SourceCandidateAssurance,
    source_prefix_hash,
)
from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment, CoverageIssue
from trade_plan_monitor.ai.source_derivation_replay import expand_update_with_evidence
from trade_plan_monitor.ai.source_human_initial_assurance import (
    _assess_schema10_human_initial_current,
)
from trade_plan_monitor.ai.source_reuse_assurance import build_reuse_alias
from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction
from trade_plan_monitor.backtest import schema10_preparation_codec as codec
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


def actual_initial_operations(item, evidence):
    candidate_record = initial_record(item, evidence).model_copy(
        update={"evidence_class": "ACTUAL_SOURCE"},
    )
    draft_record = json.loads(canonical_json(candidate_record))
    draft_record.update(
        revision=1, status="DRAFT", inputs=[], updated_at=draft_record["created_at"],
    )
    draft_record["items"][0].update(
        candidate=None, mapping=None, candidate_revision=0, attempts=[], status="DRAFT",
    )
    create = parse(models.Schema10CreateCommand, dict(
        schema_version="schema10-preparation-create-v1", preparation_id=evidence.preparation_id,
        source=item.source, auxiliary_sources=[], reviewed_base=None,
        evidence_class="ACTUAL_SOURCE",
    ))
    put = parse(models.Schema10CandidateCommand, dict(
        schema_version="schema10-preparation-candidate-command-v1",
        preparation_id=evidence.preparation_id, expected_revision=1, item_index=0,
        candidate=item.candidate, mapping=item.mapping, input=evidence, attempt=item.attempts[-1],
    ))
    return ((create, response(create, draft_record, "actual-create-" + evidence.preparation_id)),
            (put, response(put, candidate_record, "actual-put-" + evidence.preparation_id)))


def register_actual_initial(store, operation, checkpoint=None):
    command, observed = operation
    return store.register_actual_initial_operation(
        command, observed, expected_request_hash=command.request_hash,
        expected_response_hash=observed.response_hash, checkpoint=checkpoint,
    )


def test_actual_initial_input_is_registered_and_read_from_its_owned_attempt(tmp_path):
    item, evidence, checkpoint = initial_case(defaults=True, exclusion=True)
    create, put = actual_initial_operations(item, evidence)
    path = tmp_path / "actual-input.sqlite"
    with sqlite3.connect(path) as connection:
        initialize_schema10_store(connection)
        store = Schema10PreparationStore(connection)
        connection.execute("BEGIN IMMEDIATE")
        register_actual_initial(store, create)
        assert register_actual_initial(store, put, checkpoint) == put[1]
        assert register_actual_initial(store, put, checkpoint) == put[1]
        assert connection.execute(
            "SELECT count(*) FROM schema10_preparation_evidence",
        ).fetchone() == (1,)
    with sqlite3.connect(path) as connection:
        store = Schema10PreparationStore(connection)
        connection.execute("BEGIN")
        assert store.read_actual_initial_input(
            evidence.preparation_id, checkpoint=checkpoint,
        ) == evidence
        assert connection.total_changes == 0
        with pytest.raises(Schema10StoreIntegrityError, match="synthetic admission"):
            store.read_schema10_input(evidence.preparation_id, 0, evidence.attempt_id)


def test_actual_initial_input_rejects_missing_or_substituted_capture():
    item, evidence, checkpoint = initial_case()
    create, put = actual_initial_operations(item, evidence)
    substituted = _resign_derivation(
        evidence, raw_json=evidence.inputs.derivation.raw_json + "\r\n",
    )
    _, changed_put = actual_initial_operations(item, substituted)
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        store = Schema10PreparationStore(connection)
        connection.execute("BEGIN IMMEDIATE")
        register_actual_initial(store, create)
        with pytest.raises(ValueError, match="checkpoint"):
            register_actual_initial(store, put)
        with pytest.raises(ValueError, match="immutable initial input differs"):
            register_actual_initial(store, changed_put, checkpoint)
        assert connection.execute(
            "SELECT count(*) FROM schema10_preparation_idempotency",
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM schema10_preparation_evidence",
        ).fetchone() == (0,)
        register_actual_initial(store, put, checkpoint)
        with pytest.raises(ValueError, match="independently captured checkpoint"):
            store.read_actual_initial_input(evidence.preparation_id, checkpoint=replace(
                checkpoint, item_bytes=b"{}",
            ))


def test_actual_initial_input_cannot_register_the_same_attempt_for_a_second_owner():
    item, evidence, checkpoint = initial_case()
    create, put = actual_initial_operations(item, evidence)
    another = PreparationInputEvidence.build(
        preparation_id="another-initial-owner", item_index=0, attempt_id=evidence.attempt_id,
        source_binding_hash=evidence.source_binding_hash, candidate_hash=evidence.candidate_hash,
        candidate_json=evidence.candidate_json, inputs=evidence.inputs,
        created_at=evidence.created_at,
    )
    another_create, another_put = actual_initial_operations(item, another)
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        store = Schema10PreparationStore(connection)
        connection.execute("BEGIN IMMEDIATE")
        register_actual_initial(store, create)
        register_actual_initial(store, put, checkpoint)
        register_actual_initial(store, another_create)
        with pytest.raises(ValueError, match="attempt already belongs to another preparation"):
            register_actual_initial(store, another_put, replace(
                checkpoint, preparation_id=another.preparation_id,
                input_evidence_hash=another.evidence_hash,
            ))


def test_actual_initial_input_codec_refuses_valid_wrapper_with_a_coverage_blocker():
    item, evidence, _ = initial_case()
    coverage = evidence.inputs.initial_coverage
    blocked = CoverageAssessment.build(**(
        coverage.model_dump(mode="python", exclude={"status", "evidence_hash", "issues"})
        | {"obligations": coverage.obligations,
           "issues": (CoverageIssue(code="SOURCE_CONTEXT_UNVERIFIED", path="source",
                                    message="Test source coverage blocker"),)}
    ))
    create, (command, observed) = actual_initial_operations(
        item, _resign_input(evidence, initial_coverage=blocked),
    )
    draft = create[1].record
    with pytest.raises(ValueError, match="blocked coverage cannot be labeled VALID"):
        codec._encode_actual_initial_response(
            observed, expected_hash=observed.response_hash, command=command, context=draft,
            expected_context_bytes=models.content_bytes(draft),
        )


def update_case(prior, source, preparation_id, *, warning=True, modify_position=False):
    """Use the existing pure v2 producer steps with the registered owner's exact base."""
    draft = prior.mapping.draft
    if modify_position:
        draft = draft.model_copy(update={"position": draft.position.model_copy(
            update={"max_qty": draft.position.max_qty + 100},
        )})
    text, mapping = source_mapping(draft)
    source = parse(type(source), source.model_dump(mode="json") | {"text": text})
    raw = dict(
        schema_version="monitor-loop-update-extraction-v2",
        draft=draft.model_dump(mode="json"),
        clauses=[row.model_dump(mode="json") for row in mapping.clauses],
        bindings=[row.model_dump(mode="json") for row in mapping.bindings],
        scope="EXPLICIT_CHANGES", scope_clause_ids=[], retain_unmentioned=True, operations=[],
        inheritance_mode="PREDECESSOR_PATCH", assumptions=[],
        warnings=([dict(path="draft", message="Synthetic review required", material=True)]
                  if warning else []),
    )
    if modify_position:
        bound = next(row for row in mapping.bindings if row.path == "position.max_qty")
        raw["operations"] = [dict(
            target="position", action="MODIFY", rule_id=None, clause_ids=bound.clause_ids,
            intent="ASSERTED", rationale="Exact current source maximum position declaration",
        )]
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


def compact_initial_case():
    """Use a separate minute-rule policy to fit two reviewed items within the node limit."""
    def payload():
        raw = suspension_payload()
        rule = raw["ordinary_rules"][0]
        rule.update(
            zone=None,
            condition={"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 4000},
            confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
            execution_window="CURRENT_SESSION",
        )
        return raw | dict(ordinary_rules=[rule], levels=None, monitoring=None, risk_branches=[])

    # Only the test data factory changes. Keep native extraction and proofs intact.
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(initial_case.__globals__, "suspension_payload", payload)
        return initial_case()


@pytest.fixture(scope="module")
def synthetic_initial_review(request):
    with registered_initial_review(getattr(request, "param", "exact")) as value:
        yield value


@contextmanager
def registered_initial_review(mode, *, auxiliary_sources=()):
    """Register a reviewed initial plan without the historical specimen files."""
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        item, evidence, _ = compact_initial_case() if mode.startswith("compact") else initial_case()
        before = initial_record(item, evidence)
        if mode in {"auxiliary", "compact-auxiliary"}:
            auxiliary_sources = ({
                "source": item.source.model_copy(update={"source_id": "synthetic-context"}),
                "role": "HISTORICAL_CONTEXT", "documents": [],
                "legacy_preparation": None, "current_plan": None,
            },)
        if auxiliary_sources:
            before = parse(models.Schema10PreparationRecord, before.model_dump(mode="json") | {
                "auxiliary_sources": auxiliary_sources,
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


def test_first_automatic_review_rolls_back_wrong_manifest_then_reopens_exact_review(
    initial_snapshot, synthetic_initial_review, tmp_path,
):
    candidate_db, before, original_input = initial_snapshot
    _, reviewed_db, expected, receipt = synthetic_initial_review
    assert (before.revision, before.review_revision) == (2, 0)
    assert (expected.revision, expected.review_revision) == (3, 1)
    with cloned((reviewed_db,)) as reference_db:
        command, response = Schema10PreparationStore(reference_db).read_schema10_operation(
            receipt.command_id,
        )
    wrong_manifest = b2_signed(type(receipt), receipt.model_dump(mode="json") | {
        "frozen_manifest_hash": "0" * 64,
    })
    assert wrong_manifest.evidence_key == receipt.evidence_key
    assert wrong_manifest.evidence_hash != receipt.evidence_hash

    path = tmp_path / "first-review.sqlite3"
    with closing(sqlite3.connect(path)) as writer:
        candidate_db.backup(writer)
        writer.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(writer)
        original_rows = tuple(writer.iterdump())
        with pytest.raises(Schema10StoreIntegrityError) as rejected:
            register(store, command, response, wrong_manifest)
        assert "review receipt differs" in str(rejected.value.__cause__)
        assert writer.in_transaction
        assert tuple(writer.iterdump()) == original_rows

        assert register(store, command, response, receipt) == response
        reviewed_rows = tuple(writer.iterdump())
        assert register(store, command, response, receipt) == response
        assert writer.in_transaction
        assert tuple(writer.iterdump()) == reviewed_rows
        writer.commit()

    reference = models.ReviewedPlanReference(
        preparation_id=before.preparation_id, manifest_hash=expected.manifest.manifest_hash,
    )
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as reader:
        reader.execute("BEGIN")
        selected = Schema10PreparationStore(reader).reread_synthetic_initial_review(reference)
        assert (selected.record, selected.review) == (expected, receipt)
        assert (selected.review_command, selected.review_response) == (command, response)
        (registered_input,) = selected.record.inputs
        assert models.content_bytes(registered_input) == models.content_bytes(original_input)
        assert reader.in_transaction and reader.total_changes == 0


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
        with pytest.raises(Schema10StoreIntegrityError):
            store.reread_synthetic_dependent_review(reference)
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


def register_reviewed_composition(store, selections, *, selection_order=(0,)):
    identifier = "synthetic-composition"
    ordered = tuple(selections[index] for index in selection_order)
    last = ordered[-1][0]
    at = last.updated_at + timedelta(minutes=1)
    command = parse(models.Schema10ComposeCommand, dict(
        schema_version="schema10-preparation-compose-v1", preparation_id=identifier,
        plans=[dict(preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash)
               for owner, _ in selections],
        evidence_class="SYNTHETIC_CONTRACT",
    ))
    manifest = last.manifest.model_dump(mode="json") | dict(
        preparation_id=identifier, revision=1, reviewed_at=at,
        items=[owner.manifest.items[-1] for owner, _ in ordered],
        schedule=[owner.manifest.schedule[-1].model_copy(update={"item_index": index})
                  for index, (owner, _) in enumerate(ordered)],
    )
    composed = response(command, last.model_dump(mode="json") | dict(
        preparation_id=identifier, revision=1, workflow="COMPOSITION", reviewed_base=None,
        items=[owner.items[-1] for owner, _ in ordered],
        review_revision=0, review=None, manifest=manifest, created_at=at, updated_at=at,
    ), "synthetic-compose")
    placements = []
    for index, (owner, review) in enumerate(ordered):
        proof = review.proofs[-1]
        assert proof.reuse_ref is None
        placements.append(dict(
            consumer_item_index=index, owner_binding=proof.binding, owner_revision=owner.revision,
            owner_review_revision=owner.review_revision, owner_review_hash=review.evidence_hash,
            owner_manifest_hash=owner.manifest.manifest_hash, owner_proof_hash=proof.evidence_hash,
            leaf_owner_binding=proof.binding, leaf_assurance_hash=proof.evidence_hash,
            leaf_current_review_hash=review.evidence_hash,
            leaf_manifest_hash=owner.manifest.manifest_hash,
        ))
    lineage = b2_signed(models.Schema10Lineage, dict(
        version="schema10-preparation-lineage-v1", kind="LINEAGE", operation=command.operation,
        preparation_id=identifier, command_id=composed.command_id,
        command_request_hash=command.request_hash, command_json=canonical_json(command),
        created_revision=1, creation_response_hash=composed.response_hash,
        selection_order=selection_order, placements=placements, created_at=at,
        authority_granted=False,
    ))
    register(store, command, composed, lineage)
    reference = models.ReviewedPlanReference(
        preparation_id=identifier, manifest_hash=composed.record.manifest.manifest_hash,
    )
    return reference, composed, lineage


@pytest.mark.parametrize(
    "synthetic_initial_review", ["exact", "rehashed", "auxiliary"], indirect=True,
)
def test_semantic_reread_registered_composition(synthetic_initial_review, monkeypatch):
    mode, source, owner, review = synthetic_initial_review
    with cloned((source,)) as connection:
        store = Schema10PreparationStore(connection)
        reference, composed, lineage = register_reviewed_composition(store, ((owner, review),))
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        before = tuple(connection.iterdump())
        connection.execute("SAVEPOINT caller_composition_read")
        for reread in (store.reread_synthetic_predecessor, store.reread_synthetic_initial_review,
                       store.reread_synthetic_dependent_review):
            with pytest.raises(Schema10StoreIntegrityError, match="current reviewed SINGLE"):
                reread(reference)
        original = store._snapshot
        snapshots = []

        def capture(*args, **kwargs):
            snapshot = original(*args, **kwargs)
            snapshots.append(snapshot)
            return snapshot

        monkeypatch.setattr(store, "_snapshot", capture)
        if mode == "exact":
            reread = store.reread_synthetic_composition_review(reference)
            assert reread.record == composed.record and reread.lineage == lineage
            assert reread.record.review is None and reread.record.review_revision == 0
            assert len(reread.proofs) == 1
            original_proof = review.proofs[0]
            proof = reread.proofs[0]
            assert proof.binding == original_proof.binding.model_copy(update={
                "preparation_id": reference.preparation_id,
            })
            assert proof.reuse_ref.original_owner_binding == original_proof.binding
            assert proof.reuse_ref.original_assurance_hash == original_proof.evidence_hash
            assert proof.reuse_ref.original_current_review_hash == review.evidence_hash
            assert proof.reuse_ref.original_manifest_hash == owner.manifest.manifest_hash
            assert proof.reuse_ref.lineage_hash == lineage.evidence_hash
            assert proof.prefix == () and proof.parent_hash is None
            assert proof.coverage_complete and not proof.authority_granted
        else:
            with pytest.raises(Schema10StoreIntegrityError, match=(
                "regenerated source proofs differ" if mode == "rehashed" else "auxiliary"
            )):
                store.reread_synthetic_composition_review(reference)
        assert len(snapshots) == 1
        connection.execute("RELEASE caller_composition_read")
        if mode == "exact":
            stale = reference.model_copy(update={"manifest_hash": "0" * 64})
            with pytest.raises(Schema10StoreIntegrityError, match="current manifest"):
                store.reread_synthetic_composition_review(stale)
            single = models.ReviewedPlanReference(
                preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash,
            )
            with pytest.raises(Schema10StoreIntegrityError, match="current reviewed COMPOSITION"):
                store.reread_synthetic_composition_review(single)
        assert connection.in_transaction and connection.total_changes == changes
        assert tuple(connection.iterdump()) == before
        if mode == "exact":
            raw = composed.record.model_dump(mode="json")
            raw["evidence_class"] = raw["manifest"]["evidence_class"] = "ACTUAL_SOURCE"
            actual = parse(models.Schema10PreparationRecord, raw)
            actual_reference = reference.model_copy(update={
                "manifest_hash": actual.manifest.manifest_hash,
            })
            connection.execute("PRAGMA query_only=OFF")
            connection.execute("UPDATE schema10_preparation SET document_json=? "
                               "WHERE preparation_id=?", (
                canonical_json(actual), reference.preparation_id,
            ))
            connection.execute("PRAGMA query_only=ON")
            changes = connection.total_changes
            with pytest.raises(Schema10StoreIntegrityError, match="synthetic admission"):
                store.reread_synthetic_composition_review(actual_reference)
            assert connection.in_transaction and connection.total_changes == changes
        connection.rollback()
        with pytest.raises(ValueError, match="caller-owned transaction required"):
            store.reread_synthetic_composition_review(reference)


def register_reviewed_dependent(store, owner, receipt):
    identifier = "synthetic-dependent"
    at = owner.updated_at + timedelta(minutes=1)
    reference = models.ReviewedPlanReference(
        preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash,
    )
    predecessor = store.reread_synthetic_predecessor(reference)
    source = parse(models.PreparationSource, dict(
        source_id=identifier, text="Synthetic successor input",
        effective_trade_date="2026-10-09",
    ))
    item, evidence = update_case(owner.items[0], source, identifier,
                                 warning=False, modify_position=True)
    command = parse(models.Schema10CreateCommand, dict(
        schema_version="schema10-preparation-create-v1", preparation_id=identifier,
        source=item.source, auxiliary_sources=[], reviewed_base=reference,
        evidence_class="SYNTHETIC_CONTRACT",
    ))
    raw = owner.model_dump(mode="json") | dict(
        preparation_id=identifier, revision=1, status="DRAFT", reviewed_base=reference,
        review_revision=0, review=None, manifest=None, created_at=at, updated_at=at,
        items=[owner.items[0], dict(
            source=item.source, source_revision=1, candidate_revision=0,
            candidate=None, mapping=None, base_hash=item.base_hash,
            independent=False, attempts=[], status="DRAFT",
        )],
    )
    created = response(command, raw, "synthetic-create-dependent")
    lineage = initial_selection_lineage(command, created, owner, receipt)
    register(store, command, created, lineage)
    command = parse(models.Schema10CandidateCommand, dict(
        schema_version="schema10-preparation-candidate-command-v1",
        preparation_id=identifier, expected_revision=1, item_index=1,
        candidate=item.candidate, mapping=item.mapping, input=evidence,
        attempt=item.attempts[-1],
    ))
    candidate = response(command, raw | dict(
        revision=2, status="CANDIDATE", updated_at=evidence.created_at,
        inputs=[*owner.inputs, evidence],
        items=[owner.items[0], item.model_dump(mode="json") | {"status": "CANDIDATE"}],
    ), "synthetic-dependent-candidate")
    register(store, command, candidate, evidence)
    parent = receipt.proofs[0]
    alias = build_reuse_alias(
        parent, binding=parent.binding.model_copy(update={"preparation_id": identifier}),
        lineage_hash=lineage.evidence_hash, current_review_hash=receipt.evidence_hash,
        manifest_hash=reference.manifest_hash,
    )
    proof = store.regenerate_synthetic_update_assurance(identifier)
    review = register_update_review(store, candidate.record, predecessor, (alias, proof))
    child = models.ReviewedPlanReference(
        preparation_id=identifier, manifest_hash=review.frozen_manifest_hash,
    )
    return predecessor, store.reread_synthetic_predecessor(child), alias, proof


@pytest.mark.parametrize(
    "synthetic_initial_review", ["compact", "compact-auxiliary"], indirect=True,
)
def test_semantic_reread_registered_dependent(synthetic_initial_review, monkeypatch):
    mode, database, owner, receipt = synthetic_initial_review
    with cloned((database,)) as connection:
        store = Schema10PreparationStore(connection)
        predecessor, structural, alias, proof = register_reviewed_dependent(store, owner, receipt)
        review, lineage = structural.review, structural.creation_lineage
        reference = lineage.command().reviewed_base
        parent = receipt.proofs[0]
        child = models.ReviewedPlanReference(
            preparation_id=structural.record.preparation_id,
            manifest_hash=review.frozen_manifest_hash,
        )
        child_owner = structural.record
        if mode == "compact":
            with pytest.raises(ValueError, match="predecessor base differs"):
                register_reviewed_composition(store, ((child_owner, review),))
        composition, composed, composition_lineage = register_reviewed_composition(
            store, ((child_owner, review), (owner, receipt)), selection_order=(1, 0),
        )
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        before = tuple(connection.iterdump())
        assert structural.review == review
        with pytest.raises(Schema10StoreIntegrityError, match="without a predecessor"):
            store.reread_synthetic_initial_review(child)
        if mode == "compact-auxiliary":
            assert structural.record.auxiliary_sources == owner.auxiliary_sources
            assert owner.auxiliary_sources
            with pytest.raises(Schema10StoreIntegrityError, match="auxiliary"):
                store.reread_synthetic_dependent_review(child)
            with pytest.raises(Schema10StoreIntegrityError, match="auxiliary"):
                store.reread_synthetic_composition_review(composition)
            assert connection.in_transaction and connection.total_changes == changes
            assert tuple(connection.iterdump()) == before
            return

        assert store.reread_synthetic_initial_review(reference) == predecessor
        original = store._snapshot
        snapshots = []

        def capture(*args, **kwargs):
            snapshot = original(*args, **kwargs)
            snapshots.append(snapshot)
            return snapshot

        monkeypatch.setattr(store, "_snapshot", capture)
        result = store.reread_synthetic_dependent_review(child)
        assert len(snapshots) == 1
        assert result == structural and result.creation_lineage == lineage
        assert result.review_response.record == result.record
        assert result.review_command.request_hash == result.review.command_request_hash
        assert result.review.proofs == (alias, proof)
        assert alias.reuse_ref.original_current_review_hash == receipt.evidence_hash
        assert proof.parent_hash == alias.evidence_hash
        assert not result.record.manifest.authority_granted
        assert not result.review.authority_granted and all(
            not p.authority_granted for p in result.review.proofs
        )
        composition_result = store.reread_synthetic_composition_review(composition)
        assert len(snapshots) == 2 and composition_result.record == composed.record
        assert composition_result.lineage == composition_lineage
        assert composition_result.lineage.selection_order == (1, 0)
        assert composition_result.record.manifest.items == (
            owner.manifest.items[-1], child_owner.manifest.items[-1],
        )
        first, second = composition_result.proofs
        assert (first.binding.source_id, second.binding.source_id) == (
            parent.binding.source_id, proof.binding.source_id,
        )
        assert (first.binding.item_index, second.binding.item_index) == (0, 1)
        assert all(p.binding.preparation_id == composition.preparation_id
                   for p in composition_result.proofs)
        assert first.prefix == () and first.parent_hash is None
        assert second.prefix == (PrefixAssuranceRef(
            binding=first.binding, assurance_hash=first.evidence_hash,
        ),)
        assert second.parent_hash == first.evidence_hash
        assert second.reuse_ref.original_owner_binding == proof.binding
        assert second.reuse_ref.original_assurance_hash == proof.evidence_hash
        assert second.reuse_ref.original_current_review_hash == review.evidence_hash
        assert second.reuse_ref.original_manifest_hash == child.manifest_hash
        assert second.reuse_ref.lineage_hash == composition_lineage.evidence_hash
        stale = child.model_copy(update={"manifest_hash": "0" * 64})
        with pytest.raises(Schema10StoreIntegrityError, match="current manifest"):
            store.reread_synthetic_dependent_review(stale)
        with pytest.raises(Schema10StoreIntegrityError, match="dependent"):
            store.reread_synthetic_dependent_review(reference)
        assert connection.in_transaction and connection.total_changes == changes
        assert tuple(connection.iterdump()) == before

        # Re-sign the tail and the receipt with consistent local hashes. Structural
        # selection still authenticates the registered response and copied parent.
        tampered = b2_signed(type(review), review.model_dump(mode="json") | {
            "proofs": (alias, rehash_proof_without_owner(proof)),
        })
        connection.execute("PRAGMA query_only=OFF")
        guards = unguard(connection, "schema10_preparation_evidence")
        connection.execute(
            "UPDATE schema10_preparation_evidence SET payload_json=?,evidence_hash=? "
            "WHERE evidence_key=?",
            (canonical_json(tampered), tampered.evidence_hash, review.evidence_key),
        )
        for _, sql in guards:
            connection.execute(sql)
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        before = tuple(connection.iterdump())
        assert store.reread_synthetic_predecessor(child).review == tampered
        with pytest.raises(Schema10StoreIntegrityError, match="regenerated source proofs differ"):
            store.reread_synthetic_dependent_review(child)
        assert connection.in_transaction and connection.total_changes == changes
        assert tuple(connection.iterdump()) == before
        connection.rollback()
        with pytest.raises(ValueError, match="caller-owned transaction required"):
            store.reread_synthetic_dependent_review(child)
        assert not connection.in_transaction and connection.total_changes == changes


def register_compact_parent(store):
    """Use the bounded two-item codec specimen for the fully reviewed update fixture."""
    old_receipt, old_human, review = review_case()
    raw = b1_compact_manifest_specimen()
    original = models.BuySuspensionPlanExtractionResult.model_validate_json(
        raw["inputs"][0]["candidate_json"],
    )
    raw.update(preparation_id=old_receipt.preparation_id, revision=3, inputs=[], continuity=[])
    staged = raw["items"][0] | {"status": "CANDIDATE"}
    staged.pop("version")
    staged["candidate_revision"] = 1
    raw["items"][0]["candidate_revision"] = 1
    before = parse(models.Schema10PreparationRecord, review["context"].model_dump(mode="json")
                   | {"items": [staged]})
    item = before.items[0]
    command = parse(models.Schema10ReviewCommand, review["command"].model_dump(mode="json") | dict(
        items=(models.item_review_binding(item),), continuity=[],
    ))
    after = response(command, before.model_dump(mode="json") | dict(
        revision=3, status="REVIEWED", review_revision=1, updated_at=raw["reviewed_at"],
        review=dict(items=command.items, confirmed=True, evidence=command.evidence,
                    reviewed_at=raw["reviewed_at"]), manifest=raw,
    ), review["response"].command_id)
    binding = old_human.assessment_binding.model_copy(update=dict(
        source_id=item.source.source_id, source_binding_hash=item.source.binding_hash,
        candidate_hash=item.candidate.candidate_hash,
        review_evidence_hash=item.mapping.evidence_hash,
    ))
    human = b2_signed(type(old_human), old_human.model_dump(mode="json") | dict(
        source=item.source, before_candidate_hash=item.candidate.candidate_hash,
        before_evidence_hash=item.mapping.evidence_hash,
        after_candidate_hash=item.candidate.candidate_hash,
        after_evidence_hash=item.mapping.evidence_hash, original_candidate=item.candidate,
        resolved_draft=item.mapping.draft, resolved_review=item.mapping,
        resolved_mapping=original.daily_mapping, assessment_binding=binding,
        prefix_hash=source_prefix_hash((), binding), command_json=canonical_json(command),
        command_request_hash=command.request_hash, after_record_hash=after.response_hash,
        final_frozen_hash=after.record.manifest.manifest_hash,
    ))
    proof = _assess_schema10_human_initial_current(
        item.source, item.mapping, original.daily_mapping, human, binding=binding,
    )
    receipt = b2_signed(type(old_receipt), old_receipt.model_dump(mode="json") | dict(
        proofs=(proof,), command_request_hash=command.request_hash,
        response_hash=after.response_hash,
        original_review_hash=after.record.original_review_hash,
        frozen_manifest_hash=after.record.manifest.manifest_hash,
    ))
    seed_before(store, before)
    register(store, command, after, human, receipt)
    return receipt, after.record


@pytest.fixture(scope="module")
def update_snapshot(request):
    variant = getattr(request, "param", "blocked")
    with sqlite3.connect(":memory:") as connection:
        initialize_schema10_store(connection)
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        if variant == "ready":
            receipt, owner = register_compact_parent(store)
        elif variant == "wrong-parent-proof":
            receipt, human, review = review_case()
            altered = rehash_proof_without_owner(receipt.proofs[0])
            receipt = b2_signed(
                type(receipt), receipt.model_dump(mode="json") | {"proofs": (altered,)}
            )
            seed_before(store, review["context"])
            register(store, review["command"], review["response"], human, receipt)
            owner = review["response"].record
        else:
            receipt, _, review = reviewed(store)
            owner = review["response"].record
        lineage, arguments = lineage_case("create")
        old_created = arguments["response"]
        item, evidence = update_case(
            owner.items[-1], old_created.record.items[-1].source, old_created.record.preparation_id,
            warning=variant == "blocked", modify_position=variant == "ready",
        )
        reference = {
            "preparation_id": owner.preparation_id, "manifest_hash": owner.manifest.manifest_hash,
        }
        command = parse(models.Schema10CreateCommand, lineage.command().model_dump(mode="json")
                        | {"source": item.source, "reviewed_base": reference})
        raw = old_created.record.model_dump(mode="json")
        raw.update(reviewed_base=reference, inputs=owner.inputs)
        raw["items"][0] = owner.items[0]
        raw["items"][-1]["source"] = item.source
        raw["items"][-1]["base_hash"] = owner.items[0].candidate.candidate_hash
        created = response(command, raw, old_created.command_id)
        placement = lineage.placements[0].model_dump(mode="json") | dict(
            owner_binding=receipt.proofs[0].binding, leaf_owner_binding=receipt.proofs[0].binding,
            owner_manifest_hash=owner.manifest.manifest_hash,
            leaf_manifest_hash=owner.manifest.manifest_hash,
            owner_review_hash=receipt.evidence_hash,
            owner_proof_hash=receipt.proofs[0].evidence_hash,
            leaf_current_review_hash=receipt.evidence_hash,
            leaf_assurance_hash=receipt.proofs[0].evidence_hash,
        )
        lineage = b2_signed(models.Schema10Lineage, lineage.model_dump(mode="json") | dict(
            command_json=canonical_json(command), command_request_hash=command.request_hash,
            creation_response_hash=created.response_hash, placements=(placement,)))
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


@pytest.mark.parametrize(
    "method", ["replay_synthetic_derivation", "regenerate_synthetic_update_assurance"]
)
def test_update_replay_requires_selected_parent_own_registered_review(update_snapshot, method):
    with cloned(update_snapshot) as connection:
        _, record, _ = update_snapshot
        table = "schema10_preparation_evidence"
        guards = unguard(connection, table)
        connection.execute(f"DELETE FROM {table} WHERE preparation_id=? AND kind='REVIEW'",
                           (record.reviewed_base.preparation_id,))
        for _, sql in guards:
            connection.execute(sql)
        with pytest.raises(Schema10StoreIntegrityError, match="review"):
            getattr(Schema10PreparationStore(connection), method)(record.preparation_id)


def register_update_review(store, before, predecessor, proofs):
    parent_manifest = predecessor.record.manifest
    tail = before.items[-1]
    reviewed_at = before.updated_at + timedelta(minutes=1)
    revision = before.revision + 1
    command = parse(models.Schema10ReviewCommand, dict(
        schema_version="schema10-preparation-review-command-v1",
        preparation_id=before.preparation_id, expected_revision=before.revision,
        items=tuple(models.item_review_binding(item) for item in before.items),
        confirmed=True, evidence="Synthetic dependent update review",
        account=parent_manifest.account, account_origin=parent_manifest.account_origin,
        opening_evidence=parent_manifest.opening_evidence, continuity=parent_manifest.continuity,
    ))
    source_hashes = list(dict.fromkeys(
        [tail.source.binding_hash, *(bound.source_hash for bound in tail.mapping.bindings)]
    ))
    executable = tail.mapping.draft.to_executable()
    account = tail.mapping.account_context
    account_context = None if account is None else LoopAccountContext(
        core_qty=account.core_qty.value if account.core_qty else None,
        tactical_qty=account.tactical_qty.value if account.tactical_qty else None,
        dependent_rule_ids=account.dependent_rule_ids, evidence=canonical_json(account),
    )
    version = parse(models.Schema10PreparedVersion, dict(
        version_id="schema10-prepared-" + h("schema10-prepared-version-id-v1", dict(
            source_id=tail.source.source_id, source_binding_hash=tail.source.binding_hash,
            candidate_hash=tail.candidate.candidate_hash, reviewed_at=reviewed_at,
        )),
        plan_hash=plan_sha256(executable), snapshot=executable, source_hashes=source_hashes,
        evidence_hash=tail.mapping.evidence_hash, authored_at=tail.source.authored_at,
        authored_date=tail.source.authored_at.date() if tail.source.authored_at else None,
        available_at=tail.source.execution_available_at, information_cutoff=reviewed_at,
        account_context=account_context,
        review=dict(
            content_hash=daily_draft_content_sha256(tail.mapping.draft), reviewed_at=reviewed_at,
            confirmed=True, evidence=command.evidence, source_hashes=source_hashes,
            evidence_hash=tail.mapping.evidence_hash,
        ),
    ))
    manifest = parent_manifest.model_dump(mode="json") | dict(
        preparation_id=before.preparation_id, revision=revision, inputs=before.inputs,
        items=(*parent_manifest.items, tail.model_dump(mode="json", exclude={"status"})
               | {"version": version}),
        schedule=(*parent_manifest.schedule, dict(
            effective_trade_date=tail.source.effective_trade_date, item_index=len(before.items) - 1,
            version_hash=version.version_hash,
        )),
        reviewed_at=reviewed_at,
    )
    after = response(command, before.model_dump(mode="json") | dict(
        revision=revision, status="REVIEWED", review_revision=1, updated_at=reviewed_at,
        review=dict(items=command.items, confirmed=True, evidence=command.evidence,
                    reviewed_at=reviewed_at), manifest=manifest,
    ), "registered-v2-review")
    receipt = b2_signed(models.Schema10ReviewReceipt, dict(
        version="schema10-preparation-review-v1", kind="REVIEW",
        preparation_id=before.preparation_id, command_id=after.command_id,
        command_request_hash=after.request_hash, response_hash=after.response_hash,
        previous_revision=before.revision, reviewed_revision=revision, review_revision=1,
        original_review_hash=after.record.original_review_hash,
        frozen_manifest_hash=after.record.manifest.manifest_hash, proofs=proofs,
        created_at=reviewed_at, authority_granted=False,
    ))
    register(store, command, after, receipt)
    return receipt


@pytest.mark.parametrize("update_snapshot", ["ready"], indirect=True)
@pytest.mark.parametrize(
    "altered_receipt", [False, True], ids=["exact-receipt", "rehashed-receipt"]
)
def test_registered_v2_full_proof_matches_its_own_review_receipt(update_snapshot, altered_receipt):
    with cloned(update_snapshot) as connection:
        _, record, evidence = update_snapshot
        store = Schema10PreparationStore(connection)
        predecessor = store.reread_synthetic_predecessor(record.reviewed_base)
        parent = predecessor.review.proofs[-1]
        assert store.regenerate_synthetic_initial_assurance(parent.binding.preparation_id) == parent
        lineage = store.read_schema10_lineage(record.preparation_id)
        child_binding = parent.binding.model_copy(update={"preparation_id": record.preparation_id})
        alias = build_reuse_alias(
            parent, binding=child_binding, lineage_hash=lineage.evidence_hash,
            current_review_hash=predecessor.review.evidence_hash,
            manifest_hash=predecessor.record.manifest.manifest_hash,
        )

        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        proof = store.regenerate_synthetic_update_assurance(record.preparation_id)
        assert connection.in_transaction and connection.total_changes == changes
        assert proof.coverage_complete and not proof.authority_granted
        assert proof.prefix == (PrefixAssuranceRef(
            binding=alias.binding, assurance_hash=alias.evidence_hash,
        ),)
        assert proof.parent_hash == alias.evidence_hash != parent.evidence_hash
        assert proof.binding.inputs_hash == evidence.inputs.evidence_hash
        assert proof.binding.candidate_hash == record.items[-1].candidate.candidate_hash
        assert proof.source_assessment.derivation_hash == evidence.inputs.derivation.evidence_hash
        assert proof.source_assessment.raw_delta_verified
        assert not proof.current_automatic_fidelity_verified
        assert proof.source_assessment.base_hash == parent.binding.candidate_hash
        assert proof.source_refs[:-1] == parent.source_refs
        assert {owner.path for owner in proof.owners} == semantic_values(
            record.items[-1].mapping.draft
        ).keys()
        current = next(row for row in proof.owners if row.path == "position.max_qty")
        assert current.origin == "CURRENT"
        assert current.source_id == record.items[-1].source.source_id
        assert current.obligation_ids
        assert proof.source_assessment.changed_paths == ("position.max_qty",)
        inherited = next(
            row for row in proof.owners if row.origin == "BASE" and row.human_receipt_hash
        )
        parent_owner = next(
            row for row in parent.owners if row.original_path == inherited.original_path
        )
        assert inherited == parent_owner.model_copy(
            update={"path": inherited.path, "origin": "BASE"},
        )

        connection.execute("PRAGMA query_only=OFF")
        stored_proof = rehash_proof_without_owner(proof) if altered_receipt else proof
        receipt = register_update_review(store, record, predecessor, (alias, stored_proof))
        connection.execute("PRAGMA query_only=ON")
        changes = connection.total_changes
        assert store.read_schema10_review(record.preparation_id, 1) == receipt
        if altered_receipt:
            with pytest.raises(Schema10StoreIntegrityError, match="(?i)receipt|review|proof"):
                store.regenerate_synthetic_update_assurance(record.preparation_id)
        else:
            rebuilt = store.regenerate_synthetic_update_assurance(record.preparation_id)
            assert rebuilt == receipt.proofs[-1]
        assert connection.in_transaction and connection.total_changes == changes


@pytest.mark.parametrize("update_snapshot", ["wrong-parent-proof"], indirect=True)
def test_registered_v2_rejects_parent_proof_with_only_structural_binding(update_snapshot):
    with cloned(update_snapshot) as connection:
        _, record, _ = update_snapshot
        store = Schema10PreparationStore(connection)
        predecessor = store.reread_synthetic_predecessor(record.reviewed_base)
        assert store.regenerate_synthetic_initial_assurance(
            predecessor.record.preparation_id
        ) != predecessor.review.proofs[0]
        with pytest.raises(Schema10StoreIntegrityError, match="(?i)receipt|review|proof"):
            store.regenerate_synthetic_update_assurance(record.preparation_id)


def test_registered_v2_full_proof_preserves_review_blockers(update_snapshot):
    with cloned(update_snapshot) as connection:
        _, record, _ = update_snapshot
        proof = Schema10PreparationStore(connection).regenerate_synthetic_update_assurance(
            record.preparation_id
        )
        assert "UPDATE_ASSUMPTIONS_REQUIRE_REVIEW" in record.items[-1].mapping.issues
        assert proof.status == "BLOCKED"
        assert proof.source_assessment.raw_delta_verified
        assert not proof.current_automatic_fidelity_verified
