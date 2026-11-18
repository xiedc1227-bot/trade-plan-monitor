"""Frozen private content contract; synthetic values grant no actual review authority."""

import copy
import json
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_daily_state_models import signal_payload
from tests.unit.test_plan_buy_suspension_state import state_payload, trigger_payload
from tests.unit.test_schema10_preparation_proof_mapping import _complete_synthetic_inspection_shape

from trade_plan_monitor.backtest import schema10_preparation_models as models
from trade_plan_monitor.backtest.canonical import canonical_json
from trade_plan_monitor.backtest.loop_input import LoopAccountInput
from trade_plan_monitor.backtest.preparation_models import PreparationSource
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.state.daily_repository import buy_suspension_record_id
from trade_plan_monitor.state.daily_state_models import (
    DailyBuySuspensionState,
    DailyPositionState,
    DailyRiskState,
    DailySignalState,
)

ROOT = Path(__file__).resolve().parents[2]


def specimen():
    """Existing independent complete synthetic policy, not original03/04 approval."""
    raw = json.loads(canonical_json(_complete_synthetic_inspection_shape()["manifest_preview"]))
    version = raw["items"][0]["version"]
    draft = _complete_synthetic_inspection_shape()["manifest_preview"]["items"][0]["mapping"].draft
    state = DailyBuySuspensionState.model_validate(
        state_payload(
            symbol=version["snapshot"]["symbol"],
            owner_plan_version_id=version["version_id"],
            content_hash=daily_draft_content_sha256(draft),
            source_hash=raw["items"][0]["source"]["text"]
            and sha256(raw["items"][0]["source"]["text"].encode()).hexdigest(),
            definition=version["snapshot"]["buy_suspension"],
        )
    )
    record = raw["continuity"][0]
    record.update(
        id=buy_suspension_record_id(state.symbol, state.owner_plan_version_id),
        symbol=state.symbol,
        lineage=state.owner_plan_version_id,
        payload=state.model_dump(mode="json"),
        payload_json=canonical_json(state.model_dump(mode="json")),
        owner_plan_version_id=state.owner_plan_version_id,
        owner_review_id=state.review_id,
        owner_content_hash=state.content_hash,
        owner_source_hash=state.source_hash,
    )
    history = ROOT / "data/verification/2026-10-17-predecessor-continuity"
    source = PreparationSource(
        source_id="historical02-context",
        effective_trade_date=date(2026, 9, 28),
        text=(history / "02-20260928-092555.txt").read_bytes().decode(),
    )
    raw["auxiliary_sources"] = [
        dict(
            source=json.loads(canonical_json(source)),
            role="HISTORICAL_CONTEXT",
            documents=[
                (history / name).read_bytes().decode()
                for name in ("predecessor-evidence.json", "user-confirmation.json")
            ],
            legacy_preparation=None,
            current_plan=None,
        )
    ]
    return raw


def parse(model, value):
    return model.model_validate_json(canonical_json(value))


def codec():
    from trade_plan_monitor.backtest import schema10_preparation_codec

    return schema10_preparation_codec


def test_item_rejects_source_metadata_substitution():
    raw = specimen()["items"][0]
    raw.pop("version")
    assert parse(models.Schema10Item, raw)
    raw["source"]["available_at"] = "2026-09-30T09:35:00+08:00"
    with pytest.raises(ValueError, match="source|binding"):
        parse(models.Schema10Item, raw)


def test_complete_synthetic_manifest_bytes_hash_and_nested_provenance_roundtrip():
    original = parse(models.Schema10PreparationManifest, specimen())
    expected = sha256(
        b"schema10-preparation-manifest-v1\0" + canonical_json(original).encode()
    ).hexdigest()
    assert original.manifest_hash == expected
    encoded = codec().encode_synthetic_manifest(original, expected_hash=expected)
    assert encoded == canonical_json(original).encode()
    restored = codec().decode_synthetic_manifest(encoded, expected_hash=expected)
    assert restored == original and restored.manifest_hash == expected
    assert len(restored.items) == len(restored.schedule) == 1
    assert len(restored.auxiliary_sources) == 1
    assert restored.auxiliary_sources[0].documents == original.auxiliary_sources[0].documents
    bound, *_ = [b for b in restored.items[0].mapping.bindings if b.supplement is not None]
    assert bound.binding.clause_ids == () and bound.supplement is not None
    assert (
        restored.inputs[0].inputs.derivation.raw_json
        == original.inputs[0].inputs.derivation.raw_json
    )
    assert restored.inputs[0].evidence_hash == original.inputs[0].evidence_hash
    assert restored.continuity[0].revision == 0
    assert restored.continuity[0].payload.outcome == "UNVERIFIED"
    assert restored.items[0].version.snapshot.buy_suspension.effective_from.isoformat() == (
        "2026-09-30T09:30:00+08:00"
    )
    assert restored.items[0].version.information_cutoff > restored.items[0].version.available_at
    assert restored.account is None and restored.opening_evidence is None
    assert "manifest_hash" not in json.loads(encoded)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_revision", 2),
        ("source_hash", "f" * 64),
        ("base_hash", "e" * 64),
        ("evidence_hash", "d" * 64),
        ("payload_kind", "INITIAL_RESULT"),
    ],
)
def test_item_rejects_wrapper_identity_changes(field, value):
    raw = specimen()["items"][0]
    raw.pop("version")
    raw["candidate"][field] = value
    with pytest.raises(ValueError):
        parse(models.Schema10Item, raw)


@pytest.mark.parametrize("field", ["validation", "issues"])
def test_wrapper_hash_includes_validation_and_issues_without_preparing_them(field):
    raw = specimen()["items"][0]["candidate"]
    before = parse(models.Schema10Candidate, raw)
    raw[field] = "UNRESOLVED" if field == "validation" else ["UNBOUND"]
    changed = parse(models.Schema10Candidate, raw)
    assert changed.candidate_hash != before.candidate_hash


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", "prepared-loop-plan-v2"),
        ("evidence_class", "OTHER"),
        ("authority_granted", True),
        ("revision", True),
        ("revision", 0),
    ],
)
def test_new_manifest_exact_literals_and_strict_fields(field, value):
    raw = specimen()
    raw[field] = value
    with pytest.raises(ValueError):
        parse(models.Schema10PreparationManifest, raw)


@pytest.mark.parametrize(
    "mutation",
    [
        "schedule_hash",
        "schedule_index",
        "schedule_date",
        "source_id",
        "version_hash",
        "version_id",
        "version_time",
        "source_hashes",
        "candidate_revision",
        "account_origin",
        "opening",
        "state_symbol",
        "state_owner",
        "state_payload",
        "input_source",
        "input_time",
        "extra",
        "guard",
    ],
)
def test_manifest_crossbinding_mutants_are_rejected(mutation):
    raw = specimen()
    item = raw["items"][0]
    if mutation == "schedule_hash":
        raw["schedule"][0]["version_hash"] = "a" * 64
    elif mutation == "schedule_index":
        raw["schedule"][0]["item_index"] = 1
    elif mutation == "schedule_date":
        raw["schedule"][0]["effective_trade_date"] = "2026-10-09"
    elif mutation == "source_id":
        raw["auxiliary_sources"][0]["source"]["source_id"] = item["source"]["source_id"]
    elif mutation == "version_hash":
        item["version"]["plan_hash"] = "b" * 64
    elif mutation == "version_id":
        item["version"]["version_id"] = "substituted-version"
    elif mutation == "version_time":
        item["version"]["information_cutoff"] = "2026-09-30T09:30:00+08:00"
    elif mutation == "source_hashes":
        item["version"]["source_hashes"] = ["b" * 64]
    elif mutation == "candidate_revision":
        item["candidate_revision"] = 0
    elif mutation == "account_origin":
        raw["account_origin"] = "SOURCE"
    elif mutation == "opening":
        raw["opening_evidence"] = dict(
            inventory_quantity=None, lots=[], cash_fen=None, snapshot_at=None
        )
    elif mutation == "state_symbol":
        raw["continuity"][0]["symbol"] = "000001.SZ"
    elif mutation == "state_owner":
        raw["continuity"][0]["owner_review_id"] = "substituted-review"
    elif mutation == "state_payload":
        raw["continuity"][0]["payload"]["blocker"] = None
    elif mutation == "input_source":
        raw["inputs"][0]["source_binding_hash"] = "d" * 64
    elif mutation == "input_time":
        raw["reviewed_at"] = "2026-09-30T09:35:00+08:00"
    elif mutation == "extra":
        raw["grant_runtime_authority"] = True
    elif mutation == "guard":
        item["version"]["snapshot"]["buy_suspension"] = None
    with pytest.raises(ValueError):
        parse(models.Schema10PreparationManifest, raw)


@pytest.mark.parametrize("known", [False, True])
def test_actual_supplied_lot_cost_and_unknown_cost_are_preserved(known):
    raw = specimen()
    account = LoopAccountInput.model_validate_json(
        json.dumps(
            dict(
                snapshot_at="2026-09-30T09:30:00+08:00",
                inventory_known=True,
                cash=dict(kind="UNKNOWN"),
                lots=[
                    dict(
                        lot_key="original-lot",
                        bucket="TACTICAL",
                        quantity=100,
                        cost_basis_fen=253000 if known else None,
                        acquired_trade_date="2026-09-29",
                        sellable_quantity=100,
                        evidence="Synthetic original lot",
                    )
                ],
                opening_mark=None,
                evidence="Synthetic explicit account snapshot",
            )
        )
    )
    raw.update(account=json.loads(canonical_json(account)), account_origin="HUMAN_REVIEW")
    manifest = parse(models.Schema10PreparationManifest, raw)
    restored = codec().decode_synthetic_manifest(
        codec().encode_synthetic_manifest(manifest, expected_hash=manifest.manifest_hash),
        expected_hash=manifest.manifest_hash,
    )
    assert restored.account.accounting_cost_fen == (253000 if known else None)
    assert restored.account.cash.kind == "UNKNOWN"


