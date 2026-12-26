"""SQLite transactions for immutable previews, single-use dispatch and report history."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.market_data.series_store import is_current
from trade_plan_monitor.research.job_store import RequestConflict
from trade_plan_monitor.research.model_binding import preview_hash
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

PREVIEW = "REPORT_PREVIEW"
REPORT = "REPORT"
PREVIEW_SCHEMA = "report-preview-v1"
REPORT_SCHEMA = "research-report-v1"
PROPOSAL = "PROPOSAL"
PROPOSAL_SCHEMA = "plan-proposal-v1"
SUMMARY_FIELDS = (
    "reportId",
    "symbol",
    "snapshotId",
    "seriesHash",
    "tradeDate",
    "createdAt",
    "providerId",
    "model",
    "decision",
    "status",
)


class ConfirmationRequired(ValueError):
    """Frozen input or permission no longer matches. A new preview is required."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _save(session: Session, kind: str, body: dict) -> None:
    identifier, parent, schema = {
        PREVIEW: ("previewId", "snapshotId", PREVIEW_SCHEMA),
        REPORT: ("reportId", "previewId", REPORT_SCHEMA),
        PROPOSAL: ("proposalId", "inputId", PROPOSAL_SCHEMA),
    }[kind]
    document = ResearchDocument(
        document_id=body[identifier],
        kind=kind,
        parent_id=body[parent],
        schema_version=schema,
        symbol=body["symbol"],
        as_of=body["asOf"],
        series_hash=body["seriesHash"],
        created_at=body["createdAt"],
        content_hash=content_hash(body),
        payload=canonical_json(body),
    )
    ResearchRepository(session).append_document(document)


def _assert_current(session: Session, snapshot: dict, guard: Callable[[], None]) -> None:
    if not is_current(
        session, snapshot["symbol"], snapshot["sourceRevision"], snapshot["seriesHash"]
    ):
        raise ConfirmationRequired
    guard()


def _receipt(session: Session, kind: str, key: str, command: dict) -> ResearchJob | None:
    row = session.scalar(
        select(ResearchJob).where(ResearchJob.kind == kind, ResearchJob.idempotency_key == key)
    )
    if row and row.request_hash != content_hash(command):
        raise RequestConflict
    return row


def _preview(session: Session, preview_id: str) -> dict:
    doc = ResearchRepository(session).get_document(preview_id)
    if not doc or doc.kind != PREVIEW or doc.schema_version != PREVIEW_SCHEMA:
        raise ConfirmationRequired
    body = json.loads(doc.payload)
    if (
        body["previewId"] != doc.document_id
        or body["snapshotId"] != doc.parent_id
        or body["previewHash"]
        != preview_hash(body["modelBindingHash"], body["requestBody"], tuple(body["omissions"]))
    ):
        raise ConfirmationRequired
    return body


