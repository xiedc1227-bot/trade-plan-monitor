"""Durable handoff from a prepared proposal to one reviewed, inactive plan version."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from sqlalchemy import update

from trade_plan_monitor.ai.daily_review import daily_contract_bindings, semantic_values
from trade_plan_monitor.ai.plan_extraction import CurrentPlanExtractionResult
from trade_plan_monitor.ai.prompts import PLAN_EXTRACTION_PROMPT_V14
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_sha256
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import IdempotencyStatus, StoredPlanExtractionReview
from trade_plan_monitor.state.repositories import (
    IdempotencyInProgressError,
    IdempotencyKeyReuseError,
    IdempotencyRepository,
)
from trade_plan_monitor.state.research_models import ResearchJob
from trade_plan_monitor.state.research_repository import content_hash
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore

from .imports import ProposalImports
from .ordinary_rules import ORDINARY_PURPOSES
from .proposal_store import _now, acknowledge, reserve
from .report_store import ConfirmationRequired

KIND = "IMPORT_EXTRACTION"


def _request(import_id, provider_id, source):
    return {
        "researchImportId": str(import_id),
        "providerId": str(provider_id),
        "sourceHash": sha256(source.encode("utf-8")).hexdigest(),
        "expectedRevision": 0,
    }


def _verify_rules(body, position, source, draft):
    """Check the extracted meaning independently of the browser and provider."""
    if draft.symbol != body["symbol"] or draft.to_executable() is None:
        raise ConfirmationRequired
    if any(rule["purpose"] in ORDINARY_PURPOSES for rule in body["rules"]):
        from trade_plan_monitor.ai.source_ordinary_plan import matches_ordinary_plan

        # verify_source already rebuilt A from the frozen report and the selected references.
        if not matches_ordinary_plan(draft, source):
            raise ConfirmationRequired
        return
    proof = close_plan_proof(source)
    if not proof or draft.schema_version != 5:
        raise ConfirmationRequired
    allocation = proof.position
    if (
        allocation.max_qty,
        allocation.current_qty,
        allocation.core_qty,
        allocation.tactical_qty,
    ) != (position["maxQty"], position["currentQty"], position["coreQty"], position["tacticalQty"]):
        raise ConfirmationRequired
    values = semantic_values(draft)
    for product in daily_contract_bindings(draft):
        del values[product.path]
    if values != proof.values:
        raise ConfirmationRequired


def _evidence(session, job):
    record = session.get(DailyRecord, "extraction-" + job.job_id)
    review = session.get(StoredPlanExtractionReview, job.job_id)
    if not record or record.kind != "EXTRACTION" or not review:
        raise ConfirmationRequired
    result = CurrentPlanExtractionResult.model_validate_json(record.payload_json)
    inputs = SourceCoverageStore(session).input(job.job_id)
    if (
        result.status.value != "SUCCEEDED"
        or str(result.request_id) != job.job_id
        or str(result.provider_id) != job.provider_id
        or review.provider_id != job.provider_id
        or review.model != result.model
        or review.prompt_version != PLAN_EXTRACTION_PROMPT_V14
        or result.prompt_version != PLAN_EXTRACTION_PROMPT_V14
        or review.draft_hash != daily_draft_sha256(result.draft)
        or review.source_hash != result.source_text_sha256
        or not inputs
        or inputs.source_hash != review.source_hash
        or json.loads(job.request_json)["sourceHash"] != review.source_hash
    ):
        raise ConfirmationRequired
    return result.model_copy(
        update={
            "coverage": inputs.initial_coverage,
            "normalization_trace": inputs.normalization,
        }
    )


class ImportExtractions:
    """Never put these jobs on a background retry queue. Only the caller can send A."""

    def __init__(self, imports: ProposalImports, sessions):
        self.imports = imports
        self.sessions = sessions

    def recover(self):
        # Evidence and SUCCEEDED commit together. No pending row can be safely resent.
        with self.sessions.begin() as session:
            session.execute(
                update(ResearchJob)
                .where(ResearchJob.kind == KIND, ResearchJob.status.in_(("QUEUED", "RUNNING")))
                .values(status="FAILED", stage="INTERRUPTED", finished_at=_now())
            )

    def submit(self, key, request_id, import_id, provider_id, source):
        request = _request(import_id, provider_id, source)
        with self.sessions.begin() as session:
            # A lost 202 may lead to a fresh client key. Bind both keys to the same
            # successful extraction while keeping same-key/different-body checks durable.
            receipts = IdempotencyRepository(session, clock=lambda: datetime.now(UTC))
            digest = content_hash({"operation": KIND, **request})
            try:
                receipt = receipts.claim(key, digest)
            except IdempotencyInProgressError, IdempotencyKeyReuseError:
                raise ConfirmationRequired from None
            if receipt.status == IdempotencyStatus.COMPLETED:
                stored = json.loads(receipt.response_json)
                return stored["operationId"], stored["submittedAt"], False

            trace, _, _, _ = self.imports.verify_source(
                session, str(import_id), str(provider_id), source
            )
            previous = (
                session.get(ResearchJob, trace.extraction_id) if trace.extraction_id else None
            )
            if previous and previous.status in ("QUEUED", "RUNNING"):
                raise ConfirmationRequired
            if (
                previous
                and previous.status == "SUCCEEDED"
                and previous.request_hash == content_hash(request)
            ):
                self._verify(session, previous, import_id, source)
                _evidence(session, previous)
                job, new = previous, False
            else:
                job, new = reserve(session, KIND, key, request_id, request)
                job.request_document_id = trace.proposal_id
                job.provider_id = trace.provider_id
                job.model_binding_hash = trace.model_binding_hash
                trace.extraction_id = job.job_id
                trace.submitted_source_hash = request["sourceHash"]
                trace.edited = trace.original_source_hash != trace.submitted_source_hash
            receipts.complete(
                key,
                digest,
                response_code=202,
                response={"operationId": job.job_id, "submittedAt": job.created_at},
            )
            return job.job_id, job.created_at, new

    def _verify(self, session, job, import_id, source):
        request = _request(import_id, job.provider_id, source)
        trace, body, position, model = self.imports.verify_source(
            session, str(import_id), job.provider_id, source
        )
        if (
            job.kind != KIND
            or job.request_hash != content_hash(request)
            or json.loads(job.request_json) != request
            or job.request_document_id != trace.proposal_id
            or job.model_binding_hash != trace.model_binding_hash
            or trace.extraction_id != job.job_id
            or trace.submitted_source_hash != request["sourceHash"]
            or trace.edited != (trace.original_source_hash != trace.submitted_source_hash)
        ):
            raise ConfirmationRequired
        return trace, body, position, model

    def start(self, operation_id, import_id, source):
        with self.sessions.begin() as session:
            now = _now()
            changed = session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.kind == KIND,
                    ResearchJob.job_id == str(operation_id),
                    ResearchJob.status == "QUEUED",
                )
                .values(
                    status="RUNNING", stage="EXTRACTING", started_at=now, dispatch_started_at=now
                )
            )
            if changed.rowcount != 1:
                raise ConfirmationRequired
            self._verify(session, session.get(ResearchJob, str(operation_id)), import_id, source)

    def fail(self, operation_id):
        with self.sessions.begin() as session:
            session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.kind == KIND,
                    ResearchJob.job_id == str(operation_id),
                    ResearchJob.status.in_(("QUEUED", "RUNNING")),
                )
                .values(status="FAILED", stage="FAILED", finished_at=_now())
            )

    @staticmethod
    def complete(session, result):
        job = session.get(ResearchJob, str(result.request_id))
        if job and job.kind == KIND:
            if job.status != "RUNNING" or not job.request_document_id:
                raise ConfirmationRequired
            _evidence(session, job)
            acknowledge(job, job.request_document_id)

    def read(self, identity):
        with self.sessions() as session:
            job = session.get(ResearchJob, str(identity))
            if not job or job.kind != KIND:
                return None
            result = _evidence(session, job) if job.status == "SUCCEEDED" else None
            session.expunge(job)
            return job, result

    def for_draft(self, session, command, source, draft):
        job = session.get(ResearchJob, str(command.extraction_id))
        if (
            not job
            or job.kind != KIND
            or job.status != "SUCCEEDED"
            or command.base_plan_version_id
            or not command.research_import_id
        ):
            raise ConfirmationRequired
        trace, body, position, model = self._verify(
            session, job, command.research_import_id, source
        )
        result = _evidence(session, job)
        if (
            command.expected_revision != position["activationRevision"]
            or job.result_id != trace.proposal_id
            or result.model != model
            or result.draft != draft
            or result.daily_mapping != command.daily_mapping
        ):
            raise ConfirmationRequired
        _verify_rules(body, position, source, draft)
        return trace
