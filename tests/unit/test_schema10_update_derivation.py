"""Offline synthetic v2 retained-byte replay; no owner or ACTUAL admission."""

import json
import socket
from dataclasses import replace
from datetime import date
from hashlib import sha256
from uuid import UUID

import pytest
from sqlalchemy.engine import Engine
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_schema10_initial_derivation import _case as initial_case

from trade_plan_monitor.ai.daily_review import DailyFieldBinding, DailySupplement
from trade_plan_monitor.ai.openai_compatible import OpenAICompatibleProvider
from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionResult
from trade_plan_monitor.ai.source_coverage_models import CoverageIssue
from trade_plan_monitor.ai.source_derivation import DerivationStage, SourceDerivationEvidence
from trade_plan_monitor.ai.source_derivation_replay import expand_update_with_evidence
from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_models import CollectionPreparationAttempt
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Schema10Candidate,
    Schema10Item,
    content_bytes,
)
from trade_plan_monitor.backtest.schema10_update_derivation import (
    UpdateDerivationCheckpoint,
    verify_schema10_update_derivation,
)
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.state.source_coverage_values import CoverageInputs

REQUEST = UUID(int=201)
PROVIDER = UUID(int=202)


def _fields(value, *excluded):
    return {name: getattr(value, name) for name in type(value).model_fields if name not in excluded}


def _checkpoint(item, evidence, prior):
    return UpdateDerivationCheckpoint(
        evidence.preparation_id,
        evidence.item_index,
        content_bytes(item),
        evidence.evidence_hash,
        content_bytes(prior),
    )


def _input(item, inputs):
    return PreparationInputEvidence.build(
        preparation_id="synthetic-v2-replay",
        item_index=1,
        attempt_id=item.attempts[-1].attempt_id,
        source_binding_hash=item.source.binding_hash,
        candidate_hash=item.candidate.candidate_hash,
        candidate_json=item.candidate.payload_json,
        inputs=inputs,
        created_at=item.attempts[-1].finished_at,
    )


def _resign_input(evidence, **changes):
    inputs = CoverageInputs.build(**(_fields(evidence.inputs, "evidence_hash") | changes))
    return PreparationInputEvidence.build(
        **(_fields(evidence, "evidence_hash", "evidence_key") | {"inputs": inputs})
    )


def _resign_derivation(evidence, **changes):
    return _resign_input(
        evidence,
        derivation=SourceDerivationEvidence.build(
            **(
                _fields(evidence.inputs.derivation, "evidence_hash", "raw_hash", "context_hash")
                | changes
            )
        ),
    )


