"""S01/S02 owner experiments; no new frozen format or actual-source approval.

Historical bytes and supplements are real retained inputs. Current proof/lineage
fixtures are explicitly synthetic and use existing validators, never a new codec.
"""

import json
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.unit.test_daily_state_models import signal_payload
from tests.unit.test_monitor_loop_schedule import version
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_plan_buy_suspension_coverage import complete_suspension_case
from tests.unit.test_plan_buy_suspension_extraction import suspension_output
from tests.unit.test_plan_buy_suspension_state import state_payload, trigger_payload
from tests.unit.test_plan_buy_suspension_update_extraction import update_inputs
from tests.unit.test_source_coverage_treatments import _supplemented_maximum
from tests.unit.test_source_human_initial_assurance import _case as _legacy_human_case
from tests.unit.test_source_initial_assurance import _case

from trade_plan_monitor.ai.daily_review import DailyFieldBinding, DailySupplement
from trade_plan_monitor.ai.plan_extraction import (
    BuySuspensionPlanExtractionOutput,
    BuySuspensionPlanExtractionResult,
    CurrentPlanExtractionOutput,
)
from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionResult
from trade_plan_monitor.ai.source_assurance_binding import CandidateBinding
from trade_plan_monitor.ai.source_candidate_models import SourceCandidateAssurance
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_derivation import DerivationStage, SourceDerivationEvidence
from trade_plan_monitor.ai.source_derivation_replay import expand_update_with_evidence
from trade_plan_monitor.ai.source_human_initial_assurance import assess_human_initial_current
from trade_plan_monitor.ai.source_initial_assurance import (
    _verify_initial_derivation,
    assess_initial_current,
)
from trade_plan_monitor.ai.source_normalization import capture_normalization, validate_normalization
from trade_plan_monitor.ai.update_review import (
    BuySuspensionPlanCandidateReview,
    SourceBoundField,
    build_initial_review,
    context_from_review,
)
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.plan_schedule import LoopPlanReview, ScheduledPlanVersion
from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
from trade_plan_monitor.backtest.preparation_human_assurance_models import PreparationHumanOperation
from trade_plan_monitor.backtest.preparation_lineage_models import LineagePlacement
from trade_plan_monitor.backtest.preparation_models import (
    CollectionPreparationCandidate,
    PreparationCandidateInput,
    PreparationSource,
)
from trade_plan_monitor.backtest.preparation_review_assurance_models import (
    PreparationReviewAssurance,
)
from trade_plan_monitor.domain.daily_hash import canonical, daily_hash
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.daily_repository import DailyRepository, buy_suspension_record_id
from trade_plan_monitor.state.daily_state_models import (
    DailyBuySuspensionState,
    DailyHumanSupplementState,
    DailyPositionState,
    DailyRiskState,
    DailySignalState,
)
from trade_plan_monitor.state.source_coverage_authority import extraction_inputs
from trade_plan_monitor.state.source_coverage_values import (
    CoverageInputs,
    CoverageReviewReceipt,
    StoredCoverage,
    coverage_request_hash,
)

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / "data/verification/2026-10-17-predecessor-continuity"
ORIGINALS = (
    ("03-20260930-095728", date(2026, 9, 30),
     "ed0addcd166735798111a6a22e9951270a2e4a8b1fc4448d0f49443baf8eb6bc", 1787),
    ("04-20261009-091956", date(2026, 10, 9),
     "e71ab6dbfda744c92358b14ffd1ef8c09b2af13d6a12f6bc2d0e3255ea4f7d2b", 2005),
)


def _historical_supplement():
    confirmation = json.loads((HISTORY / "user-confirmation.json").read_bytes())
    mapping = confirmation["mapping"]
    binding, = [row for row in mapping["bindings"] if row["origin"] == "HUMAN_SUPPLEMENT"]
    supplement, = mapping["supplements"]
    source = PreparationSource(source_id="02-20260928-092555",
        effective_trade_date=date(2026, 9, 28),
        text=(HISTORY / "02-20260928-092555.txt").read_bytes().decode("utf-8"))
    return SourceBoundField(path=binding["path"], original_path=binding["path"],
        source_id=source.source_id, source_hash=source.binding_hash,
        candidate_content_hash=mapping["candidate_content_hash"],
        binding=DailyFieldBinding.model_validate(binding), clauses=(),
        supplement=DailySupplement.model_validate(supplement))