@pytest.mark.parametrize("kind", ["BUY_SUSPENSION", "RISK", "SIGNAL", "POSITION"])
def test_finite_record_kind_payload_metadata_and_absent_owner_survive(kind):
    raw = specimen()["continuity"][0]
    if kind == "BUY_SUSPENSION":
        payload = DailyBuySuspensionState.model_validate(state_payload(trigger=trigger_payload()))
        raw.update(
            id=buy_suspension_record_id(payload.symbol, payload.owner_plan_version_id),
            symbol=payload.symbol,
            lineage=payload.owner_plan_version_id,
            owner_plan_version_id=payload.owner_plan_version_id,
            owner_review_id=payload.review_id,
            owner_content_hash=payload.content_hash,
            owner_source_hash=payload.source_hash,
        )
    elif kind == "RISK":
        payload = DailyRiskState(
            kind="ORDINARY_TECHNICAL",
            status="CLEAR",
            priority=3,
            target_core_qty=0,
            target_tactical_qty=0,
            involves_core=False,
            scope_evidence="Synthetic",
            evidence_ids=(),
            earliest_execution_date=None,
            blockers=(),
        )
        raw.update(
            id="risk-record",
            lineage="original-risk",
            owner_plan_version_id=None,
            owner_review_id=None,
            owner_content_hash=None,
            owner_source_hash=None,
        )
    elif kind == "SIGNAL":
        payload = DailySignalState.model_validate(signal_payload())
        raw.update(
            id="signal-record",
            lineage=payload.lineage,
            owner_plan_version_id=payload.plan_version_id,
            owner_review_id=payload.review_id,
            owner_content_hash=None,
            owner_source_hash=None,
            owner_rule_id=payload.rule_id,
        )
    else:
        payload = DailyPositionState(
            simulation_version="daily-simulation-v1",
            initialized_at="2026-09-30T09:35:00+08:00",
            initial_core_qty=0,
            initial_tactical_qty=0,
            batches=(),
        )
        raw.update(
            id="position-record",
            lineage="original-position",
            owner_plan_version_id=None,
            owner_review_id=None,
            owner_content_hash=None,
            owner_source_hash=None,
        )
    raw.update(
        kind=kind,
        payload=payload.model_dump(mode="json"),
        payload_json=canonical_json(payload.model_dump(mode="json")),
    )
    value = parse(models.Schema10ContinuityRecord, raw)
    assert parse(models.Schema10ContinuityRecord, json.loads(canonical_json(value))) == value
    assert value.revision == 0 and value.payload == payload
    if kind == "RISK":
        assert value.owner_plan_version_id is None and value.owner_review_id is None
    if kind == "POSITION":
        assert "cost_basis_fen" not in json.loads(value.payload_json)


def test_wrong_expected_hash_and_actual_source_are_refused_without_boolean_override():
    value = parse(models.Schema10PreparationManifest, specimen())
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_manifest(value, expected_hash="a" * 64)
    encoded = canonical_json(value).encode()
    with pytest.raises(ValueError, match="hash"):
        codec().decode_synthetic_manifest(encoded, expected_hash="a" * 64)
    raw = specimen()
    raw["evidence_class"] = "ACTUAL_SOURCE"
    actual = parse(models.Schema10PreparationManifest, raw)
    with pytest.raises(ValueError, match="ACTUAL"):
        codec().encode_synthetic_manifest(actual, expected_hash=actual.manifest_hash)
    with pytest.raises(ValueError, match="ACTUAL"):
        codec().decode_synthetic_manifest(
            canonical_json(actual).encode(), expected_hash=actual.manifest_hash
        )


@pytest.mark.parametrize(
    "mutation", ["whitespace", "bom", "duplicate", "nonfinite", "float", "utf8"]
)
def test_outer_bytes_reject_noncanonical_or_invalid_json(mutation):
    value = parse(models.Schema10PreparationManifest, specimen())
    encoded = canonical_json(value).encode()
    if mutation == "whitespace":
        encoded += b"\n"
    elif mutation == "bom":
        encoded = b"\xef\xbb\xbf" + encoded
    elif mutation == "duplicate":
        encoded = encoded[:-1] + b',"revision":2}'
    elif mutation == "nonfinite":
        encoded = encoded.replace(b'"revision":2', b'"revision":NaN', 1)
    elif mutation == "float":
        encoded = encoded.replace(b'"revision":2', b'"revision":2.0', 1)
    else:
        encoded = b"\xff"
    with pytest.raises(ValueError):
        codec().decode_synthetic_manifest(encoded, expected_hash=value.manifest_hash)


def test_nested_consistent_mutation_cannot_be_silently_resigned():
    value = parse(models.Schema10PreparationManifest, specimen())
    expected = value.manifest_hash
    bound = next(b for b in value.items[0].mapping.bindings if b.supplement is not None)
    # Bypass frozen assignment only to emulate an untrusted mutated object at
    # the codec boundary; the rejection must come from full codec revalidation.
    object.__setattr__(bound.supplement, "reason", bound.supplement.reason + " changed")
    with pytest.raises(ValueError):
        codec().encode_synthetic_manifest(value, expected_hash=expected)
    # A JSON-value array is mutable even inside a frozen mapping. Recomputing a
    # complete human checkpoint is not permission to replace an expected hash.
    raw = specimen()
    raw["auxiliary_sources"][0]["documents"][0] += " "
    changed = parse(models.Schema10PreparationManifest, raw)
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_manifest(changed, expected_hash=expected)


def test_embedded_raw_whitespace_is_preserved_and_document_limits_are_independent():
    value = parse(models.Schema10PreparationManifest, specimen())
    raw = value.inputs[0].inputs.derivation.raw_json
    assert "\n" in raw
    restored = codec().decode_synthetic_manifest(
        codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash),
        expected_hash=value.manifest_hash,
    )
    assert restored.inputs[0].inputs.derivation.raw_json.encode() == raw.encode()


def test_embedded_document_byte_node_and_depth_boundaries():
    limit = 1048576
    assert models._parse_document('{"v":"' + "x" * (limit - 8) + '"}')
    with pytest.raises(ValueError):
        models._parse_document('{"v":"' + "x" * (limit - 7) + '"}')
    assert models._parse_document(canonical_json({"v": [0] * 9998}))
    with pytest.raises(ValueError):
        models._parse_document(canonical_json({"v": [0] * 9999}))
    nested = 0
    for _ in range(63):
        nested = {"v": nested}
    assert models._parse_document(canonical_json(nested))
    with pytest.raises(ValueError):
        models._parse_document(canonical_json({"v": nested}))


def test_auxiliary_and_index_types_keep_required_nullable_and_strict_bounds():
    raw = specimen()["auxiliary_sources"][0]
    missing = copy.deepcopy(raw)
    del missing["current_plan"]
    with pytest.raises(ValueError):
        parse(models.Schema10AuxiliarySource, missing)
    entry = dict(effective_trade_date="2026-09-30", item_index=255, version_hash="a" * 64)
    assert parse(models.Schema10ScheduleEntry, entry).item_index == 255
    for invalid in (256, True, -1):
        with pytest.raises(ValueError):
            parse(models.Schema10ScheduleEntry, entry | {"item_index": invalid})


def h(domain, value):
    """Independent frozen H preimage, deliberately not a production helper."""
    return sha256(domain.encode() + b"\0" + canonical_json(value).encode()).hexdigest()


@pytest.mark.parametrize("kind", ["candidate", "version"])
def test_candidate_and_version_independent_canonical_bytes_and_hash_roundtrip(kind):
    raw = specimen()["items"][0][kind]
    model, domain = (
        (models.Schema10Candidate, "schema10-preparation-candidate-v1")
        if kind == "candidate"
        else (models.Schema10PreparedVersion, "schema10-prepared-version-v1")
    )
    value = parse(model, raw)
    expected = h(domain, value)
    encode = getattr(codec(), "encode_synthetic_" + kind)
    decode = getattr(codec(), "decode_synthetic_" + kind)
    wire = encode(value, expected_hash=expected)
    assert wire == canonical_json(value).encode()
    assert decode(wire, expected_hash=expected) == value
    with pytest.raises(ValueError, match="hash"):
        decode(wire, expected_hash="0" * 64)
    assert not {"candidate_hash", "version_hash", "retrospective"} & json.loads(wire).keys()


def ordinary_successor_specimen(initial=None):
    """Synthetic checkpoint continuation, without claiming source coverage authority."""
    raw = specimen() if initial is None else copy.deepcopy(initial)
    prior = raw["items"][0]
    item = copy.deepcopy(prior)
    item["source"].update(
        source_id="synthetic-ordinary-successor",
        effective_trade_date="2026-10-09",
        text="Synthetic ordinary successor. Inherit the entire earlier guard.",
    )
    source = parse(PreparationSource, item["source"])
    item.update(
        base_hash=h("schema10-preparation-candidate-v1", prior["candidate"]), independent=False
    )
    item["mapping"].update(
        source_id=source.source_id,
        source_hash=source.binding_hash,
        available_at=source.execution_available_at,
    )
    from trade_plan_monitor.ai.update_review import BuySuspensionPlanCandidateReview

    review = parse(BuySuspensionPlanCandidateReview, item["mapping"])
    item["candidate"].update(
        payload_json=canonical_json(review),
        source_hash=source.binding_hash,
        evidence_hash=review.evidence_hash,
        base_hash=item["base_hash"],
    )
    version = item["version"]
    hashes = [
        source.binding_hash,
        prior["source"]["text"] and parse(PreparationSource, prior["source"]).binding_hash,
    ]
    version.update(
        source_hashes=hashes,
        evidence_hash=review.evidence_hash,
        available_at=source.execution_available_at,
    )
    version["review"].update(source_hashes=hashes, evidence_hash=review.evidence_hash)
    version["version_id"] = "schema10-prepared-" + h(
        "schema10-prepared-version-id-v1",
        dict(
            source_id=source.source_id,
            source_binding_hash=source.binding_hash,
            candidate_hash=h("schema10-preparation-candidate-v1", item["candidate"]),
            reviewed_at=parse(models.Schema10PreparedVersion, version).review.reviewed_at,
        ),
    )
    raw["items"].append(item)
    raw["schedule"].append(
        dict(
            effective_trade_date="2026-10-09",
            item_index=1,
            version_hash=h(
                "schema10-prepared-version-v1", parse(models.Schema10PreparedVersion, version)
            ),
        )
    )
    return raw


def test_two_synthetic_items_preserve_guard_start_parent_schedule_and_original_owner():
    value = parse(models.Schema10PreparationManifest, ordinary_successor_specimen())
    restored = codec().decode_synthetic_manifest(
        codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash),
        expected_hash=value.manifest_hash,
    )
    assert len(restored.items) == 2 and len(restored.auxiliary_sources) == 1
    assert restored.items[1].base_hash == restored.items[0].candidate.candidate_hash
    first, second = [item.version.snapshot.buy_suspension for item in restored.items]
    assert first == second and first.effective_from.isoformat() == "2026-09-30T09:30:00+08:00"
    assert restored.continuity[0].owner_plan_version_id == restored.items[0].version.version_id
    assert restored.schedule[1].effective_trade_date == date(2026, 10, 9)


@pytest.mark.parametrize("mutation", ["base", "chronology", "mixed_asset", "future_owner"])
def test_two_item_crossbindings_reject_substitution(mutation):
    raw = ordinary_successor_specimen()
    if mutation == "base":
        raw["items"][1]["base_hash"] = "f" * 64
    elif mutation == "chronology":
        raw["schedule"].reverse()
    elif mutation == "mixed_asset":
        raw["items"][1]["version"]["snapshot"]["symbol"] = "000001.SZ"
    else:
        raw["items"][0]["mapping"]["bindings"][0]["source_id"] = raw["items"][1]["source"][
            "source_id"
        ]
    with pytest.raises(ValueError):
        parse(models.Schema10PreparationManifest, raw)