def _case(*, legacy=False, warning=False, prior_human=False, modify=False):
    prior, original, _ = initial_case()
    if prior_human:
        bound = next(
            row for row in prior.mapping.bindings if row.path == "ordinary_rules[0].quantity"
        )
        supplement = DailySupplement(
            supplement_id="synthetic-original-human-quantity",
            candidate_content_hash=bound.candidate_content_hash,
            path=bound.original_path,
            value=bound.binding.value,
            reason="Original synthetic human evidence retained without an invented source quote",
        )
        human_bound = bound.model_copy(
            update=dict(
                binding=DailyFieldBinding(
                    path=bound.original_path,
                    value=bound.binding.value,
                    origin="HUMAN_SUPPLEMENT",
                    unit=bound.binding.unit,
                    clause_ids=(),
                    supplement_id=supplement.supplement_id,
                ),
                clauses=(),
                supplement=supplement,
            )
        )
        review = prior.mapping.model_copy(
            update={
                "bindings": tuple(
                    human_bound if row.path == bound.path else row for row in prior.mapping.bindings
                )
            }
        )
        candidate = Schema10Candidate.model_validate(
            prior.candidate.model_dump(mode="python")
            | dict(
                payload_kind="HUMAN_REVIEW",
                payload_json=canonical_json(review),
                evidence_hash=review.evidence_hash,
            )
        )
        prior = Schema10Item.model_validate(
            prior.model_dump(mode="python") | {"candidate": candidate, "mapping": review}
        )
    source = prior.source.model_copy(
        update={"source_id": "synthetic-v2-current", "effective_trade_date": date(2026, 10, 9)}
    )
    raw = json.loads(original.inputs.derivation.stages[0].output_json)
    raw.pop("contract_version")
    if modify:
        draft = prior.mapping.draft.model_copy(
            update={"position": prior.mapping.draft.position.model_copy(update={"max_qty": 500})}
        )
        text, mapping = source_mapping(draft)
        source = source.model_copy(update={"text": text})
        raw.update(
            draft=draft.model_dump(mode="json"),
            clauses=[row.model_dump(mode="json") for row in mapping.clauses],
            bindings=[row.model_dump(mode="json") for row in mapping.bindings],
        )
    raw.update(
        schema_version="monitor-loop-update-extraction-v2",
        scope="EXPLICIT_CHANGES",
        scope_clause_ids=[],
        retain_unmentioned=True,
        operations=[],
        inheritance_mode="PREDECESSOR_PATCH",
        assumptions=[],
        warnings=[],
    )
    if modify:
        raw["operations"] = [
            dict(
                target="position",
                action="MODIFY",
                rule_id=None,
                clause_ids=next(
                    row["clause_ids"]
                    for row in raw["bindings"]
                    if row["path"] == "position.max_qty"
                ),
                intent="ASSERTED",
                rationale="Exact new source max_qty declaration",
            )
        ]
    if legacy:
        raw.pop("inheritance_mode")
        raw["scope_clause_ids"] = [raw["clauses"][0]["clause_id"]]
        raw["operations"] = [
            dict(
                target="metadata",
                action="RETAIN",
                rule_id=None,
                clause_ids=[raw["clauses"][0]["clause_id"]],
            )
        ]
    if warning:
        raw["warnings"] = [dict(path="draft", message="Synthetic review required", material=True)]
    document = json.dumps(raw, ensure_ascii=False, indent=1).replace("\n", "\r\n") + "\r\n"
    context = context_from_review(prior.mapping, prior.candidate.candidate_hash)
    output, derivation = expand_update_with_evidence(document, source, context)
    evidence_hash = sha256(
        canonical_json(
            dict(
                domain="monitor-loop-update-evidence-v2",
                source_binding_hash=source.binding_hash,
                context=context,
                output=output,
            )
        ).encode()
    ).hexdigest()
    extraction = BuySuspensionPlanUpdateExtractionResult(
        request_id=REQUEST,
        provider_id=PROVIDER,
        model="synthetic-only",
        source_text_sha256=source.source_hash,
        source_id=source.source_id,
        source_binding_hash=source.binding_hash,
        base_hash=context.base_hash,
        authored_at=source.authored_at,
        available_at=source.available_at,
        effective_trade_date=source.effective_trade_date,
        output=output,
        evidence_hash=evidence_hash,
        usage=None,
        source_derivation=derivation,
    )
    materialized = materialize_extraction(prior.mapping, context.base_hash, source, extraction)
    candidate = Schema10Candidate(
        schema_version="schema10-preparation-candidate-v1",
        payload_kind="MATERIALIZED_UPDATE",
        payload_json=canonical_json(materialized),
        validation="UNRESOLVED" if materialized.review.issues else "VALID",
        evidence_hash=materialized.review.evidence_hash,
        issues=materialized.review.issues,
        source_revision=1,
        source_hash=source.binding_hash,
        base_hash=context.base_hash,
    )
    attempt = CollectionPreparationAttempt(
        attempt_id=str(REQUEST),
        source_revision=1,
        source_hash=source.binding_hash,
        base_hash=context.base_hash,
        status="SUCCEEDED",
        started_at="2026-11-19T10:00:00+08:00",
        finished_at="2026-11-19T10:00:01+08:00",
    )
    item = Schema10Item(
        source=source,
        source_revision=1,
        candidate_revision=1,
        candidate=candidate,
        mapping=materialized.review,
        base_hash=context.base_hash,
        independent=False,
        attempts=(attempt,),
    )
    inputs = CoverageInputs.build(
        source_hash=source.source_hash,
        source_binding_hash=source.binding_hash,
        derivation=materialized.extraction.source_derivation,
    )
    evidence = _input(item, inputs)
    return item, evidence, prior, _checkpoint(item, evidence, prior)


def _verify(item, evidence, prior, checkpoint=None):
    return verify_schema10_update_derivation(
        item, evidence, prior, checkpoint=checkpoint or _checkpoint(item, evidence, prior)
    )


def _replace_result(item, evidence, **changes):
    payload = item.candidate.decoded_payload()
    extraction = payload.extraction.model_copy(update=changes)
    payload = payload.model_copy(update={"extraction": extraction})
    candidate = Schema10Candidate.model_validate(
        item.candidate.model_dump(mode="python") | {"payload_json": canonical_json(payload)}
    )
    item = Schema10Item.model_validate(item.model_dump(mode="python") | {"candidate": candidate})
    return item, _input(item, evidence.inputs)