@pytest.mark.parametrize("name,day,digest,codepoints", ORIGINALS)
def test_full_original_bytes_survive_existing_source_canonical_roundtrip(
    name, day, digest, codepoints,
):
    raw = (ROOT / f"tests/fixtures/shengxin_sources/{name}.txt").read_bytes()
    source = PreparationSource(source_id=name, effective_trade_date=day, text=raw.decode("utf-8"))
    reread = PreparationSource.model_validate_json(canonical_json(source))
    assert sha256(raw).hexdigest() == source.source_hash == digest
    assert len(source.text) == codepoints and "\r\n" in source.text
    assert reread == source and reread.text.encode("utf-8") == raw
    assert source.binding_hash != source.source_hash
    changed = source.model_copy(update={
        "available_at": source.execution_available_at + timedelta(minutes=5)})
    assert changed.source_hash == digest and changed.binding_hash != source.binding_hash


def test_actual_historical_answer_retains_supplement_not_an_invented_source_excerpt():
    bound = _historical_supplement()
    reread = SourceBoundField.model_validate_json(canonical_json(bound))
    assert reread == bound
    assert bound.binding.origin == "HUMAN_SUPPLEMENT" and bound.binding.clause_ids == ()
    assert bound.clauses == ()
    assert bound.supplement.supplement_id == "user-suspension-20261017"
    assert bound.binding.value == bound.supplement.value == "RESUME_FIRST_CLOSE"
    assert "2026-10-17" in bound.supplement.reason


@pytest.mark.parametrize("field,value", [
    ("supplement", None), ("candidate_content_hash", "0" * 64),
    ("original_path", "risk_branches[1].suspension_confirmation_policy"),
])
def test_historical_answer_rejects_missing_or_substituted_origin(field, value):
    with pytest.raises(ValueError):
        SourceBoundField.model_validate(
            _historical_supplement().model_dump(mode="python") | {field: value})


def test_existing_update_context_retains_value_but_has_no_excerpt_for_empty_clause_supplement():
    draft, text, mapping, _ = _supplemented_maximum()
    source = PreparationSource(source_id="synthetic-supplement", text=text,
                               effective_trade_date=date(2026, 9, 30))
    review = build_initial_review(draft, mapping, source)
    assert review.issues == ()
    supplement, = [row for row in review.bindings if row.supplement is not None]
    context = context_from_review(review, "a" * 64)
    assert context.snapshot.position.max_qty == supplement.binding.value == 300
    assert not any(row.path == supplement.path for row in context.evidence)
    assert review.bindings == type(review).model_validate_json(canonical_json(review)).bindings


def test_existing_current_assurance_rejects_metadata_and_review_substitution():
    source, review, mapping, inputs, binding = _case()
    proof = assess_initial_current(source, review, mapping, inputs, binding=binding)
    assert proof.coverage_complete and proof.authority_granted is False
    changed_source = source.model_copy(update={
        "available_at": source.available_at + timedelta(minutes=1)})
    with pytest.raises(ValueError):
        assess_initial_current(changed_source, review, mapping, inputs, binding=binding)
    changed_review = review.model_copy(update={"issues": ("UNBOUND_CURRENT_REVIEW",)})
    changed_binding = binding.model_copy(update={
        "review_evidence_hash": changed_review.evidence_hash})
    with pytest.raises(ValueError):
        assess_initial_current(source, changed_review, mapping, inputs, binding=changed_binding)


def test_review_receipt_is_a_bound_synthetic_model_not_a_trust_anchor():
    source, review, mapping, inputs, binding = _case()
    proof = assess_initial_current(source, review, mapping, inputs, binding=binding)
    values = dict(preparation_id=binding.preparation_id, command_id="synthetic-review",
        command_request_hash="a" * 64, previous_revision=1, reviewed_revision=2,
        review_revision=1, original_review_hash="b" * 64, frozen_manifest_hash="c" * 64,
        proofs=(proof,), created_at=source.available_at)
    receipt = PreparationReviewAssurance.build(**values)
    assert PreparationReviewAssurance.model_validate_json(canonical_json(receipt)) == receipt
    with pytest.raises(ValueError):
        PreparationReviewAssurance.model_validate(receipt.model_dump(mode="json") | {
            "frozen_manifest_hash": "d" * 64})
    # Structural rehashing is possible; only the real store/idempotency reread can
    # reject this changed claim against a previously registered receipt.
    rehashed = PreparationReviewAssurance.build(**(values | {"frozen_manifest_hash": "d" * 64}))
    assert rehashed.evidence_hash != receipt.evidence_hash
    assert rehashed.authority_granted is False


