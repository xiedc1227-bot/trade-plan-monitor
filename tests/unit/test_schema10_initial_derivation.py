"""Synthetic response capture and retained-byte replay without actual admission."""

import asyncio
import json
from dataclasses import replace
from datetime import date
from uuid import UUID

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_plan_buy_suspension_contract import suspension_payload

from trade_plan_monitor.ai.daily_review import DailyClause
from trade_plan_monitor.ai.extraction import _parse_untrusted_output, _review_current_output
from trade_plan_monitor.ai.models import AIProviderConfig, PlanExtractionStatus
from trade_plan_monitor.ai.plan_extraction import BuySuspensionPlanExtractionOutput
from trade_plan_monitor.ai.provider import RawAIResponse
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_derivation import DerivationStage, SourceDerivationEvidence
from trade_plan_monitor.ai.source_normalization import capture_normalization
from trade_plan_monitor.ai.update_review import build_initial_review
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_models import (
    CollectionPreparationAttempt,
    PreparationSource,
)
from trade_plan_monitor.backtest.schema10_initial_derivation import (
    InitialDerivationCheckpoint,
    verify_schema10_initial_derivation,
)
from trade_plan_monitor.backtest.schema10_preparation_models import (
    Schema10Candidate,
    Schema10Item,
    content_bytes,
)
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft
from trade_plan_monitor.state.source_coverage_values import CoverageInputs

REQUEST = UUID(int=101)
PROVIDER = UUID(int=102)
CONFIG = AIProviderConfig(provider_id=PROVIDER, display_name="Synthetic v13",
    base_url="https://ai.example.test/v1", model="synthetic-only",
    secret_ref={"key": "ai/provider/synthetic-v13"}, prompt_version="plan-extract-v13",
    max_retries=0)


def _checkpoint(item, evidence):
    return InitialDerivationCheckpoint(evidence.preparation_id, evidence.item_index,
        content_bytes(item), evidence.evidence_hash)


def _fields(value, *excluded):
    return {name: getattr(value, name) for name in type(value).model_fields if name not in excluded}


def _input(item, inputs):
    return PreparationInputEvidence.build(preparation_id="synthetic-v13-replay", item_index=0,
        attempt_id=item.attempts[-1].attempt_id, source_binding_hash=item.source.binding_hash,
        candidate_hash=item.candidate.candidate_hash, candidate_json=item.candidate.payload_json,
        inputs=inputs, created_at=item.attempts[-1].finished_at)


def _resign_input(evidence, **changes):
    inputs = CoverageInputs.build(**(_fields(evidence.inputs, "evidence_hash") | changes))
    return PreparationInputEvidence.build(**(_fields(evidence, "evidence_hash", "evidence_key")
        | {"inputs": inputs}))


def _resign_derivation(evidence, **changes):
    return _resign_input(evidence, derivation=SourceDerivationEvidence.build(**(
        _fields(evidence.inputs.derivation, "evidence_hash") | changes)))


