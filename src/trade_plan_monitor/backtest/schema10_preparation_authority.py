"""Read exact auxiliary owners for actual Schema10 preparation evidence."""

import sqlite3
from dataclasses import dataclass

from sqlalchemy import Connection
from sqlalchemy.orm import Session

from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.plan_extraction import (
    BuySuspensionPlanExtractionResult,
    CurrentPlanExtractionResult,
)
from trade_plan_monitor.ai.update_review import SourceBoundField
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import (
    ASSURANCE_TABLES,
    PreparationInputEvidence,
    input_evidence,
)
from trade_plan_monitor.backtest.preparation_current_assurance import (
    require_current_reviewed_preparation,
)
from trade_plan_monitor.backtest.preparation_human_assurance_store import human_operation
from trade_plan_monitor.backtest.preparation_models import CollectionPreparationRecord
from trade_plan_monitor.backtest.preparation_review import (
    FrozenPreparedCollection,
    frozen_preparation,
)
from trade_plan_monitor.backtest.preparation_review_assurance_models import (
    PreparationReviewAssurance,
)
from trade_plan_monitor.backtest.preparation_store import PreparationConflictError, PreparationStore
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Schema10AuxiliarySource,
    Schema10CurrentPlanAnchor,
)
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_sha256
from trade_plan_monitor.state.models import Base, PlanReviewOrigin, StoredPlanExtractionReview
from trade_plan_monitor.state.repositories import PlanVersionDetailsRecord
from trade_plan_monitor.state.source_action_reads import ActionOwnerReader
from trade_plan_monitor.state.source_coverage_authority import (
    SourceCoverageAuthorityError,
    require_current_coverage,
)
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore
from trade_plan_monitor.state.source_coverage_values import (
    CoverageInputs,
    CoverageReviewReceipt,
    StoredCoverage,
)
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork


@dataclass(frozen=True)
class VerifiedLegacyAuxiliary:
    record: CollectionPreparationRecord
    manifest: FrozenPreparedCollection
    review: PreparationReviewAssurance
    fields: tuple[SourceBoundField, ...]


@dataclass(frozen=True)
class VerifiedCurrentPlanAnchor:
    details: PlanVersionDetailsRecord
    coverage: StoredCoverage
    receipt: CoverageReviewReceipt


def resolve_current_plan_anchor(
    work: SqlAlchemyUnitOfWork,
    anchor: Schema10CurrentPlanAnchor,
    *,
    connection: Connection,
) -> VerifiedCurrentPlanAnchor:
    """Verify a state-store anchor on the caller's already enlisted connection."""
    if type(anchor) is not Schema10CurrentPlanAnchor:
        raise ValueError("exact Schema10CurrentPlanAnchor required")
    anchor = Schema10CurrentPlanAnchor.model_validate(anchor)
    try:
        session = work.daily.session
    except RuntimeError as error:
        raise ValueError("caller-owned SQLite transaction required") from error
    with session.no_autoflush:
        _require_anchor_transaction(session, connection)
        reader = ActionOwnerReader(work)
        details = reader.details(anchor.plan_version_id)
        if details.daily_mapping is None or details.review_id is None:
            raise SourceCoverageAuthorityError()
        reader.coverage(details)
        coverage = require_current_coverage(work, details, require_review=True)
        receipt = SourceCoverageStore(session).receipt(details.review_id)
        if receipt is None:
            raise SourceCoverageAuthorityError()
        if (
            details.id, details.review_id, details.review_revision, coverage.revision,
            coverage.evidence_hash, coverage.assessment.evidence_hash, receipt.evidence_hash,
        ) != (
            anchor.plan_version_id, anchor.review_id, anchor.review_revision,
            anchor.coverage_revision, anchor.coverage_bundle_hash, anchor.coverage_evidence_hash,
            anchor.receipt_hash,
        ):
            raise SourceCoverageAuthorityError("SOURCE_COVERAGE_STALE")
    return VerifiedCurrentPlanAnchor(details, coverage, receipt)


