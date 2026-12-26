"""Atomic plan input revisions and authorization of a single outbound proposal."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.ai.composition import ConfiguredAIProviderBinding
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.series_store import is_current
from trade_plan_monitor.market_data.verified_history import history_is_current
from trade_plan_monitor.state.research_models import MarketSeries, ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

from . import model_binding
from .adapter import restore_research
from .candidates import TEMPLATE_HASH, TEMPLATE_VERSION, build_candidates
from .job_store import RequestConflict
from .jobs import MarketAccess
from .plan_inputs import PlanInputCommand, freeze_position, ordinary_state
from .proposal import parse_choices, proposal_messages
from .render import render_proposal
from .report_store import PROPOSAL, REPORT, REPORT_SCHEMA, ConfirmationRequired
from .supplement_store import verify_sources

PENDING = "PLAN_INPUT"
CONFIRMED = "CONFIRMED_INPUT"
_SELECTION = ("candidateId", "levelId", "evidenceRefs", "priceFen", "purpose")


class UnsupportedSelection(ValueError):
    """The command contains an invalid choice, a missing rule or an impossible quantity."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def reserve(
    session: Session, kind: str, key: str, request_id: str, command: dict
) -> tuple[ResearchJob, bool]:
    """Take the SQLite writer before reading a mutable input or its simulation ledger."""
    identifier = str(uuid4())
    digest = content_hash(command)
    session.execute(
        insert(ResearchJob)
        .values(
            job_id=identifier,
            kind=kind,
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
    job = session.scalars(
        select(ResearchJob).where(ResearchJob.kind == kind, ResearchJob.idempotency_key == key)
    ).one()
    if job.request_hash != digest:
        raise RequestConflict
    return job, job.job_id == identifier


def acknowledge(job: ResearchJob, document_id: str) -> None:
    job.status, job.stage = "SUCCEEDED", "COMPLETE"
    job.result_id, job.finished_at = document_id, _now()


def _conservative_view(report: dict) -> dict:
    """Apply today's quality gate to a historical report without altering its record."""
    if restore_research(report["snapshot"]).quality.directional_conclusion_allowed:
        return report
    return {
        **report,
        "decision": "HOLD",
        "confidence": min(report["confidence"], 35),
        "directionalAllowed": False,
    }


def _select(candidates: list[dict], choices: dict) -> list[dict]:
    """Only the exact reviewed tuple is actionable, never a client-supplied rule."""
    chosen = {item["candidateId"]: item for item in choices["selectedCandidates"]}
    excluded = set(choices["excludedCandidateIds"])
    if (
        not chosen
        or len(chosen) != len(choices["selectedCandidates"])
        or len(excluded) != len(choices["excludedCandidateIds"])
        or chosen.keys() & excluded
        or chosen.keys() | excluded != {c["candidateId"] for c in candidates}
    ):
        raise UnsupportedSelection
    selected = [c for c in candidates if c["candidateId"] in chosen]
    for item in selected:
        if chosen[item["candidateId"]] != {k: item[k] for k in _SELECTION}:
            raise UnsupportedSelection
    return selected


@dataclass(frozen=True)
class ProposalContext:
    binding: ConfiguredAIProviderBinding
    report: dict
    frozen: dict
    selected: list[dict]

    def result(self, command: dict, raw: str) -> dict:
        """Keep the original verified input even if it becomes historical in flight."""
        choices = parse_choices(raw, self.selected)
        rendered = render_proposal(self.report, self.frozen["position"], self.selected, choices)
        return {
            **command,
            **rendered,
            "choices": choices,
            "proposalId": str(uuid4()),
            "createdAt": _now(),
            "model": self.binding.config.model,
            "warnings": [],
            **{
                k: self.frozen[k]
                for k in (
                    "symbol",
                    "seriesHash",
                    "asOf",
                    "tradeDate",
                    "reportId",
                    "reportHash",
                    "templateVersion",
                    "templateHash",
                )
            },
        }


class ProposalStore:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        access: Callable[[], MarketAccess | None],
        binding: Callable[[dict, str], ConfiguredAIProviderBinding],
        *,
        ordinary_rules_enabled: bool = False,
        research_config=None,
        cache=None,
    ):
        self.ordinary_rules_enabled = ordinary_rules_enabled
        self._research_config = research_config
        self._cache = cache
        self.sessions = sessions
        self._access = access
        self._binding = binding

    def _source(self, session: Session, command: PlanInputCommand) -> tuple[dict, dict]:
        repository = ResearchRepository(session)
        row = repository.get_document(command.report_id)
        if (
            not row
            or row.kind != REPORT
            or row.schema_version != REPORT_SCHEMA
            or row.content_hash != command.report_hash
        ):
            raise ConfirmationRequired
        report = json.loads(row.payload)
        snapshot = report["snapshot"]
        proof = repository.get_document(snapshot["snapshotId"])
        series = session.get(MarketSeries, row.series_hash)
        access = self._access()
        if (
            not access
            or not series
            or not proof
            or proof.kind != "SNAPSHOT"
            or proof.content_hash != snapshot["snapshotHash"]
            or proof.content_hash
            != content_hash({k: v for k, v in snapshot.items() if k != "snapshotHash"})
            or report["reportId"] != row.document_id
            or report["previewId"] != row.parent_id
            or any(
                report[k] != snapshot[k]
                for k in ("symbol", "snapshotId", "seriesHash", "asOf", "tradeDate")
            )
            or not is_current(session, row.symbol, snapshot["sourceRevision"], row.series_hash)
        ):
            raise ConfirmationRequired
        history = json.loads(series.payload)
        access.ensure_local_current()
        if content_hash(history) != row.series_hash or not history_is_current(
            history, access.now()
        ):
            raise ConfirmationRequired
        verify_sources(session, snapshot, self._research_config, access, self._cache)
        position = freeze_position(session, row.symbol, command, clock=access.now)
        if self.ordinary_rules_enabled:
            certified = DailySeries.model_validate(history["series"])
            if certified.symbol != row.symbol or certified.basis_id != snapshot["basisId"]:
                raise ConfirmationRequired
            position["ordinary"] = ordinary_state(session, position, certified, clock=access.now)
        return _conservative_view(report), position

    def prepare(self, key: str, request_id: str, data: dict) -> dict:
        command = PlanInputCommand.model_validate(data)
        with self.sessions.begin() as session:
            job, new = reserve(session, PENDING, key, request_id, data)
            if not new:
                return self._replay(session, job)
            report, position = self._source(session, command)
            candidates = build_candidates(report, report["snapshot"], position)
            self._binding(data, "PLAN_PROPOSAL")
            if not candidates:
                raise UnsupportedSelection
            body = {
                **{k: report[k] for k in ("symbol", "seriesHash", "asOf", "tradeDate")},
                **{
                    k: data[k] for k in ("providerId", "modelBindingHash", "reportId", "reportHash")
                },
                "inputId": str(uuid4()),
                "status": "PENDING",
                "createdAt": _now(),
                "templateVersion": TEMPLATE_VERSION,
                "templateHash": TEMPLATE_HASH,
                "command": data,
                "position": position,
                "candidates": candidates,
            }
            return self._append(session, job, command.report_id, body)

    @staticmethod
    def _append(session: Session, job: ResearchJob, parent: str, body: dict) -> dict:
        digest = content_hash(body)
        ResearchRepository(session).append_document(
            ResearchDocument(
                document_id=body["inputId"],
                parent_id=parent,
                kind=job.kind,
                symbol=body["symbol"],
                as_of=body["asOf"],
                series_hash=body["seriesHash"],
                schema_version="plan-input-v1",
                payload=canonical_json(body),
                content_hash=digest,
                created_at=body["createdAt"],
            )
        )
        job.request_document_id = parent
        job.model_binding_hash, job.provider_id = body["modelBindingHash"], body["providerId"]
        job.preview_hash = body.get("previewHash")
        acknowledge(job, body["inputId"])
        return {**body, "inputHash": digest}

    @staticmethod
    def _replay(session: Session, job: ResearchJob) -> dict:
        row = ResearchRepository(session).get_document(job.result_id)
        if not row or row.kind != job.kind:
            raise ConfirmationRequired
        return {**json.loads(row.payload), "inputHash": row.content_hash}

    def _current(
        self, session: Session, command: dict
    ) -> tuple[dict, dict, ConfiguredAIProviderBinding]:
        try:
            body = ResearchRepository(session).current_input(
                command["inputId"], command["inputHash"]
            )
            if (
                body["modelBindingHash"] != command["modelBindingHash"]
                or body["templateHash"] != TEMPLATE_HASH
                or body["templateVersion"] != TEMPLATE_VERSION
            ):
                raise ConfirmationRequired
            report, position = self._source(
                session, PlanInputCommand.model_validate(body["command"])
            )
            if (
                position != body["position"]
                or build_candidates(report, report["snapshot"], position) != body["candidates"]
                or any(
                    body[k] != report[k]
                    for k in ("symbol", "reportId", "seriesHash", "asOf", "tradeDate")
                )
            ):
                raise ConfirmationRequired
            return body, report, self._binding(body, "PLAN_PROPOSAL")
        except ValueError, KeyError, TypeError:
            raise ConfirmationRequired from None

    def confirm(self, key: str, request_id: str, command: dict) -> dict:
        with self.sessions.begin() as session:
            job, new = reserve(session, CONFIRMED, key, request_id, command)
            if not new:
                return self._replay(session, job)
            current, report, binding = self._current(session, command)
            selected = _select(current["candidates"], command)
            try:
                system, evidence = proposal_messages(report, current["position"], selected)
                request = model_binding.freeze_request(binding, system, evidence, "PLAN_PROPOSAL")
            except ValueError:
                raise UnsupportedSelection from None
            body = {
                **current,
                "inputId": str(uuid4()),
                "parentInputId": current["inputId"],
                "createdAt": _now(),
                "status": "CONFIRMED",
                "requestBody": request,
                "previewHash": model_binding.preview_hash(current["modelBindingHash"], request),
                "selectedCandidates": [{k: c[k] for k in _SELECTION} for c in selected],
                "excludedCandidateIds": sorted(command["excludedCandidateIds"]),
            }
            return self._append(session, job, current["inputId"], body)

    def verify(self, session: Session, command: dict) -> ProposalContext:
        frozen, report, binding = self._current(session, command)
        if frozen["status"] != "CONFIRMED" or any(
            frozen[k] != command[k] for k in ("providerId", "previewHash")
        ):
            raise ConfirmationRequired
        selected = _select(frozen["candidates"], frozen)
        approved = frozen["requestBody"]
        # Compare against the authorized projection. Always send the stored bytes.
        system, evidence = proposal_messages(report, frozen["position"], selected)
        if (
            model_binding.preview_hash(frozen["modelBindingHash"], approved)
            != command["previewHash"]
            or model_binding.freeze_request(binding, system, evidence, "PLAN_PROPOSAL") != approved
        ):
            raise ConfirmationRequired
        return ProposalContext(binding, report, frozen, selected)

    def enqueue(self, key: str, request_id: str, command: dict) -> str:
        with self.sessions.begin() as session:
            job, new = reserve(session, PROPOSAL, key, request_id, command)
            if not new:
                return job.job_id
            self.verify(session, command)
            # A consumed confirmation cannot be sent with a different key, even
            # if the previous request timed out and its outcome is unknown.
            if session.scalar(
                select(ResearchJob.job_id).where(
                    ResearchJob.kind == PROPOSAL,
                    ResearchJob.request_document_id == command["inputId"],
                )
            ):
                raise ConfirmationRequired
            job.request_document_id, job.preview_hash = command["inputId"], command["previewHash"]
            job.provider_id, job.model_binding_hash = (
                command["providerId"],
                command["modelBindingHash"],
            )
            return job.job_id

    def verify_job(self, job: ResearchJob, dispatch: bool = False) -> ProposalContext:
        command = json.loads(job.request_json)
        if content_hash(command) != job.request_hash or command != {
            "inputId": job.request_document_id,
            "inputHash": command["inputHash"],
            "previewHash": job.preview_hash,
            "providerId": job.provider_id,
            "modelBindingHash": job.model_binding_hash,
        }:
            raise ConfirmationRequired
        with self.sessions.begin() as session:
            if dispatch:
                marked = session.execute(
                    update(ResearchJob)
                    .where(
                        ResearchJob.job_id == job.job_id,
                        ResearchJob.kind == PROPOSAL,
                        ResearchJob.status == "RUNNING",
                        ResearchJob.dispatch_started_at.is_(None),
                        ResearchJob.request_hash == job.request_hash,
                        ResearchJob.request_json == job.request_json,
                        ResearchJob.request_document_id == job.request_document_id,
                        ResearchJob.model_binding_hash == job.model_binding_hash,
                        ResearchJob.preview_hash == job.preview_hash,
                        ResearchJob.provider_id == job.provider_id,
                    )
                    .values(stage="MODEL", dispatch_started_at=_now())
                )
                if marked.rowcount != 1:
                    raise ConfirmationRequired
            # A failed final check rolls back the dispatch marker with this transaction.
            context = self.verify(session, command)
            if dispatch:
                # Config lives outside SQLite. Fence drift during evidence verification
                # before the single-use marker becomes durable.
                self._binding(context.frozen, "PLAN_PROPOSAL")
            return context
