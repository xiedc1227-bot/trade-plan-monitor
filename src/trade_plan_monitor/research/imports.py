"""Revalidate proposal provenance before preparing the A-only source for extraction."""

import json
from collections.abc import Callable
from hashlib import sha256

from sqlalchemy.orm import Session

from trade_plan_monitor.ai.prompts import PLAN_EXTRACTION_PROMPT_V14, build_plan_extraction_prompt
from trade_plan_monitor.cache import StaleReadError
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.state.research_models import ResearchImport
from trade_plan_monitor.state.research_repository import ResearchRepository

from .proposal_store import ProposalStore, UnsupportedSelection, acknowledge, reserve
from .render import render_proposal
from .report_store import PROPOSAL, PROPOSAL_SCHEMA, ConfirmationRequired
from .validation import validate_choices


def _load(session: Session, identifier: str) -> dict | None:
    doc = ResearchRepository(session).get_document(identifier)
    if not doc or doc.kind != PROPOSAL or doc.schema_version != PROPOSAL_SCHEMA:
        return None
    body = json.loads(doc.payload)
    if body["proposalId"] != identifier or body["inputId"] != doc.parent_id:
        raise ConfirmationRequired
    return {**body, "proposalHash": doc.content_hash}


class ProposalImports:
    def __init__(self, store: ProposalStore, capabilities: Callable[[], dict]):
        self._store = store
        self._capabilities = capabilities

    def _verify(self, session: Session, body: dict) -> None:
        context = self._store.verify(session, body)
        choices = validate_choices(body["choices"], context.selected)
        checked = render_proposal(
            context.report, context.frozen["position"], context.selected, choices
        )
        if any(body.get(field) != value for field, value in checked.items()):
            raise ConfirmationRequired
        if not checked["importable"]:
            raise UnsupportedSelection

    def _eligible(self, source: str) -> list[dict]:
        # PlanExtractionRequest budgets the entire v14 instruction and source, not A alone.
        prompt = build_plan_extraction_prompt(source, prompt_version=PLAN_EXTRACTION_PROMPT_V14)
        return [
            op
            for op in self._capabilities()["operations"]
            if op["operation"] == "EXTRACT_PLAN"
            and op["canImport"]
            and len(prompt) <= op["maxInputChars"]
        ]

    def get(self, identifier: str) -> dict | None:
        """History is readable after drift. Never use a cached import permission."""
        with self._store.sessions() as session:
            body = _load(session, identifier)
            if not body:
                return None
            reasons = []
            try:
                self._verify(session, body)
                if not self._eligible(body["sectionA"]):
                    reasons.append("EXTRACTION_UNAVAILABLE")
            except UnsupportedSelection:
                reasons.append("NO_IMPORTABLE_RULES")
            except ValueError, KeyError, TypeError, StaleReadError, ResearchMarketError:
                reasons.append("RESEARCH_INPUT_CHANGED")
            return {**body, "importable": not reasons, "reasonCodes": reasons}

    def prepare(self, key: str, request_id: str, command: dict) -> dict:
        """Create a trace only. This command cannot extract, register, save or activate."""
        with self._store.sessions.begin() as session:
            job, new = reserve(session, "PREPARE_IMPORT", key, request_id, command)
            body = _load(session, command["proposalId"])
            if not body or body["proposalHash"] != command["proposalHash"]:
                raise ConfirmationRequired
            self._verify(session, body)
            source = body["sectionA"]
            if not any(
                op["providerId"] == command["providerId"]
                and op["modelBindingHash"] == command["modelBindingHash"]
                for op in self._eligible(source)
            ):
                raise ConfirmationRequired
            digest = sha256(source.encode("utf-8")).hexdigest()
            if new:
                session.add(
                    ResearchImport(
                        import_id=job.job_id,
                        proposal_id=body["proposalId"],
                        provider_id=command["providerId"],
                        model_binding_hash=command["modelBindingHash"],
                        original_source_hash=digest,
                        edited=False,
                    )
                )
                job.provider_id, job.model_binding_hash = (
                    command["providerId"],
                    command["modelBindingHash"],
                )
                job.request_document_id = body["proposalId"]
                acknowledge(job, body["proposalId"])
            else:
                trace = session.get(ResearchImport, job.job_id)
                if (
                    not trace
                    or trace.proposal_id != body["proposalId"]
                    or trace.provider_id != command["providerId"]
                    or trace.model_binding_hash != command["modelBindingHash"]
                    or trace.original_source_hash != digest
                ):
                    raise ConfirmationRequired
            return {"importId": job.job_id, "sourceText": source, "sourceHash": digest}