def test_lineage_placement_cannot_exchange_exact_owner_or_direct_proof_layers():
    *_, binding = _case()
    placement = LineagePlacement(consumer_item_index=0, owner_binding=binding,
        owner_revision=2, owner_review_revision=1, owner_review_hash="a" * 64,
        owner_manifest_hash="b" * 64, owner_proof_hash="c" * 64,
        leaf_owner_binding=binding, leaf_assurance_hash="c" * 64,
        leaf_current_review_hash="a" * 64, leaf_manifest_hash="b" * 64)
    assert LineagePlacement.model_validate_json(canonical_json(placement)) == placement
    for change in ({"leaf_current_review_hash": "f" * 64},
                   {"leaf_owner_binding": binding.model_copy(update={"candidate_hash": "f" * 64})}):
        with pytest.raises(ValueError):
            LineagePlacement.model_validate(placement.model_dump(mode="python") | change)
    # Placements preserve distinct container/leaf locations. This is structure,
    # not authentication of the new container or its revision in a real store.
    relocated = binding.model_copy(update={
        "preparation_id": "synthetic-container", "item_index": 1})
    indirect = LineagePlacement.model_validate(placement.model_dump(mode="python") | {
        "owner_binding": relocated, "owner_review_hash": "d" * 64})
    assert indirect.leaf_owner_binding == binding and indirect.owner_binding == relocated


def test_current_schema10_review_keeps_supplements_but_old_preparation_stays_rejected():
    draft, text, mapping, _ = complete_suspension_case(clarified=True)
    source = PreparationSource(source_id="synthetic-schema10", text=text,
                               effective_trade_date=date(2026, 9, 30))
    review = build_initial_review(draft, mapping, source)
    assert type(review) is BuySuspensionPlanCandidateReview
    assert any(row.supplement is not None for row in review.bindings)
    assert BuySuspensionPlanCandidateReview.model_validate_json(canonical_json(review)) == review
    with pytest.raises(ValueError, match="BUY_SUSPENSION_FROZEN_UNSUPPORTED"):
        review.to_preparation_candidate()
    plan = BuySuspensionTradePlan.model_validate(suspension_payload())
    with pytest.raises(ValueError, match="BUY_SUSPENSION_FROZEN_UNSUPPORTED"):
        version(plan=plan)
    payload = version().model_dump(mode="python") | {"snapshot": plan}
    with pytest.raises(ValueError, match="BUY_SUSPENSION_FROZEN_UNSUPPORTED"):
        ScheduledPlanVersion.model_validate(payload)


def test_exact_schema10_current_assessment_is_serializable_but_unregistered_supplements_block():
    draft, text, mapping, obligation = complete_suspension_case(clarified=True)
    source = PreparationSource(source_id="synthetic-schema10-current", text=text,
                               effective_trade_date=date(2026, 9, 30))
    review = build_initial_review(draft, mapping, source)
    image = draft.model_dump(mode="json")
    inputs = CoverageInputs.build(source_hash=source.source_hash,
        source_binding_hash=source.binding_hash,
        normalization=capture_normalization(image, image, text))
    # The candidate hash is explicitly opaque/synthetic: there is no new-format
    # observed candidate wrapper or registered human receipt in this experiment.
    binding = CandidateBinding(preparation_id="synthetic-schema10-current", item_index=0,
        source_id=source.source_id, source_revision=1, source_binding_hash=source.binding_hash,
        candidate_revision=1, candidate_hash="a" * 64, review_evidence_hash=review.evidence_hash,
        attempt_id=None, inputs_hash=inputs.evidence_hash, independent=True)
    proof = assess_initial_current(source, review, mapping, inputs, binding=binding)
    assert SourceCandidateAssurance.model_validate_json(canonical_json(proof)) == proof
    assert proof.source_assessment.source_hash == source.source_hash
    assert obligation.obligation_id in {
        row.obligation_id for row in proof.source_assessment.obligations}
    assert proof.status == "BLOCKED" and proof.coverage_complete is False
    assert proof.current_automatic_fidelity_verified is False and proof.authority_granted is False
    assert any(row.code == "SOURCE_COVERAGE_REQUIRED" for row in proof.issues)
    assert any(row.origin == "HUMAN" and row.human_receipt_hash is None for row in proof.owners)
    with pytest.raises(ValueError):
        assess_initial_current(source, review, mapping, inputs,
            binding=binding.model_copy(update={"review_evidence_hash": "f" * 64}))


