"""Private pairing registry for server-selected SQLite stores."""

import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter
from sqlalchemy import event

from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.models import Sha256Hex, StableIdentifier
from trade_plan_monitor.backtest.plan_schedule import LoopTimestamp
from trade_plan_monitor.backtest.preparation_models import CollectionPreparationRecord
from trade_plan_monitor.backtest.preparation_store import PreparationConflictError, PreparationStore
from trade_plan_monitor.backtest.schema10_preparation_authority import (
    resolve_current_plan_extraction_input,
    resolve_legacy_auxiliary_input,
)
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Rev,
    ReviewedPlanReference,
    Schema10AuxiliarySource,
    Schema10CurrentPlanAnchor,
    _Content,
)
from trade_plan_monitor.backtest.schema10_preparation_store import (
    Schema10PreparationStore,
    Schema10StoreIntegrityError,
    SyntheticComposition,
    SyntheticPredecessor,
)
from trade_plan_monitor.state.database import (
    _SOURCE_ADMISSION_WRITER,
    create_session_factory,
    create_sqlite_engine,
)
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork

_TABLE = "schema10_auxiliary_pairing"
_MAX_DOCUMENT_BYTES = 16_384
_IDENTIFIER = TypeAdapter(StableIdentifier)
_SCHEMA = {
    _TABLE: f"CREATE TABLE {_TABLE} (pair_id TEXT PRIMARY KEY NOT NULL, "
    "document_json TEXT NOT NULL, evidence_hash TEXT NOT NULL) WITHOUT ROWID",
    **{
        name: f"CREATE TRIGGER {name} BEFORE {action} ON {_TABLE}{condition} "
        "BEGIN SELECT RAISE(ABORT,'Schema10 auxiliary pairing is immutable'); END"
        for action, condition in (
            ("INSERT", f" WHEN EXISTS(SELECT 1 FROM {_TABLE} WHERE pair_id=NEW.pair_id)"),
            ("UPDATE", ""),
            ("DELETE", ""),
        )
        for name in (f"{_TABLE}_{action.lower()}_immutable",)
    },
}


class Schema10AuxiliaryPairingError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class _PairRegistration(_Content):
    version: Literal["schema10-auxiliary-pairing-v1"] = "schema10-auxiliary-pairing-v1"
    pair_id: StableIdentifier
    current_plan: Schema10CurrentPlanAnchor
    state_source_id: StableIdentifier
    state_source_hash: Sha256Hex
    state_extraction_id: StableIdentifier
    state_input_hash: Sha256Hex
    legacy_preparation: ReviewedPlanReference
    legacy_record_revision: Rev
    legacy_review_revision: Rev
    legacy_review_hash: Sha256Hex
    legacy_tail_proof_hash: Sha256Hex
    legacy_input_item_index: int = Field(ge=0, le=511)
    legacy_input_attempt_id: StableIdentifier
    legacy_input_key: Sha256Hex
    legacy_input_hash: Sha256Hex
    legacy_source_id: StableIdentifier
    legacy_source_binding_hash: Sha256Hex
    legacy_authored_at: LoopTimestamp | None
    legacy_available_at: LoopTimestamp | None
    legacy_effective_trade_date: date | None


def _schema(connection):
    return dict(connection.exec_driver_sql(
        "SELECT name,sql FROM main.sqlite_schema "
        "WHERE name=? COLLATE NOCASE OR tbl_name=? COLLATE NOCASE", (_TABLE, _TABLE),
    ).all())


def _require_schema(connection):
    actual = _schema(connection)
    if not actual:
        raise Schema10AuxiliaryPairingError("PAIRING_NOT_INSTALLED")
    if actual != _SCHEMA:
        raise Schema10AuxiliaryPairingError("PAIRING_INTEGRITY")


def _read_registration(connection, pair_id):
    row = connection.exec_driver_sql(
        f"SELECT document_json,evidence_hash FROM main.{_TABLE} WHERE pair_id=?", (pair_id,),
    ).one_or_none()
    if row is None:
        return None
    document, digest = row
    try:
        if (type(document) is not str or len(document) > _MAX_DOCUMENT_BYTES
                or sha256(document.encode("utf-8")).hexdigest() != digest):
            raise ValueError("invalid registration bytes")
        record = _PairRegistration.model_validate_json(document)
        if record.pair_id != pair_id or canonical_json(record) != document:
            raise ValueError("registration identity or canonical bytes differ")
    except (TypeError, ValueError, RecursionError) as error:
        raise Schema10AuxiliaryPairingError("PAIRING_INTEGRITY") from error
    return record