def resolve_current_plan_source_identity(
    work: SqlAlchemyUnitOfWork,
    anchor: Schema10CurrentPlanAnchor,
    *,
    connection: Connection,
    expected_state_source_id: str,
    expected_source_bytes: bytes,
) -> VerifiedCurrentPlanAnchor:
    """Attest the reviewed version's local PlanSource link and stored UTF-8 bytes."""
    if (type(expected_state_source_id) is not str or not expected_state_source_id
            or type(expected_source_bytes) is not bytes):
        raise ValueError("exact state source ID and UTF-8 bytes required")
    verified = resolve_current_plan_anchor(work, anchor, connection=connection)
    if (verified.details.source_id != expected_state_source_id
            or verified.details.source_text.encode("utf-8") != expected_source_bytes):
        raise SourceCoverageAuthorityError("SOURCE_COVERAGE_STALE")
    return verified


def resolve_current_plan_extraction_input(
    work: SqlAlchemyUnitOfWork,
    anchor: Schema10CurrentPlanAnchor,
    *,
    connection: Connection,
) -> tuple[VerifiedCurrentPlanAnchor, CoverageInputs]:
    """Read the anchored version's registered native input in the caller's snapshot.

    This verifies state-store extraction provenance. Original source times remain unknown.
    """
    verified = resolve_current_plan_anchor(work, anchor, connection=connection)
    details = verified.details
    extraction_id = details.extraction_id
    current_input = verified.coverage.inputs
    if extraction_id is None or details.review_origin is not PlanReviewOrigin.AI_EXTRACTION:
        raise SourceCoverageAuthorityError()
    session = work.daily.session
    with session.no_autoflush:
        reader = ActionOwnerReader(work)
        try:
            original = reader.daily("extraction-" + extraction_id)
        except SourceCoverageAuthorityError:
            raise
        except (TypeError, ValueError, RecursionError) as error:
            raise SourceCoverageAuthorityError("SOURCE_COVERAGE_INTEGRITY") from error
        registered = SourceCoverageStore(session).input(extraction_id)
        extraction_review = reader._row(StoredPlanExtractionReview, extraction_id)
    if original is None or registered is None or current_input is None or extraction_review is None:
        raise SourceCoverageAuthorityError()
    if original["kind"] != "EXTRACTION":
        raise SourceCoverageAuthorityError("SOURCE_COVERAGE_STALE")
    payload = original["payload"]
    model = (BuySuspensionPlanExtractionResult if payload["draft"].get("schema_version") == 10
             else CurrentPlanExtractionResult)
    try:
        extraction = model.model_validate(payload)
    except (TypeError, ValueError, RecursionError) as error:
        raise SourceCoverageAuthorityError("SOURCE_COVERAGE_INTEGRITY") from error
    if (
        extraction.status is not PlanExtractionStatus.SUCCEEDED
        or str(extraction.request_id) != extraction_id
        or extraction.draft.symbol != details.symbol or original["symbol"] != details.symbol
        or original["lineage"] != extraction.draft.plan_id
        or (
            extraction_review.id, extraction_review.provider_id, extraction_review.model,
            extraction_review.prompt_version, extraction_review.draft_hash,
        ) != (
            extraction_id, str(extraction.provider_id), extraction.model, extraction.prompt_version,
            daily_draft_sha256(extraction.draft),
        )
        or not (extraction.source_text_sha256 == extraction_review.source_hash
                == registered.source_hash == current_input.source_hash
                == details.source_hash == verified.receipt.source_hash)
        or registered.source_binding_hash is not None
        or current_input.source_binding_hash is not None
    ):
        raise SourceCoverageAuthorityError("SOURCE_COVERAGE_STALE")
    return verified, registered


