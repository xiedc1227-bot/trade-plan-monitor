"""Private synthetic semantic reread with a registered auxiliary source."""

import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from tests.integration import test_schema10_registered_derivation as derivation
from tests.integration.test_schema10_auxiliary_authority import (
    _competing_sqlite_lock,
    _observe_anchor_read,
    _observe_sqlite_read,
)
from tests.integration.test_schema10_auxiliary_authority import (
    paired_source_owners as paired_source_owners,
)
from tests.integration.test_schema10_auxiliary_authority import state as state
from tests.integration.test_schema10_auxiliary_pairing import _service
from tests.integration.test_source_coverage_authority import _CONFIRMED_AT

from trade_plan_monitor.backtest import schema10_auxiliary_pairing as pairing_module
from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest import schema10_preparation_store as store_module
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.schema10_auxiliary_pairing import (
    Schema10AuxiliaryPairingError,
    Schema10PairedCompositionReviewReader,
    Schema10PairedDependentReviewReader,
    Schema10PairedInitialReviewReader,
)
from trade_plan_monitor.backtest.schema10_preparation_store import (
    Schema10PreparationStore,
    Schema10StoreIntegrityError,
)
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore


def _registered_schema10(path, auxiliary):
    with derivation.registered_initial_review("compact", auxiliary_sources=(auxiliary,)) as built:
        _, original, record, receipt = built
        with closing(sqlite3.connect(path)) as connection:
            original.backup(connection)
    reference = models.ReviewedPlanReference(
        preparation_id=record.preparation_id, manifest_hash=record.manifest.manifest_hash,
    )
    return reference, record, receipt


def _trace_fenced_rebuild(
    patch, state_path, legacy_path, schema10_path, *, dependent=False, composition=False,
):
    pair_read = pairing_module._observe_registration
    selection_method = (
        "_read_synthetic_composition" if composition else "_read_synthetic_selection"
    )
    selection_read = getattr(Schema10PreparationStore, selection_method)
    initial_proof = Schema10PreparationStore._initial_proof
    events = []
    preparation_connections = []

    def observe(work, current, legacy, *args):
        _competing_sqlite_lock(state_path, blocked=True)
        _competing_sqlite_lock(legacy_path, blocked=True)
        _competing_sqlite_lock(schema10_path, blocked=False)
        events.append("pair")
        with _observe_anchor_read(current), _observe_sqlite_read(legacy):
            return pair_read(work, current, legacy, *args)

    def select(store, reference):
        assert events == ["pair"]
        preparation_connections.append(store._connection)
        with _observe_sqlite_read(store._connection):
            return selection_read(store, reference)

    def rebuild(store, snapshot, record):
        for path in (state_path, legacy_path, schema10_path):
            _competing_sqlite_lock(path, blocked=True)
        events.append("proof")
        with _observe_sqlite_read(store._connection):
            return initial_proof(store, snapshot, record)

    patch.setattr(pairing_module, "_observe_registration", observe)
    patch.setattr(Schema10PreparationStore, selection_method, select)
    patch.setattr(Schema10PreparationStore, "_initial_proof", rebuild)
    if dependent:
        update_proof = store_module._regenerate_update_assurance

        def rebuild_tail(*args, **kwargs):
            for path in (state_path, legacy_path, schema10_path):
                _competing_sqlite_lock(path, blocked=True)
            events.append("tail")
            connection, = preparation_connections
            with _observe_sqlite_read(connection):
                return update_proof(*args, **kwargs)

        patch.setattr(store_module, "_regenerate_update_assurance", rebuild_tail)
    return events


def _replace_registered_proof(path, receipt, *, proof_index=0):
    proofs = list(receipt.proofs)
    proofs[proof_index] = derivation.rehash_proof_without_owner(proofs[proof_index])
    changed = derivation.b2_signed(type(receipt), receipt.model_dump(mode="json") | {
        "proofs": proofs,
    })
    _replace_registered_sidecars(path, changed)


def _replace_registered_sidecars(path, *values):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        guards = derivation.unguard(connection, "schema10_preparation_evidence")
        for value in values:
            connection.execute(
                "UPDATE schema10_preparation_evidence SET payload_json=?,evidence_hash=? "
                "WHERE evidence_key=?",
                (canonical_json(value), value.evidence_hash, value.evidence_key),
            )
        for _, sql in guards:
            connection.execute(sql)