def _observe_registration(work, current, legacy, pair_id, anchor, reference):
    state, input_record = resolve_current_plan_extraction_input(work, anchor, connection=current)
    # Pull the source preimage from the exact selected record, then use the
    # legacy resolver to authenticate that record, its receipt and original input.
    try:
        record = PreparationStore._read(legacy, reference.preparation_id)
    except (ValueError, TypeError, RecursionError, sqlite3.DatabaseError) as error:
        raise PreparationConflictError("SOURCE_COVERAGE_INTEGRITY") from error
    if not isinstance(record, CollectionPreparationRecord):
        raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
    old, registered = resolve_legacy_auxiliary_input(legacy, Schema10AuxiliarySource(
        source=record.items[-1].source, role="HISTORICAL_CONTEXT", documents=(),
        legacy_preparation=reference, current_plan=None,
    ))
    source = old.manifest.items[-1].source
    return _PairRegistration(
        pair_id=pair_id, current_plan=anchor,
        state_source_id=state.details.source_id, state_source_hash=state.details.source_hash,
        state_extraction_id=state.details.extraction_id,
        state_input_hash=input_record.evidence_hash,
        legacy_preparation=reference, legacy_record_revision=old.record.revision,
        legacy_review_revision=old.review.review_revision,
        legacy_review_hash=old.review.evidence_hash,
        legacy_tail_proof_hash=old.review.proofs[-1].evidence_hash,
        legacy_input_item_index=registered.item_index,
        legacy_input_attempt_id=registered.attempt_id,
        legacy_input_key=registered.evidence_key, legacy_input_hash=registered.evidence_hash,
        legacy_source_id=source.source_id, legacy_source_binding_hash=source.binding_hash,
        legacy_authored_at=source.authored_at, legacy_available_at=source.available_at,
        legacy_effective_trade_date=source.effective_trade_date,
    )


class Schema10AuxiliaryPairing:
    """Register or reread a private pair during a common, fenced read window."""

    def __init__(self, state_path: str | Path, legacy_path: str | Path, *,
                 clock: Callable[[], datetime] | None = None):
        state_path = Path(state_path).resolve(strict=True)
        legacy_path = Path(legacy_path).resolve(strict=True)
        if (not state_path.is_file() or not legacy_path.is_file()
                or state_path.samefile(legacy_path)):
            raise ValueError("two distinct existing SQLite files required")
        self._state_path = state_path
        self._legacy_path = legacy_path
        self._legacy_uri = legacy_path.as_uri() + "?mode=rw"
        self._engine = create_sqlite_engine(state_path)
        state_uri = state_path.as_uri() + "?mode=rw"

        @event.listens_for(self._engine, "do_connect")
        def open_existing(_dialect, _record, _args, params):
            return sqlite3.connect(state_uri, **(params | {"uri": True}))

        self._sessions = create_session_factory(self._engine)
        self._clock = clock

    def close(self) -> None:
        self._engine.dispose()

    @contextmanager
    def _state_transaction(self):
        with SqlAlchemyUnitOfWork(self._sessions, clock=self._clock) as work:
            connection = work.daily.session.connection(
                execution_options={_SOURCE_ADMISSION_WRITER: True},
            )
            yield work, connection

    @contextmanager
    def _locked_stores(self):
        with self._state_transaction() as (work, current):
            with closing(sqlite3.connect(self._legacy_uri, uri=True, timeout=0)) as legacy:
                legacy.execute("BEGIN IMMEDIATE")
                try:
                    yield work, current, legacy
                finally:
                    legacy.rollback()

    def install(self) -> None:
        """Explicitly install the registry on an initialized state store."""
        with self._state_transaction() as (work, current):
            SourceCoverageStore(work.daily.session).installation()
            if not _schema(current):
                for sql in _SCHEMA.values():
                    current.exec_driver_sql(sql)
            _require_schema(current)
            work.commit()

    def register(
        self, pair_id: str, current_plan: Schema10CurrentPlanAnchor,
        legacy_preparation: ReviewedPlanReference,
    ) -> _PairRegistration:
        pair_id = _IDENTIFIER.validate_python(pair_id, strict=True)
        if (type(current_plan) is not Schema10CurrentPlanAnchor
                or type(legacy_preparation) is not ReviewedPlanReference):
            raise ValueError("exact current plan and legacy preparation references required")
        anchor = Schema10CurrentPlanAnchor.model_validate(current_plan)
        reference = ReviewedPlanReference.model_validate_json(canonical_json(legacy_preparation))
        with self._locked_stores() as (work, current, legacy):
            _require_schema(current)
            previous = _read_registration(current, pair_id)
            if previous is not None and (previous.current_plan, previous.legacy_preparation) != (
                anchor, reference,
            ):
                raise Schema10AuxiliaryPairingError("PAIRING_CONFLICT")
            actual = _observe_registration(work, current, legacy, pair_id, anchor, reference)
            document = canonical_json(actual)
            if previous is None:
                current.exec_driver_sql(
                    f"INSERT INTO main.{_TABLE} (pair_id,document_json,evidence_hash) "
                    "VALUES (?,?,?)",
                    (pair_id, document, sha256(document.encode("utf-8")).hexdigest()),
                )
            elif canonical_json(previous) != document:
                raise Schema10AuxiliaryPairingError("PAIRING_STALE")
            work.commit()
            return actual

    def reread(self, pair_id: str) -> _PairRegistration:
        with self._reread_fence(pair_id) as registered:
            return registered

    @contextmanager
    def _reread_fence(self, pair_id: str):
        """Keep both authoritative stores fenced during a private consumer's reread."""
        pair_id = _IDENTIFIER.validate_python(pair_id, strict=True)
        with self._locked_stores() as (work, current, legacy):
            _require_schema(current)
            registered = _read_registration(current, pair_id)
            if registered is None:
                raise Schema10AuxiliaryPairingError("PAIRING_NOT_FOUND")
            actual = _observe_registration(
                work, current, legacy, pair_id,
                registered.current_plan, registered.legacy_preparation,
            )
            if canonical_json(registered) != canonical_json(actual):
                raise Schema10AuxiliaryPairingError("PAIRING_STALE")
            yield registered