def _require_anchor_transaction(session: Session, connection: Connection) -> None:
    transaction = session.get_nested_transaction() or session.get_transaction()
    bind = session.bind
    # SQLAlchemy 2.0 has no passive public lookup for the enlisted connection.
    # Session.connection() would enlist one and could start BEGIN or a SAVEPOINT.
    enlisted = None if transaction is None else transaction._connections.get(bind)
    if (
        enlisted is None or not transaction.is_active or enlisted[0] is not connection
        or not enlisted[1].is_active or bind is not connection.engine
        or connection.closed or connection.invalidated or not connection.in_transaction()
        or connection.dialect.name != "sqlite"
    ):
        raise ValueError("caller-owned SQLite transaction required")
    driver = connection.connection.driver_connection
    if not isinstance(driver, sqlite3.Connection) or not driver.in_transaction:
        raise ValueError("caller-owned SQLite transaction required")
    if session.get_bind() is not bind or any(
        session.get_bind(mapper=mapper) is not bind
        or session.get_bind(clause=mapper.local_table) is not bind
        for mapper in Base.registry.mappers
    ):
        raise ValueError("current plan anchor requires one state-store bind")


def resolve_legacy_auxiliary_source(
    connection: sqlite3.Connection,
    auxiliary: Schema10AuxiliarySource,
    *,
    inherited_fields: tuple[SourceBoundField, ...] = (),
) -> VerifiedLegacyAuxiliary:
    """Resolve one explicit auxiliary reference within the trusted legacy store transaction.

    Documents used as evidence must resolve to complete clauses in the proved source
    or to the exact registered command for a proved human supplement. This read
    never registers a review or adds auxiliary credit to another source's assessment.
    """
    if not connection.in_transaction:
        raise ValueError("caller-owned transaction required")
    auxiliary = Schema10AuxiliarySource.model_validate_json(auxiliary.model_dump_json())
    reference = auxiliary.legacy_preparation
    if reference is None:
        raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
    required_tables = {"backtest_preparation", "backtest_preparation_idempotency"}
    try:
        main_tables = {
            name
            for (name,) in connection.execute(
                "SELECT name FROM main.sqlite_schema WHERE type='table'"
            )
        }
        temp_names = {
            name.casefold() for (name,) in connection.execute("SELECT name FROM temp.sqlite_schema")
        }
        if not required_tables <= main_tables or temp_names & (required_tables | ASSURANCE_TABLES):
            raise PreparationConflictError("SOURCE_COVERAGE_INTEGRITY")
        record = PreparationStore._read(connection, reference.preparation_id)
        if (
            not isinstance(record, CollectionPreparationRecord)
            or record.workflow != "SINGLE"
            or record.status != "REVIEWED"
            or record.work_claim is not None
        ):
            raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
        manifest = frozen_preparation(record)
        item = manifest.items[-1]
        if manifest.manifest_hash != reference.manifest_hash or item.source != auxiliary.source:
            raise PreparationConflictError("SOURCE_COVERAGE_STALE")
        review = require_current_reviewed_preparation(connection, record)
        if not isinstance(review, PreparationReviewAssurance) or len(review.proofs) != len(
            manifest.items
        ):
            raise PreparationConflictError("SOURCE_COVERAGE_STALE")
        fields = _verify_evidence(
            connection, record, item, review.proofs[-1], auxiliary, inherited_fields
        )
    except PreparationConflictError:
        raise
    except (ValueError, TypeError, sqlite3.DatabaseError) as error:
        raise PreparationConflictError("SOURCE_COVERAGE_INTEGRITY") from error
    return VerifiedLegacyAuxiliary(record, manifest, review, fields)


