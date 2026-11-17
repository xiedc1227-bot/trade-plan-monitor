"""Private, bounded Schema10 preparation content without store or review authority."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trade_plan_monitor.ai.loop_plan_extraction import (
    OpeningAccountFacts,
    validate_opening_evidence,
)
from trade_plan_monitor.ai.plan_extraction import BuySuspensionPlanExtractionResult
from trade_plan_monitor.ai.update_review import (
    BuySuspensionMaterializedUpdateCandidate,
    BuySuspensionPlanCandidateReview,
    build_initial_review,
)
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.loop_input import LoopAccountInput
from trade_plan_monitor.backtest.models import Sha256Hex, StableIdentifier
from trade_plan_monitor.backtest.plan_schedule import (
    LoopAccountContext,
    LoopPlanReview,
    LoopTimestamp,
)
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_models import (
    CollectionPreparationAttempt,
    PreparationSource,
    ReviewedPlanReference,
)
from trade_plan_monitor.backtest.research_input import ResearchValue
from trade_plan_monitor.domain.plan_hash import daily_plan_content_sha256, plan_sha256
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan
from trade_plan_monitor.market_data.models import AShareSymbol
from trade_plan_monitor.state.daily_repository import buy_suspension_record_id
from trade_plan_monitor.state.daily_state_models import (
    DailyBuySuspensionState,
    DailyPositionState,
    DailyRiskState,
    DailySignalState,
)

DOCUMENT_BYTES = 1_048_576
FILE_BYTES = 8 * DOCUMENT_BYTES
Rev = Annotated[int, Field(strict=True, ge=1, le=9_007_199_254_740_991)]
Revision = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]
Index = Annotated[int, Field(strict=True, ge=0, le=255)]
Document = Annotated[str, Field(min_length=2)]


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _no_number(value):
    raise ValueError("nonfinite or floating JSON number")


def _observation_day(value):
    """Read a native or persisted observation date without changing its payload."""
    if type(value) is date:
        return value
    if type(value) is str:
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise ValueError("invalid continuity observation date") from None
        if parsed.isoformat() == value:
            return parsed
    raise ValueError("invalid continuity observation date")


def _shape(value):
    pending, nodes = [(value, 1)], 0
    while pending:
        item, depth = pending.pop()
        nodes += 1
        if nodes > 10_000 or depth > 64:
            raise ValueError("JSON node/depth limit exceeded")
        if isinstance(item, dict):
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, (list, tuple)):
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, float):
            raise ValueError("floating JSON number")


def _parse_document(value: str, *, limit: int = DOCUMENT_BYTES, allow_decimal: bool = False):
    if (
        not isinstance(value, str)
        or value.startswith("\ufeff")
        or len(value.encode("utf-8")) > limit
    ):
        raise ValueError("JSON byte limit or BOM")
    try:
        decoded = json.loads(
            value,
            object_pairs_hook=_unique,
            parse_constant=_no_number,
            parse_float=Decimal if allow_decimal else _no_number,
        )
        _shape(decoded)
    except (RecursionError, UnicodeError) as error:
        raise ValueError("invalid bounded JSON") from error
    return decoded


def _plain(value):
    if isinstance(value, BaseModel):
        return _plain(value.model_dump(mode="python", round_trip=True))
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return tuple(_plain(item) for item in value)
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def _nested_documents(value):
    """Keep raw strings intact while enforcing their individual document budgets."""
    if isinstance(value, BaseModel):
        _nested_documents(value.model_dump(mode="python"))
    elif isinstance(value, dict):
        for key, child in value.items():
            if key in {"payload_json", "candidate_json", "raw_json", "context_json", "output_json"}:
                if child is not None:
                    _parse_document(
                        child, allow_decimal=key in {"raw_json", "context_json", "output_json"}
                    )
            _nested_documents(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _nested_documents(child)


def content_bytes(value: _Content) -> bytes:
    """Fully revalidate, including existing nested JSON-mode signatures, before C."""
    checked = type(value).model_validate(_plain(value))
    _nested_documents(checked)
    encoded = canonical_json(checked).encode("utf-8")
    _parse_document(encoded.decode("utf-8"), limit=FILE_BYTES)
    return encoded


def content_hash(domain: str, value: _Content) -> str:
    return sha256(domain.encode("utf-8") + b"\0" + content_bytes(value)).hexdigest()


class _Content(ResearchValue):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
        str_strip_whitespace=False,
    )

    @classmethod
    def model_validate(cls, value, **kwargs):
        return cls.model_validate_json(canonical_json(_plain(value)), **kwargs)

    @model_validator(mode="after")
    def recheck_instances(self):
        # Existing nested models do not all enable revalidate_instances. Clone
        # their full wire shape so their own signature validators run again.
        for name in type(self).model_fields:
            value = getattr(self, name)
            if isinstance(value, BaseModel):
                value = type(value).model_validate_json(canonical_json(value))
            elif isinstance(value, tuple):
                value = tuple(
                    type(item).model_validate_json(canonical_json(item))
                    if isinstance(item, BaseModel)
                    else item
                    for item in value
                )
            object.__setattr__(self, name, value)
        return self


class Schema10Candidate(_Content):
    schema_version: Literal["schema10-preparation-candidate-v1"]
    payload_kind: Literal["INITIAL_RESULT", "MATERIALIZED_UPDATE", "HUMAN_REVIEW"]
    payload_json: Document
    validation: Literal["VALID", "INVALID", "UNRESOLVED"]
    evidence_hash: Sha256Hex
    issues: tuple[Annotated[str, Field(min_length=1, max_length=512)], ...] = Field(max_length=128)
    source_revision: Rev
    source_hash: Sha256Hex
    base_hash: Sha256Hex | None

    @model_validator(mode="after")
    def payload_bound(self):
        payload = self.decoded_payload()
        if canonical_json(payload) != self.payload_json:
            raise ValueError("candidate payload is not canonical server JSON")
        evidence = (
            payload.review.evidence_hash
            if self.payload_kind == "MATERIALIZED_UPDATE"
            else payload.evidence_hash
            if self.payload_kind == "HUMAN_REVIEW"
            else None
        )
        if evidence is not None and evidence != self.evidence_hash:
            raise ValueError("candidate evidence hash differs from payload")
        return self

    def decoded_payload(self):
        _parse_document(self.payload_json)
        model = {
            "INITIAL_RESULT": BuySuspensionPlanExtractionResult,
            "MATERIALIZED_UPDATE": BuySuspensionMaterializedUpdateCandidate,
            "HUMAN_REVIEW": BuySuspensionPlanCandidateReview,
        }[self.payload_kind]
        return model.model_validate_json(self.payload_json)

    @property
    def candidate_hash(self):
        return content_hash("schema10-preparation-candidate-v1", self)


class Schema10Item(_Content):
    source: PreparationSource
    source_revision: Rev
    candidate_revision: Rev
    candidate: Schema10Candidate
    mapping: BuySuspensionPlanCandidateReview
    base_hash: Sha256Hex | None
    independent: bool
    attempts: tuple[CollectionPreparationAttempt, ...] = Field(max_length=3)

    @model_validator(mode="after")
    def source_binding(self):
        expected = self.source_revision, self.source.binding_hash, self.base_hash
        if (
            self.candidate.source_revision,
            self.candidate.source_hash,
            self.candidate.base_hash,
        ) != expected:
            raise ValueError("candidate source binding/base differs")
        if (self.mapping.source_id, self.mapping.source_hash, self.mapping.available_at) != (
            self.source.source_id,
            self.source.binding_hash,
            self.source.execution_available_at,
        ):
            raise ValueError("mapping source binding differs")
        if self.candidate.evidence_hash != self.mapping.evidence_hash:
            raise ValueError("mapping evidence hash differs")
        if self.independent and self.base_hash is not None:
            raise ValueError("independent item cannot have base")
        payload = self.candidate.decoded_payload()
        if self.candidate.payload_kind == "INITIAL_RESULT":
            if self.base_hash is not None or payload.source_text_sha256 != self.source.source_hash:
                raise ValueError("initial source/base differs")
            if (
                build_initial_review(payload.draft, payload.daily_mapping, self.source)
                != self.mapping
            ):
                raise ValueError("initial mapping differs from result")
        elif self.candidate.payload_kind == "MATERIALIZED_UPDATE":
            extraction = payload.extraction
            if (
                extraction.source_text_sha256,
                extraction.source_id,
                extraction.source_binding_hash,
                extraction.base_hash,
                extraction.authored_at,
                extraction.available_at,
                extraction.effective_trade_date,
            ) != (
                self.source.source_hash,
                self.source.source_id,
                self.source.binding_hash,
                self.base_hash,
                self.source.authored_at,
                self.source.available_at,
                self.source.effective_trade_date,
            ):
                raise ValueError("update extraction source/base metadata differs")
            if payload.review != self.mapping:
                raise ValueError("update mapping differs")
        elif payload != self.mapping:
            raise ValueError("human checkpoint mapping differs")
        if len({a.attempt_id for a in self.attempts}) != len(self.attempts):
            raise ValueError("duplicate attempt")
        if any((a.source_revision, a.source_hash, a.base_hash) != expected for a in self.attempts):
            raise ValueError("attempt source/base differs")
        return self


class Schema10CurrentPlanAnchor(_Content):
    plan_version_id: StableIdentifier
    review_id: StableIdentifier
    review_revision: Rev
    coverage_revision: Rev
    coverage_bundle_hash: Sha256Hex
    coverage_evidence_hash: Sha256Hex
    receipt_hash: Sha256Hex


class Schema10AuxiliarySource(_Content):
    source: PreparationSource
    role: Literal["HISTORICAL_CONTEXT", "HUMAN_CONFIRMATION"]
    documents: tuple[Annotated[str, Field(min_length=1)], ...] = Field(max_length=8)
    legacy_preparation: ReviewedPlanReference | None
    current_plan: Schema10CurrentPlanAnchor | None

    @model_validator(mode="after")
    def routes(self):
        if self.legacy_preparation is not None and self.current_plan is not None:
            raise ValueError("auxiliary source has two owner routes")
        if any(len(d.encode("utf-8")) > DOCUMENT_BYTES for d in self.documents):
            raise ValueError("auxiliary document byte limit")
        return self


class Schema10PreparedVersion(_Content):
    version_id: StableIdentifier
    plan_hash: Sha256Hex
    snapshot: BuySuspensionTradePlan
    source_hashes: tuple[Sha256Hex, ...] = Field(min_length=1, max_length=256)
    evidence_hash: Sha256Hex
    authored_at: LoopTimestamp | None
    authored_date: date | None
    available_at: LoopTimestamp
    information_cutoff: LoopTimestamp
    review: LoopPlanReview
    account_context: LoopAccountContext | None

    @model_validator(mode="after")
    def identities(self):
        if (
            self.plan_hash != plan_sha256(self.snapshot)
            or self.review.content_hash != daily_plan_content_sha256(self.snapshot)
            or (self.review.source_hashes, self.review.evidence_hash)
            != (self.source_hashes, self.evidence_hash)
        ):
            raise ValueError("version plan/review identity differs")
        if len(set(self.source_hashes)) != len(self.source_hashes):
            raise ValueError("duplicate version source hashes")
        if self.authored_date != (self.authored_at.date() if self.authored_at else None):
            raise ValueError("version authored date differs")
        if self.information_cutoff != self.review.reviewed_at:
            raise ValueError("version cutoff differs from review")
        if self.available_at > self.information_cutoff:
            raise ValueError("version source availability after evidence cutoff")
        if self.account_context is not None and not set(
            self.account_context.dependent_rule_ids
        ) <= {rule.rule_id for rule in self.snapshot.ordinary_rules}:
            raise ValueError("account context names absent rule")
        return self

    @property
    def version_hash(self):
        return content_hash("schema10-prepared-version-v1", self)

    @property
    def retrospective(self):
        return self.information_cutoff > self.available_at


class Schema10PreparedItem(Schema10Item):
    version: Schema10PreparedVersion

    @model_validator(mode="after")
    def prepared(self):
        if self.candidate.validation != "VALID" or self.candidate.issues or self.mapping.issues:
            raise ValueError("prepared item must be valid and issue-free")
        v = self.version
        identity = dict(
            source_id=self.source.source_id,
            source_binding_hash=self.source.binding_hash,
            candidate_hash=self.candidate.candidate_hash,
            reviewed_at=v.review.reviewed_at,
        )
        expected_id = (
            "schema10-prepared-"
            + sha256(
                b"schema10-prepared-version-id-v1\0" + canonical_json(identity).encode()
            ).hexdigest()
        )
        hashes = tuple(
            dict.fromkeys(
                (self.source.binding_hash, *(b.source_hash for b in self.mapping.bindings))
            )
        )
        context = self.mapping.account_context
        expected_context = (
            None
            if context is None
            else LoopAccountContext(
                core_qty=context.core_qty.value if context.core_qty else None,
                tactical_qty=context.tactical_qty.value if context.tactical_qty else None,
                dependent_rule_ids=context.dependent_rule_ids,
                evidence=canonical_json(context),
            )
        )
        if (
            v.version_id != expected_id
            or v.snapshot != self.mapping.draft.to_executable()
            or v.source_hashes != hashes
            or v.evidence_hash != self.mapping.evidence_hash
            or v.authored_at != self.source.authored_at
            or v.available_at != self.source.execution_available_at
            or v.account_context != expected_context
        ):
            raise ValueError("prepared version source/mapping/identity differs")
        return self


class Schema10ScheduleEntry(_Content):
    effective_trade_date: date
    item_index: Index
    version_hash: Sha256Hex


_PAYLOADS = {
    "BUY_SUSPENSION": DailyBuySuspensionState,
    "RISK": DailyRiskState,
    "SIGNAL": DailySignalState,
    "POSITION": DailyPositionState,
}


class Schema10ContinuityRecord(_Content):
    id: StableIdentifier
    kind: Literal["BUY_SUSPENSION", "RISK", "SIGNAL", "POSITION"]
    symbol: AShareSymbol
    lineage: StableIdentifier
    revision: Revision
    created_at: Annotated[str, Field(min_length=1, max_length=40)]
    updated_at: Annotated[str, Field(min_length=1, max_length=40)]
    payload_json: Document
    payload: DailyBuySuspensionState | DailyRiskState | DailySignalState | DailyPositionState
    owner_plan_version_id: StableIdentifier | None
    owner_review_id: StableIdentifier | None
    owner_content_hash: Sha256Hex | None
    owner_source_hash: Sha256Hex | None
    owner_rule_id: StableIdentifier | None

    @model_validator(mode="before")
    @classmethod
    def select_payload(cls, value):
        value = _plain(value)
        if isinstance(value, dict) and value.get("kind") in _PAYLOADS:
            value = dict(value)
            value["payload"] = _PAYLOADS[value["kind"]].model_validate_json(
                canonical_json(value["payload"])
            )
        return value

    @model_validator(mode="after")
    def metadata(self):
        p = self.payload
        if type(p) is not _PAYLOADS[self.kind]:
            raise ValueError("continuity kind/payload differs")
        if _parse_document(self.payload_json) != p.model_dump(mode="json"):
            raise ValueError("continuity payload JSON differs")
        created, updated = (
            datetime.fromisoformat(self.created_at),
            datetime.fromisoformat(self.updated_at),
        )
        if created.utcoffset() is None or updated.utcoffset() is None or created > updated:
            raise ValueError("continuity timestamps must be aware and ordered")
        if self.kind == "BUY_SUSPENSION":
            if (
                self.id,
                self.symbol,
                self.lineage,
                self.owner_plan_version_id,
                self.owner_review_id,
                self.owner_content_hash,
                self.owner_source_hash,
                self.owner_rule_id,
            ) != (
                buy_suspension_record_id(p.symbol, p.owner_plan_version_id),
                p.symbol,
                p.owner_plan_version_id,
                p.owner_plan_version_id,
                p.review_id,
                p.content_hash,
                p.source_hash,
                None,
            ):
                raise ValueError("buy suspension original owner metadata differs")
        elif self.kind == "SIGNAL":
            if self.lineage != p.lineage:
                raise ValueError("signal lineage differs")
            for actual, expected in (
                (self.owner_plan_version_id, p.plan_version_id),
                (self.owner_review_id, p.review_id),
                (self.owner_rule_id, p.rule_id),
            ):
                if actual is not None and actual != expected:
                    raise ValueError("signal owner metadata differs")
        elif self.kind == "RISK" and self.owner_rule_id is not None and p.rule_id is not None:
            if self.owner_rule_id != p.rule_id:
                raise ValueError("risk owner rule differs")
        return self

    def require_observed_by(self, cutoff: datetime):
        """Check finite observation fields, excluding future strategy parameters."""
        p = self.payload
        times, days, evidence = [], [], ()
        if self.kind == "BUY_SUSPENSION":
            times.extend((p.evaluated_at, p.target))
            if p.coverage is not None:
                times.append(p.coverage.through)
            if p.trigger is not None:
                times.extend(
                    (p.trigger.bar_end, p.trigger.observed_at, p.trigger.basis.verified_at)
                )
        elif self.kind == "RISK":
            times.extend((p.verified_at, p.fulfilled_at, p.cause_cutover_at))
            days.extend(
                (
                    p.confirmed_trade_date,
                    p.breach_trade_date,
                    p.second_close_date,
                    p.cause_cutover_date,
                )
            )
            evidence = p.technical_evidence
        elif self.kind == "SIGNAL":
            times.append(p.confirmed_at)
            days.extend((p.confirmed_trade_date, p.reset_trade_date))
            if p.simulated_qty:
                days.append(p.execution_date)
            evidence = p.evidence
        elif self.kind == "POSITION":
            times.append(p.initialized_at)
            for batch in p.batches:
                days.extend(
                    (batch.acquired_trade_date, getattr(batch, "observed_trade_date", None))
                )
        pending = list(evidence)
        while pending:
            observed = pending.pop()
            days.extend(_observation_day(value) for value in observed.session_dates)
            pending.extend(observed.children)
        if any(value is not None and value > cutoff for value in times) or any(
            value is not None and value > cutoff.date() for value in days
        ):
            raise ValueError("continuity observation after cutoff")


class Schema10PreparationManifest(_Content):
    schema_version: Literal["schema10-preparation-manifest-v1"]
    evidence_class: Literal["SYNTHETIC_CONTRACT", "ACTUAL_SOURCE"]
    preparation_id: StableIdentifier
    revision: Rev
    items: tuple[Schema10PreparedItem, ...] = Field(min_length=1, max_length=256)
    auxiliary_sources: tuple[Schema10AuxiliarySource, ...] = Field(max_length=256)
    inputs: tuple[PreparationInputEvidence, ...] = Field(max_length=768)
    schedule: tuple[Schema10ScheduleEntry, ...] = Field(min_length=1, max_length=256)
    account: LoopAccountInput | None
    account_origin: Literal["SOURCE", "HUMAN_REVIEW", "ABSENT"]
    opening_evidence: OpeningAccountFacts | None
    continuity: tuple[Schema10ContinuityRecord, ...] = Field(max_length=1000)
    reviewed_at: LoopTimestamp
    authority_granted: Literal[False]

    @field_validator("authority_granted", mode="before")
    @classmethod
    def explicit_false(cls, value):
        if type(value) is not bool or value:
            raise ValueError("authority_granted must be false")
        return value

    @model_validator(mode="after")
    def crossbindings(self):
        all_sources = [i.source for i in self.items] + [a.source for a in self.auxiliary_sources]
        sources = {s.source_id: s for s in all_sources}
        if len(sources) != len(all_sources):
            raise ValueError("duplicate source ID")
        size = sum(len(s.text.encode("utf-8")) for s in all_sources)
        size += sum(len(d.encode("utf-8")) for a in self.auxiliary_sources for d in a.documents)
        if size > FILE_BYTES:
            raise ValueError("source byte limit")
        if len(self.schedule) != len(self.items):
            raise ValueError("schedule count differs")
        first = self.items[0]
        previous = None
        for index, (item, row) in enumerate(zip(self.items, self.schedule, strict=True)):
            source, version = item.source, item.version
            if (version.snapshot.symbol, version.snapshot.market) != (
                first.version.snapshot.symbol,
                first.version.snapshot.market,
            ):
                raise ValueError("mixed asset")
            if (
                row.item_index != index
                or row.effective_trade_date != source.effective_trade_date
                or (row.version_hash != version.version_hash)
            ):
                raise ValueError("schedule identity differs")
            if source.effective_trade_date is None or source.execution_available_at is None:
                raise ValueError("source timeline missing")
            activation = version.snapshot.activation
            if (
                activation.mode == "TRADING_DAY"
                and activation.trading_day != row.effective_trade_date
            ) or (
                activation.mode == "DATE_RANGE"
                and not activation.start_date <= row.effective_trade_date <= activation.end_date
            ):
                raise ValueError("schedule outside activation")
            if version.review.reviewed_at > self.reviewed_at:
                raise ValueError("version review is in future")
            if item.base_hash != (
                None if previous is None or item.independent else previous.candidate.candidate_hash
            ):
                raise ValueError("candidate predecessor base differs")
            if previous is not None:
                if (
                    source.effective_trade_date <= previous.source.effective_trade_date
                    or version.available_at < previous.version.available_at
                    or source.authored_at is not None
                    and previous.source.authored_at is not None
                    and source.authored_at < previous.source.authored_at
                ):
                    raise ValueError("source chronology differs")
                if (
                    not item.independent
                    and previous.version.snapshot.buy_suspension is not None
                    and (
                        version.snapshot.buy_suspension != previous.version.snapshot.buy_suspension
                    )
                ):
                    raise ValueError("ordinary successor changed inherited guard")
            for bound in item.mapping.bindings:
                owner = sources.get(bound.source_id)
                if (
                    owner is None
                    or owner.binding_hash != bound.source_hash
                    or any(owner.text[c.start : c.end] != c.excerpt for c in bound.clauses)
                ):
                    raise ValueError("bound source/clause differs")
                if owner.source_id in {later.source.source_id for later in self.items[index + 1 :]}:
                    raise ValueError("binding refers to future item source")
            for attempt in item.attempts:
                if attempt.started_at > version.information_cutoff or (
                    attempt.finished_at is not None
                    and attempt.finished_at > version.information_cutoff
                ):
                    raise ValueError("attempt after cutoff")
            previous = item
        if (self.account is None) != (self.account_origin == "ABSENT"):
            raise ValueError("account origin differs")
        if self.account is None and self.opening_evidence is not None:
            raise ValueError("absent account cannot carry opening evidence")
        if self.opening_evidence is not None:
            validate_opening_evidence(self.opening_evidence, first.source.text)
        if self.account_origin == "SOURCE":
            from trade_plan_monitor.backtest.preparation_review import _source_account

            if self.opening_evidence is None or self.account != _source_account(
                self.opening_evidence,
                first.source,
                position_limit_only=self.account.cash.kind == "POSITION_LIMIT_ONLY",
            ):
                raise ValueError("source account differs from original opening facts")
        if self.account is not None:
            if self.account.snapshot_at > self.reviewed_at or (
                self.account.opening_mark is not None
                and self.account.opening_mark.available_at > self.reviewed_at
            ):
                raise ValueError("account timeline differs")
            if (
                sum(lot.quantity for lot in self.account.lots)
                > first.version.snapshot.position.max_qty
            ):
                raise ValueError("account inventory exceeds plan")
        keys = set()
        for evidence in self.inputs:
            if evidence.evidence_key in keys:
                raise ValueError("duplicate input identity")
            keys.add(evidence.evidence_key)
            input_sources = [
                s for s in all_sources if s.binding_hash == evidence.source_binding_hash
            ]
            if (
                len(input_sources) != 1
                or evidence.inputs.source_hash != input_sources[0].source_hash
            ):
                raise ValueError("input source is not represented")
            if evidence.preparation_id == self.preparation_id:
                if evidence.item_index >= len(self.items) or evidence.item_index > 255:
                    raise ValueError("input index outside consumer items")
                item = self.items[evidence.item_index]
                if (
                    evidence.source_binding_hash != item.source.binding_hash
                    or evidence.inputs.source_hash != item.source.source_hash
                    or evidence.created_at > item.version.information_cutoff
                ):
                    raise ValueError("input source/time differs")
                if item.attempts and evidence.attempt_id not in {
                    a.attempt_id for a in item.attempts
                }:
                    raise ValueError("input attempt differs")
            if evidence.created_at > self.reviewed_at:
                raise ValueError("input captured after review")
            if evidence.candidate_json is not None:
                observed = _parse_document(evidence.candidate_json)
                if not isinstance(observed, dict):
                    raise ValueError("input candidate must be a typed server payload")
                if observed.get("contract_version") == "plan-buy-suspension-extraction-v1":
                    payload = BuySuspensionPlanExtractionResult.model_validate_json(
                        evidence.candidate_json
                    )
                    if payload.source_text_sha256 != input_sources[0].source_hash or (
                        str(payload.request_id) != evidence.attempt_id
                    ):
                        raise ValueError("input candidate source/attempt differs")
                    derivation = evidence.inputs.derivation
                    if derivation is not None and (
                        derivation.kind != "FULL_DRAFT"
                        or tuple(stage.phase for stage in derivation.stages)
                        != ("SOURCE_NORMALIZED",)
                    ):
                        raise ValueError("initial derivation requires one normalized stage")
                elif observed.get("schema_version") == "monitor-loop-materialized-update-v2":
                    payload = BuySuspensionMaterializedUpdateCandidate.model_validate_json(
                        evidence.candidate_json
                    )
                    if payload.extraction.source_binding_hash != evidence.source_binding_hash or (
                        str(payload.extraction.request_id) != evidence.attempt_id
                    ):
                        raise ValueError("update input candidate source/attempt differs")
                elif observed.get("schema_version") == "monitor-loop-candidate-evidence-v2":
                    payload = BuySuspensionPlanCandidateReview.model_validate_json(
                        evidence.candidate_json
                    )
                    if payload.source_hash != evidence.source_binding_hash:
                        raise ValueError("human input candidate source differs")
                else:
                    raise ValueError("unknown input candidate version")
                if canonical_json(payload) != evidence.candidate_json:
                    raise ValueError("input candidate payload is not canonical")
                if evidence.preparation_id == self.preparation_id and (
                    evidence.candidate_hash == item.candidate.candidate_hash
                    and evidence.candidate_json != item.candidate.payload_json
                ):
                    raise ValueError("matching input checkpoint payload differs")
        ids = set()
        for record in self.continuity:
            if record.id in ids or record.symbol != first.version.snapshot.symbol:
                raise ValueError("continuity duplicate/asset differs")
            ids.add(record.id)
            if datetime.fromisoformat(record.updated_at) > self.reviewed_at:
                raise ValueError("continuity after cutoff")
            record.require_observed_by(self.reviewed_at)
            for item in self.items:
                if record.owner_plan_version_id == item.version.version_id and (
                    record.owner_content_hash is not None
                    and record.owner_content_hash != item.version.review.content_hash
                    or record.owner_source_hash is not None
                    and record.owner_source_hash != item.source.source_hash
                    or record.kind == "BUY_SUSPENSION"
                    and record.payload.definition != item.version.snapshot.buy_suspension
                ):
                    raise ValueError("continuity owner differs from represented version")
        _nested_documents(self)
        wire = canonical_json(self)
        _parse_document(wire, limit=FILE_BYTES)
        return self

    @property
    def manifest_hash(self):
        return content_hash("schema10-preparation-manifest-v1", self)