@pytest.mark.parametrize("mutation", ["raw", "stage", "normalization", "input", "index", "attempt"])
def test_nested_signed_input_mutations_are_not_resigned(mutation):
    raw = specimen()
    evidence = raw["inputs"][0]
    if mutation == "raw":
        evidence["inputs"]["derivation"]["raw_json"] += " "
    elif mutation == "stage":
        evidence["inputs"]["derivation"]["stages"][0]["output_hash"] = "f" * 64
    elif mutation == "normalization":
        evidence["inputs"]["normalization"]["evidence_hash"] = "f" * 64
    elif mutation == "input":
        evidence["evidence_hash"] = "f" * 64
    else:
        # Re-signing the input itself does not repair wrong consumer metadata.
        from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence

        evidence = PreparationInputEvidence.model_validate_json(canonical_json(evidence))
        values = evidence.model_dump(mode="python", exclude={"evidence_key", "evidence_hash"})
        values["inputs"] = evidence.inputs
        values["item_index" if mutation == "index" else "attempt_id"] = (
            256 if mutation == "index" else "unobserved-attempt"
        )
        evidence = PreparationInputEvidence.build(**values)
        raw["inputs"][0] = json.loads(canonical_json(evidence))
    with pytest.raises(ValueError):
        parse(models.Schema10PreparationManifest, raw)


def test_provider_finite_decimal_is_bounded_exactly_and_retains_original_bytes():
    from trade_plan_monitor.ai.plan_extraction import BuySuspensionPlanExtractionOutput
    from trade_plan_monitor.ai.source_derivation import SourceDerivationEvidence
    from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
    from trade_plan_monitor.state.source_coverage_values import CoverageInputs

    raw = specimen()
    observed = json.loads(raw["inputs"][0]["inputs"]["derivation"]["raw_json"])
    numeric = next(binding for binding in observed["bindings"] if type(binding["value"]) is int)
    numeric["value"] = float(numeric["value"])
    provider_raw = json.dumps(observed, ensure_ascii=False, indent=2)
    assert BuySuspensionPlanExtractionOutput.model_validate_json(provider_raw)
    assert models._parse_document(provider_raw, allow_decimal=True)
    evidence = PreparationInputEvidence.model_validate_json(canonical_json(raw["inputs"][0]))
    original_expected = parse(models.Schema10PreparationManifest, raw).manifest_hash
    derivation = evidence.inputs.derivation.model_dump(mode="python")
    derivation["raw_json"] = provider_raw
    derivation = SourceDerivationEvidence.build(
        **{
            key: value
            for key, value in derivation.items()
            if key not in {"evidence_hash", "raw_hash", "context_hash"}
        }
    )
    inputs = CoverageInputs.build(
        **{
            key: value
            for key, value in evidence.inputs.model_dump(mode="python").items()
            if key not in {"evidence_hash", "derivation", "normalization"}
        },
        derivation=derivation,
        normalization=evidence.inputs.normalization,
    )
    evidence = PreparationInputEvidence.build(
        **{
            key: value
            for key, value in evidence.model_dump(mode="python").items()
            if key not in {"evidence_hash", "evidence_key", "inputs"}
        },
        inputs=inputs,
    )
    raw["inputs"][0] = json.loads(canonical_json(evidence))
    value = parse(models.Schema10PreparationManifest, raw)
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_manifest(value, expected_hash=original_expected)
    wire = codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash)
    restored = codec().decode_synthetic_manifest(wire, expected_hash=value.manifest_hash)
    assert restored.inputs[0].inputs.derivation.raw_json.encode() == provider_raw.encode()
    assert (
        restored.inputs[0].inputs.derivation.raw_hash == sha256(provider_raw.encode()).hexdigest()
    )
    # This content preservation test does not assert normalization replay or fidelity.


@pytest.mark.parametrize("field", ["schema_version", "base_hash"])
def test_candidate_required_fields_are_not_inferred(field):
    raw = specimen()["items"][0]["candidate"]
    del raw[field]
    with pytest.raises(ValueError):
        parse(models.Schema10Candidate, raw)


def test_mutable_json_binding_is_rechecked_at_codec_and_hash_boundaries():
    value = parse(models.Schema10PreparationManifest, specimen())
    expected = value.manifest_hash
    bound = next(
        bound for bound in value.items[0].mapping.bindings if isinstance(bound.binding.value, list)
    )
    bound.binding.value.append("synthetic-tamper")
    with pytest.raises(ValueError):
        codec().encode_synthetic_manifest(value, expected_hash=expected)
    with pytest.raises(ValueError):
        _ = value.manifest_hash


def test_whole_file_and_source_byte_limits_are_independent():
    raw = specimen()
    raw["auxiliary_sources"][0]["documents"] = ["x" * 1_048_576] * 8
    with pytest.raises(ValueError, match="byte limit"):
        parse(models.Schema10PreparationManifest, raw)
    original = parse(models.Schema10PreparationManifest, specimen())
    with pytest.raises(ValueError, match="byte limit"):
        codec().decode_synthetic_manifest(
            b" " * (8 * 1_048_576 + 1), expected_hash=original.manifest_hash
        )


def test_auxiliary_owner_routes_are_exclusive_and_anchors_strict():
    raw = specimen()["auxiliary_sources"][0]
    anchor = dict(
        plan_version_id="synthetic-plan",
        review_id="synthetic-review",
        review_revision=1,
        coverage_revision=1,
        coverage_bundle_hash="a" * 64,
        coverage_evidence_hash="b" * 64,
        receipt_hash="c" * 64,
    )
    assert parse(models.Schema10CurrentPlanAnchor, anchor)
    raw.update(
        current_plan=anchor,
        legacy_preparation=dict(preparation_id="synthetic-old", manifest_hash="d" * 64),
    )
    with pytest.raises(ValueError):
        parse(models.Schema10AuxiliarySource, raw)
    for field in ("review_revision", "coverage_revision"):
        with pytest.raises(ValueError):
            parse(models.Schema10CurrentPlanAnchor, anchor | {field: True})


def test_old_nested_omissions_and_new_required_nulls_survive_exactly():
    value = parse(models.Schema10PreparationManifest, specimen())
    wire = json.loads(codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash))
    assert wire["items"][0]["source"]["authored_at"] is None
    assert "base_hash" in wire["items"][0]["candidate"]
    assert "supplement" in next(
        bound
        for bound in wire["items"][0]["mapping"]["bindings"]
        if bound["binding"]["origin"] == "HUMAN_SUPPLEMENT"
    )
    assert "repair_context_json" not in wire["items"][0]["attempts"]


def test_earlier_actual_account_snapshot_time_and_lot_cost_are_preserved():
    raw = specimen()
    account = dict(
        snapshot_at="2026-09-28T15:00:00+08:00",
        inventory_known=True,
        cash=dict(kind="UNKNOWN"),
        lots=[
            dict(
                lot_key="synthetic-earlier-owned-lot",
                bucket="TACTICAL",
                quantity=100,
                cost_basis_fen=253000,
                acquired_trade_date="2026-09-25",
                sellable_quantity=100,
                evidence="Synthetic actual supplied earlier snapshot",
            )
        ],
        opening_mark=None,
        evidence="Synthetic explicit older account, never inferred",
    )
    raw.update(account=account, account_origin="HUMAN_REVIEW")
    value = parse(models.Schema10PreparationManifest, raw)
    restored = codec().decode_synthetic_manifest(
        codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash),
        expected_hash=value.manifest_hash,
    )
    assert restored.account.snapshot_at.isoformat() == account["snapshot_at"]
    assert restored.account.accounting_cost_fen == 253000
    assert restored.account.lots[0].acquired_trade_date == date(2026, 9, 25)


def test_declared_late_source_availability_is_preserved_as_preparation_only():
    from datetime import datetime

    raw = specimen()
    item = raw["items"][0]
    item["source"]["available_at"] = "2026-10-01T09:30:00+08:00"
    source = parse(PreparationSource, item["source"])
    own_id = source.source_id
    item["mapping"].update(
        source_hash=source.binding_hash, available_at=source.execution_available_at
    )
    for bound in item["mapping"]["bindings"]:
        if bound["source_id"] == own_id:
            bound["source_hash"] = source.binding_hash
    from trade_plan_monitor.ai.update_review import BuySuspensionPlanCandidateReview

    review = parse(BuySuspensionPlanCandidateReview, item["mapping"])
    item["candidate"].update(
        source_hash=source.binding_hash,
        payload_json=canonical_json(review),
        evidence_hash=review.evidence_hash,
    )
    version = item["version"]
    version.update(
        available_at=source.execution_available_at,
        source_hashes=[source.binding_hash],
        evidence_hash=review.evidence_hash,
    )
    version["review"].update(
        source_hashes=[source.binding_hash], evidence_hash=review.evidence_hash
    )
    version["version_id"] = "schema10-prepared-" + h(
        "schema10-prepared-version-id-v1",
        dict(
            source_id=own_id,
            source_binding_hash=source.binding_hash,
            candidate_hash=h("schema10-preparation-candidate-v1", item["candidate"]),
            reviewed_at=datetime.fromisoformat(version["review"]["reviewed_at"]),
        ),
    )
    raw["schedule"][0]["version_hash"] = h(
        "schema10-prepared-version-v1", parse(models.Schema10PreparedVersion, version)
    )
    # This separate synthetic shape does not invent a new observed input or
    # mutate an original checkpoint to follow the changed source metadata.
    raw["inputs"] = []
    raw["continuity"] = []
    value = parse(models.Schema10PreparationManifest, raw)
    wire = codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash)
    restored = codec().decode_synthetic_manifest(wire, expected_hash=value.manifest_hash)
    assert restored.items[0].source.effective_trade_date == date(2026, 9, 30)
    assert restored.items[0].version.available_at.isoformat() == "2026-10-01T09:30:00+08:00"
    assert restored.items[0].version.retrospective
    assert restored.authority_granted is False


def test_initial_observed_wrapper_keeps_unresolved_checkpoint_and_cannot_prepare():
    from trade_plan_monitor.ai.plan_extraction import BuySuspensionPlanExtractionResult
    from trade_plan_monitor.ai.update_review import build_initial_review

    shape = _complete_synthetic_inspection_shape()
    original = shape["original_candidate"]
    source = shape["manifest_preview"]["items"][0]["source"]
    result = BuySuspensionPlanExtractionResult.model_validate_json(original["payload_json"])
    mapping = build_initial_review(result.draft, result.daily_mapping, source)
    raw = dict(
        source=source,
        source_revision=1,
        candidate_revision=1,
        candidate=original,
        mapping=mapping,
        base_hash=None,
        independent=True,
        attempts=[],
    )
    item = parse(models.Schema10Item, raw)
    expected = h("schema10-preparation-candidate-v1", item.candidate)
    assert (
        codec().decode_synthetic_candidate(
            codec().encode_synthetic_candidate(item.candidate, expected_hash=expected),
            expected_hash=expected,
        )
        == item.candidate
    )
    assert item.candidate.payload_kind == "INITIAL_RESULT" and item.candidate.issues
    raw["version"] = specimen()["items"][0]["version"]
    with pytest.raises(ValueError):
        parse(models.Schema10PreparedItem, raw)


