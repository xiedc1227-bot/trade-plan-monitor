"""Coordinate local, confirmed report generation independently of plan state."""

import asyncio
import json
from collections.abc import Callable
from datetime import datetime
from functools import partial
from uuid import UUID, uuid4

from anyio import to_thread
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.ai.composition import ConfiguredAIProviderBinding
from trade_plan_monitor.ai.provider import AIProviderError, AIProviderErrorCode
from trade_plan_monitor.cache import CacheKey, CacheManager, Namespace, StaleReadError
from trade_plan_monitor.config import ResearchConfiguration
from trade_plan_monitor.market_data.series_store import SeriesStore
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.market_data.verified_history import ResearchMarketError, history_is_current
from trade_plan_monitor.research import model_binding
from trade_plan_monitor.research.imports import ProposalImports
from trade_plan_monitor.research.job_store import SnapshotJobs
from trade_plan_monitor.research.jobs import MarketAccess
from trade_plan_monitor.research.proposal_store import ProposalStore
from trade_plan_monitor.research.report import (
    SCHEMA_REJECTED,
    ReportError,
    build_report_prompt,
    finalize_report,
)
from trade_plan_monitor.research.report_store import (
    PREVIEW,
    PROPOSAL,
    PROPOSAL_SCHEMA,
    REPORT,
    REPORT_SCHEMA,
    ConfirmationRequired,
    ReportStore,
)
from trade_plan_monitor.research.supplement_store import verify_sources
from trade_plan_monitor.state.research_models import ResearchJob
from trade_plan_monitor.state.research_repository import content_hash