@pytest.mark.parametrize("latched", [False, True])
def test_represented_guard_state_survives_canonical_reread_without_clearing(latched):
    state = DailyBuySuspensionState.model_validate(state_payload(
        **({"trigger": trigger_payload()} if latched else {})))
    reread = DailyBuySuspensionState.model_validate_json(canonical_json(state))
    assert reread == state and reread.state_hash == state.state_hash
    assert reread.outcome == ("LATCHED" if latched else "UNVERIFIED")
    assert reread.definition.effective_from.isoformat() == "2026-09-30T09:30:00+08:00"
    assert reread.target.isoformat() == "2026-09-30T09:35:00+08:00"
    with pytest.raises(ValueError, match="clear suspension requires"):
        DailyBuySuspensionState.model_validate(state_payload(blocker=None))


def test_complete_audit_archive_roundtrip_does_not_establish_final_wire_feasibility():
    names = [f"tests/fixtures/shengxin_sources/{name}.txt" for name, *_ in ORIGINALS]
    names += ["data/verification/2026-10-17-predecessor-continuity/02-20260928-092555.txt",
              "data/verification/2026-10-17-predecessor-continuity/predecessor-evidence.json",
              "data/verification/2026-10-17-predecessor-continuity/user-confirmation.json",
              "tests/fixtures/ai/shengxin-unified-base-03.json",
              "tests/fixtures/ai/shengxin-unified-update-04.json",
              "docs/verification/pma-t13-obligation-matrix-2026-11-16.md"]
    originals = {name: (ROOT / name).read_bytes().decode("utf-8-sig") for name in names}
    # This plain measurement mapping is deliberately not a proposed typed format.
    encoded = canonical_json(originals)
    candidate = PreparationCandidateInput(payload_json=encoded, validation="UNRESOLVED",
        evidence_hash=sha256(encoded.encode()).hexdigest(), issues=("FINAL_PAYLOAD_PENDING",))
    assert json.loads(candidate.payload_json) == originals
    assert all(json.loads(encoded)[name] == text for name, text in originals.items())
    assert candidate.policy_ready is False
    assert len(encoded) > 50000  # Offline storage acceptance says nothing about prompt limits.


@pytest.mark.parametrize("field,value", [
    ("validation", "INVALID"), ("issues", ("NEW_UNRESOLVED_ISSUE",)),
    ("evidence_hash", "b" * 64), ("source_revision", 2),
    ("source_hash", "c" * 64), ("base_hash", "d" * 64),
])
def test_existing_opaque_wrapper_hash_binds_every_checkpoint_field(field, value):
    source = PreparationSource(source_id="synthetic-wrapper", text="complete source",
                               effective_trade_date=date(2026, 9, 30))
    candidate = CollectionPreparationCandidate(payload_json='{"observed":"unaltered"}',
        validation="UNRESOLVED", issues=("NO_CURRENT_AUTHORITY",), evidence_hash="a" * 64,
        source_revision=1, source_hash=source.binding_hash, base_hash=None)
    expected = sha256(canonical_json({
        "domain": "preparation-candidate-v2", "value": candidate}).encode()).hexdigest()
    assert candidate.candidate_hash == expected
    reread = CollectionPreparationCandidate.model_validate_json(canonical_json(candidate))
    assert reread == candidate
    changed = CollectionPreparationCandidate.model_validate(
        candidate.model_dump(mode="python") | {field: value})
    assert changed.candidate_hash != candidate.candidate_hash