@pytest.mark.parametrize(
    "options", [{}, {"legacy": True}, {"warning": True}, {"prior_human": True}, {"modify": True}]
)
def test_full_production_replay_retains_bytes_and_review_blockers(options):
    item, evidence, prior, checkpoint = _case(**options)
    item = Schema10Item.model_validate_json(content_bytes(item))
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    outcome = _verify(item, evidence, prior, checkpoint)
    assert outcome.semantic_verified and outcome.attempt_id == str(REQUEST)
    assert outcome.review_issues == item.mapping.issues
    assert b"\r\n" in evidence.inputs.derivation.raw_json.encode()
    assert evidence.inputs.normalization is None and evidence.inputs.initial_coverage is None
    stages = evidence.inputs.derivation.stages
    assert len(stages) == 3 and stages[0].output_json == stages[1].output_json
    assert not hasattr(outcome, "authority_granted") and not hasattr(outcome, "coverage_complete")
    if options.get("warning"):
        assert "UPDATE_ASSUMPTIONS_REQUIRE_REVIEW" in outcome.review_issues
    if options.get("prior_human"):
        assert prior.candidate.payload_kind == "HUMAN_REVIEW"
        inherited = next(row for row in item.mapping.bindings if row.supplement is not None)
        assert inherited == next(
            row for row in prior.mapping.bindings if row.path == inherited.path
        )
        context = json.loads(evidence.inputs.derivation.context_json)
        assert not any(row["path"] == inherited.path for row in context["evidence"])
    if options.get("modify"):
        assert item.mapping.draft.position.max_qty == 500
        assert item.mapping.changes and item.mapping.changes[0].target == "position"


@pytest.mark.parametrize("change", ["raw", "stage0", "stage1", "stage2", "context"])
def test_self_consistently_rehashed_alterations_cannot_replace_exact_replay(change):
    item, evidence, prior, _ = _case()
    derivation = evidence.inputs.derivation
    if change == "raw":
        value = json.loads(derivation.raw_json)
        value["warnings"] = [dict(path="draft", message="Substitution", material=False)]
        evidence = _resign_derivation(evidence, raw_json=canonical(value))
    elif change == "context":
        value = json.loads(derivation.context_json)
        value["snapshot"]["name"] = "Substitution"
        evidence = _resign_derivation(evidence, context_json=canonical(value))
    else:
        index = int(change[-1])
        stages = list(derivation.stages)
        value = json.loads(stages[index].output_json)
        value["draft"]["name"] = "Substitution"
        stages[index] = DerivationStage.build(
            phase=stages[index].phase, output_json=canonical(value)
        )
        evidence = _resign_derivation(evidence, stages=tuple(stages))
    assert PreparationInputEvidence.model_validate_json(canonical_json(evidence)) == evidence
    with pytest.raises(ValueError):
        _verify(item, evidence, prior)


def test_immutable_original_hash_rejects_fully_rehashed_substituted_capture():
    item, evidence, prior, checkpoint = _case()
    evidence = _resign_derivation(
        evidence, raw_json=canonical(json.loads(evidence.inputs.derivation.raw_json))
    )
    with pytest.raises(ValueError, match="immutable update input"):
        _verify(item, evidence, prior, checkpoint)


@pytest.mark.parametrize("which", ["current", "prior"])
def test_independent_item_byte_pins_reject_self_consistent_item_replacement(which):
    item, evidence, prior, checkpoint = _case()
    target = item if which == "current" else prior
    changed = Schema10Item.model_validate(
        target.model_dump(mode="python") | {"candidate_revision": target.candidate_revision + 1}
    )
    if which == "current":
        item = changed
    else:
        prior = changed
    with pytest.raises(ValueError, match="independently captured checkpoint"):
        _verify(item, evidence, prior, checkpoint)