def synthetic_materialized_item():
    """Existing pure materializer, with explicit unresolved synthetic scope issues."""
    from uuid import UUID

    from trade_plan_monitor.ai.plan_update_extraction import (
        BuySuspensionPlanUpdateExtractionOutput,
        BuySuspensionPlanUpdateExtractionResult,
    )
    from trade_plan_monitor.ai.update_review import context_from_review, materialize_extraction

    shape = _complete_synthetic_inspection_shape()
    base = shape["manifest_preview"]["items"][0]["mapping"]
    base_hash = "b" * 64
    raw = json.loads(shape["manifest_preview"]["inputs"][0].inputs.derivation.raw_json)
    raw.pop("contract_version")
    clause = raw["clauses"][0]["clause_id"]
    raw.update(
        schema_version="monitor-loop-update-extraction-v2",
        scope="EXPLICIT_CHANGES",
        scope_clause_ids=[clause],
        retain_unmentioned=True,
        operations=[dict(target="metadata", action="RETAIN", rule_id=None, clause_ids=[clause])],
    )
    output = parse(BuySuspensionPlanUpdateExtractionOutput, raw)
    source = PreparationSource(
        source_id="synthetic-update-source",
        text=shape["manifest_preview"]["items"][0]["source"].text,
        effective_trade_date=date(2026, 10, 9),
    )
    context = context_from_review(base, base_hash)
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
    result = BuySuspensionPlanUpdateExtractionResult(
        request_id=UUID(int=21),
        provider_id=UUID(int=22),
        model="synthetic-only",
        source_text_sha256=source.source_hash,
        source_id=source.source_id,
        source_binding_hash=source.binding_hash,
        base_hash=base_hash,
        authored_at=source.authored_at,
        available_at=source.available_at,
        effective_trade_date=source.effective_trade_date,
        output=output,
        evidence_hash=evidence_hash,
        usage=None,
    )
    materialized = materialize_extraction(base, base_hash, source, result)
    candidate = dict(
        schema_version="schema10-preparation-candidate-v1",
        payload_kind="MATERIALIZED_UPDATE",
        payload_json=canonical_json(materialized),
        validation="UNRESOLVED",
        evidence_hash=materialized.review.evidence_hash,
        issues=materialized.review.issues,
        source_revision=1,
        source_hash=source.binding_hash,
        base_hash=base_hash,
    )
    return dict(
        source=source,
        source_revision=1,
        candidate_revision=1,
        candidate=candidate,
        mapping=materialized.review,
        base_hash=base_hash,
        independent=False,
        attempts=[],
    )


def test_materialized_update_wrapper_retains_extraction_and_review_without_promoting_it():
    item = parse(models.Schema10Item, synthetic_materialized_item())
    expected = h("schema10-preparation-candidate-v1", item.candidate)
    restored = codec().decode_synthetic_candidate(
        codec().encode_synthetic_candidate(item.candidate, expected_hash=expected),
        expected_hash=expected,
    )
    assert restored.payload_kind == "MATERIALIZED_UPDATE"
    payload = json.loads(restored.payload_json)
    assert payload["schema_version"] == "monitor-loop-materialized-update-v2"
    assert payload["extraction"]["prompt_version"] == "monitor-loop-update-extract-v2"
    assert payload["review"]["schema_version"] == "monitor-loop-candidate-evidence-v2"
    assert restored.validation == "UNRESOLVED" and restored.issues


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_id", "substituted-source"),
        ("base_hash", "f" * 64),
        ("source_binding_hash", "f" * 64),
        ("effective_trade_date", "2026-10-10"),
        ("prompt_version", "monitor-loop-update-extract-v1"),
    ],
)
def test_materialized_update_extraction_metadata_rejects_substitution(field, value):
    raw = json.loads(canonical_json(synthetic_materialized_item()))
    payload = json.loads(raw["candidate"]["payload_json"])
    payload["extraction"][field] = value
    raw["candidate"]["payload_json"] = canonical_json(payload)
    with pytest.raises(ValueError):
        parse(models.Schema10Item, raw)


def finite_record(kind, **changes):
    raw = specimen()["continuity"][0]
    if kind == "RISK":
        payload = DailyRiskState(
            kind="ORDINARY_TECHNICAL",
            status="CLEAR",
            priority=3,
            target_core_qty=0,
            target_tactical_qty=0,
            involves_core=False,
            scope_evidence="Synthetic",
            evidence_ids=(),
            earliest_execution_date=date(2027, 1, 4),
            blockers=(),
            rule_id="risk-rule",
            **changes,
        )
        raw.update(
            id="synthetic-risk",
            lineage="original-risk",
            owner_plan_version_id=None,
            owner_review_id=None,
            owner_content_hash=None,
            owner_source_hash=None,
            owner_rule_id="risk-rule",
        )
    elif kind == "SIGNAL":
        payload = DailySignalState.model_validate(signal_payload() | changes)
        raw.update(
            id="synthetic-signal",
            lineage=payload.lineage,
            owner_plan_version_id=payload.plan_version_id,
            owner_review_id=payload.review_id,
            owner_content_hash=None,
            owner_source_hash=None,
            owner_rule_id=payload.rule_id,
        )
    elif kind == "POSITION":
        payload = DailyPositionState(
            simulation_version="daily-simulation-v1",
            initialized_at=changes.pop("initialized_at", "2026-09-30T09:35:00+08:00"),
            initial_core_qty=0,
            initial_tactical_qty=0,
            batches=(),
            **changes,
        )
        raw.update(
            id="synthetic-position",
            lineage="original-position",
            owner_plan_version_id=None,
            owner_review_id=None,
            owner_content_hash=None,
            owner_source_hash=None,
            owner_rule_id=None,
        )
    else:
        payload = DailyBuySuspensionState.model_validate(
            state_payload(symbol=raw["symbol"], **changes)
        )
        raw.update(
            id=buy_suspension_record_id(payload.symbol, payload.owner_plan_version_id),
            lineage=payload.owner_plan_version_id,
            owner_plan_version_id=payload.owner_plan_version_id,
            owner_review_id=payload.review_id,
            owner_content_hash=payload.content_hash,
            owner_source_hash=payload.source_hash,
            owner_rule_id=None,
        )
    raw.update(
        kind=kind,
        payload=payload.model_dump(mode="json"),
        payload_json=canonical_json(payload.model_dump(mode="json")),
    )
    return raw


def test_risk_rule_owner_conflict_rejects_without_fabricating_absent_anchors():
    raw = finite_record("RISK")
    assert parse(models.Schema10ContinuityRecord, raw).owner_plan_version_id is None
    raw["owner_rule_id"] = "substituted-rule"
    with pytest.raises(ValueError, match="risk owner rule"):
        parse(models.Schema10ContinuityRecord, raw)


@pytest.mark.parametrize(
    "kind,changes",
    [
        ("BUY_SUSPENSION", dict(evaluated_at="2026-11-18T09:35:00+08:00")),
        ("RISK", dict(verified_at="2026-11-18T09:35:00+08:00")),
        ("RISK", dict(fulfilled_at="2026-11-18T09:35:00+08:00")),
        ("SIGNAL", dict(confirmed_at="2026-11-18T09:35:00+08:00")),
        ("POSITION", dict(initialized_at="2026-11-18T09:35:00+08:00")),
    ],
)
def test_finite_actual_observation_times_cannot_follow_capture_cutoff(kind, changes):
    raw = specimen()
    raw["continuity"] = [finite_record(kind, **changes)]
    assert parse(models.Schema10ContinuityRecord, raw["continuity"][0])
    with pytest.raises(ValueError, match="observation after cutoff"):
        parse(models.Schema10PreparationManifest, raw)


def test_future_execution_parameter_is_preserved_without_becoming_an_observed_event():
    raw = specimen()
    raw["continuity"] = [finite_record("RISK")]
    value = parse(models.Schema10PreparationManifest, raw)
    assert value.continuity[0].payload.earliest_execution_date == date(2027, 1, 4)
    assert value.continuity[0].owner_plan_version_id is None
    assert value.authority_granted is False


def test_observed_attempt_keeps_legacy_nested_omissions_and_rejects_stale_source():
    raw = specimen()
    item = raw["items"][0]
    attempt = dict(
        attempt_id=raw["inputs"][0]["attempt_id"],
        source_revision=1,
        source_hash=item["candidate"]["source_hash"],
        base_hash=None,
        status="SUCCEEDED",
        started_at="2026-11-17T11:59:00+08:00",
        finished_at="2026-11-17T12:00:00+08:00",
        error_code=None,
        retryable=False,
    )
    item["attempts"] = [attempt]
    value = parse(models.Schema10PreparationManifest, raw)
    wire = codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash)
    embedded = json.loads(wire)["items"][0]["attempts"][0]
    assert "repair_context_json" not in embedded and "repair_feedback" not in embedded
    assert codec().decode_synthetic_manifest(wire, expected_hash=value.manifest_hash) == value
    attempt["source_hash"] = "a" * 64
    with pytest.raises(ValueError, match="attempt source/base"):
        parse(models.Schema10PreparationManifest, raw)


def replace_input_checkpoint(raw, *, candidate_json, candidate_hash):
    from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence

    original = PreparationInputEvidence.model_validate_json(canonical_json(raw["inputs"][0]))
    values = original.model_dump(mode="python", exclude={"evidence_hash", "evidence_key"})
    values.update(
        inputs=original.inputs, candidate_json=candidate_json, candidate_hash=candidate_hash
    )
    raw["inputs"][0] = json.loads(canonical_json(PreparationInputEvidence.build(**values)))


def test_same_payload_original_unresolved_wrapper_is_not_misidentified_as_current_wrapper():
    raw = specimen()
    current = raw["items"][0]["candidate"]
    original = current | dict(validation="UNRESOLVED", issues=["SYNTHETIC_ORIGINAL_UNRESOLVED"])
    expected_original = h("schema10-preparation-candidate-v1", original)
    expected_current = h("schema10-preparation-candidate-v1", current)
    assert expected_original != expected_current
    replace_input_checkpoint(
        raw, candidate_json=original["payload_json"], candidate_hash=expected_original
    )
    value = parse(models.Schema10PreparationManifest, raw)
    restored = codec().decode_synthetic_manifest(
        codec().encode_synthetic_manifest(value, expected_hash=value.manifest_hash),
        expected_hash=value.manifest_hash,
    )
    assert restored.inputs[0].candidate_json == restored.items[0].candidate.payload_json
    assert restored.inputs[0].candidate_hash == expected_original
    assert restored.items[0].candidate.candidate_hash == expected_current
    # The omitted original wrapper/operation remains a later trusted-owner check.


def test_current_wrapper_hash_cannot_name_a_different_observed_payload():
    raw = specimen()
    current_hash = h("schema10-preparation-candidate-v1", raw["items"][0]["candidate"])
    different_payload = raw["inputs"][0]["candidate_json"]
    assert different_payload != raw["items"][0]["candidate"]["payload_json"]
    replace_input_checkpoint(raw, candidate_json=different_payload, candidate_hash=current_hash)
    with pytest.raises(ValueError, match="matching input checkpoint payload differs"):
        parse(models.Schema10PreparationManifest, raw)


