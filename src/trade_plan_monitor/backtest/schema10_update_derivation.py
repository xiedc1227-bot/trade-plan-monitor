"""Pure v2 dependent replay and source proof construction for Schema10.

Checkpoints are independently retained comparison inputs. They do not authenticate
an owner or select a predecessor; the store authenticates the registered evidence.
"""

import json
from dataclasses import dataclass
from typing import Literal

from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateContext
from trade_plan_monitor.ai.source_candidate_models import (
    CandidateBinding,
    PrefixAssuranceRef,
    SourceCandidateAssurance,
)
from trade_plan_monitor.ai.source_change_assurance import _assess_bound_source_changes
from trade_plan_monitor.ai.source_change_composition import compose_source_change_assurance
from trade_plan_monitor.ai.source_derivation_replay import verify_update_derivation
from trade_plan_monitor.ai.source_normalization import (
    capture_normalization,
    validate_policy_preservation,
)
from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Schema10Item,
    _nested_documents,
    content_bytes,
)
from trade_plan_monitor.domain.daily_hash import canonical


@dataclass(frozen=True)
class UpdateDerivationCheckpoint:
    """Original item bytes and input hash retained independently before replay.

    predecessor_bytes pins the complete immediate prior item, including reviewed
    human content. It grants neither automatic provenance to inherited fields nor
    authentication to a supplied checkpoint.
    """

    preparation_id: str
    item_index: int
    item_bytes: bytes
    input_evidence_hash: str
    predecessor_bytes: bytes


@dataclass(frozen=True)
class UpdateDerivationVerification:
    """Semantic correspondence and retained review blockers, never an assurance."""

    preparation_id: str
    item_index: int
    attempt_id: str
    input_evidence_key: str
    review_issues: tuple[str, ...]
    semantic_verified: Literal[True] = True


def verify_schema10_update_derivation(
    item: Schema10Item,
    evidence: PreparationInputEvidence,
    predecessor: Schema10Item,
    *,
    checkpoint: UpdateDerivationCheckpoint,
) -> UpdateDerivationVerification:
    """Replay the exact observed v2 protocol against the pinned immediate prior item.

    The wrapper candidate hash supplies the extraction context base. The internal
    review builder separately uses the prior mapping evidence hash; neither hash
    can replace the other. Optional trace/coverage absence remains absent, as in
    the v2 producer. Review blockers remain visible without implying COMPLETE.
    """
    if (
        type(item) is not Schema10Item
        or type(predecessor) is not Schema10Item
        or type(evidence) is not PreparationInputEvidence
        or type(checkpoint) is not UpdateDerivationCheckpoint
    ):
        raise ValueError("exact typed update replay inputs are required")
    if (
        type(checkpoint.item_index) is not int
        or not 1 <= checkpoint.item_index <= 255
        or type(checkpoint.item_bytes) is not bytes
        or type(checkpoint.predecessor_bytes) is not bytes
    ):
        raise ValueError("invalid update checkpoint location or bytes")
    current_bytes, prior_bytes = content_bytes(item), content_bytes(predecessor)
    if current_bytes != checkpoint.item_bytes or prior_bytes != checkpoint.predecessor_bytes:
        raise ValueError("update or predecessor differs from independently captured checkpoint")
    item = Schema10Item.model_validate_json(current_bytes)
    predecessor = Schema10Item.model_validate_json(prior_bytes)
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    _nested_documents(evidence)
    if (evidence.preparation_id, evidence.item_index, evidence.evidence_hash) != (
        checkpoint.preparation_id,
        checkpoint.item_index,
        checkpoint.input_evidence_hash,
    ):
        raise ValueError("immutable update input differs from checkpoint")
    candidate = item.candidate
    if (
        item.independent
        or candidate.payload_kind != "MATERIALIZED_UPDATE"
        or item.base_hash != predecessor.candidate.candidate_hash
    ):
        raise ValueError("replay requires dependent MATERIALIZED_UPDATE with exact prior base")
    if (evidence.source_binding_hash, evidence.candidate_hash, evidence.candidate_json) != (
        item.source.binding_hash,
        candidate.candidate_hash,
        candidate.payload_json,
    ):
        raise ValueError("original observed input differs from current update candidate")
    if (
        not item.attempts
        or item.attempts[-1].attempt_id != evidence.attempt_id
        or item.attempts[-1].status != "SUCCEEDED"
    ):
        raise ValueError("update input is not the current successful attempt")
    inputs, source = evidence.inputs, item.source
    derivation = inputs.derivation
    if (
        inputs.source_hash != source.source_hash
        or inputs.source_binding_hash != source.binding_hash
        or derivation is None
        or derivation.kind != "PREDECESSOR_PATCH"
        or tuple(row.phase for row in derivation.stages)
        != ("DELTA_EXPANDED", "SOURCE_NORMALIZED", "MATERIALIZED")
    ):
        raise ValueError("update input lacks the complete observed PREDECESSOR_PATCH protocol")
    if inputs.derivation_issues:
        raise ValueError("retained update derivation blockers remain blocking")
    # Exact typed context fields are produced by the existing context builder.
    context = context_from_review(predecessor.mapping, predecessor.candidate.candidate_hash)
    if type(context) is not BuySuspensionPlanUpdateContext:
        raise ValueError("exact Schema10 predecessor context required")
    result = candidate.decoded_payload()
    extraction = result.extraction
    if str(extraction.request_id) != evidence.attempt_id:
        raise ValueError("update result request differs from current successful attempt")
    output = verify_update_derivation(derivation, source, context, extraction.output)
    # v2 legitimately captures identical DELTA_EXPANDED and SOURCE_NORMALIZED outputs.
    # Replay the whole typed result/review, including changes and original bindings.
    replayed = materialize_extraction(predecessor.mapping, context.base_hash, source, extraction)
    if (
        replayed.extraction.derivation_issues
        or canonical_json(replayed) != canonical_json(result)
        or replayed.review != item.mapping
    ):
        raise ValueError("update result differs from complete replayed materialization/review")
    expected_validation = "UNRESOLVED" if replayed.review.issues else "VALID"
    if candidate.issues != replayed.review.issues or candidate.validation != expected_validation:
        raise ValueError("update wrapper blockers differ from complete replayed review")
    # Unlike v13 initial extraction, v2 does not produce normalization/initial_coverage.
    # If retained, a trace must still describe the actual original draft and output.
    if inputs.normalization is not None:
        before = validate_policy_preservation(inputs.normalization, output.draft, source.text)
        raw_draft = json.loads(derivation.raw_json)["draft"]
        trace = capture_normalization(raw_draft, output.draft.model_dump(mode="json"), source.text)
        if canonical(before) != canonical(raw_draft) or trace != inputs.normalization:
            raise ValueError("update normalization differs from actual deterministic replay")
    if inputs.initial_coverage is not None:
        raise ValueError("v2 producer has no initial coverage capture")
    return UpdateDerivationVerification(
        evidence.preparation_id,
        evidence.item_index,
        evidence.attempt_id,
        evidence.evidence_key,
        replayed.review.issues,
    )