class ReportLifecycle:
    """Use the owning research supervisor and the existing AI transport capacity."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        config: ResearchConfiguration,
        cache: CacheManager,
        access: Callable[[], MarketAccess | None],
        ai,
    ):
        self._sessions = sessions
        self._store = ReportStore(sessions)
        self._snapshots = SnapshotJobs(sessions)
        self._series = SeriesStore(sessions, cache)
        self._cache = cache
        self._access = access
        self._config = config
        self._ai = ai
        self.enabled = False
        self.proposals = ProposalStore(
            sessions,
            access,
            self._binding,
            ordinary_rules_enabled=config.ordinary_rules_enabled,
            research_config=config,
            cache=cache,
        )
        self.imports = ProposalImports(self.proposals, self.capabilities)

    def _bindings(self) -> tuple[ConfiguredAIProviderBinding, ...]:
        if not self._ai or not hasattr(self._ai, "research_bindings"):
            return ()
        return self._ai.research_bindings()

    def capabilities(self) -> dict:
        config = self._config if self.enabled else ResearchConfiguration()
        return {
            "enabled": self.enabled,
            "operations": model_binding.capabilities(self._bindings(), config),
            "allowSupplementImport": self.enabled and self._config.allow_supplement_import,
        }

    def _binding(
        self, command: dict, operation: str = "RESEARCH_REPORT"
    ) -> ConfiguredAIProviderBinding:
        if operation == "PLAN_PROPOSAL" and not self._config.proposal_enabled:
            raise ConfirmationRequired
        for binding in self._bindings():
            if (
                str(binding.config.provider_id) == command["providerId"]
                and model_binding.model_binding_hash(binding, operation)
                == command["modelBindingHash"]
                and model_binding.is_available(binding)
            ):
                return binding
        raise ConfirmationRequired

    async def _source(self, command: dict) -> tuple[dict, Callable[[], None]]:
        snapshot = await to_thread.run_sync(self._snapshots.snapshot, command["snapshotId"])
        if not snapshot or snapshot["snapshotHash"] != command["snapshotHash"]:
            raise ConfirmationRequired
        history = await self._series.current(snapshot["symbol"])
        if not history or history["seriesHash"] != snapshot["seriesHash"]:
            raise ConfirmationRequired
        access = self._access()
        if not access:
            raise ConfirmationRequired

        def guard() -> None:
            # This check runs again after acquiring the writer. The configuration
            # or the last official close may have changed while waiting for it.
            self._binding(command)
            access.ensure_local_current()
            if snapshot["evidence"]["collection"].get("supplementSources"):
                with self._sessions() as session:
                    verify_sources(session, snapshot, self._config, access, self._cache)
            if not history_is_current(history, access.now()):
                raise ConfirmationRequired

        await to_thread.run_sync(guard)
        return snapshot, guard

    async def preview(self, key: str, request_id: str, command: dict) -> dict:
        replay = await to_thread.run_sync(self._store.replay, PREVIEW, key, command)
        binding = await to_thread.run_sync(self._binding, command)
        snapshot, guard = await self._source(command)
        if replay:
            return await to_thread.run_sync(self._store.preview, replay)
        prompt = await to_thread.run_sync(
            build_report_prompt, snapshot, binding.config.max_input_chars
        )
        body = model_binding.freeze_request(binding, prompt.system, prompt.evidence)
        preview = {
            **command,
            "previewId": str(uuid4()),
            "previewHash": model_binding.preview_hash(
                command["modelBindingHash"], body, prompt.omissions
            ),
            "requestBody": body,
            "omissions": list(prompt.omissions),
            "evidenceIds": sorted(prompt.evidence_ids),
            "symbol": snapshot["symbol"],
            "seriesHash": snapshot["seriesHash"],
            "asOf": snapshot["asOf"],
            "createdAt": datetime.now(SHANGHAI).isoformat(),
        }
        identifier = await to_thread.run_sync(
            self._store.save_command, PREVIEW, key, request_id, command, preview, snapshot, guard
        )
        if identifier != preview["previewId"]:
            return await to_thread.run_sync(self._store.preview, identifier)
        return preview

    async def _verify(self, command: dict):
        preview = await to_thread.run_sync(self._store.preview, command["previewId"])
        if any(preview.get(field) != value for field, value in command.items()):
            raise ConfirmationRequired
        snapshot, guard = await self._source(preview)
        if (
            preview["symbol"] != snapshot["symbol"]
            or preview["seriesHash"] != snapshot["seriesHash"]
        ):
            raise ConfirmationRequired
        binding = await to_thread.run_sync(self._binding, command)
        return binding, preview, snapshot, guard

    async def enqueue(self, key: str, request_id: str, command: dict) -> str:
        replay = await to_thread.run_sync(self._store.replay, REPORT, key, command)
        if replay:
            return replay
        _, preview, snapshot, guard = await self._verify(command)
        return await to_thread.run_sync(
            self._store.save_command, REPORT, key, request_id, command, preview, snapshot, guard
        )

    async def _verify_job(self, job: ResearchJob):
        command = json.loads(job.request_json)
        if content_hash(command) != job.request_hash or command != {
            "previewId": job.request_document_id,
            "previewHash": job.preview_hash,
            "modelBindingHash": job.model_binding_hash,
            "providerId": job.provider_id,
        }:
            raise ConfirmationRequired
        return await self._verify(command)

    async def recover(self) -> None:
        # Resolve interrupted dispatches first, even if the model changed on restart.
        for job in await to_thread.run_sync(self._store.recover):
            try:
                if job.kind == PROPOSAL:
                    await to_thread.run_sync(self.proposals.verify_job, job)
                else:
                    await self._verify_job(job)
            except ValueError, KeyError, TypeError, StaleReadError, ResearchMarketError:
                await to_thread.run_sync(
                    self._store.finish, job.job_id, "RECONFIRM_REQUIRED", "RESEARCH_INPUT_CHANGED"
                )

    async def execute(self, job: ResearchJob) -> None:
        dispatched = False
        usage, details = None, ()
        try:
            if not self._ai or not hasattr(self._ai, "research_slot"):
                raise ConfirmationRequired
            async with self._ai.research_slot():
                if job.kind == PROPOSAL:
                    context = await to_thread.run_sync(self.proposals.verify_job, job, True)
                    binding, preview = context.binding, context.frozen
                else:
                    binding, preview, snapshot, guard = await self._verify_job(job)
                    await to_thread.run_sync(
                        self._store.mark_dispatch, job, preview, snapshot, guard
                    )
                # SQLite committed the dispatch fence. Never hold its lock over transport.
                dispatched = True
                response = await model_binding.generate(
                    binding,
                    UUID(job.job_id),
                    preview["requestBody"],
                    "PLAN_PROPOSAL" if job.kind == PROPOSAL else "RESEARCH_REPORT",
                )
            usage = response.usage.model_dump(mode="json") if response.usage else {}
            if job.kind == PROPOSAL:
                proposal = await to_thread.run_sync(
                    context.result, json.loads(job.request_json), response.content
                )
                await to_thread.run_sync(
                    self._store.complete, job.job_id, proposal, usage, PROPOSAL
                )
                return
            try:
                values = await to_thread.run_sync(
                    finalize_report, snapshot, json.loads(response.content), preview["evidenceIds"]
                )
            except ReportError:
                raise
            except ValueError, KeyError, TypeError:
                raise ReportError("RESEARCH_RESPONSE_INVALID", (SCHEMA_REJECTED,)) from None
            report = {
                **values,
                **json.loads(job.request_json),
                "reportId": str(uuid4()),
                "status": "SUCCEEDED",
                "createdAt": datetime.now(SHANGHAI).isoformat(),
                "model": binding.config.model,
                "snapshot": snapshot,
                **{
                    k: snapshot[k]
                    for k in ("symbol", "snapshotId", "tradeDate", "asOf", "seriesHash")
                },
            }
            await to_thread.run_sync(self._store.complete, job.job_id, report, usage)
            return
        except AIProviderError as exc:
            ambiguous = exc.code in {
                AIProviderErrorCode.TIMEOUT,
                AIProviderErrorCode.TRANSIENT,
                AIProviderErrorCode.RESPONSE_TOO_LARGE,
            }
            state, error = ("UNKNOWN" if ambiguous else "FAILED"), "MODEL_" + exc.code.value
        except ReportError as exc:
            state, error = "FAILED", exc.code
            # Only a received but rejected report response has usage and reasons to keep.
            if job.kind == REPORT and exc.reasons and usage is not None:
                details = (usage, exc.reasons)
        except ValueError, KeyError, TypeError, StaleReadError, ResearchMarketError:
            if dispatched:
                state, error = "FAILED", "RESEARCH_RESPONSE_INVALID"
            else:
                state, error = "RECONFIRM_REQUIRED", "RESEARCH_INPUT_CHANGED"
        except Exception:
            state = "UNKNOWN" if dispatched else "FAILED"
            error = "RESEARCH_DISPATCH_UNKNOWN" if dispatched else "RESEARCH_STORAGE_UNAVAILABLE"
        # Retry only a terminal write, never the provider request.
        delay = 0.1
        while True:
            try:
                await to_thread.run_sync(self._store.finish, job.job_id, state, error, *details)
                return
            except SQLAlchemyError:
                await asyncio.sleep(delay)
                delay = min(delay * 2, 5)

    async def history(self, symbol: str, limit: int, cursor: str | None) -> dict:
        return await to_thread.run_sync(self._store.history, symbol, limit, cursor)

    async def report(self, identifier: str) -> dict | None:
        return await self._document(
            identifier, REPORT, REPORT_SCHEMA, self._store.revision, self._store.report
        )

    async def proposal(self, identifier: str) -> dict | None:
        body = await self._document(
            identifier, PROPOSAL, PROPOSAL_SCHEMA, self.imports.revision, self.imports.document
        )
        if body is None:
            return None
        return await to_thread.run_sync(self.imports.inspect, body)

    async def _document(
        self,
        identifier: str,
        kind: str,
        schema: str,
        revision_of: Callable[[str], str | None],
        read: Callable[[str, str], dict],
    ) -> dict | None:
        """Reuse only the immutable document. Check its SQLite digest on every read."""
        revision = partial(revision_of, identifier)
        digest = await to_thread.run_sync(revision)
        if not digest:
            return None
        key = CacheKey(
            Namespace.DOCUMENT,
            identifier,
            revision=digest,
            document_type=kind,
            schema_version=schema,
        )

        async def load() -> dict:
            return await to_thread.run_sync(read, identifier, digest)

        return await self._cache.get_or_load(key, load, verify=lambda: revision() == digest)