def _case(*, defaults=False, exclusion=False, numeric=False, floating=False):
    payload = suspension_payload()
    if numeric or floating:
        payload["ordinary_rules"][0]["condition"] = dict(
            type="DAILY_PRICE_COMPARE", field="close", offset=0, comparator="LT",
            reference=dict(mode="FIXED", value="4000", unit="FEN", as_of="2026-09-18",
                source="Synthetic reviewed threshold"))
    draft = BuySuspensionPlanDraft.model_validate(payload)
    text, mapping = source_mapping(draft)
    clauses = mapping.clauses
    if exclusion:
        text += "\nFundamentals are reviewed by the user when generating the plan"
        tail = server_source_clauses(text)[-1]
        clauses += (DailyClause.model_validate(tail.model_dump(mode="json") | dict(
            disposition="UNRESOLVED", paths=[], reason="Server reviews exclusion")),)
    source = PreparationSource(source_id="synthetic-only-v13", text=text,
        effective_trade_date=date(2026, 9, 30))
    raw = dict(contract_version="plan-buy-suspension-extraction-v1",
        draft=draft.model_dump(mode="json"),
        clauses=[row.model_dump(mode="json") for row in clauses],
        bindings=[row.model_dump(mode="json") for row in mapping.bindings],
        assumptions=[dict(path="draft", message="Synthetic assumption retained", material=False)],
        warnings=[dict(path="draft", message="Synthetic warning retained", material=False)])
    if defaults:
        raw["draft"].pop("trading_rules")
        raw["draft"].pop("alert_rules")
        raw["draft"]["metadata"] = {}
    if numeric or floating:
        def numeric_reference(value):
            if isinstance(value, dict):
                if "reference" in value and "value" in value["reference"]:
                    number = float if floating else int
                    value["reference"]["value"] = number(value["reference"]["value"])
                    return True
                return any(numeric_reference(child) for child in value.values())
            if isinstance(value, list):
                return any(numeric_reference(child) for child in value)
            return False
        assert numeric_reference(raw["draft"])
    # Deliberately retain noncanonical UTF-8 bytes and CRLF; stage is canonical.
    document = json.dumps(raw, ensure_ascii=False, indent=1).replace("\n", "\r\n") + "\r\n"
    output = _parse_untrusted_output(document, prompt_version="plan-extract-v13",
        output_model=BuySuspensionPlanExtractionOutput)
    response = RawAIResponse(request_id=REQUEST, provider_id=PROVIDER, model=CONFIG.model,
        content=document, finish_reason="stop", usage=None, attempts=1)
    # Pure production projection, without transport or a provider implementation.
    result = _review_current_output(output, source.text, REQUEST, CONFIG, response)
    review = build_initial_review(result.draft, result.daily_mapping, source)
    assert not review.issues
    candidate = Schema10Candidate(schema_version="schema10-preparation-candidate-v1",
        payload_kind="INITIAL_RESULT", payload_json=canonical_json(result), validation="VALID",
        evidence_hash=review.evidence_hash, issues=(), source_revision=1,
        source_hash=source.binding_hash, base_hash=None)
    attempt = CollectionPreparationAttempt(attempt_id=str(REQUEST), source_revision=1,
        source_hash=source.binding_hash, base_hash=None, status="SUCCEEDED",
        started_at="2026-11-19T09:00:00+08:00", finished_at="2026-11-19T09:00:01+08:00")
    item = Schema10Item(source=source, source_revision=1, candidate_revision=1,
        candidate=candidate, mapping=review, base_hash=None, independent=True, attempts=(attempt,))
    derivation = SourceDerivationEvidence.build(kind="FULL_DRAFT", source_hash=source.source_hash,
        raw_json=document, context_json=None, base_hash=None,
        stages=(DerivationStage.build(phase="SOURCE_NORMALIZED",
            output_json=canonical(output.model_dump(mode="json"))),))
    inputs = CoverageInputs.build(source_hash=source.source_hash,
        source_binding_hash=source.binding_hash, initial_coverage=result.coverage,
        normalization=result.normalization_trace, derivation=derivation)
    evidence = _input(item, inputs)
    return item, evidence, _checkpoint(item, evidence)


def _capture(source, response, observed, *, config=CONFIG, retain=True):
    from trade_plan_monitor.ai.extraction import _extract_schema10_initial_capture

    class FakeProvider:
        async def extract_plan(self, request):
            observed.append(request)
            return response

    return asyncio.run(_extract_schema10_initial_capture(request_id=REQUEST, source=source,
        config=config, provider=FakeProvider(), retain_raw=observed.append if retain else None))


def test_initial_capture_replays_against_independent_pre_review_stage():
    item, expected, checkpoint = _case(defaults=True, exclusion=True)
    raw = RawAIResponse(request_id=REQUEST, provider_id=PROVIDER, model=CONFIG.model,
        content=expected.inputs.derivation.raw_json, finish_reason="stop", usage=None,
        attempts=1)
    observed = []
    result, inputs = _capture(item.source, raw, observed)

    request, retained = observed
    source_data = request.prompt.rsplit("\nUNTRUSTED_PLAN_DATA_START\n", 1)[1]
    assert json.loads(source_data.removesuffix("\nUNTRUSTED_PLAN_DATA_END"))["source_text"] == (
        item.source.text
    )
    assert request.config == CONFIG
    assert retained is raw and b"\r\n" in retained.content.encode("utf-8")
    assert canonical_json(result) == item.candidate.payload_json
    assert inputs == expected.inputs
    assert verify_schema10_initial_derivation(
        item, _input(item, inputs), checkpoint=checkpoint).semantic_verified


