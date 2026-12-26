"""Short SQLite transactions for durable, idempotent snapshot preparation."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.cache import StaleReadError
from trade_plan_monitor.market_data.series_store import is_current
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

KIND = "SNAPSHOT"
SCHEMA = "research-snapshot-v1"


class RequestConflict(ValueError):
    """A different command already owns this idempotency key."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class SnapshotJobs:
    def __init__(self, sessions: sessionmaker[Session]):
        self._sessions = sessions

    def submit(self, key: str, request_id: str, command: dict) -> str:
        digest = content_hash(command)
        with self._sessions.begin() as session:
            session.execute(
                insert(ResearchJob)
                .values(
                    job_id=str(uuid4()),
                    kind=KIND,
                    idempotency_key=key,
                    request_id=request_id,
                    request_hash=digest,
                    request_json=canonical_json(command),
                    created_at=_now(),
                    status="QUEUED",
                    stage="QUEUED",
                )
                .on_conflict_do_nothing(index_elements=["kind", "idempotency_key"])
            )
            job_id, stored = session.execute(
                select(ResearchJob.job_id, ResearchJob.request_hash).where(
                    ResearchJob.kind == KIND, ResearchJob.idempotency_key == key
                )
            ).one()
            if digest != stored:
                raise RequestConflict
            return job_id

    def recover(self) -> None:
        """Never silently repeat a request interrupted after dispatch intent."""
        running = (ResearchJob.kind == KIND, ResearchJob.status == "RUNNING")
        with self._sessions.begin() as session:
            session.execute(
                update(ResearchJob)
                .where(*running, ResearchJob.dispatch_started_at.is_not(None))
                .values(
                    status="UNKNOWN",
                    stage="FETCH",
                    error_code="FETCH_INTERRUPTED",
                    finished_at=_now(),
                )
            )
            session.execute(
                update(ResearchJob)
                .where(*running)
                .values(status="QUEUED", stage="QUEUED", started_at=None)
            )

    def claim(self, *, with_reports: bool = False) -> ResearchJob | None:
        kinds = (KIND, "REPORT", "PROPOSAL") if with_reports else (KIND,)
        queued = (ResearchJob.kind.in_(kinds), ResearchJob.status == "QUEUED")
        next_job = (
            select(ResearchJob.job_id)
            .where(*queued)
            .order_by(ResearchJob.created_at, ResearchJob.job_id)
            .limit(1)
            .scalar_subquery()
        )
        with self._sessions.begin() as session:
            return session.scalar(
                update(ResearchJob)
                .where(*queued, ResearchJob.job_id == next_job)
                .values(status="RUNNING", stage="LOCAL", started_at=_now())
                .returning(ResearchJob)
                .execution_options(synchronize_session=False)
            )

    def mark_fetch(self, job_id: str) -> None:
        with self._sessions.begin() as session:
            changed = session.execute(
                update(ResearchJob)
                .where(
                    ResearchJob.job_id == job_id,
                    ResearchJob.status == "RUNNING",
                    ResearchJob.dispatch_started_at.is_(None),
                )
                .values(stage="FETCH", dispatch_started_at=_now())
            )
            if changed.rowcount != 1:
                raise StaleReadError("job already dispatched")

    def fail(self, job_id: str, code: str) -> None:
        with self._sessions.begin() as session:
            session.execute(
                update(ResearchJob)
                .where(ResearchJob.job_id == job_id, ResearchJob.status == "RUNNING")
                .values(status="FAILED", error_code=code, finished_at=_now())
            )

    def complete(
        self,
        job_id: str,
        body: dict,
        guard: Callable[[], None],
        publish: Callable[[Session], None] | None = None,
    ) -> None:
        """Take the SQLite writer before the last head check and publish both rows together."""
        document = ResearchDocument(
            document_id=body["snapshotId"],
            symbol=body["symbol"],
            kind=KIND,
            as_of=body["asOf"],
            schema_version=SCHEMA,
            series_hash=body["seriesHash"],
            payload=canonical_json(body),
            content_hash=content_hash(body),
            created_at=_now(),
        )
        with self._sessions.begin() as session:
            claimed = session.execute(
                update(ResearchJob)
                .where(ResearchJob.job_id == job_id, ResearchJob.status == "RUNNING")
                .values(stage="EVIDENCE")
            )
            if claimed.rowcount != 1 or not is_current(
                session, body["symbol"], body["sourceRevision"], body["seriesHash"]
            ):
                raise StaleReadError("source revision changed")
            if publish:
                publish(session)
            ResearchRepository(session).append_document(document)
            session.execute(
                update(ResearchJob)
                .where(ResearchJob.job_id == job_id)
                .values(
                    status="SUCCEEDED",
                    stage="COMPLETE",
                    result_id=document.document_id,
                    finished_at=_now(),
                    warnings_json=canonical_json(body["gaps"]),
                )
            )
            guard()

    def job(self, job_id: str) -> dict | None:
        with self._sessions() as session:
            job = session.get(ResearchJob, job_id)
            if job is None or job.kind not in {KIND, "REPORT", "PROPOSAL"}:
                return None
            return {
                "jobId": job.job_id,
                "status": job.status,
                "stage": job.stage,
                "resultId": job.result_id,
                "errorCode": job.error_code,
                "warnings": json.loads(job.warnings_json),
            }

    def snapshot(self, identifier: str) -> dict | None:
        with self._sessions() as session:
            document = ResearchRepository(session).get_document(identifier)
            if document is None or document.kind != KIND or document.schema_version != SCHEMA:
                return None
            body = json.loads(document.payload)
            if body.get("snapshotId") != identifier or body.get("asOf") != document.as_of:
                raise ValueError("snapshot metadata mismatch")
            return {**body, "snapshotHash": document.content_hash}