def test_schema10_update_derivation_must_be_attached_before_excluded_result_serialization():
    raw, context, source = update_inputs()
    provider_json = json.dumps(raw, ensure_ascii=False, indent=2)
    output, derivation = expand_update_with_evidence(provider_json, source, context)
    result = BuySuspensionPlanUpdateExtractionResult(request_id=UUID(int=1),
        provider_id=UUID(int=2), model="synthetic-only", source_text_sha256=source.source_hash,
        source_id=source.source_id, source_binding_hash=source.binding_hash,
        base_hash=context.base_hash, authored_at=source.authored_at,
        available_at=source.available_at, effective_trade_date=source.effective_trade_date,
        output=output, evidence_hash="a" * 64, usage=None, source_derivation=derivation)
    captured = extraction_inputs(result)
    reread = BuySuspensionPlanUpdateExtractionResult.model_validate_json(canonical_json(result))
    assert reread.source_derivation is None
    assert "source_derivation" not in json.loads(canonical_json(result))
    assert captured.derivation == derivation
    assert captured.derivation.raw_json == provider_json
    assert captured.derivation.raw_hash == sha256(provider_json.encode()).hexdigest()
    assert CoverageInputs.model_validate_json(canonical_json(captured)) == captured
    assert SourceDerivationEvidence.model_validate_json(canonical_json(derivation)) == derivation
    with pytest.raises(ValueError):
        CoverageInputs.model_validate(captured.model_dump(mode="json") | {
            "source_hash": "f" * 64})


@pytest.mark.parametrize("kind", ["BUY_SUSPENSION", "RISK", "SIGNAL", "POSITION"])
def test_daily_record_metadata_and_typed_payload_are_separate_without_invented_owners(kind):
    guard = DailyBuySuspensionState.model_validate(state_payload())
    payloads = {
        "BUY_SUSPENSION": guard,
        "RISK": DailyRiskState(kind="ORDINARY_TECHNICAL", status="CLEAR", priority=3,
            target_core_qty=0, target_tactical_qty=0, involves_core=False,
            scope_evidence="Synthetic scope only", evidence_ids=(),
            earliest_execution_date=None, blockers=()),
        "SIGNAL": DailySignalState.model_validate(signal_payload()),
        "POSITION": DailyPositionState(simulation_version="daily-simulation-v1",
            initialized_at=guard.evaluated_at, initial_core_qty=0, initial_tactical_qty=0,
            batches=()),
    }
    typed = payloads[kind]
    identity = (buy_suspension_record_id(guard.symbol, guard.owner_plan_version_id)
                if kind == "BUY_SUSPENSION" else "synthetic-" + kind.lower())
    lineage = guard.owner_plan_version_id if kind == "BUY_SUSPENSION" else "synthetic-lineage"
    raw_payload = canonical(typed.model_dump(mode="json"))
    row = DailyRecord(id=identity, kind=kind, symbol=guard.symbol, lineage=lineage,
        revision=7, payload_json=raw_payload, created_at=guard.evaluated_at.isoformat(),
        updated_at=guard.evaluated_at.isoformat())
    projected = DailyRepository(None, clock=lambda: guard.evaluated_at, id_factory=None)._value(row)
    assert projected["revision"] == 7
    assert projected["id"] == identity and projected["lineage"] == lineage
    assert type(typed).model_validate(projected["payload"]) == typed
    assert canonical(projected["payload"]) == raw_payload
    assert projected["created_at"] == projected["updated_at"] == guard.evaluated_at.isoformat()
    if kind == "BUY_SUSPENSION":
        assert "revision" not in projected["payload"]
    elif kind == "RISK":
        assert "plan_version_id" not in projected["payload"]
        assert "review_id" not in projected["payload"]
    elif kind == "POSITION":
        assert "cost_basis_fen" not in projected["payload"]