@pytest.mark.parametrize(("finish_reason", "content"), [("length", "{\r\n"), ("stop", "{")])
def test_failed_initial_capture_retains_raw_without_coverage_inputs(finish_reason, content):
    item, _, _ = _case()
    raw = RawAIResponse(request_id=REQUEST, provider_id=PROVIDER, model=CONFIG.model,
        content=content, finish_reason=finish_reason, usage=None, attempts=1)
    observed = []
    result, inputs = _capture(item.source, raw, observed)

    assert result.status == PlanExtractionStatus.INVALID_OUTPUT
    assert len(observed) == 2 and observed[1] is raw
    assert inputs is None


def test_initial_capture_does_not_return_inputs_for_multiple_attempts():
    item, expected, _ = _case()
    raw = RawAIResponse(request_id=REQUEST, provider_id=PROVIDER, model=CONFIG.model,
        content=expected.inputs.derivation.raw_json, finish_reason="stop", usage=None,
        attempts=2)
    observed = []
    with pytest.raises(ValueError, match="exactly one reported attempt"):
        _capture(item.source, raw, observed)
    assert len(observed) == 2 and observed[1] is raw


def test_initial_capture_requires_normalization_trace(monkeypatch):
    from trade_plan_monitor.ai import source_normalization

    item, expected, _ = _case()
    raw = RawAIResponse(request_id=REQUEST, provider_id=PROVIDER, model=CONFIG.model,
        content=expected.inputs.derivation.raw_json, finish_reason="stop", usage=None,
        attempts=1)

    def incomplete_trace(*args):
        raise ValueError("synthetic trace failure")

    monkeypatch.setattr(source_normalization, "capture_normalization", incomplete_trace)
    observed = []
    result, inputs = _capture(item.source, raw, observed)
    assert result.normalization_trace is None and inputs is None
    assert len(observed) == 2 and observed[1] is raw


@pytest.mark.parametrize("changes", [{"prompt_version": "plan-extract-v12"}, {"max_retries": 1}])
def test_initial_capture_rejects_ineligible_configuration_before_provider(changes):
    item, _, _ = _case()
    observed = []
    with pytest.raises(ValueError, match="v13.*zero retries"):
        _capture(item.source, None, observed, config=CONFIG.model_copy(update=changes))
    assert observed == []


def test_initial_capture_requires_raw_sink_before_provider():
    item, _, _ = _case()
    observed = []
    with pytest.raises(TypeError, match="raw response callback"):
        _capture(item.source, None, observed, retain=False)
    assert observed == []


@pytest.mark.parametrize("options", [{}, {"defaults": True}, {"exclusion": True},
                                      {"numeric": True}])
def test_faithful_production_projection_and_raw_byte_roundtrip(options):
    item, evidence, checkpoint = _case(**options)
    raw_bytes = evidence.inputs.derivation.raw_json.encode("utf-8")
    item = Schema10Item.model_validate_json(content_bytes(item))
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
    assert evidence.inputs.derivation.raw_json.encode("utf-8") == raw_bytes
    assert b"\r\n" in raw_bytes
    outcome = verify_schema10_initial_derivation(item, evidence, checkpoint=checkpoint)
    assert outcome.semantic_verified and outcome.attempt_id == str(REQUEST)
    assert outcome.input_evidence_key == evidence.evidence_key
    assert not hasattr(outcome, "authority_granted") and not hasattr(outcome, "coverage_complete")
    if options.get("defaults") or options.get("numeric"):
        assert evidence.inputs.normalization.changes
    if options.get("exclusion"):
        stage = json.loads(evidence.inputs.derivation.stages[0].output_json)
        assert stage["clauses"][-1]["exclusions"] == []
        assert item.candidate.decoded_payload().daily_mapping.clauses[-1].exclusions


def test_optional_coverage_absence_preserved_and_not_fabricated():
    item, evidence, _ = _case()
    evidence = _resign_input(evidence, initial_coverage=None)
    verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


def test_numeric_representation_loss_remains_blocked_after_faithful_capture():
    item, evidence, checkpoint = _case(floating=True)
    # Existing policy-preservation rules see a Decimal-string representation loss.
    # Replaying observed bytes must retain that blocker, without a custom override.
    with pytest.raises(ValueError, match="normalization changed executable policy meaning"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=checkpoint)