def unified_observation_record(kind, session_dates, *, child=False):
    """Native finite evidence permits untyped session dates; retain its JSON as supplied."""
    from trade_plan_monitor.decision.unified_conditions import UnifiedConditionEvidence

    observed = UnifiedConditionEvidence.model_validate(
        dict(
            outcome="SATISFIED",
            condition=dict(type="MINUTE_CLOSE_BELOW", timeframe_minutes=5, price_fen=2420),
            session_dates=tuple(session_dates),
        )
    )
    if child:
        observed = UnifiedConditionEvidence(
            outcome="SATISFIED", condition=observed.condition, children=(observed,)
        )
    raw = finite_record(kind)
    key = "technical_evidence" if kind == "RISK" else "evidence"
    raw["payload"][key] = [observed.model_dump(mode="json")]
    raw["payload_json"] = canonical_json(raw["payload"])
    return raw


@pytest.mark.parametrize("kind", ["RISK", "SIGNAL"])
def test_native_unified_observation_dates_survive_json_reread(kind):
    raw = specimen()
    raw["continuity"] = [unified_observation_record(kind, ["2026-09-30"])]
    assert parse(models.Schema10ContinuityRecord, raw["continuity"][0])
    value = parse(models.Schema10PreparationManifest, raw)
    expected = h("schema10-preparation-manifest-v1", value)
    wire = codec().encode_synthetic_manifest(value, expected_hash=expected)
    restored = codec().decode_synthetic_manifest(wire, expected_hash=expected)
    assert restored == value
    assert restored.continuity[0].payload_json == raw["continuity"][0]["payload_json"]
    assert wire == canonical_json(restored).encode()


@pytest.mark.parametrize("kind", ["RISK", "SIGNAL"])
@pytest.mark.parametrize("child", [False, True])
def test_native_unified_historical_date_objects_and_children_preserve_content(kind, child):
    raw = specimen()
    raw["continuity"] = [unified_observation_record(kind, [date(2026, 9, 30)], child=child)]
    before = raw["continuity"][0]["payload_json"]
    value = parse(models.Schema10PreparationManifest, raw)
    expected = h("schema10-preparation-manifest-v1", value)
    wire = codec().encode_synthetic_manifest(value, expected_hash=expected)
    restored = codec().decode_synthetic_manifest(wire, expected_hash=expected)
    assert restored == value and restored.manifest_hash == expected
    assert restored.continuity[0].payload_json == before
    assert json.loads(wire)["continuity"][0]["payload"] == raw["continuity"][0]["payload"]
    assert wire == canonical_json(restored).encode()


@pytest.mark.parametrize("kind", ["RISK", "SIGNAL"])
def test_native_in_memory_date_observations_are_only_read_for_cutoff(kind):
    from trade_plan_monitor.decision.unified_conditions import UnifiedConditionEvidence

    record = parse(models.Schema10ContinuityRecord, finite_record(kind))
    day = date(2026, 9, 30)
    observed = UnifiedConditionEvidence.model_validate(
        dict(
            outcome="SATISFIED",
            condition=dict(type="MINUTE_CLOSE_BELOW", timeframe_minutes=5, price_fen=2420),
            session_dates=(day,),
        )
    )
    key = "technical_evidence" if kind == "RISK" else "evidence"
    payload_values = record.payload.model_dump(mode="python")
    payload_values[key] = (observed,)
    payload = type(record.payload).model_validate(payload_values)
    assert getattr(payload, key)[0].session_dates == (day,)
    # All other metadata was already validated. Keep the native in-memory date
    # branch for this read-only check, before the canonical wire turns it into ISO.
    native_record = models.Schema10ContinuityRecord.model_construct(
        **(record.model_dump(mode="python") | dict(payload=payload))
    )
    original_json = canonical_json(payload)
    native_record.require_observed_by(
        parse(models.Schema10PreparationManifest, specimen()).reviewed_at
    )
    assert getattr(native_record.payload, key)[0].session_dates == (day,)
    assert canonical_json(native_record.payload) == original_json


@pytest.mark.parametrize("kind", ["RISK", "SIGNAL"])
@pytest.mark.parametrize("child", [False, True])
def test_native_unified_future_observation_dates_reject_without_clamping(kind, child):
    raw = specimen()
    raw["continuity"] = [unified_observation_record(kind, ["2026-11-18"], child=child)]
    before = raw["continuity"][0]["payload_json"]
    with pytest.raises(ValueError, match="continuity observation after cutoff"):
        parse(models.Schema10PreparationManifest, raw)
    assert raw["continuity"][0]["payload_json"] == before
    assert "2026-11-18" in before


@pytest.mark.parametrize("kind", ["RISK", "SIGNAL"])
@pytest.mark.parametrize("bad", ["2026-02-30", "20260930", "2026-09-30T09:35:00+08:00", 42, None])
def test_native_unified_invalid_observation_date_rejects_as_sanitized_value_error(kind, bad):
    raw = specimen()
    raw["continuity"] = [unified_observation_record(kind, [bad], child=True)]
    before = raw["continuity"][0]["payload_json"]
    with pytest.raises(ValueError, match="invalid continuity observation date"):
        parse(models.Schema10PreparationManifest, raw)
    assert raw["continuity"][0]["payload_json"] == before


def b1_create_command_payload():
    raw = specimen()
    return dict(
        schema_version="schema10-preparation-create-v1",
        preparation_id="synthetic-b1",
        source=raw["items"][0]["source"],
        auxiliary_sources=raw["auxiliary_sources"],
        reviewed_base=None,
        evidence_class="SYNTHETIC_CONTRACT",
    )


def test_b1_frozen_create_command_and_new_dispatch_are_available():
    model = getattr(models, "Schema10CreateCommand", None)
    assert model is not None, "Frozen SFP-05 create-command DTO is not implemented"
    value = parse(model, b1_create_command_payload())
    encode = getattr(codec(), "encode_synthetic_command", None)
    decode = getattr(codec(), "decode_synthetic_command", None)
    assert callable(encode) and callable(decode), (
        "Frozen new-command codec dispatch is not implemented"
    )
    expected = h(
        "schema10-preparation-command-v1",
        dict(operation="CREATE_SINGLE", preparation_id=value.preparation_id, payload=value),
    )
    wire = encode(value, expected_hash=expected)
    assert wire == canonical_json(value).encode()
    assert decode(wire, expected_hash=expected) == value


def b1_record_payload(status="CANDIDATE", *, workflow="SINGLE"):
    raw = specimen()
    items = [
        dict((key, value) for key, value in item.items() if key != "version")
        | dict(status="CANDIDATE")
        for item in raw["items"]
    ]
    if status == "DRAFT":
        items[0].update(candidate=None, mapping=None, candidate_revision=0, status="DRAFT")
    elif status == "FAILED":
        items[0]["status"] = "FAILED"
    record = dict(
        schema_version="schema10-preparation-record-v1",
        preparation_id="synthetic-b1",
        revision=2,
        workflow=workflow,
        evidence_class="SYNTHETIC_CONTRACT",
        reviewed_base=None,
        items=items,
        auxiliary_sources=raw["auxiliary_sources"],
        inputs=[] if status == "DRAFT" else raw["inputs"],
        status=status,
        review_revision=0,
        review=None,
        manifest=None,
        created_at="2026-11-17T11:00:00+08:00",
        updated_at="2026-11-17T12:00:00+08:00",
    )
    if status == "REVIEWED":
        raw.update(preparation_id=record["preparation_id"], revision=record["revision"])
        record["manifest"] = raw
        if workflow == "SINGLE":
            item = items[0]
            binding = dict(
                source_id=item["source"]["source_id"],
                source_revision=item["source_revision"],
                candidate_revision=item["candidate_revision"],
                candidate_hash=h("schema10-preparation-candidate-v1", item["candidate"]),
                evidence_hash=item["candidate"]["evidence_hash"],
                base_hash=item["base_hash"],
            )
            record.update(
                review_revision=1,
                review=dict(
                    items=[binding],
                    confirmed=True,
                    evidence="Synthetic explicit review; no actual receipt.",
                    reviewed_at=raw["reviewed_at"],
                ),
            )
    return record


@pytest.mark.parametrize("missing", ["candidate", "mapping"])
def test_b1_failed_partial_checkpoint_is_preserved_but_cannot_be_prepared(missing):
    raw = b1_record_payload("FAILED")
    item_raw = raw["items"][0]
    item_raw[missing] = None
    value = parse(models.Schema10PreparationRecord, raw)
    assert getattr(value.items[0], missing) is None
    assert value.items[0].candidate_revision == item_raw["candidate_revision"]
    expected = canonical_json(value).encode()
    wire = codec().encode_synthetic_record(value, expected_bytes=expected)
    restored = codec().decode_synthetic_record(wire, expected_bytes=expected)
    assert restored == value and json.loads(wire)["items"][0] == item_raw
    assert restored.inputs[0].candidate_json == raw["inputs"][0]["candidate_json"]
    assert restored.inputs[0].evidence_hash == raw["inputs"][0]["evidence_hash"]
    prepared = item_raw | dict(version=specimen()["items"][0]["version"])
    prepared.pop("status")
    with pytest.raises(ValueError):
        parse(models.Schema10PreparedItem, prepared)
    complete = b1_record_payload("REVIEWED")
    review = dict(
        schema_version="schema10-preparation-review-command-v1",
        preparation_id=value.preparation_id,
        expected_revision=value.revision,
        items=complete["review"]["items"],
        confirmed=True,
        evidence="Synthetic review attempt",
        account=None,
        account_origin="ABSENT",
        opening_evidence=None,
        continuity=[],
    )
    command = parse(models.Schema10ReviewCommand, review)
    with pytest.raises(ValueError):
        codec().encode_synthetic_command(
            command,
            expected_hash=command.request_hash,
            context=value,
            expected_context_bytes=expected,
        )


def b1_binding(item):
    return dict(
        source_id=item["source"]["source_id"],
        source_revision=item["source_revision"],
        candidate_revision=item["candidate_revision"],
        candidate_hash=h("schema10-preparation-candidate-v1", item["candidate"]),
        evidence_hash=item["candidate"]["evidence_hash"],
        base_hash=item["base_hash"],
    )


def b1_command_payload(kind):
    record = b1_record_payload()
    common = dict(preparation_id=record["preparation_id"], expected_revision=record["revision"])
    if kind == "create":
        return b1_create_command_payload()
    if kind == "compose":
        return dict(
            schema_version="schema10-preparation-compose-v1",
            preparation_id="synthetic-b1-composition",
            plans=[dict(preparation_id="synthetic-parent-a", manifest_hash="a" * 64)],
            evidence_class="SYNTHETIC_CONTRACT",
        )
    if kind == "candidate":
        return common | dict(
            schema_version="schema10-preparation-candidate-command-v1",
            item_index=0,
            candidate=record["items"][0]["candidate"],
            mapping=record["items"][0]["mapping"],
            input=None,
            attempt=None,
        )
    if kind == "correct":
        from tests.unit.test_plan_buy_suspension_coverage import complete_suspension_case

        draft, _, mapping, _ = complete_suspension_case(clarified=True)
        return common | dict(
            schema_version="schema10-preparation-correct-v1",
            item_index=0,
            binding=b1_binding(record["items"][0]),
            confirmed=True,
            evidence="Synthetic explicit correction",
            draft=draft,
            mapping=mapping,
            update=None,
        )
    return common | dict(
        schema_version="schema10-preparation-review-command-v1",
        items=[b1_binding(record["items"][0])],
        confirmed=True,
        evidence="Synthetic explicit review; no actual receipt.",
        account=None,
        account_origin="ABSENT",
        opening_evidence=None,
        continuity=specimen()["continuity"],
    )