def test_schema10_current_plan_coverage_values_work_but_legacy_prep_human_admission_refuses():
    draft, text, mapping, _ = complete_suspension_case(clarified=True)
    source = PreparationSource(source_id="synthetic-current-plan", text=text,
                               effective_trade_date=date(2026, 9, 30))
    review = build_initial_review(draft, mapping, source)
    assessment = assess_source_coverage(draft, mapping, text, origin="HUMAN")
    assert assessment.coverage_complete
    supplement = DailyHumanSupplementState(content_hash=daily_draft_content_sha256(draft),
        source="EXPLICIT_HUMAN_OPERATION", supplements=mapping.supplements)
    stored = StoredCoverage.build(plan_version_id="synthetic-version", revision=1,
        before_hash=None, command_id="synthetic-save",
        request_hash=coverage_request_hash("synthetic-version", 0, assessment, None),
        assessment=assessment, inputs=None, created_at=source.execution_available_at)
    receipt = CoverageReviewReceipt.build(plan_version_id=stored.plan_version_id,
        review_id="synthetic-review", review_revision=1, coverage_revision=stored.revision,
        coverage_evidence_hash=assessment.evidence_hash, coverage_bundle_hash=stored.evidence_hash,
        source_hash=source.source_hash, content_hash=daily_draft_content_sha256(draft),
        mapping_hash=assessment.mapping_hash, original_review_evidence_hash=review.evidence_hash,
        confirmed_at=source.execution_available_at)
    for value in (supplement, stored, receipt):
        assert type(value).model_validate_json(canonical_json(value)) == value
    assert receipt.authority_granted is False  # No actual registered current-plan operation.
    _, _, _, legacy_operation, legacy_binding, *_ = _legacy_human_case()
    with pytest.raises(ValueError):
        # The persisted whole legacy operation cannot decode the Schema10 draft
        # and current review, even though native subclasses fit an isolated field.
        PreparationHumanOperation.model_validate_json(canonical(
            legacy_operation.model_dump(mode="json") | {
                "resolved_draft": draft.model_dump(mode="json"),
                "resolved_review": review.model_dump(mode="json")}))
    with pytest.raises(ValueError):
        assess_human_initial_current(source, review, mapping, legacy_operation,
                                     binding=legacy_binding)


def test_v13_full_draft_derivation_is_representable_but_old_initial_dispatch_rejects_it():
    raw = BuySuspensionPlanExtractionOutput.model_validate(
        suspension_output("Synthetic source only")).model_dump(mode="json")
    source = PreparationSource(source_id="synthetic-v13-raw", text="Synthetic source only",
                               effective_trade_date=date(2026, 9, 30))
    encoded = canonical(raw)
    evidence = SourceDerivationEvidence.build(kind="FULL_DRAFT", source_hash=source.source_hash,
        raw_json=encoded, context_json=None, base_hash=None,
        stages=(DerivationStage.build(phase="SOURCE_NORMALIZED", output_json=encoded),))
    inputs = CoverageInputs.build(source_hash=source.source_hash,
        source_binding_hash=source.binding_hash, derivation=evidence,
        normalization=capture_normalization(raw["draft"], raw["draft"], source.text))
    assert CoverageInputs.model_validate_json(canonical_json(inputs)) == inputs
    # This exact existing validator selects legacy CurrentPlanExtractionOutput;
    # the future v13 adapter must use BuySuspensionPlanExtractionOutput instead.
    output = BuySuspensionPlanExtractionOutput.model_validate(raw)
    mapping = output.review(source.text).mapping
    review = build_initial_review(output.draft, mapping, source)
    assert validate_normalization(inputs.normalization, review.draft, source.text) == raw["draft"]
    with pytest.raises(ValidationError) as legacy_error:
        CurrentPlanExtractionOutput.model_validate_json(encoded)
    assert any("draft" in error["loc"] for error in legacy_error.value.errors())
    with pytest.raises(ValidationError) as helper_error:
        _verify_initial_derivation(inputs, review, mapping, source)
    assert helper_error.value.errors(include_url=False) == legacy_error.value.errors(
        include_url=False)