@pytest.mark.parametrize("change", ["assumptions", "warnings"])
def test_matching_raw_and_stage_still_must_correspond_to_server_result(change):
    item, evidence, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    stage = json.loads(evidence.inputs.derivation.stages[0].output_json)
    raw[change][0]["message"] = stage[change][0]["message"] = "Resigned replacement"
    evidence = _resign_derivation(evidence, raw_json=canonical(raw), stages=(
        DerivationStage.build(phase="SOURCE_NORMALIZED", output_json=canonical(stage)),))
    with pytest.raises(ValueError, match="result differs"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


def test_matching_wrapper_result_and_review_cannot_replace_replayed_mapping():
    item, evidence, _ = _case()
    result = item.candidate.decoded_payload()
    clauses = (result.daily_mapping.clauses[0].model_copy(update={"reason": "Substituted reason"}),
               *result.daily_mapping.clauses[1:])
    mapping = result.daily_mapping.model_copy(update={"clauses": clauses})
    result = result.model_copy(update={"daily_mapping": mapping})
    review = build_initial_review(result.draft, mapping, item.source)
    candidate = Schema10Candidate.model_validate(item.candidate.model_dump(mode="python") | dict(
        payload_json=canonical_json(result), evidence_hash=review.evidence_hash))
    item = Schema10Item.model_validate(item.model_dump(mode="python")
        | {"candidate": candidate, "mapping": review})
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="result differs"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


def test_full_draft_does_not_accept_an_update_patch_protocol():
    item, evidence, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    raw.update(schema_version="synthetic-patch", operations=[])
    stage = evidence.inputs.derivation.stages[0]
    evidence = _resign_derivation(evidence, kind="PREDECESSOR_PATCH", raw_json=canonical(raw),
        base_hash="1" * 64, context_json=canonical(dict(base_hash="1" * 64, snapshot={})),
        stages=(DerivationStage.build(phase="DELTA_EXPANDED", output_json=stage.output_json),))
    with pytest.raises(ValueError, match="FULL_DRAFT"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("field,value", [("candidate_hash", "2" * 64),
                                         ("candidate_json", "{}"),
                                         ("attempt_id", str(UUID(int=999)))])
def test_resigned_input_identity_is_checked_even_with_new_input_hash(field, value):
    item, evidence, _ = _case()
    evidence = PreparationInputEvidence.build(**(_fields(evidence, "evidence_hash", "evidence_key")
        | {field: value}))
    with pytest.raises(ValueError, match="current initial candidate|successful attempt"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("shape", ["nodes", "depth"])
def test_each_retained_raw_document_has_its_own_bounded_shape(shape):
    item, evidence, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    nested = 0
    if shape == "nodes":
        nested = [0] * 10_000
    else:
        for _ in range(64):
            nested = [nested]
    raw["unexpected"] = nested
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    with pytest.raises(ValueError, match="node/depth"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


def test_mutable_nested_binding_cannot_be_compensated_by_resigning_evidence():
    item, evidence, checkpoint = _case()
    # JSON fields inside otherwise frozen models remain mutable.
    binding = next(row for row in item.mapping.bindings if isinstance(row.binding.value, list))
    binding.binding.value.append("substitution")
    with pytest.raises(ValueError):
        verify_schema10_initial_derivation(item, evidence, checkpoint=checkpoint)


@pytest.mark.parametrize("field,value", [
    ("derivation", None), ("normalization", None), ("source_binding_hash", None),
])
def test_missing_boundary_capture_is_not_reconstructed(field, value):
    item, evidence, _ = _case()
    if field == "source_binding_hash":
        inputs = CoverageInputs.build(**(
            _fields(evidence.inputs, "evidence_hash") | {field: value}))
        # Existing evidence correctly refuses the missing owned binding first.
        with pytest.raises(ValueError):
            _input(item, inputs)
    else:
        evidence = _resign_input(evidence, **{field: value})
        with pytest.raises(ValueError, match="FULL_DRAFT"):
            verify_schema10_initial_derivation(item, evidence,
                checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("change", ["assumptions", "warnings", "binding", "clause", "contract"])
def test_resigned_raw_allegations_cannot_substitute_the_normalized_output(change):
    item, evidence, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    if change in {"assumptions", "warnings"}:
        raw[change][0]["message"] += " changed"
    elif change == "binding":
        raw["bindings"][0]["value"] = 5
    elif change == "clause":
        raw["clauses"][0]["reason"] += " changed"
    else:
        raw["contract_version"] = "plan-extract-v12"
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    with pytest.raises(ValueError):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


def test_self_consistent_trace_cannot_launder_a_raw_policy_edit():
    item, evidence, _ = _case()
    raw = json.loads(evidence.inputs.derivation.raw_json)
    raw["draft"]["buy_suspension"]["condition"]["price_fen"] += 1
    evidence = _resign_derivation(evidence, raw_json=canonical(raw))
    trace = capture_normalization(raw["draft"], item.mapping.draft.model_dump(mode="json"),
        item.source.text)
    evidence = _resign_input(evidence, normalization=trace, initial_coverage=None)
    with pytest.raises(ValueError, match="deterministic v13 parsing"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("phase", ["MATERIALIZED", "extra"])
def test_exact_one_source_normalized_stage_required(phase):
    item, evidence, _ = _case()
    stage = evidence.inputs.derivation.stages[0]
    if phase == "extra":
        stages = (stage, DerivationStage.build(phase="MATERIALIZED", output_json=stage.output_json))
    else:
        # Typed derivation already refuses an invalid first stage.
        with pytest.raises(ValueError):
            _resign_derivation(evidence, stages=(stage.model_copy(update={"phase": phase}),))
        return
    evidence = _resign_derivation(evidence, stages=stages)
    with pytest.raises(ValueError, match="FULL_DRAFT"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("field,value", [("item_index", 1), ("preparation_id", "another"),
                                         ("candidate_hash", "0" * 64)])
def test_resigned_original_input_cannot_replace_independent_capture(field, value):
    item, evidence, checkpoint = _case()
    changed = PreparationInputEvidence.build(**(_fields(evidence, "evidence_hash", "evidence_key")
        | {field: value}))
    with pytest.raises(ValueError, match="checkpoint"):
        verify_schema10_initial_derivation(item, changed, checkpoint=checkpoint)


def test_raw_whitespace_rehash_is_rejected_against_original_byte_pin():
    item, evidence, checkpoint = _case()
    changed = _resign_derivation(evidence, raw_json=evidence.inputs.derivation.raw_json + " ")
    with pytest.raises(ValueError, match="checkpoint"):
        verify_schema10_initial_derivation(item, changed, checkpoint=checkpoint)


@pytest.mark.parametrize("change", ["source", "candidate_revision", "independent", "human"])
def test_changed_current_checkpoint_or_human_input_is_not_automatic_fidelity(change):
    item, evidence, checkpoint = _case()
    if change == "source":
        values = item.model_dump(mode="python")
        values["source"] = item.source.model_copy(update={"source_id": "other"})
        with pytest.raises(ValueError):
            Schema10Item.model_validate(values)
        return
    if change == "candidate_revision":
        changed = Schema10Item.model_validate(item.model_dump(mode="python")
            | {"candidate_revision": 2})
        with pytest.raises(ValueError, match="checkpoint"):
            verify_schema10_initial_derivation(changed, evidence, checkpoint=checkpoint)
        return
    if change == "independent":
        changed = Schema10Item.model_validate(item.model_dump(mode="python")
            | {"independent": False})
    else:
        candidate = Schema10Candidate.model_validate(item.candidate.model_dump(mode="python")
            | dict(payload_kind="HUMAN_REVIEW", payload_json=canonical_json(item.mapping)))
        changed = Schema10Item.model_validate(item.model_dump(mode="python")
            | {"candidate": candidate})
        evidence = _input(changed, evidence.inputs)
    with pytest.raises(ValueError, match="independent INITIAL_RESULT"):
        verify_schema10_initial_derivation(changed, evidence,
            checkpoint=_checkpoint(changed, evidence))


def test_stale_result_request_cannot_replace_the_attempt_identity():
    item, evidence, _ = _case()
    result = item.candidate.decoded_payload().model_copy(update={"request_id": UUID(int=999)})
    candidate = Schema10Candidate.model_validate(item.candidate.model_dump(mode="python")
        | {"payload_json": canonical_json(result)})
    item = Schema10Item.model_validate(item.model_dump(mode="python") | {"candidate": candidate})
    evidence = _input(item, evidence.inputs)
    with pytest.raises(ValueError, match="result differs"):
        verify_schema10_initial_derivation(item, evidence, checkpoint=_checkpoint(item, evidence))


@pytest.mark.parametrize("index", [True, 256, -1])
def test_consumer_checkpoint_index_keeps_strict_schema10_range(index):
    item, evidence, checkpoint = _case()
    with pytest.raises(ValueError, match="checkpoint location"):
        verify_schema10_initial_derivation(item, evidence,
            checkpoint=replace(checkpoint, item_index=index))