def b1_command_model(kind):
    return getattr(
        models,
        "Schema10"
        + dict(
            create="Create",
            candidate="Candidate",
            correct="Correct",
            review="Review",
            compose="Compose",
        )[kind]
        + "Command",
    )


def b1_response(kind):
    command = parse(b1_command_model(kind), b1_command_payload(kind))
    context = None
    if kind == "create":
        raw = b1_record_payload("DRAFT")
        raw.update(revision=1, inputs=[])
    elif kind == "compose":
        raw = b1_record_payload("REVIEWED", workflow="COMPOSITION")
        raw.update(preparation_id=command.preparation_id, revision=1)
        raw["manifest"].update(preparation_id=command.preparation_id, revision=1)
    else:
        before = b1_record_payload()
        context = parse(models.Schema10PreparationRecord, before)
        raw = b1_record_payload("REVIEWED" if kind == "review" else "CANDIDATE")
        raw["revision"] = context.revision + 1
        raw["updated_at"] = "2026-11-17T12:01:00+08:00"
        if kind == "review":
            raw["manifest"]["revision"] = raw["revision"]
        else:
            raw["items"][0]["candidate_revision"] += 1
            if kind == "candidate":
                raw["items"][0].update(
                    candidate=json.loads(canonical_json(command.candidate)),
                    mapping=json.loads(canonical_json(command.mapping)),
                )
    value = parse(
        models.Schema10OperationResponse,
        dict(
            schema_version="schema10-preparation-response-v1",
            operation=dict(
                create="CREATE_SINGLE",
                candidate="PUT_CANDIDATE",
                correct="CORRECT_ITEM",
                review="REVIEW_AND_FREEZE",
                compose="COMPOSE_REVIEWED",
            )[kind],
            command_id="synthetic-b1-command-" + kind,
            request_hash=h(
                "schema10-preparation-command-v1",
                dict(
                    operation=command.operation,
                    preparation_id=command.preparation_id,
                    payload=command,
                ),
            ),
            record=raw,
        ),
    )
    return command, value, context


@pytest.mark.parametrize("kind", ["create", "candidate", "correct", "review", "compose"])
def test_b1_all_five_commands_roundtrip_with_independent_request_preimage(kind):
    command = parse(b1_command_model(kind), b1_command_payload(kind))
    context = (
        None
        if kind in {"create", "compose"}
        else parse(models.Schema10PreparationRecord, b1_record_payload())
    )
    kwargs = (
        dict(context=context, expected_context_bytes=canonical_json(context).encode())
        if context
        else {}
    )
    expected = h(
        "schema10-preparation-command-v1",
        dict(operation=command.operation, preparation_id=command.preparation_id, payload=command),
    )
    wire = codec().encode_synthetic_command(command, expected_hash=expected, **kwargs)
    assert command.request_hash == expected
    assert wire == canonical_json(command).encode()
    assert codec().decode_synthetic_command(wire, expected_hash=expected, **kwargs) == command
    assert "operation" not in json.loads(wire) and "request_hash" not in json.loads(wire)
    with pytest.raises(ValueError, match="hash"):
        codec().decode_synthetic_command(wire, expected_hash="f" * 64, **kwargs)


@pytest.mark.parametrize("kind", ["create", "candidate", "correct", "review", "compose"])
def test_b1_operation_response_uses_full_response_domain_and_exact_command(kind):
    command, response, context = b1_response(kind)
    kwargs = dict(command=command)
    if context is not None:
        kwargs.update(context=context, expected_context_bytes=canonical_json(context).encode())
    expected = h("schema10-preparation-response-v1", response)
    assert response.response_hash == expected
    wire = codec().encode_synthetic_response(response, expected_hash=expected, **kwargs)
    assert wire == canonical_json(response).encode()
    assert codec().decode_synthetic_response(wire, expected_hash=expected, **kwargs) == response
    assert (
        not {"response_hash", "review_receipt", "lineage", "proofs", "work_claim"}
        & json.loads(wire).keys()
    )
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_response(response, expected_hash="f" * 64, **kwargs)


@pytest.mark.parametrize(
    "kind",
    [
        "create",
        "candidate",
        "correct",
        "review",
        "compose",
        "record_item",
        "declaration",
        "record",
        "response",
    ],
)
def test_b1_each_new_dto_has_only_required_fields(kind):
    if kind in {"create", "candidate", "correct", "review", "compose"}:
        model, raw = b1_command_model(kind), b1_command_payload(kind)
    elif kind == "record_item":
        model, raw = models.Schema10RecordItem, b1_record_payload()["items"][0]
    elif kind == "declaration":
        model, raw = models.Schema10ReviewDeclaration, b1_record_payload("REVIEWED")["review"]
    elif kind == "record":
        model, raw = models.Schema10PreparationRecord, b1_record_payload()
    else:
        model, raw = models.Schema10OperationResponse, b1_response("review")[1]
    raw = json.loads(canonical_json(raw))
    assert parse(model, raw)
    assert all(field.is_required() for field in model.model_fields.values())
    for field in model.model_fields:
        missing = dict(raw)
        del missing[field]
        with pytest.raises(ValueError):
            parse(model, missing)
    with pytest.raises(ValueError):
        parse(model, raw | dict(invented_authority=True))


@pytest.mark.parametrize("status", ["DRAFT", "CANDIDATE", "FAILED", "REVIEWED"])
def test_b1_single_record_states_keep_exact_c_bytes_without_record_hash(status):
    value = parse(models.Schema10PreparationRecord, b1_record_payload(status))
    expected = canonical_json(value).encode()
    assert (
        codec().decode_synthetic_record(
            codec().encode_synthetic_record(value, expected_bytes=expected), expected_bytes=expected
        )
        == value
    )
    assert "record_hash" not in json.loads(expected) and not hasattr(value, "record_hash")
    with pytest.raises(ValueError, match="bytes"):
        codec().encode_synthetic_record(value, expected_bytes=expected + b"\n")
    if status == "REVIEWED":
        assert value.original_review_hash == h(
            "schema10-preparation-original-review-v1", value.review
        )
    else:
        with pytest.raises(ValueError, match="explicit SINGLE"):
            _ = value.original_review_hash


def test_b1_composition_keeps_null_review_zero_revision_and_no_original_review_identity():
    value = parse(
        models.Schema10PreparationRecord, b1_record_payload("REVIEWED", workflow="COMPOSITION")
    )
    expected = canonical_json(value).encode()
    restored = codec().decode_synthetic_record(expected, expected_bytes=expected)
    assert restored.review is None and restored.review_revision == 0
    with pytest.raises(ValueError, match="explicit SINGLE"):
        _ = restored.original_review_hash
    assert "lineage" not in json.loads(expected)
    # Detached lineage/current owner checks are deliberately absent from B1.


@pytest.mark.parametrize("kind", ["correct", "review", "declaration"])
@pytest.mark.parametrize("bad", [1, 0, "true", False])
def test_b1_confirmation_is_an_exact_true_bool(kind, bad):
    if kind == "declaration":
        model, raw = models.Schema10ReviewDeclaration, b1_record_payload("REVIEWED")["review"]
    else:
        model, raw = b1_command_model(kind), b1_command_payload(kind)
    with pytest.raises(ValueError, match="exact true"):
        parse(model, raw | dict(confirmed=bad))


@pytest.mark.parametrize("kind", ["candidate", "correct", "review"])
def test_b1_unmarked_commands_need_pinned_synthetic_record_context(kind):
    value = parse(b1_command_model(kind), b1_command_payload(kind))
    expected = value.request_hash
    with pytest.raises(ValueError, match="context"):
        codec().encode_synthetic_command(value, expected_hash=expected)
    context = parse(models.Schema10PreparationRecord, b1_record_payload())
    with pytest.raises(ValueError, match="bytes"):
        codec().encode_synthetic_command(value, expected_hash=expected, context=context)
    original_bytes = canonical_json(context).encode()
    raw = b1_record_payload()
    raw["auxiliary_sources"][0]["documents"][0] += " "
    changed = parse(models.Schema10PreparationRecord, raw)
    with pytest.raises(ValueError, match="bytes"):
        codec().encode_synthetic_command(
            value, expected_hash=expected, context=changed, expected_context_bytes=original_bytes
        )


@pytest.mark.parametrize("kind", ["create", "compose", "record", "response", "unmarked_context"])
def test_b1_private_codecs_refuse_actual_markers_even_with_self_consistent_expected_identity(kind):
    if kind in {"create", "compose"}:
        raw = b1_command_payload(kind) | dict(evidence_class="ACTUAL_SOURCE")
        value = parse(b1_command_model(kind), raw)
        with pytest.raises(ValueError, match="ACTUAL_SOURCE"):
            codec().encode_synthetic_command(value, expected_hash=value.request_hash)
    elif kind == "record":
        raw = b1_record_payload() | dict(evidence_class="ACTUAL_SOURCE")
        value = parse(models.Schema10PreparationRecord, raw)
        with pytest.raises(ValueError, match="ACTUAL_SOURCE"):
            codec().decode_synthetic_record(
                canonical_json(value).encode(), expected_bytes=canonical_json(value).encode()
            )
    elif kind == "response":
        command, value, context = b1_response("review")
        raw = json.loads(canonical_json(value))
        raw["record"]["evidence_class"] = raw["record"]["manifest"]["evidence_class"] = (
            "ACTUAL_SOURCE"
        )
        value = parse(models.Schema10OperationResponse, raw)
        with pytest.raises(ValueError, match="ACTUAL_SOURCE"):
            codec().encode_synthetic_response(
                value,
                expected_hash=value.response_hash,
                command=command,
                context=context,
                expected_context_bytes=canonical_json(context).encode(),
            )
    else:
        value = parse(models.Schema10ReviewCommand, b1_command_payload("review"))
        context = parse(
            models.Schema10PreparationRecord,
            b1_record_payload() | dict(evidence_class="ACTUAL_SOURCE"),
        )
        with pytest.raises(ValueError, match="ACTUAL_SOURCE"):
            codec().encode_synthetic_command(
                value,
                expected_hash=value.request_hash,
                context=context,
                expected_context_bytes=canonical_json(context).encode(),
            )


def b1_dependent_record_payload(manifest=None):
    manifest = ordinary_successor_specimen() if manifest is None else manifest
    raw = b1_record_payload()
    raw["items"] = [
        dict((key, value) for key, value in item.items() if key != "version")
        | dict(status="CANDIDATE")
        for item in manifest["items"]
    ]
    raw["reviewed_base"] = dict(
        preparation_id=specimen()["preparation_id"],
        manifest_hash=h(
            "schema10-preparation-manifest-v1",
            parse(models.Schema10PreparationManifest, specimen()),
        ),
    )
    return raw