@pytest.mark.parametrize("count", [1, 2])
def test_complete_three_stages_required(count):
    item, evidence, prior, _ = _case()
    evidence = _resign_derivation(evidence, stages=evidence.inputs.derivation.stages[:count])
    with pytest.raises(ValueError, match="complete observed"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize(
    "field,value",
    [("candidate_hash", "2" * 64), ("candidate_json", "{}"), ("attempt_id", str(UUID(int=999)))],
)
def test_exact_original_candidate_and_attempt_identities(field, value):
    item, evidence, prior, _ = _case()
    evidence = PreparationInputEvidence.build(
        **(_fields(evidence, "evidence_hash", "evidence_key") | {field: value})
    )
    with pytest.raises(ValueError, match="current update candidate|successful attempt"):
        _verify(item, evidence, prior)


def test_request_id_cannot_replace_the_attempt():
    item, evidence, prior, _ = _case()
    item, evidence = _replace_result(item, evidence, request_id=UUID(int=999))
    with pytest.raises(ValueError, match="request differs"):
        _verify(item, evidence, prior)


def test_wrapper_candidate_hash_is_distinct_from_review_semantic_hash():
    item, evidence, prior, _ = _case()
    context = json.loads(evidence.inputs.derivation.context_json)
    assert context["base_hash"] == prior.candidate.candidate_hash != prior.mapping.evidence_hash
    context["base_hash"] = prior.mapping.evidence_hash
    evidence = _resign_derivation(
        evidence, context_json=canonical(context), base_hash=prior.mapping.evidence_hash
    )
    with pytest.raises(ValueError, match="binding"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("code", ["SOURCE_NORMALIZATION_LOSS", "SOURCE_COVERAGE_LIMIT_EXCEEDED"])
def test_retained_derivation_blockers_remain_blocking(code):
    item, evidence, prior, _ = _case()
    evidence = _resign_input(
        evidence,
        derivation_issues=(CoverageIssue(code=code, path="source", message="Retained blocker"),),
    )
    with pytest.raises(ValueError, match="blockers remain blocking"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("index", [True, -1, 0, 256, 511])
def test_update_consumer_index_is_strict_and_bounded(index):
    item, evidence, prior, checkpoint = _case()
    with pytest.raises(ValueError, match="checkpoint location"):
        _verify(item, evidence, prior, replace(checkpoint, item_index=index))


@pytest.mark.parametrize("shape", ["nodes", "depth"])
def test_each_retained_document_has_independent_shape_budget(shape):
    item, evidence, prior, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    nested = [0] * 10_000 if shape == "nodes" else 0
    if shape == "depth":
        for _ in range(64):
            nested = [nested]
    raw["unexpected"] = nested
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    with pytest.raises(ValueError, match="node/depth"):
        _verify(item, evidence, prior)


def test_pure_replay_does_not_access_provider_network_or_database(monkeypatch):
    item, evidence, prior, checkpoint = _case()

    def forbidden(*args, **kwargs):
        raise AssertionError("provider/network/database access")

    monkeypatch.setattr(OpenAICompatibleProvider, "extract_plan", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    assert _verify(item, evidence, prior, checkpoint).semantic_verified


@pytest.mark.parametrize("field,value", [("issues", ()), ("validation", "VALID")])
def test_replayed_review_blockers_cannot_be_greenwashed_by_wrapper(field, value):
    item, evidence, prior, _ = _case(warning=True)
    candidate = Schema10Candidate.model_validate(
        item.candidate.model_dump(mode="python") | {field: value}
    )
    item = Schema10Item.model_validate(item.model_dump(mode="python") | {"candidate": candidate})
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="wrapper blockers"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("field", ["bindings", "changes", "issues"])
def test_matching_wrapper_and_result_cannot_substitute_complete_replayed_review(field):
    item, evidence, prior, _ = _case()
    review = item.mapping.model_dump(mode="json")
    if field == "bindings":
        review["bindings"][0]["clauses"][0]["reason"] = "Substituted original review"
    elif field == "changes":
        review["changes"] = [
            dict(
                target="metadata", action="RETAIN", rule_id=None, before={}, after={}, clause_ids=[]
            )
        ]
    else:
        review["issues"] = ["Substituted review blocker"]
    review = type(item.mapping).model_validate_json(canonical(review))
    payload = item.candidate.decoded_payload().model_copy(update={"review": review})
    candidate = Schema10Candidate.model_validate(
        item.candidate.model_dump(mode="python")
        | dict(
            payload_json=canonical_json(payload),
            evidence_hash=review.evidence_hash,
            issues=review.issues,
            validation="UNRESOLVED" if review.issues else "VALID",
        )
    )
    item = Schema10Item.model_validate(
        item.model_dump(mode="python") | {"candidate": candidate, "mapping": review}
    )
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="result differs"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("field", ["warnings", "assumptions", "operations", "bindings", "clauses"])
def test_matching_stage_and_nested_result_cannot_replace_complete_observed_output(field):
    item, evidence, prior, _ = _case()
    output = item.candidate.decoded_payload().extraction.output.model_dump(mode="json")
    if field in {"warnings", "assumptions"}:
        output[field] = [dict(path="draft", message="Substitution", material=False)]
    elif field == "operations":
        output[field] = [
            dict(
                target="metadata",
                action="RETAIN",
                rule_id=None,
                clause_ids=[output["clauses"][0]["clause_id"]],
                intent="ASSERTED",
                rationale="Retain",
            )
        ]
    elif field == "bindings":
        output[field] = []
    else:
        output[field][0]["reason"] = "Substitution"
    output = type(item.candidate.decoded_payload().extraction.output).model_validate_json(
        canonical(output)
    )
    stages = evidence.inputs.derivation.stages
    evidence = _resign_derivation(
        evidence,
        stages=(
            stages[0],
            DerivationStage.build(phase="SOURCE_NORMALIZED", output_json=canonical_json(output)),
            stages[2],
        ),
    )
    item, evidence = _replace_result(item, evidence, output=output)
    with pytest.raises(ValueError):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("protocol", ["monitor-loop-update-extraction-v1", "plan-extract-v12"])
def test_legacy_protocol_cannot_enter_exact_v2_replay(protocol):
    item, evidence, prior, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    raw["schema_version"] = protocol
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    with pytest.raises(ValueError):
        _verify(item, evidence, prior)


def test_current_human_review_cannot_enter_automatic_update_replay():
    item, evidence, prior, _ = _case()
    candidate = Schema10Candidate.model_validate(
        item.candidate.model_dump(mode="python")
        | dict(payload_kind="HUMAN_REVIEW", payload_json=canonical_json(item.mapping))
    )
    item = Schema10Item.model_validate(item.model_dump(mode="python") | {"candidate": candidate})
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="dependent MATERIALIZED_UPDATE"):
        _verify(item, evidence, prior)


def test_current_human_binding_cannot_be_alleged_as_observed_automatic_evidence():
    item, evidence, prior, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    raw["bindings"][0].update(origin="HUMAN_SUPPLEMENT", clause_ids=[], supplement_id="forged")
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    with pytest.raises(ValueError):
        _verify(item, evidence, prior)


def test_missing_retained_protocol_is_not_reconstructed_from_result():
    item, evidence, prior, _ = _case()
    evidence = _resign_input(evidence, derivation=None)
    with pytest.raises(ValueError, match="complete observed"):
        _verify(item, evidence, prior)


def test_mutable_inherited_binding_cannot_escape_original_byte_pin():
    item, evidence, prior, checkpoint = _case()
    binding = next(row for row in prior.mapping.bindings if isinstance(row.binding.value, list))
    binding.binding.value.append("Substitution")
    with pytest.raises(ValueError):
        _verify(item, evidence, prior, checkpoint)


def test_optional_normalization_is_validated_against_actual_original_raw_draft():
    from trade_plan_monitor.ai.source_normalization import capture_normalization

    item, evidence, prior, _ = _case()
    output = item.candidate.decoded_payload().extraction.output
    raw = json.loads(evidence.inputs.derivation.raw_json)
    trace = capture_normalization(
        raw["draft"], output.draft.model_dump(mode="json"), item.source.text
    )
    evidence = _resign_input(evidence, normalization=trace)
    assert _verify(item, evidence, prior).semantic_verified
    raw["draft"]["name"] = "Changed display preimage"
    trace = capture_normalization(
        raw["draft"], output.draft.model_dump(mode="json"), item.source.text
    )
    evidence = _resign_input(evidence, normalization=trace)
    with pytest.raises(ValueError, match="normalization differs"):
        _verify(item, evidence, prior)


def test_original_capture_has_independent_fixed_bytes_and_identity_pins():
    item, evidence, prior, checkpoint = _case()
    assert sha256(content_bytes(item)).hexdigest() == (
        "c07fc5d315a1404afe766e38ee19077f21efb9ac770d5e70159d263cb48951ae"
    )
    assert sha256(content_bytes(prior)).hexdigest() == (
        "6f266f6117e2b443d4ce6e1ab6032651a80b31c34a9438f3864b64440cc420e2"
    )
    assert evidence.evidence_hash == (
        "6ac0e9ef9b111bfdaa2c7c603d0e76a00da541a5f1ea6c23e09a96258eb9cd28"
    )
    assert sha256(evidence.inputs.derivation.raw_json.encode()).hexdigest() == (
        "c32a6a4b0360cb7c42994365eddd9d1d812a7e53e68048c313201ee2f954946a"
    )
    assert item.candidate.candidate_hash == (
        "9474af176ea993ab99d5cf89b83cb75e8a01dd0c171f51dd381d3026f4ddfcff"
    )
    assert prior.candidate.candidate_hash == (
        "c670a1afc99abf2864c753435800ac1fce3bbd6a6da5cc284accfff6bc1ff878"
    )
    assert prior.mapping.evidence_hash == (
        "1d7733870ea1dac05d477dc0c1614348a7f3647dc84b611ecebc39cec48445e5"
    )
    assert _verify(item, evidence, prior, checkpoint).input_evidence_key == (
        "4aea324a619941e8828fa4456558da19564506f997f752f1b29543cb9bda5eb5"
    )


@pytest.mark.parametrize("field", ["draft", "origins", "changes"])
def test_rehashed_materialization_must_preserve_full_draft_changes_and_origins(field):
    item, evidence, prior, _ = _case()
    stages = list(evidence.inputs.derivation.stages)
    value = json.loads(stages[2].output_json)
    if field == "draft":
        value["draft"]["buy_suspension"]["condition"]["price_fen"] += 1
    elif field == "origins":
        value["origins"][0]["original_path"] = "ordinary_rules[999].quantity"
    else:
        value["changes"] = [
            dict(
                target="metadata", action="RETAIN", rule_id=None, before={}, after={}, clause_ids=[]
            )
        ]
    stages[2] = DerivationStage.build(phase="MATERIALIZED", output_json=canonical(value))
    evidence = _resign_derivation(evidence, stages=tuple(stages))
    with pytest.raises(ValueError, match="stage differs"):
        _verify(item, evidence, prior)


@pytest.mark.parametrize("field", ["available_at", "evidence"])
def test_rehashed_context_cannot_substitute_predecessor_timeline_or_original_evidence(field):
    item, evidence, prior, _ = _case()
    context = json.loads(evidence.inputs.derivation.context_json)
    if field == "available_at":
        context[field] = "2026-09-30T09:31:00+08:00"
    else:
        context[field][0]["excerpt"] = "Forged predecessor excerpt"
        context[field][0]["end"] = context[field][0]["start"] + len(context[field][0]["excerpt"])
    evidence = _resign_derivation(evidence, context_json=canonical(context))
    with pytest.raises(ValueError, match="binding"):
        _verify(item, evidence, prior)


def test_failed_current_attempt_cannot_be_used_as_successful_observed_capture():
    item, evidence, prior, _ = _case()
    attempt = item.attempts[-1].model_copy(update={"status": "FAILED", "error_code": "SYNTHETIC"})
    item = Schema10Item.model_validate(item.model_dump(mode="python") | {"attempts": (attempt,)})
    with pytest.raises(ValueError, match="successful attempt"):
        _verify(item, evidence, prior)


def test_unresolved_predecessor_cannot_become_a_valid_comparison_context():
    item, evidence, prior, _ = _case()
    mapping = prior.mapping.model_copy(update={"issues": ("Unresolved original mapping",)})
    candidate = Schema10Candidate.model_validate(
        prior.candidate.model_dump(mode="python")
        | dict(
            payload_kind="HUMAN_REVIEW",
            payload_json=canonical_json(mapping),
            evidence_hash=mapping.evidence_hash,
            issues=mapping.issues,
            validation="UNRESOLVED",
        )
    )
    prior = Schema10Item.model_validate(
        prior.model_dump(mode="python") | {"candidate": candidate, "mapping": mapping}
    )
    # Re-pin the dependent wrapper identity without treating the predecessor issue as approval.
    extraction = item.candidate.decoded_payload().extraction.model_copy(
        update={"base_hash": candidate.candidate_hash}
    )
    payload = item.candidate.decoded_payload().model_copy(update={"extraction": extraction})
    current = Schema10Candidate.model_validate(
        item.candidate.model_dump(mode="python")
        | dict(base_hash=candidate.candidate_hash, payload_json=canonical_json(payload))
    )
    attempts = (item.attempts[-1].model_copy(update={"base_hash": candidate.candidate_hash}),)
    item = Schema10Item.model_validate(
        item.model_dump(mode="python")
        | dict(candidate=current, base_hash=candidate.candidate_hash, attempts=attempts)
    )
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="unresolved predecessor"):
        _verify(item, evidence, prior)