class _PairedReviewReader:
    def __init__(self, pairing: Schema10AuxiliaryPairing, preparation_path: str | Path):
        if type(pairing) is not Schema10AuxiliaryPairing:
            raise ValueError("exact server-owned pairing service required")
        path = Path(preparation_path).resolve(strict=True)
        if not path.is_file() or any(
            path.samefile(other) for other in (pairing._state_path, pairing._legacy_path)
        ):
            raise ValueError("distinct existing Schema10 preparation file required")
        self._pairing = pairing
        self._preparation_uri = path.as_uri() + "?mode=rw"

    @contextmanager
    def _fenced_store(self, pair_id: str, expected_current_plan: Schema10CurrentPlanAnchor):
        if type(expected_current_plan) is not Schema10CurrentPlanAnchor:
            raise ValueError("exact expected current plan anchor required")
        anchor = Schema10CurrentPlanAnchor.model_validate(expected_current_plan)
        with self._pairing._reread_fence(pair_id) as registered:
            if registered.current_plan != anchor:
                raise Schema10AuxiliaryPairingError("PAIRING_CURRENT_PLAN_MISMATCH")
            with closing(sqlite3.connect(self._preparation_uri, uri=True, timeout=0)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    yield Schema10PreparationStore(connection), registered
                finally:
                    connection.rollback()

    @contextmanager
    def _fenced_selection(self, pair_id, expected_current_plan, reference):
        with self._fenced_store(pair_id, expected_current_plan) as (store, registered):
            snapshot, selection = store._read_synthetic_selection(reference)
            yield store, snapshot, selection, registered


class Schema10PairedInitialReviewReader(_PairedReviewReader):
    """Private opt-in synthetic reread of one legacy historical context reference."""

    def reread(
        self, pair_id: str, expected_current_plan: Schema10CurrentPlanAnchor,
        reference: ReviewedPlanReference,
    ) -> SyntheticPredecessor:
        with self._fenced_selection(pair_id, expected_current_plan, reference) as selected:
            store, snapshot, selection, registered = selected
            _require_paired_initial(selection, registered)
            proof, = store._verify_reviewed_proofs(snapshot, selection.record, selection.review)
            if (proof.prefix or proof.parent_hash is not None or proof.reuse_ref is not None
                    or len(proof.source_refs) != 1
                    or any(owner.origin == "BASE" for owner in proof.owners)):
                raise Schema10StoreIntegrityError("paired reread forbids inherited proofs")
            return selection


class Schema10PairedDependentReviewReader(_PairedReviewReader):
    """Private opt-in reread of a synthetic initial owner and its direct v2 successor."""

    def reread(
        self, pair_id: str, expected_current_plan: Schema10CurrentPlanAnchor,
        reference: ReviewedPlanReference,
    ) -> SyntheticPredecessor:
        with self._fenced_selection(pair_id, expected_current_plan, reference) as selected:
            store, snapshot, selection, registered = selected
            record = selection.record
            lineage = selection.creation_lineage
            base = record.reviewed_base
            if (base is None or lineage is None or lineage.operation != "CREATE_SINGLE"
                    or lineage.command().reviewed_base != base):
                raise Schema10StoreIntegrityError(
                    "paired reread requires a direct dependent SINGLE",
                )
            allowed = _require_paired_successor(snapshot, record, registered)
            proofs = store._verify_reviewed_proofs(snapshot, record, selection.review)
            _require_local_pair_proofs(proofs, allowed)
            return selection


class Schema10PairedCompositionReviewReader(_PairedReviewReader):
    """Private reread of a composition selecting an initial owner and its direct successor."""

    def reread(
        self, pair_id: str, expected_current_plan: Schema10CurrentPlanAnchor,
        reference: ReviewedPlanReference,
    ) -> SyntheticComposition:
        with self._fenced_store(pair_id, expected_current_plan) as (store, registered):
            snapshot, record = store._read_synthetic_composition(reference)
            _require_paired_auxiliary(record, registered)
            lineage, selections = store._composition_selections(snapshot, record)
            if len(selections) != 2:
                raise Schema10StoreIntegrityError("paired composition requires exactly two owners")
            (initial, _), (successor, _) = selections
            if successor.reviewed_base != ReviewedPlanReference(
                preparation_id=initial.preparation_id,
                manifest_hash=initial.manifest.manifest_hash,
            ):
                raise Schema10StoreIntegrityError("paired composition changed its selected parent")
            if record.auxiliary_sources != initial.auxiliary_sources:
                raise Schema10StoreIntegrityError(
                    "paired composition changed the auxiliary context",
                )
            allowed = _require_paired_successor(snapshot, successor, registered)
            result = store._rebuild_synthetic_composition(
                snapshot, record, lineage, selections, require_no_auxiliary=False,
            )
            _require_local_pair_proofs(result.proofs, allowed)
            return result


def _require_paired_successor(snapshot, record, registered: _PairRegistration):
    if record.reviewed_base is None or len(record.items) != 2:
        raise Schema10StoreIntegrityError("paired reread requires a direct dependent SINGLE")
    parent, _ = snapshot._selected_reference(record.reviewed_base)
    first, tail = record.items
    if (parent.reviewed_base is not None or len(parent.items) != 1 or not first.independent
            or tail.independent or tail.candidate.payload_kind != "MATERIALIZED_UPDATE"):
        raise Schema10StoreIntegrityError("paired reread requires one initial owner and v2 tail")
    if parent.auxiliary_sources != record.auxiliary_sources:
        raise Schema10StoreIntegrityError("paired reread changed the inherited auxiliary context")
    _require_paired_auxiliary(parent, registered)
    _require_paired_auxiliary(record, registered)

    parent_source = first.source.source_id, first.source.binding_hash
    tail_source = tail.source.source_id, tail.source.binding_hash
    allowed = ({parent_source}, {parent_source, tail_source})
    for item, permitted in zip(record.items, allowed, strict=True):
        if any((field.source_id, field.source_hash) not in permitted
               for field in item.mapping.bindings):
            raise Schema10StoreIntegrityError("paired reread forbids auxiliary fields")
    return allowed


def _require_local_pair_proofs(proofs, allowed):
    for proof, permitted in zip(proofs, allowed, strict=True):
        if any((row.source_id, row.source_binding_hash) not in permitted
               for row in (*proof.source_refs, *proof.owners)):
            raise Schema10StoreIntegrityError("paired reread forbids auxiliary proof credit")
    if any(owner.origin == "BASE" and (owner.source_id, owner.source_binding_hash) not in allowed[0]
           for owner in proofs[-1].owners):
        raise Schema10StoreIntegrityError("paired reread requires the exact BASE source")


def _require_paired_auxiliary(record, registered: _PairRegistration):
    if len(record.auxiliary_sources) != 1:
        raise Schema10StoreIntegrityError("paired reread requires exactly one auxiliary source")
    auxiliary, = record.auxiliary_sources
    if (auxiliary.role != "HISTORICAL_CONTEXT" or auxiliary.documents
            or auxiliary.legacy_preparation is None or auxiliary.current_plan is not None):
        raise Schema10StoreIntegrityError("paired reread requires a legacy historical context link")
    if (
        auxiliary.legacy_preparation, auxiliary.source.source_id, auxiliary.source.binding_hash,
    ) != (
        registered.legacy_preparation, registered.legacy_source_id,
        registered.legacy_source_binding_hash,
    ):
        raise Schema10AuxiliaryPairingError("PAIRING_LEGACY_SOURCE_MISMATCH")


def _require_paired_initial(selection: SyntheticPredecessor, registered: _PairRegistration):
    record = selection.record
    if (record.reviewed_base is not None or selection.creation_lineage is not None
            or len(record.items) != 1 or not record.items[0].independent):
        raise Schema10StoreIntegrityError("paired reread requires an independent initial SINGLE")
    _require_paired_auxiliary(record, registered)
    item = record.items[0]
    source_id, binding_hash = item.source.source_id, item.source.binding_hash
    if any(
        (field.source_id, field.source_hash, field.original_path)
        != (source_id, binding_hash, field.path)
        for field in item.mapping.bindings
    ):
        raise Schema10StoreIntegrityError("paired reread forbids inherited fields")