def _regenerate_update_assurance(
    item: Schema10Item,
    evidence: PreparationInputEvidence,
    predecessor: Schema10Item,
    *,
    checkpoint: UpdateDerivationCheckpoint,
    verified_parent: SourceCandidateAssurance,
) -> SourceCandidateAssurance:
    """Rebuild native v2 ownership after replaying the original registered input."""
    verify_schema10_update_derivation(item, evidence, predecessor, checkpoint=checkpoint)
    item = Schema10Item.model_validate_json(checkpoint.item_bytes)
    predecessor = Schema10Item.model_validate_json(checkpoint.predecessor_bytes)
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    materialized = item.candidate.decoded_payload()
    candidate_hash = item.candidate.candidate_hash
    binding = CandidateBinding(
        preparation_id=evidence.preparation_id,
        item_index=evidence.item_index,
        source_id=item.source.source_id,
        source_revision=item.source_revision,
        source_binding_hash=item.source.binding_hash,
        candidate_revision=item.candidate_revision,
        candidate_hash=candidate_hash,
        review_evidence_hash=item.mapping.evidence_hash,
        attempt_id=evidence.attempt_id,
        inputs_hash=evidence.inputs.evidence_hash,
        independent=item.independent,
    )
    context = context_from_review(predecessor.mapping, predecessor.candidate.candidate_hash)
    prefix = (*verified_parent.prefix, PrefixAssuranceRef(
        binding=verified_parent.binding, assurance_hash=verified_parent.evidence_hash,
    ))
    assessment = _assess_bound_source_changes(
        item.source, materialized.extraction.output, materialized, evidence.inputs,
        context=context, base_review=predecessor.mapping, verified_parent=verified_parent,
        binding=binding, candidate_hash=candidate_hash,
    )
    return compose_source_change_assurance(
        item.source, materialized.review, assessment, base_review=predecessor.mapping,
        verified_parent=verified_parent, binding=binding, prefix=prefix,
    )