def _complete_synthetic_inspection_shape():
    """One finite field-shape specimen, not a format builder, parser or authority."""
    draft, text, mapping, _ = complete_suspension_case(clarified=True)
    source = PreparationSource(source_id="synthetic-shape-source", text=text,
                               effective_trade_date=date(2026, 9, 30))
    reviewed_at = datetime.fromisoformat("2026-11-17T12:00:00+08:00")
    review = build_initial_review(draft, mapping, source)
    raw_mapping = mapping.model_copy(update={
        "supplements": (), "bindings": tuple(
            bound for bound in mapping.bindings if bound.origin != "HUMAN_SUPPLEMENT")})
    raw_output = BuySuspensionPlanExtractionOutput(
        contract_version="plan-buy-suspension-extraction-v1", draft=draft,
        clauses=raw_mapping.clauses, bindings=raw_mapping.bindings)
    provider_json = json.dumps(raw_output.model_dump(mode="json"), ensure_ascii=False, indent=2)
    derivation = SourceDerivationEvidence.build(kind="FULL_DRAFT", source_hash=source.source_hash,
        raw_json=provider_json, context_json=None, base_hash=None,
        stages=(DerivationStage.build(phase="SOURCE_NORMALIZED",
                                      output_json=canonical(raw_output.model_dump(mode="json"))),))
    inputs = CoverageInputs.build(source_hash=source.source_hash,
        source_binding_hash=source.binding_hash,
        normalization=capture_normalization(draft.model_dump(mode="json"),
                                            draft.model_dump(mode="json"), text),
        derivation=derivation)
    initial_review = build_initial_review(draft, raw_mapping, source)
    result = BuySuspensionPlanExtractionResult(request_id=UUID(int=11), provider_id=UUID(int=12),
        model="synthetic-shape-only", source_text_sha256=source.source_hash,
        draft=draft, daily_mapping=raw_mapping, assumptions=(), warnings=(),
        validation_issues=(), usage=None, status="SUCCEEDED")
    original = dict(schema_version="schema10-preparation-candidate-v1",
        payload_kind="INITIAL_RESULT",
        payload_json=canonical_json(result), validation="UNRESOLVED",
        evidence_hash=initial_review.evidence_hash, issues=initial_review.issues,
        source_revision=1, source_hash=source.binding_hash, base_hash=None)
    original_hash = daily_hash("schema10-preparation-candidate-v1", original)
    captured = PreparationInputEvidence.build(preparation_id="synthetic-shape", item_index=0,
        attempt_id=str(result.request_id), source_binding_hash=source.binding_hash,
        candidate_hash=original_hash, candidate_json=original["payload_json"], inputs=inputs,
        created_at=reviewed_at)
    current = original | dict(payload_kind="HUMAN_REVIEW", payload_json=canonical_json(review),
        evidence_hash=review.evidence_hash, issues=(), validation="VALID")
    current_hash = daily_hash("schema10-preparation-candidate-v1", current)
    binding = CandidateBinding(preparation_id="synthetic-shape", item_index=0,
        source_id=source.source_id, source_revision=1, source_binding_hash=source.binding_hash,
        candidate_revision=2, candidate_hash=current_hash,
        review_evidence_hash=review.evidence_hash,
        attempt_id=str(result.request_id), inputs_hash=inputs.evidence_hash, independent=True)
    proof = assess_initial_current(source, review, mapping, inputs, binding=binding)
    version_identity = dict(source_id=source.source_id, source_binding_hash=source.binding_hash,
        candidate_hash=current_hash, reviewed_at=reviewed_at)
    version_id = "schema10-prepared-" + sha256(
        b"schema10-prepared-version-id-v1\0" + canonical_json(
            version_identity).encode()).hexdigest()
    version_value = dict(version_id=version_id,
        plan_hash=plan_sha256(draft.to_executable()), snapshot=draft.to_executable(),
        source_hashes=(source.binding_hash,), evidence_hash=review.evidence_hash,
        authored_at=None, authored_date=None, available_at=source.execution_available_at,
        information_cutoff=reviewed_at, review=LoopPlanReview(
            content_hash=daily_draft_content_sha256(draft), reviewed_at=reviewed_at,
            confirmed=True, evidence="Synthetic preparation shape; no registered review.",
            source_hashes=(source.binding_hash,), evidence_hash=review.evidence_hash),
        account_context=None)
    item = dict(source=source, source_revision=1, candidate_revision=2, candidate=current,
        mapping=review, base_hash=None, independent=True, attempts=())
    state = DailyBuySuspensionState.model_validate(state_payload())
    record_snapshot = dict(id=buy_suspension_record_id(state.symbol, state.owner_plan_version_id),
        kind="BUY_SUSPENSION", symbol=state.symbol, lineage=state.owner_plan_version_id, revision=0,
        created_at=state.evaluated_at.isoformat(), updated_at=state.evaluated_at.isoformat(),
        payload_json=canonical(state.model_dump(mode="json")), payload=state,
        owner_plan_version_id=state.owner_plan_version_id, owner_review_id=state.review_id,
        owner_content_hash=state.content_hash, owner_source_hash=state.source_hash,
        owner_rule_id=None)
    manifest = dict(schema_version="schema10-preparation-manifest-v1",
        evidence_class="SYNTHETIC_CONTRACT", preparation_id="synthetic-shape", revision=2,
        items=(item | {"version": version_value},), auxiliary_sources=(), inputs=(captured,),
        schedule=(dict(effective_trade_date=source.effective_trade_date, item_index=0,
            version_hash=daily_hash("schema10-prepared-version-v1", json.loads(
                canonical_json(version_value)))),), account=None, account_origin="ABSENT",
        opening_evidence=None, continuity=(record_snapshot,), reviewed_at=reviewed_at,
        authority_granted=False)
    record = dict(schema_version="schema10-preparation-record-v1", preparation_id="synthetic-shape",
        revision=2, workflow="SINGLE", evidence_class="SYNTHETIC_CONTRACT", reviewed_base=None,
        items=(item | {"status": "CANDIDATE"},), auxiliary_sources=(), inputs=(captured,),
        status="CANDIDATE", review_revision=0, review=None, manifest=None,
        created_at=reviewed_at, updated_at=reviewed_at)
    return dict(record=record, manifest_preview=manifest, original_candidate=original,
                proofs=(proof,), human_operation=None, current_review=None, lineage=None)


