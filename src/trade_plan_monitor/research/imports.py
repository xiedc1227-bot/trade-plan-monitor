"""Revalidate proposal provenance before preparing the A-only source for extraction."""

import json
import re
from collections.abc import Callable
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from trade_plan_monitor.ai.prompts import PLAN_EXTRACTION_PROMPT_V14, build_plan_extraction_prompt
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.cache import StaleReadError
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchImport, ResearchJob
from trade_plan_monitor.state.research_repository import ResearchRepository, content_hash

from .ordinary_rules import ORDINARY_PURPOSES
from .proposal_store import (
    ProposalContext,
    ProposalStore,
    UnsupportedSelection,
    acknowledge,
    reserve,
)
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


def _verify_edit(body, source, position):
    """Do not send another symbol, altered holdings or appended commentary to the extractor."""
    original = body["sectionA"]
    if source == original:
        return
    if any(rule["purpose"] in ORDINARY_PURPOSES for rule in body["rules"]):
        # The v14 declaration fixes quantities, the opening window and the A1 dependency.
        for old, new in zip(original.split("\n"), source.split("\n"), strict=True):
            if old == new:
                continue
            path, _ = old.split(" = ", 1)
            key, value = new.split(" = ", 1)
            if path != key:
                raise ConfirmationRequired
            if path.endswith(".reference.value"):
                valid = re.fullmatch(r'"[1-9][0-9]{0,10}"', value)
            elif path.endswith(".execution_open_max_fen"):
                valid = re.fullmatch(r"[1-9][0-9]{0,10}", value)
            else:
                raise ConfirmationRequired
            if not valid:
                raise ConfirmationRequired
        return
    proof = close_plan_proof(source)
    if not proof or proof.values["symbol"] != body["symbol"]:
        raise ConfirmationRequired
    held = proof.position
    if (held.max_qty, held.current_qty, held.core_qty, held.tactical_qty) != (
        position["maxQty"],
        position["currentQty"],
        position["coreQty"],
        position["tacticalQty"],
    ):
        raise ConfirmationRequired


class ProposalImports:
    def __init__(self, store: ProposalStore, capabilities: Callable[[], dict]):
        self._store = store
        self._capabilities = capabilities

    def _verify(self, session: Session, body: dict) -> ProposalContext:
        context = self._store.verify(session, body)
        choices = validate_choices(body["choices"], context.selected)
        checked = render_proposal(
            context.report, context.frozen["position"], context.selected, choices
        )
        if any(body.get(field) != value for field, value in checked.items()):
            raise ConfirmationRequired
        if not checked["importable"]:
            raise UnsupportedSelection
        return context

    @staticmethod
    def _required_chars(source: str) -> int:
        # PlanExtractionRequest budgets the entire v14 instruction and source, not A alone.
        return len(build_plan_extraction_prompt(source, prompt_version=PLAN_EXTRACTION_PROMPT_V14))

    def _eligible(self, required: int) -> list[dict]:
        return [
            op
            for op in self._capabilities()["operations"]
            if op["operation"] == "EXTRACT_PLAN"
            and op["canImport"]
            and required <= op["maxInputChars"]
        ]

    def revision(self, identifier: str) -> str | None:
        with self._store.sessions() as session:
            return session.scalar(
                select(ResearchDocument.content_hash).where(
                    ResearchDocument.document_id == identifier,
                    ResearchDocument.kind == PROPOSAL,
                    ResearchDocument.schema_version == PROPOSAL_SCHEMA,
                )
            )

    def document(self, identifier: str, digest: str) -> dict:
        with self._store.sessions() as session:
            body = _load(session, identifier)
            if not body or body["proposalHash"] != digest:
                raise StaleReadError("proposal revision unavailable")
            return body

    def inspect(self, body: dict) -> dict:
        """History is readable after drift. Never use a cached import permission."""
        with self._store.sessions() as session:
            required = self._required_chars(body["sectionA"])
            reasons = []
            try:
                self._verify(session, body)
                if not self._eligible(required):
                    reasons.append("EXTRACTION_UNAVAILABLE")
            except UnsupportedSelection:
                reasons.append("NO_IMPORTABLE_RULES")
            except ValueError, KeyError, TypeError, StaleReadError, ResearchMarketError:
                reasons.append("RESEARCH_INPUT_CHANGED")
            return {
                **body,
                "importable": not reasons,
                "reasonCodes": reasons,
                "requiredInputChars": required,
            }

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
                for op in self._eligible(self._required_chars(source))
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

    def verify_source(self, session: Session, import_id: str, provider_id: str, source: str):
        """Resolve the original receipt and current authorities in the caller's transaction."""
        trace = session.get(ResearchImport, import_id)
        receipt = session.get(ResearchJob, import_id)
        if not trace or trace.plan_version_id or trace.provider_id != provider_id or not receipt:
            raise ConfirmationRequired
        body = _load(session, trace.proposal_id)
        if not body:
            raise ConfirmationRequired
        prepared = {
            "proposalId": trace.proposal_id,
            "proposalHash": body["proposalHash"],
            "providerId": provider_id,
            "modelBindingHash": trace.model_binding_hash,
        }
        if (
            receipt.kind != "PREPARE_IMPORT"
            or receipt.status != "SUCCEEDED"
            or receipt.result_id != trace.proposal_id
            or receipt.request_hash != content_hash(prepared)
            or json.loads(receipt.request_json) != prepared
            or trace.original_source_hash != sha256(body["sectionA"].encode()).hexdigest()
            or (body["sectionB"] and body["sectionB"] in source)
        ):
            raise ConfirmationRequired
        context = self._verify(session, body)
        _verify_edit(body, source, context.frozen["position"])
        for operation in self._eligible(self._required_chars(source)):
            if (
                operation["providerId"] == provider_id
                and operation["modelBindingHash"] == trace.model_binding_hash
            ):
                return trace, body, context.frozen["position"], operation["model"]
        raise ConfirmationRequired