def test_b1_dependent_single_preserves_prefix_tail_and_reference_without_authenticating_owner():
    raw = b1_dependent_record_payload()
    command_raw = b1_create_command_payload()
    command_raw.update(
        source=raw["items"][-1]["source"], auxiliary_sources=[], reviewed_base=raw["reviewed_base"]
    )
    raw.update(revision=1, status="DRAFT")
    raw["items"][-1].update(candidate=None, mapping=None, candidate_revision=0, status="DRAFT")
    record = parse(models.Schema10PreparationRecord, raw)
    expected = canonical_json(record).encode()
    assert codec().decode_synthetic_record(expected, expected_bytes=expected) == record
    command = parse(models.Schema10CreateCommand, command_raw)
    response = parse(
        models.Schema10OperationResponse,
        dict(
            schema_version="schema10-preparation-response-v1",
            operation="CREATE_SINGLE",
            command_id="synthetic-dependent-create",
            request_hash=command.request_hash,
            record=record,
        ),
    )
    wire = codec().encode_synthetic_response(
        response, expected_hash=response.response_hash, command=command
    )
    assert (
        codec().decode_synthetic_response(
            wire, expected_hash=response.response_hash, command=command
        )
        == response
    )
    assert record.items[-1].base_hash == record.items[0].candidate.candidate_hash
    assert record.items[-1].mapping is None and record.items[-1].candidate is None
    assert record.inputs[0].preparation_id == specimen()["inputs"][0]["preparation_id"]
    assert not hasattr(record, "work_claim")
    # No supplied reference was resolved or authenticated as an actual current parent.


def b1_compact_manifest_specimen():
    """Complete smaller synthetic policy; the larger proof-rich specimen stays unchanged."""
    from tests.integration.test_market_linkage_review import source_mapping
    from tests.unit.test_plan_buy_suspension_contract import suspension_payload

    from trade_plan_monitor.ai.plan_extraction import (
        BuySuspensionPlanExtractionOutput,
        BuySuspensionPlanExtractionResult,
    )
    from trade_plan_monitor.ai.source_derivation import DerivationStage, SourceDerivationEvidence
    from trade_plan_monitor.ai.source_normalization import capture_normalization
    from trade_plan_monitor.ai.update_review import build_initial_review
    from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
    from trade_plan_monitor.domain.plan_hash import plan_sha256
    from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft
    from trade_plan_monitor.state.source_coverage_values import CoverageInputs

    raw = specimen()
    item = raw["items"][0]
    payload = suspension_payload()
    # One ordinary risk branch is a separate synthetic policy, not an abridged
    # source/proof serialization of the original two-branch specimen.
    payload["risk_branches"] = payload["risk_branches"][:1]
    draft = parse(BuySuspensionPlanDraft, payload)
    text, mapping = source_mapping(draft)
    source = parse(PreparationSource, item["source"] | dict(text=text))
    review = build_initial_review(draft, mapping, source)
    assert not review.issues
    output = BuySuspensionPlanExtractionOutput(
        contract_version="plan-buy-suspension-extraction-v1",
        draft=draft, clauses=mapping.clauses, bindings=mapping.bindings,
    )
    provider_json = json.dumps(output.model_dump(mode="json"), ensure_ascii=False, indent=2)
    derivation = SourceDerivationEvidence.build(
        kind="FULL_DRAFT", source_hash=source.source_hash, raw_json=provider_json,
        context_json=None, base_hash=None,
        stages=(DerivationStage.build(
            phase="SOURCE_NORMALIZED", output_json=canonical_json(output),
        ),),
    )
    inputs = CoverageInputs.build(
        source_hash=source.source_hash, source_binding_hash=source.binding_hash,
        normalization=capture_normalization(
            draft.model_dump(mode="json"), draft.model_dump(mode="json"), text,
        ),
        derivation=derivation,
    )
    prior_result = json.loads(raw["inputs"][0]["candidate_json"])
    result = parse(BuySuspensionPlanExtractionResult, prior_result | dict(
        source_text_sha256=source.source_hash,
        draft=draft, daily_mapping=mapping,
    ))
    original = item["candidate"] | dict(
        payload_kind="INITIAL_RESULT", payload_json=canonical_json(result),
        evidence_hash=review.evidence_hash, source_hash=source.binding_hash,
    )
    raw["inputs"] = [PreparationInputEvidence.build(
        preparation_id=raw["inputs"][0]["preparation_id"], item_index=0,
        attempt_id=str(result.request_id), source_binding_hash=source.binding_hash,
        candidate_hash=h("schema10-preparation-candidate-v1", original),
        candidate_json=original["payload_json"], inputs=inputs,
        created_at=datetime.fromisoformat(raw["reviewed_at"]),
    )]
    item.update(source=source, mapping=review, candidate=original | dict(
        payload_kind="HUMAN_REVIEW", payload_json=canonical_json(review),
    ))
    version = item["version"]
    version.update(
        plan_hash=plan_sha256(draft.to_executable()), snapshot=draft.to_executable(),
        source_hashes=[source.binding_hash], evidence_hash=review.evidence_hash,
    )
    version["review"].update(
        content_hash=daily_draft_content_sha256(draft),
        source_hashes=[source.binding_hash], evidence_hash=review.evidence_hash,
    )
    version["version_id"] = "schema10-prepared-" + h(
        "schema10-prepared-version-id-v1", dict(
            source_id=source.source_id, source_binding_hash=source.binding_hash,
            candidate_hash=h("schema10-preparation-candidate-v1", item["candidate"]),
            reviewed_at=parse(models.Schema10PreparedVersion, version).review.reviewed_at,
        ),
    )
    raw["schedule"][0]["version_hash"] = h(
        "schema10-prepared-version-v1", parse(models.Schema10PreparedVersion, version),
    )
    state = parse(DailyBuySuspensionState, state_payload(
        symbol=draft.symbol, owner_plan_version_id=version["version_id"],
        content_hash=daily_draft_content_sha256(draft), source_hash=source.source_hash,
        definition=version["snapshot"].buy_suspension,
    ))
    raw["continuity"][0].update(
        id=buy_suspension_record_id(state.symbol, state.owner_plan_version_id),
        lineage=state.owner_plan_version_id, payload=state,
        payload_json=canonical_json(state.model_dump(mode="json")),
        owner_plan_version_id=state.owner_plan_version_id, owner_review_id=state.review_id,
        owner_content_hash=state.content_hash, owner_source_hash=state.source_hash,
    )
    return json.loads(canonical_json(raw))


def b1_composition_record_payload(manifest):
    raw = b1_dependent_record_payload(manifest)
    raw.update(workflow="COMPOSITION", reviewed_base=None, status="REVIEWED", revision=1)
    manifest.update(preparation_id=raw["preparation_id"], revision=1)
    raw["manifest"] = manifest
    raw["inputs"] = manifest["inputs"]
    return raw


def test_b1_two_item_composition_retains_existing_versions_and_null_own_review():
    initial = b1_compact_manifest_specimen()
    manifest = ordinary_successor_specimen(initial)
    manifest["preparation_id"] = "synthetic-successor-single"
    selected = [
        dict(
            preparation_id=owner["preparation_id"],
            manifest_hash=h(
                "schema10-preparation-manifest-v1",
                parse(models.Schema10PreparationManifest, owner),
            ),
        )
        for owner in (initial, manifest)
    ]
    raw = b1_composition_record_payload(manifest)
    record = parse(models.Schema10PreparationRecord, raw)
    expected = canonical_json(record).encode()
    wire = codec().encode_synthetic_record(record, expected_bytes=expected)
    assert wire == expected
    restored = codec().decode_synthetic_record(wire, expected_bytes=expected)
    assert restored.review is None and restored.review_revision == 0
    assert [item.source.source_id for item in restored.items] == [
        item["source"]["source_id"] for item in manifest["items"]
    ]
    for copied, original in zip(restored.manifest.items, manifest["items"], strict=True):
        assert copied.version == parse(models.Schema10PreparedVersion, original["version"])
    first, second = restored.manifest.items
    assert second.base_hash == first.candidate.candidate_hash
    assert second.mapping.bindings == first.mapping.bindings
    assert second.version.source_hashes == (second.source.binding_hash, first.source.binding_hash)
    assert restored.manifest.continuity[0].owner_plan_version_id == (
        restored.manifest.items[0].version.version_id
    )
    assert restored.manifest.continuity == record.manifest.continuity
    assert restored.manifest.auxiliary_sources == record.auxiliary_sources
    assert restored.inputs == record.inputs == record.manifest.inputs
    assert restored.inputs[0].inputs.derivation is not None
    assert restored.inputs[0].inputs.normalization is not None
    assert restored.manifest.account is None and restored.manifest.account_origin == "ABSENT"
    command = parse(models.Schema10ComposeCommand, dict(
        schema_version="schema10-preparation-compose-v1",
        preparation_id=record.preparation_id, plans=selected,
        evidence_class="SYNTHETIC_CONTRACT",
    ))
    request_hash = h("schema10-preparation-command-v1", dict(
        operation="COMPOSE_REVIEWED", preparation_id=record.preparation_id, payload=command,
    ))
    command_wire = codec().encode_synthetic_command(command, expected_hash=request_hash)
    assert codec().decode_synthetic_command(command_wire, expected_hash=request_hash) == command
    response = parse(models.Schema10OperationResponse, dict(
        schema_version="schema10-preparation-response-v1", operation="COMPOSE_REVIEWED",
        command_id="synthetic-b1-two-item-compose", request_hash=request_hash, record=record,
    ))
    response_hash = h("schema10-preparation-response-v1", response)
    response_wire = codec().encode_synthetic_response(
        response, expected_hash=response_hash, command=command,
    )
    assert response_wire == canonical_json(response).encode()
    decoded = codec().decode_synthetic_response(
        response_wire, expected_hash=response_hash, command=command,
    )
    assert decoded == response and decoded.record == restored
    assert decoded.record.inputs == record.inputs
    assert decoded.record.inputs[0].evidence_hash == initial["inputs"][0]["evidence_hash"]
    assert decoded.record.manifest.items == restored.manifest.items
    # These exact synthetic owner references are format inputs; B1 does not
    # resolve their current reviews or manufacture detached lineage/proofs.
    assert [reference.preparation_id for reference in command.plans] == [
        initial["preparation_id"], "synthetic-successor-single",
    ]