class ReportStore:
    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions

    def replay(self, kind: str, key: str, command: dict) -> str | None:
        with self.sessions() as session:
            row = _receipt(session, kind, key, command)
            if row is None:
                return None
            return row.job_id if kind == REPORT else row.result_id

    def preview(self, preview_id: str) -> dict:
        with self.sessions() as session:
            return _preview(session, preview_id)

    def save_command(
        self,
        kind: str,
        key: str,
        request_id: str,
        command: dict,
        preview: dict,
        snapshot: dict,
        guard: Callable[[], None],
    ) -> str:
        """Reserve the idempotency key before reading mutable authority under the writer."""
        job_id = str(uuid4())
        preview_id = preview["previewId"]
        with self.sessions.begin() as session:
            session.execute(
                insert(ResearchJob)
                .values(
                    job_id=job_id,
                    kind=kind,
                    idempotency_key=key,
                    request_id=request_id,
                    request_hash=content_hash(command),
                    request_json=canonical_json(command),
                    created_at=_now(),
                    status="QUEUED",
                    stage="QUEUED",
                    provider_id=preview["providerId"],
                    model_binding_hash=preview["modelBindingHash"],
                    preview_hash=preview["previewHash"],
                    request_document_id=preview_id if kind == REPORT else snapshot["snapshotId"],
                )
                .on_conflict_do_nothing(index_elements=["kind", "idempotency_key"])
            )
            job = _receipt(session, kind, key, command)
            if job.job_id != job_id:
                return job.job_id if kind == REPORT else job.result_id
            _assert_current(session, snapshot, guard)
            if kind == PREVIEW:
                _save(session, PREVIEW, preview)
                job.status, job.stage = "SUCCEEDED", "COMPLETE"
                job.result_id, job.finished_at = preview_id, _now()
                return preview_id
            # A new key cannot silently resubmit a previously consumed preview.
            if (
                session.scalar(
                    select(ResearchJob.job_id).where(
                        ResearchJob.kind == REPORT,
                        ResearchJob.request_document_id == preview_id,
                        ResearchJob.job_id != job_id,
                    )
                )
                or _preview(session, preview_id) != preview
            ):
                raise ConfirmationRequired
            return job_id

    def recover(self) -> list[ResearchJob]:
        with self.sessions.begin() as session:
            pending = (
                ResearchJob.kind.in_((REPORT, PROPOSAL)),
                ResearchJob.status.in_(("QUEUED", "RUNNING")),
            )
            session.execute(
                update(ResearchJob)
                .where(*pending, ResearchJob.dispatch_started_at.is_not(None))
                .values(
                    status="UNKNOWN",
                    stage="MODEL",
                    error_code="MODEL_INTERRUPTED",
                    finished_at=_now(),
                )
            )
            return list(
                session.scalars(
                    update(ResearchJob)
                    .where(*pending)
                    .values(status="QUEUED", stage="QUEUED", started_at=None)
                    .returning(ResearchJob)
                )
            )

    def mark_dispatch(
        self, job: ResearchJob, preview: dict, snapshot: dict, guard: Callable[[], None]
    ) -> None:
        with self.sessions.begin() as session:
            changed = session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.job_id == job.job_id,
                    ResearchJob.kind == REPORT,
                    ResearchJob.status == "RUNNING",
                    ResearchJob.dispatch_started_at.is_(None),
                    ResearchJob.request_hash == job.request_hash,
                    ResearchJob.request_json == job.request_json,
                    ResearchJob.request_document_id == preview["previewId"],
                    ResearchJob.preview_hash == preview["previewHash"],
                    ResearchJob.model_binding_hash == preview["modelBindingHash"],
                    ResearchJob.provider_id == preview["providerId"],
                )
                .values(stage="MODEL", dispatch_started_at=_now())
            )
            if changed.rowcount != 1 or _preview(session, preview["previewId"]) != preview:
                raise ConfirmationRequired
            _assert_current(session, snapshot, guard)

    def finish(
        self,
        job_id: str,
        state: str,
        error: str,
        usage: dict | None = None,
        warnings: tuple[str, ...] = (),
    ) -> None:
        """Record usage and content-free warnings only when a response was received."""
        details = (
            {}
            if usage is None
            else {"usage": canonical_json(usage), "warnings_json": canonical_json(list(warnings))}
        )
        with self.sessions.begin() as session:
            session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.job_id == job_id,
                    ResearchJob.kind.in_((REPORT, PROPOSAL)),
                    ResearchJob.status.in_(("QUEUED", "RUNNING")),
                )
                .values(status=state, error_code=error, finished_at=_now(), **details)
            )

    def complete(self, job_id: str, report: dict, usage: dict, kind: str = REPORT) -> None:
        identifier, parent = (
            ("proposalId", "inputId") if kind == PROPOSAL else ("reportId", "previewId")
        )
        with self.sessions.begin() as session:
            result = session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.job_id == job_id,
                    ResearchJob.kind == kind,
                    ResearchJob.status == "RUNNING",
                    ResearchJob.dispatch_started_at.is_not(None),
                    ResearchJob.request_document_id == report[parent],
                )
                .values(stage="EVIDENCE")
            )
            if result.rowcount != 1:
                raise ValueError("missing dispatch")
            _save(session, kind, report)
            session.execute(
                update(ResearchJob)
                .where(ResearchJob.job_id == job_id)
                .values(
                    status="SUCCEEDED",
                    stage="COMPLETE",
                    result_id=report[identifier],
                    usage=canonical_json(usage),
                    warnings_json=canonical_json(report["warnings"]),
                    finished_at=_now(),
                )
            )

    def history(self, symbol: str, limit: int, cursor: str | None) -> dict:
        with self.sessions() as session:
            rows = ResearchRepository(session).report_page(symbol, limit, cursor)
            items = []
            for doc in rows[:limit]:
                data = json.loads(doc.payload)
                item = {name: data[name] for name in SUMMARY_FIELDS}
                items.append({**item, "reportHash": doc.content_hash})
            return {
                "items": items,
                "nextCursor": rows[limit - 1].document_id if len(rows) > limit else None,
            }

    def revision(self, report_id: str) -> str | None:
        with self.sessions() as session:
            return session.scalar(
                select(ResearchDocument.content_hash).where(
                    ResearchDocument.document_id == report_id,
                    ResearchDocument.kind == REPORT,
                    ResearchDocument.schema_version == REPORT_SCHEMA,
                )
            )

    def report(self, report_id: str, digest: str) -> dict:
        with self.sessions() as session:
            doc = ResearchRepository(session).get_document(report_id)
            if not doc or doc.kind != REPORT or doc.content_hash != digest:
                raise ValueError("unavailable report")
            body = json.loads(doc.payload)
            if body["reportId"] != report_id or body["previewId"] != doc.parent_id:
                raise ValueError("report identity mismatch")
            return {**body, "reportHash": digest}
