"""Private v13 semantic replay; supplied checkpoints confer no preparation authority.

This pure verifier neither captures provider output nor authenticates its origin.
The caller must retain independently observed item bytes and immutable input hash.
Transaction-local record/revision authentication and ACTUAL admission remain absent.
"""

import json
from dataclasses import dataclass
from typing import Literal

from trade_plan_monitor.ai.extraction import _blocking_warning, _parse_untrusted_output
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.plan_extraction import BuySuspensionPlanExtractionOutput
from trade_plan_monitor.ai.source_candidate_models import CandidateBinding, SourceCandidateAssurance
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_initial_assurance import _build_initial_assurance
from trade_plan_monitor.ai.source_normalization import (
    capture_normalization,
    validate_policy_preservation,
)
from trade_plan_monitor.ai.update_review import build_initial_review
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Schema10Item,
    _nested_documents,
    content_bytes,
)
from trade_plan_monitor.domain.daily_hash import canonical


@dataclass(frozen=True)
class InitialDerivationCheckpoint:
    """Transient comparison inputs, not a signed format or caller-selected trust root.

    item_bytes is the original content_bytes(item), captured independently before
    replay. It pins source metadata, revisions, wrapper, review and attempts. The
    separate original input hash pins every retained byte, including provider JSON.
    """

    preparation_id: str
    item_index: int
    item_bytes: bytes
    input_evidence_hash: str


@dataclass(frozen=True)
class InitialDerivationVerification:
    """Only a semantic result and its compared input location, never an assurance."""

    preparation_id: str
    item_index: int
    attempt_id: str
    input_evidence_key: str
    semantic_verified: Literal[True] = True