def test_registered_pair_enables_exact_private_initial_proof_reread(
    paired_source_owners, tmp_path, monkeypatch,
):
    state_store, (first, second), (old, other_old), _, _ = paired_source_owners
    state_path = state_store.engine.url.database
    anchor = first[0]
    legacy_path, auxiliary, _, _ = old
    schema10_path = tmp_path / "paired-private-schema10.sqlite3"
    auxiliary = auxiliary.model_copy(update={"documents": ()})
    reference, record, receipt = _registered_schema10(schema10_path, auxiliary)
    pairing = _service(state_store, legacy_path)
    try:
        pairing.install()
        pairing.register("paired-auxiliary", anchor, auxiliary.legacy_preparation)
        pairing.register("other-state-version", second[0], auxiliary.legacy_preparation)
        reader = Schema10PairedInitialReviewReader(pairing, schema10_path)
        with monkeypatch.context() as patch:
            events = _trace_fenced_rebuild(patch, state_path, legacy_path, schema10_path)
            resolved = reader.reread("paired-auxiliary", anchor, reference)
            assert events == ["pair", "proof"]
        assert resolved.record == record and resolved.review == receipt
        assert resolved.record.auxiliary_sources[0].source.authored_at is None
        proof, = resolved.review.proofs
        assert proof.coverage_complete and not proof.authority_granted
        assert tuple(ref.source_id for ref in proof.source_refs) == (
            record.items[0].source.source_id,
        )

        with pytest.raises(Schema10AuxiliaryPairingError, match="PAIRING_CURRENT_PLAN_MISMATCH"):
            reader.reread("other-state-version", anchor, reference)
        with pytest.raises(Schema10AuxiliaryPairingError, match="PAIRING_NOT_FOUND"):
            reader.reread("unregistered-pair", anchor, reference)

        other_path, other_auxiliary, _, _ = other_old
        assert other_auxiliary.source == auxiliary.source
        different = _service(state_store, other_path)
        try:
            different.register("other-legacy-owner", anchor, other_auxiliary.legacy_preparation)
            other_reader = Schema10PairedInitialReviewReader(different, schema10_path)
            with pytest.raises(
                Schema10AuxiliaryPairingError, match="PAIRING_LEGACY_SOURCE_MISMATCH",
            ):
                other_reader.reread("other-legacy-owner", anchor, reference)
        finally:
            different.close()

        with closing(sqlite3.connect(schema10_path, timeout=0)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            with pytest.raises(sqlite3.OperationalError) as error:
                reader.reread("paired-auxiliary", anchor, reference)
            assert error.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
            _competing_sqlite_lock(state_path, blocked=False)
            _competing_sqlite_lock(legacy_path, blocked=False)
            with pytest.raises(Schema10StoreIntegrityError, match="does not resolve auxiliary"):
                Schema10PreparationStore(connection).reread_synthetic_initial_review(reference)

        _replace_registered_proof(schema10_path, receipt)
        with pytest.raises(Schema10StoreIntegrityError, match="regenerated source proofs differ"):
            reader.reread("paired-auxiliary", anchor, reference)

        with state_store.work() as work:
            store = SourceCoverageStore(work.daily.session)
            coverage = store.latest(anchor.plan_version_id)
            store.append(anchor.plan_version_id, coverage.assessment, inputs=coverage.inputs,
                         expected_revision=coverage.revision, command_id="paired-reread-drift",
                         now=_CONFIRMED_AT + timedelta(seconds=1))
            work.commit()
        with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
            reader.reread("paired-auxiliary", anchor, reference)
    finally:
        pairing.close()
    for path in (state_store.engine.url.database, legacy_path, schema10_path):
        _competing_sqlite_lock(path, blocked=False)


def test_registered_pair_enables_exact_dependent_proof_reread(
    paired_source_owners, tmp_path, monkeypatch,
):
    state_store, (first, second), (old, other_old), _, _ = paired_source_owners
    state_path = state_store.engine.url.database
    anchor = first[0]
    legacy_path, auxiliary, _, _ = old
    auxiliary = auxiliary.model_copy(update={"documents": ()})
    schema10_path = tmp_path / "dependent-private-schema10.sqlite3"
    parent_ref, parent, parent_receipt = _registered_schema10(schema10_path, auxiliary)
    with closing(sqlite3.connect(schema10_path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        predecessor, child, alias, tail = derivation.register_reviewed_dependent(
            Schema10PreparationStore(connection), parent, parent_receipt,
        )
    child_ref = models.ReviewedPlanReference(
        preparation_id=child.record.preparation_id, manifest_hash=child.review.frozen_manifest_hash,
    )
    pairing = _service(state_store, legacy_path)
    try:
        pairing.install()
        pairing.register("paired-dependent", anchor, auxiliary.legacy_preparation)
        pairing.register("other-state-version", second[0], auxiliary.legacy_preparation)
        reader = Schema10PairedDependentReviewReader(pairing, schema10_path)
        with monkeypatch.context() as patch:
            events = _trace_fenced_rebuild(
                patch, state_path, legacy_path, schema10_path, dependent=True,
            )
            verified = reader.reread("paired-dependent", anchor, child_ref)
            assert events == ["pair", "proof", "tail"]
        assert verified == child
        assert predecessor.record == parent and predecessor.review == parent_receipt
        assert verified.record.reviewed_base == parent_ref
        assert verified.creation_lineage.command().reviewed_base == parent_ref
        assert verified.record.manifest.items[0] == parent.manifest.items[0]
        assert verified.record.auxiliary_sources == parent.auxiliary_sources == (auxiliary,)
        assert verified.record.auxiliary_sources[0].source.authored_at is None
        assert verified.review.proofs == (alias, tail)
        assert alias.reuse_ref.original_current_review_hash == parent_receipt.evidence_hash
        assert alias.reuse_ref.original_manifest_hash == parent_ref.manifest_hash
        assert tail.parent_hash == alias.evidence_hash
        assert tuple((row.binding, row.assurance_hash) for row in tail.prefix) == (
            (alias.binding, alias.evidence_hash),
        )
        source = parent.items[0].source
        assert any(owner.origin == "BASE" and (owner.source_id, owner.source_binding_hash)
                   == (source.source_id, source.binding_hash) for owner in tail.owners)
        assert all(row.source_id != auxiliary.source.source_id
                   and row.source_binding_hash != auxiliary.source.binding_hash
                   for proof in (alias, tail) for row in (*proof.source_refs, *proof.owners))

        with pytest.raises(Schema10AuxiliaryPairingError, match="PAIRING_CURRENT_PLAN_MISMATCH"):
            reader.reread("other-state-version", anchor, child_ref)

        other_path, other_auxiliary, _, _ = other_old
        assert other_auxiliary.source == auxiliary.source
        different = _service(state_store, other_path)
        try:
            different.register("other-legacy-owner", anchor, other_auxiliary.legacy_preparation)
            other_reader = Schema10PairedDependentReviewReader(different, schema10_path)
            with pytest.raises(
                Schema10AuxiliaryPairingError, match="PAIRING_LEGACY_SOURCE_MISMATCH",
            ):
                other_reader.reread("other-legacy-owner", anchor, child_ref)
        finally:
            different.close()

        with closing(sqlite3.connect(schema10_path)) as connection:
            connection.execute("BEGIN")
            with pytest.raises(Schema10StoreIntegrityError, match="auxiliary"):
                Schema10PreparationStore(connection).reread_synthetic_dependent_review(child_ref)

        _replace_registered_proof(schema10_path, parent_receipt)
        with pytest.raises(Schema10StoreIntegrityError):
            reader.reread("paired-dependent", anchor, child_ref)
        _replace_registered_sidecars(schema10_path, parent_receipt)

        _replace_registered_proof(schema10_path, child.review, proof_index=1)
        with pytest.raises(Schema10StoreIntegrityError, match="regenerated source proofs differ"):
            reader.reread("paired-dependent", anchor, child_ref)

        with state_store.work() as work:
            store = SourceCoverageStore(work.daily.session)
            coverage = store.latest(anchor.plan_version_id)
            store.append(anchor.plan_version_id, coverage.assessment, inputs=coverage.inputs,
                         expected_revision=coverage.revision, command_id="paired-dependent-drift",
                         now=_CONFIRMED_AT + timedelta(seconds=1))
            work.commit()
        with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
            reader.reread("paired-dependent", anchor, child_ref)
    finally:
        pairing.close()
    for path in (state_path, legacy_path, schema10_path):
        _competing_sqlite_lock(path, blocked=False)


def _replace_composition_tail_proof(path, receipt, lineage):
    tampered = derivation.rehash_proof_without_owner(receipt.proofs[-1])
    changed_review = derivation.b2_signed(type(receipt), receipt.model_dump(mode="json") | {
        "proofs": (*receipt.proofs[:-1], tampered),
    })
    placement = lineage.placements[-1].model_copy(update={
        "owner_review_hash": changed_review.evidence_hash,
        "owner_proof_hash": tampered.evidence_hash,
        "leaf_current_review_hash": changed_review.evidence_hash,
        "leaf_assurance_hash": tampered.evidence_hash,
    })
    changed_lineage = derivation.b2_signed(type(lineage), lineage.model_dump(mode="json") | {
        "placements": (*lineage.placements[:-1], placement),
    })
    _replace_registered_sidecars(path, changed_review, changed_lineage)


def test_registered_pair_enables_exact_composition_proof_reread(
    paired_source_owners, tmp_path, monkeypatch,
):
    state_store, (first, second), (old, other_old), _, _ = paired_source_owners
    state_path = state_store.engine.url.database
    anchor = first[0]
    legacy_path, auxiliary, _, _ = old
    auxiliary = auxiliary.model_copy(update={"documents": ()})
    schema10_path = tmp_path / "composition-private-schema10.sqlite3"
    parent_ref, parent, parent_receipt = _registered_schema10(schema10_path, auxiliary)
    with closing(sqlite3.connect(schema10_path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        store = Schema10PreparationStore(connection)
        _, child, _, tail = derivation.register_reviewed_dependent(store, parent, parent_receipt)
        reference, response, lineage = derivation.register_reviewed_composition(
            store, ((child.record, child.review), (parent, parent_receipt)), selection_order=(1, 0),
        )
    pairing = _service(state_store, legacy_path)
    try:
        pairing.install()
        pairing.register("paired-composition", anchor, auxiliary.legacy_preparation)
        pairing.register("other-state-version", second[0], auxiliary.legacy_preparation)
        reader = Schema10PairedCompositionReviewReader(pairing, schema10_path)
        with monkeypatch.context() as patch:
            events = _trace_fenced_rebuild(
                patch, state_path, legacy_path, schema10_path, dependent=True, composition=True,
            )
            verified = reader.reread("paired-composition", anchor, reference)
            assert events == ["pair", "proof", "tail"]
        assert verified.record == response.record and verified.lineage == lineage
        assert verified.record.review_revision == 0 and verified.record.review is None
        assert verified.lineage.selection_order == (1, 0)
        assert verified.record.manifest.items == (
            parent.manifest.items[0], child.record.manifest.items[1],
        )
        assert verified.record.auxiliary_sources == (auxiliary,)
        assert verified.record.auxiliary_sources[0].source.authored_at is None
        initial_alias, child_alias = verified.proofs
        assert initial_alias.reuse_ref.original_current_review_hash == parent_receipt.evidence_hash
        assert initial_alias.reuse_ref.original_manifest_hash == parent_ref.manifest_hash
        assert child_alias.reuse_ref.original_current_review_hash == child.review.evidence_hash
        assert child_alias.reuse_ref.original_manifest_hash == child.review.frozen_manifest_hash
        assert child_alias.reuse_ref.original_assurance_hash == tail.evidence_hash
        assert child_alias.parent_hash == initial_alias.evidence_hash
        assert tuple((row.binding, row.assurance_hash) for row in child_alias.prefix) == (
            (initial_alias.binding, initial_alias.evidence_hash),
        )
        source = parent.items[0].source
        assert any(owner.origin == "BASE" and (owner.source_id, owner.source_binding_hash)
                   == (source.source_id, source.binding_hash) for owner in child_alias.owners)
        assert all(row.source_id != auxiliary.source.source_id
                   and row.source_binding_hash != auxiliary.source.binding_hash
                   for proof in verified.proofs for row in (*proof.source_refs, *proof.owners))

        with closing(sqlite3.connect(schema10_path)) as connection:
            connection.execute("BEGIN")
            with pytest.raises(Schema10StoreIntegrityError, match="does not resolve composition"):
                Schema10PreparationStore(connection).reread_synthetic_composition_review(reference)
        with pytest.raises(Schema10AuxiliaryPairingError, match="PAIRING_CURRENT_PLAN_MISMATCH"):
            reader.reread("other-state-version", anchor, reference)

        other_path, other_auxiliary, _, _ = other_old
        assert other_auxiliary.source == auxiliary.source
        different = _service(state_store, other_path)
        try:
            different.register("other-legacy-owner", anchor, other_auxiliary.legacy_preparation)
            other_reader = Schema10PairedCompositionReviewReader(different, schema10_path)
            with pytest.raises(
                Schema10AuxiliaryPairingError, match="PAIRING_LEGACY_SOURCE_MISMATCH",
            ):
                other_reader.reread("other-legacy-owner", anchor, reference)
        finally:
            different.close()

        _replace_composition_tail_proof(schema10_path, child.review, lineage)
        with pytest.raises(Schema10StoreIntegrityError, match="regenerated source proofs differ"):
            reader.reread("paired-composition", anchor, reference)

        with state_store.work() as work:
            store = SourceCoverageStore(work.daily.session)
            coverage = store.latest(anchor.plan_version_id)
            store.append(anchor.plan_version_id, coverage.assessment, inputs=coverage.inputs,
                         expected_revision=coverage.revision, command_id="paired-composition-drift",
                         now=_CONFIRMED_AT + timedelta(seconds=1))
            work.commit()
        with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_STALE$"):
            reader.reread("paired-composition", anchor, reference)
    finally:
        pairing.close()
    for path in (state_path, legacy_path, schema10_path):
        _competing_sqlite_lock(path, blocked=False)