def test_complete_synthetic_candidate_shape_retains_nested_evidence_and_explicit_blockers():
    shape = _complete_synthetic_inspection_shape()
    encoded = canonical_json(shape)
    reread = json.loads(encoded)
    manifest = shape["manifest_preview"]
    assert set(manifest) == {"schema_version", "evidence_class", "preparation_id", "revision",
        "items", "auxiliary_sources", "inputs", "schedule", "account", "account_origin",
        "opening_evidence", "continuity", "reviewed_at", "authority_granted"}
    captured = manifest["inputs"][0]
    assert PreparationInputEvidence.model_validate(
        reread["manifest_preview"]["inputs"][0]) == captured
    assert captured.candidate_json == shape["original_candidate"]["payload_json"]
    assert captured.inputs.derivation.raw_json == json.loads(encoded)[
        "manifest_preview"]["inputs"][0]["inputs"]["derivation"]["raw_json"]
    assert SourceCandidateAssurance.model_validate(reread["proofs"][0]) == shape["proofs"][0]
    assert shape["proofs"][0].status == "BLOCKED"
    assert shape["human_operation"] is shape["current_review"] is shape["lineage"] is None
    assert shape["record"]["status"] == "CANDIDATE" and shape["record"]["manifest"] is None
    assert manifest["continuity"][0]["revision"] == 0
    assert manifest["account_origin"] == "ABSENT" and manifest["account"] is None
    assert manifest["items"][0]["version"]["information_cutoff"] > manifest[
        "items"][0]["version"]["available_at"]
    assert len(encoded.encode("utf-8")) < 8 * 1024 * 1024
    bounded = PreparationCandidateInput(payload_json=encoded, validation="UNRESOLVED",
        evidence_hash=sha256(encoded.encode()).hexdigest(), issues=("SYNTHETIC_INSPECTION_ONLY",))
    assert bounded.payload_json == encoded and bounded.policy_ready is False


def test_nested_json_mutation_needs_revalidation_and_an_independent_expected_hash():
    supplement = DailySupplement(supplement_id="synthetic-json", candidate_content_hash="a" * 64,
        path="synthetic.policy", value={"limits": [100, 200]},
        reason="Synthetic JSON mutation probe")
    binding = DailyFieldBinding(path=supplement.path, value={"limits": [100, 200]},
        origin="HUMAN_SUPPLEMENT", unit="JSON", clause_ids=(),
        supplement_id=supplement.supplement_id)
    bound = SourceBoundField(path=supplement.path, original_path=supplement.path,
        source_id="synthetic-json-source", source_hash="b" * 64, candidate_content_hash="a" * 64,
        binding=binding, clauses=(), supplement=supplement)
    expected_bytes = canonical_json(bound).encode()
    expected_hash = sha256(expected_bytes).hexdigest()
    # frozen=True does not deep-freeze JsonValue lists/dicts.
    bound.binding.value["limits"].append(300)
    with pytest.raises(ValueError, match="inherited supplement differs"):
        SourceBoundField.model_validate(bound.model_dump(mode="python"))
    bound.supplement.value["limits"].append(300)
    revalidated = SourceBoundField.model_validate(bound.model_dump(mode="python"))
    assert canonical_json(revalidated).encode() != expected_bytes
    assert sha256(canonical_json(revalidated).encode()).hexdigest() != expected_hash