def resolve_legacy_auxiliary_input(
    connection: sqlite3.Connection,
    auxiliary: Schema10AuxiliarySource,
) -> tuple[VerifiedLegacyAuxiliary, PreparationInputEvidence]:
    """Read the registered original input of the exact reviewed legacy tail."""
    verified = resolve_legacy_auxiliary_source(connection, auxiliary)
    binding = verified.review.proofs[-1].binding
    if binding.attempt_id is None or binding.inputs_hash is None:
        raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
    # The current review revalidates the original input and, for a human tail,
    # authenticates its envelope against the owned correction's original input reference.
    registered = input_evidence(connection, binding.preparation_id, binding.attempt_id)
    if registered is None or registered.candidate_json is None:
        raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
    source = verified.manifest.items[-1].source
    if (
        registered.preparation_id, registered.item_index, registered.attempt_id,
        registered.source_binding_hash, registered.inputs.source_binding_hash,
        registered.inputs.evidence_hash, registered.inputs.source_hash,
    ) != (
        binding.preparation_id, binding.item_index, binding.attempt_id,
        binding.source_binding_hash, binding.source_binding_hash,
        binding.inputs_hash, source.source_hash,
    ):
        raise PreparationConflictError("SOURCE_COVERAGE_STALE")
    return verified, registered


def _verify_evidence(connection, record, item, proof, auxiliary, inherited_fields):
    source = item.source
    index = len(record.items) - 1
    if (
        proof.binding.preparation_id,
        proof.binding.item_index,
        proof.binding.source_id,
        proof.binding.source_binding_hash,
        proof.content_hash,
    ) != (
        record.preparation_id,
        index,
        source.source_id,
        source.binding_hash,
        item.version.review.content_hash,
    ):
        raise PreparationConflictError("SOURCE_COVERAGE_STALE")
    owners = {owner.path: owner for owner in proof.owners}
    verified = {}
    spans = set()
    human_paths = []
    for field in item.mapping.bindings:
        owner = owners.get(field.path)
        if owner is None or (field.source_id, field.source_hash) != (
            source.source_id,
            source.binding_hash,
        ):
            continue
        if (owner.source_id, owner.source_hash, owner.source_binding_hash, owner.original_path) != (
            source.source_id,
            source.source_hash,
            source.binding_hash,
            field.original_path,
        ) or any(source.text[c.start : c.end] != c.excerpt for c in field.clauses):
            raise PreparationConflictError("SOURCE_COVERAGE_STALE")
        verified[field.path] = field
        spans.update((c.start, c.end) for c in field.clauses if owner.obligation_ids)
        if field.supplement is not None:
            human_paths.append(field.path)

    command_json = None
    if human_paths:
        operation = human_operation(
            connection, record.preparation_id, index, record.items[index].candidate_revision
        )
        if operation is None or any(
            owners[path].human_receipt_hash != operation.evidence_hash
            or verified[path].supplement not in operation.resolved_mapping.supplements
            for path in human_paths
        ):
            raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")
        command_json = operation.command_json

    clause_spans = tuple(sorted(spans))
    for document in auxiliary.documents:
        if document != command_json and not _matches_complete_quote(
            source.text, document, clause_spans
        ):
            raise PreparationConflictError("SOURCE_COVERAGE_REQUIRED")

    result = []
    for claimed in inherited_fields:
        field = verified.get(claimed.path)
        if field is None or canonical_json(claimed) != canonical_json(field):
            raise PreparationConflictError("SOURCE_COVERAGE_STALE")
        result.append(field)
    return tuple(result)


def _matches_complete_quote(
    source: str, document: str, clause_spans: tuple[tuple[int, int], ...]
) -> bool:
    """Match exact source text covered by whole clauses sorted by start and end."""
    clause_ends = {end for _, end in clause_spans}
    for index, (start, covered) in enumerate(clause_spans):
        quote_end = start + len(document)
        if quote_end not in clause_ends or covered > quote_end:
            continue
        if not source.startswith(document, start):
            continue
        for next_index in range(index + 1, len(clause_spans)):
            if covered == quote_end:
                break
            next_start, next_end = clause_spans[next_index]
            if next_start > covered:
                break
            if next_end <= quote_end:
                covered = max(covered, next_end)
        if covered == quote_end:
            return True
    return False