def verify_schema10_initial_derivation(
    item: Schema10Item,
    evidence: PreparationInputEvidence,
    *,
    checkpoint: InitialDerivationCheckpoint,
) -> InitialDerivationVerification:
    """Compare provenance pins, then replay the exact independent FULL_DRAFT v13 path.

    Faithfully reproduced coverage blockers remain blockers; this result does not
    assert COMPLETE coverage, current review, provider fidelity or ACTUAL authority.
    Missing capture is rejected instead of reconstructed from the server result.
    """
    if (type(item) is not Schema10Item or type(evidence) is not PreparationInputEvidence
            or type(checkpoint) is not InitialDerivationCheckpoint):
        raise ValueError("exact typed initial replay inputs are required")
    if (type(checkpoint.item_index) is not int or not 0 <= checkpoint.item_index <= 255
            or type(checkpoint.item_bytes) is not bytes):
        raise ValueError("invalid initial checkpoint location or bytes")

    # content_bytes fully clones/revalidates signed nested values and documents.
    actual_bytes = content_bytes(item)
    if actual_bytes != checkpoint.item_bytes:
        raise ValueError("initial item differs from independently captured checkpoint")
    item = Schema10Item.model_validate_json(actual_bytes)
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    _nested_documents(evidence)
    if (evidence.preparation_id, evidence.item_index, evidence.evidence_hash) != (
        checkpoint.preparation_id, checkpoint.item_index, checkpoint.input_evidence_hash,
    ):
        raise ValueError("immutable initial input differs from checkpoint")
    candidate = item.candidate
    if (not item.independent or item.base_hash is not None
            or candidate.payload_kind != "INITIAL_RESULT"):
        raise ValueError("replay requires an independent INITIAL_RESULT without base")
    if (evidence.source_binding_hash, evidence.candidate_hash, evidence.candidate_json) != (
        item.source.binding_hash, candidate.candidate_hash, candidate.payload_json,
    ):
        raise ValueError("original observed input differs from current initial candidate")
    if (not item.attempts or item.attempts[-1].attempt_id != evidence.attempt_id
            or item.attempts[-1].status != "SUCCEEDED"):
        raise ValueError("initial input is not the current successful attempt")

    inputs = evidence.inputs
    derivation = inputs.derivation
    if (inputs.source_hash != item.source.source_hash
            or inputs.source_binding_hash != item.source.binding_hash
            or inputs.normalization is None or derivation is None
            or derivation.kind != "FULL_DRAFT"
            or derivation.source_hash != item.source.source_hash
            or any(value is not None for value in (
                derivation.context_json, derivation.context_hash, derivation.base_hash,
            ))
            or len(derivation.stages) != 1
            or derivation.stages[0].phase != "SOURCE_NORMALIZED"):
        raise ValueError("initial input lacks its complete observed FULL_DRAFT protocol")

    stage_document = derivation.stages[0].output_json
    original = _parse_untrusted_output(
        derivation.raw_json, prompt_version="plan-extract-v13",
        output_model=BuySuspensionPlanExtractionOutput,
    )
    raw_draft = json.loads(original._source_preimage_json)
    normalized = _parse_untrusted_output(
        stage_document, prompt_version="plan-extract-v13",
        output_model=BuySuspensionPlanExtractionOutput,
    )
    # The captured stage is the typed parser output, before review-owned exclusions.
    if (canonical(original.model_dump(mode="json")) != stage_document
            or canonical(normalized.model_dump(mode="json")) != stage_document):
        raise ValueError("normalized output differs from actual deterministic v13 parsing")
    before = validate_policy_preservation(inputs.normalization, normalized.draft, item.source.text)
    if canonical(raw_draft) != canonical(before):
        raise ValueError("normalization preimage differs from observed raw draft")
    trace = capture_normalization(raw_draft,
        original.draft.model_dump(mode="json"), item.source.text)
    if trace != inputs.normalization:
        raise ValueError("normalization trace differs from actual deterministic replay")

    snapshot = normalized.review(item.source.text)
    result = candidate.decoded_payload()
    if (snapshot.issues or snapshot.mapping.supplements
            or canonical_json(snapshot.mapping) != canonical_json(result.daily_mapping)
            or canonical_json(normalized.draft) != canonical_json(result.draft)
            or normalized.assumptions != result.assumptions
            or normalized.warnings != result.warnings
            or str(result.request_id) != evidence.attempt_id
            or result.source_text_sha256 != item.source.source_hash
            or result.status != PlanExtractionStatus.SUCCEEDED
            or build_initial_review(result.draft, snapshot.mapping, item.source) != item.mapping):
        raise ValueError("initial result differs from complete replayed output/source review")

    assessment = assess_source_coverage(result.draft, snapshot.mapping, item.source.text,
        normalization=trace, origin="AI_NEW")
    if (inputs.initial_coverage is not None and inputs.initial_coverage != assessment):
        raise ValueError("captured initial coverage differs from actual replay")
    if any(issue.code == "SOURCE_NORMALIZATION_LOSS" for issue in (
        *inputs.derivation_issues, *assessment.issues,
    )):
        raise ValueError("initial semantic normalization loss remains blocking")
    validation = tuple(_blocking_warning(row.code, row.path, row.reason) for row in snapshot.issues)
    known = {(row.code, row.path, row.message) for row in validation}
    validation += tuple(_blocking_warning(row.code, row.path, row.message)
        for row in assessment.issues if (row.code, row.path, row.message) not in known)
    if validation != result.validation_issues:
        raise ValueError("initial result validation issues differ from actual replay")
    return InitialDerivationVerification(evidence.preparation_id, evidence.item_index,
        evidence.attempt_id, evidence.evidence_key)


def _regenerate_initial_assurance(
    item: Schema10Item, evidence: PreparationInputEvidence, *,
    checkpoint: InitialDerivationCheckpoint,
) -> SourceCandidateAssurance:
    """Replay exact v13 evidence before reusing the initial coverage/owner semantics.

    The store supplies the registered current checkpoint. This private pure helper
    grants no current-review, provider-origin or ACTUAL authority.
    """
    verify_schema10_initial_derivation(item, evidence, checkpoint=checkpoint)
    item = Schema10Item.model_validate_json(content_bytes(item))
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    binding = CandidateBinding(
        preparation_id=evidence.preparation_id, item_index=evidence.item_index,
        source_id=item.source.source_id, source_revision=item.source_revision,
        source_binding_hash=item.source.binding_hash,
        candidate_revision=item.candidate_revision, candidate_hash=item.candidate.candidate_hash,
        review_evidence_hash=item.mapping.evidence_hash, attempt_id=evidence.attempt_id,
        inputs_hash=evidence.inputs.evidence_hash, independent=item.independent,
    )
    result = item.candidate.decoded_payload()
    assessment = assess_source_coverage(result.draft, result.daily_mapping, item.source.text,
        normalization=evidence.inputs.normalization, origin="AI_NEW")
    return _build_initial_assurance(item.source, item.mapping, result.daily_mapping,
        assessment, binding=binding, issues=evidence.inputs.derivation_issues)