def test_b1_original_oversized_two_item_composition_rejects_at_record_boundary():
    raw = b1_composition_record_payload(ordinary_successor_specimen())
    # Its full manifest fits; copying record items alongside it exceeds the
    # separate frozen whole-record node limit. No proof fields are removed.
    assert parse(models.Schema10PreparationManifest, raw["manifest"])
    with pytest.raises(ValueError, match="JSON node/depth limit exceeded"):
        parse(models.Schema10PreparationRecord, raw)
    wire = canonical_json(raw).encode()
    with pytest.raises(ValueError, match="JSON node/depth limit exceeded"):
        codec().decode_synthetic_record(wire, expected_bytes=wire)


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_review",
        "zero_revision",
        "missing_manifest",
        "unreviewed_declaration",
        "composition_review",
        "composition_revision",
        "composition_base",
        "manifest_revision",
        "manifest_inputs",
        "manifest_item_revision",
        "review_binding",
        "duplicate_aux_source",
    ],
)
def test_b1_record_rejects_frozen_local_state_and_binding_contradictions(mutation):
    raw = b1_record_payload("REVIEWED")
    if mutation == "missing_review":
        raw["review"] = None
    elif mutation == "zero_revision":
        raw["review_revision"] = 0
    elif mutation == "missing_manifest":
        raw["manifest"] = None
    elif mutation == "unreviewed_declaration":
        raw["status"] = "CANDIDATE"
    elif mutation.startswith("composition_"):
        raw["workflow"] = "COMPOSITION"
        if mutation != "composition_review":
            raw["review"] = None
        if mutation != "composition_revision":
            raw["review_revision"] = 0
        if mutation == "composition_base":
            raw["reviewed_base"] = dict(preparation_id="synthetic-base", manifest_hash="a" * 64)
    elif mutation == "manifest_revision":
        raw["manifest"]["revision"] += 1
    elif mutation == "manifest_inputs":
        raw["manifest"]["inputs"] = []
    elif mutation == "manifest_item_revision":
        raw["manifest"]["items"][0]["candidate_revision"] += 1
    elif mutation == "review_binding":
        raw["review"]["items"][0]["source_revision"] += 1
    else:
        raw["auxiliary_sources"].append(copy.deepcopy(raw["auxiliary_sources"][0]))
    with pytest.raises(ValueError):
        parse(models.Schema10PreparationRecord, raw)


@pytest.mark.parametrize(
    "kind,field",
    [
        ("candidate", "item_index"),
        ("candidate", "expected_revision"),
        ("review", "expected_revision"),
        ("correct", "item_index"),
        ("record", "revision"),
        ("record", "review_revision"),
        ("record_item", "source_revision"),
        ("record_item", "candidate_revision"),
    ],
)
def test_b1_new_integer_fields_reject_bool(kind, field):
    if kind == "record":
        model, raw = models.Schema10PreparationRecord, b1_record_payload()
    elif kind == "record_item":
        model, raw = models.Schema10RecordItem, b1_record_payload()["items"][0]
    else:
        model, raw = b1_command_model(kind), b1_command_payload(kind)
    with pytest.raises(ValueError):
        parse(model, raw | {field: True})


@pytest.mark.parametrize("kind", ["candidate", "correct", "review"])
@pytest.mark.parametrize("mutation", ["revision", "preparation", "synthetic_marker"])
def test_b1_before_context_must_match_command_fields_and_fixed_bytes(kind, mutation):
    command = parse(b1_command_model(kind), b1_command_payload(kind))
    raw = b1_record_payload()
    if mutation == "revision":
        raw["revision"] += 1
    elif mutation == "preparation":
        raw["preparation_id"] = "synthetic-substitute"
    else:
        raw["evidence_class"] = "ACTUAL_SOURCE"
    context = parse(models.Schema10PreparationRecord, raw)
    with pytest.raises(ValueError):
        codec().encode_synthetic_command(
            command,
            expected_hash=command.request_hash,
            context=context,
            expected_context_bytes=canonical_json(context).encode(),
        )


@pytest.mark.parametrize("kind", ["create", "candidate", "correct", "review", "compose"])
@pytest.mark.parametrize(
    "version", [None, "backtest-preparation-v2", "schema10-preparation-create-v2"]
)
def test_b1_command_dispatch_never_falls_back_to_missing_legacy_or_unknown_versions(kind, version):
    raw = b1_command_payload(kind)
    if version is None:
        raw.pop("schema_version")
    else:
        raw["schema_version"] = version
    with pytest.raises(ValueError, match="version"):
        codec().decode_synthetic_command(canonical_json(raw).encode(), expected_hash="a" * 64)


@pytest.mark.parametrize("mutation", ["newline", "bom", "duplicate", "float", "nonfinite"])
def test_b1_new_command_wire_rejects_noncanonical_json_before_model_admission(mutation):
    value = parse(models.Schema10CreateCommand, b1_create_command_payload())
    wire = canonical_json(value).encode()
    if mutation == "newline":
        wire += b"\n"
    elif mutation == "bom":
        wire = b"\xef\xbb\xbf" + wire
    elif mutation == "duplicate":
        wire = wire[:-1] + b',"preparation_id":"other"}'
    elif mutation == "float":
        wire = wire[:-1] + b',"extra":1.25}'
    else:
        wire = wire[:-1] + b',"extra":NaN}'
    with pytest.raises(ValueError):
        codec().decode_synthetic_command(wire, expected_hash=value.request_hash)


@pytest.mark.parametrize("kind", ["correct", "review"])
def test_b1_self_consistent_changed_command_does_not_replace_fixed_request_identity(kind):
    raw = b1_command_payload(kind)
    value = parse(b1_command_model(kind), raw)
    expected = value.request_hash
    raw["evidence"] += " changed"
    changed = parse(b1_command_model(kind), raw)
    context = parse(models.Schema10PreparationRecord, b1_record_payload())
    assert changed.request_hash != expected
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_command(
            changed,
            expected_hash=expected,
            context=context,
            expected_context_bytes=canonical_json(context).encode(),
        )


def test_b1_full_response_self_consistent_change_is_rejected_against_original_expected_hash():
    command, value, _ = b1_response("create")
    expected = value.response_hash
    raw = json.loads(canonical_json(value))
    raw["command_id"] = "synthetic-another-operation"
    changed = parse(models.Schema10OperationResponse, raw)
    assert changed.response_hash != expected
    with pytest.raises(ValueError, match="hash"):
        codec().encode_synthetic_response(changed, expected_hash=expected, command=command)


@pytest.mark.parametrize("review_revision", [2, 99])
def test_b1_first_review_response_cannot_skip_revision_one(review_revision):
    command, value, context = b1_response("review")
    raw = json.loads(canonical_json(value))
    raw["record"]["review_revision"] = review_revision
    changed = parse(models.Schema10OperationResponse, raw)
    with pytest.raises(ValueError, match="reviewed revision"):
        codec().encode_synthetic_response(
            changed, expected_hash=changed.response_hash, command=command,
            context=context, expected_context_bytes=canonical_json(context).encode(),
        )


def test_b1_initial_correction_response_must_match_command_mapping():
    command, value, context = b1_response("correct")
    command_raw = json.loads(canonical_json(command))
    command_raw["mapping"]["clauses"][0]["reason"] += " Changed explicit mapping."
    changed_command = parse(models.Schema10CorrectCommand, command_raw)
    raw = json.loads(canonical_json(value))
    raw["request_hash"] = changed_command.request_hash
    unchanged_checkpoint = parse(models.Schema10OperationResponse, raw)
    with pytest.raises(ValueError, match="correction response"):
        codec().encode_synthetic_response(
            unchanged_checkpoint, expected_hash=unchanged_checkpoint.response_hash,
            command=changed_command, context=context,
            expected_context_bytes=canonical_json(context).encode(),
        )


def b1_dependent_correction_response():
    from tests.unit.test_plan_buy_suspension_update_extraction import update_inputs

    from trade_plan_monitor.ai.daily_review import DailyMapping
    from trade_plan_monitor.ai.plan_update_extraction import BuySuspensionPlanUpdateExtractionOutput
    from trade_plan_monitor.ai.review import server_source_clauses
    from trade_plan_monitor.ai.update_review import build_update_review

    update_raw, _, source = update_inputs()
    source = parse(PreparationSource, source.model_dump(mode="json") | dict(
        text="retain unmentioned; retain metadata",
    ))
    update_raw["clauses"] = [
        clause.model_dump(mode="json") | dict(
            disposition="POLICY", paths=["ordinary_rules[0].side"],
            reason="Synthetic explicit retention of the existing BUY rule.",
        )
        for clause in server_source_clauses(source.text)
    ]
    update_raw["scope_clause_ids"] = [update_raw["clauses"][0]["clause_id"]]
    update_raw["operations"][0]["clause_ids"] = [update_raw["clauses"][1]["clause_id"]]
    update = parse(BuySuspensionPlanUpdateExtractionOutput, update_raw)
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(update.draft),
        clauses=update.clauses, bindings=(), supplements=(),
    )
    raw = b1_dependent_record_payload()
    tail = raw["items"][-1]
    base = parse(models.Schema10Item, {
        key: value for key, value in raw["items"][0].items() if key != "status"
    })
    review = build_update_review(base.mapping, source, update, mapping=mapping)
    assert not review.issues
    tail.update(source=source, mapping=review)
    tail["candidate"].update(
        source_hash=source.binding_hash, payload_json=canonical_json(review),
        evidence_hash=review.evidence_hash,
    )
    before = parse(models.Schema10PreparationRecord, raw)
    command = parse(models.Schema10CorrectCommand, dict(
        schema_version="schema10-preparation-correct-v1",
        preparation_id=before.preparation_id, expected_revision=before.revision,
        item_index=1, binding=b1_binding(json.loads(canonical_json(tail))),
        confirmed=True, evidence="Synthetic dependent correction.",
        draft=None, mapping=mapping, update=update,
    ))
    tail["candidate_revision"] += 1
    raw["revision"] += 1
    response = parse(models.Schema10OperationResponse, dict(
        schema_version="schema10-preparation-response-v1", operation="CORRECT_ITEM",
        command_id="synthetic-dependent-correct", request_hash=command.request_hash,
        record=raw,
    ))
    return command, response, before


def test_b1_dependent_correction_response_is_recomputed_from_exact_update_and_base():
    command, response, before = b1_dependent_correction_response()
    context_bytes = canonical_json(before).encode()
    wire = codec().encode_synthetic_response(
        response, expected_hash=response.response_hash, command=command,
        context=before, expected_context_bytes=context_bytes,
    )
    assert codec().decode_synthetic_response(
        wire, expected_hash=response.response_hash, command=command,
        context=before, expected_context_bytes=context_bytes,
    ) == response
    command_raw = json.loads(canonical_json(command))
    command_raw["update"]["assumptions"] = [dict(
        path="metadata", message="An unresolved extra assumption.", material=True,
    )]
    changed_command = parse(models.Schema10CorrectCommand, command_raw)
    raw = json.loads(canonical_json(response))
    raw["request_hash"] = changed_command.request_hash
    unchanged_checkpoint = parse(models.Schema10OperationResponse, raw)
    with pytest.raises(ValueError, match="correction response"):
        codec().encode_synthetic_response(
            unchanged_checkpoint, expected_hash=unchanged_checkpoint.response_hash,
            command=changed_command, context=before, expected_context_bytes=context_bytes,
        )


@pytest.mark.parametrize("missing", ["candidate", "mapping"])
def test_b1_failed_partial_fields_cannot_bypass_their_known_source_binding(missing):
    raw = b1_record_payload("FAILED")["items"][0]
    raw[missing] = None
    raw["source"]["available_at"] = "2026-09-30T09:35:00+08:00"
    with pytest.raises(ValueError, match="source"):
        parse(models.Schema10RecordItem, raw)


def test_b1_nested_signed_input_mutation_is_revalidated_at_record_codec_boundary():
    value = parse(models.Schema10PreparationRecord, b1_record_payload())
    expected = canonical_json(value).encode()
    derivation = value.inputs[0].inputs.derivation
    object.__setattr__(derivation, "raw_json", derivation.raw_json + " ")
    with pytest.raises(ValueError):
        codec().encode_synthetic_record(value, expected_bytes=expected)
