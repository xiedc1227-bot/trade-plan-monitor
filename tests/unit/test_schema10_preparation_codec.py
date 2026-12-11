"""Frozen private content contract; synthetic values grant no actual review authority."""

import copy
import json
from datetime import date, datetime, timedelta
from functools import cache, wraps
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


@pytest.mark.parametrize("floor", [True, -1, 1.0, "1", 2])
def test_b1_review_rejects_illegal_previous_revision_context(floor):
    command, value, context = b1_response("review")
    with pytest.raises(ValueError, match="previous review revision"):
        codec().encode_synthetic_response(
            value, expected_hash=value.response_hash, command=command, context=context,
            expected_context_bytes=canonical_json(context).encode(),
            previous_review_revision=floor,
        )


def test_b1_direct_rereview_uses_positive_current_revision_and_cannot_override_it():
    command, value, _ = b1_response("review")
    before = value.record
    command = parse(type(command), command.model_dump(mode="json") | dict(expected_revision=3))
    raw = json.loads(canonical_json(value.record))
    raw.update(revision=4, review_revision=2)
    raw["manifest"]["revision"] = 4
    after = parse(type(value), value.model_dump(mode="json") | dict(
        request_hash=command.request_hash, record=raw,
    ))
    arguments = dict(expected_hash=after.response_hash, command=command, context=before,
                     expected_context_bytes=canonical_json(before).encode())
    expected = canonical_json(after).encode()
    assert codec().encode_synthetic_response(after, **arguments) == expected
    assert codec().encode_synthetic_response(
        after, **arguments, previous_review_revision=1,
    ) == expected
    for floor in (0, 2):
        with pytest.raises(ValueError, match="previous review revision"):
            codec().encode_synthetic_response(after, **arguments, previous_review_revision=floor)


def test_b1_nonreview_rejects_unused_review_revision_context():
    command, value, context = b1_response("correct")
    with pytest.raises(ValueError, match="previous review revision"):
        codec().encode_synthetic_response(
            value, expected_hash=value.response_hash, command=command, context=context,
            expected_context_bytes=canonical_json(context).encode(), previous_review_revision=0,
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


def b2_cached(factory):
    """Cache only new synthetic specimens, returning isolated mutable copies per test."""
    cached = cache(factory)

    @wraps(factory)
    def isolated(*args, **kwargs):
        return copy.deepcopy(cached(*args, **kwargs))

    return isolated


def b2_signed(model, values):
    """Test-only synthetic signing; this does not register production trust."""
    from pydantic import TypeAdapter

    from trade_plan_monitor.domain.daily_hash import daily_hash

    typed = {
        name: TypeAdapter(model.model_fields[name].annotation).validate_json(
            canonical_json(value), strict=True
        )
        for name, value in values.items()
        if name not in {"evidence_key", "evidence_hash"}
    }
    unsigned = model.model_construct(**typed, evidence_key="0" * 64, evidence_hash="0" * 64)
    raw = unsigned.model_dump(mode="json", exclude={"evidence_hash"})
    raw["evidence_key"] = unsigned.identity()
    raw.pop("evidence_hash", None)
    raw["evidence_hash"] = daily_hash(raw["version"], raw)
    return parse(model, raw)


@b2_cached
def b2_human(kind="correct", *, present=False, dependent=False):
    from trade_plan_monitor.ai.source_assurance_binding import CandidateBinding
    from trade_plan_monitor.ai.source_candidate_models import PrefixAssuranceRef, source_prefix_hash
    from trade_plan_monitor.ai.update_review import build_initial_review

    command, response, before = (
        b1_dependent_correction_response() if dependent else b1_response(kind)
    )
    before_raw = json.loads(canonical_json(before))
    after_raw = json.loads(canonical_json(response.record))
    index = len(before.items) - 1
    if present:
        assert kind == "correct" and not dependent
        original = parse(
            models.Schema10Candidate, _complete_synthetic_inspection_shape()["original_candidate"]
        )
        result = models.BuySuspensionPlanExtractionResult.model_validate_json(original.payload_json)
        initial_review = build_initial_review(
            result.draft, result.daily_mapping, before.items[0].source
        )
        before_raw["preparation_id"] = after_raw["preparation_id"] = "synthetic-shape"
        before_raw["items"][0].update(
            candidate=original, candidate_revision=1, mapping=initial_review
        )
        after_raw["items"][0]["candidate_revision"] = 2
    else:
        before_raw["inputs"] = after_raw["inputs"] = []
        if after_raw["manifest"] is not None:
            after_raw["manifest"]["inputs"] = []
    before = parse(models.Schema10PreparationRecord, before_raw)
    if kind == "correct":
        command = parse(
            models.Schema10CorrectCommand,
            json.loads(canonical_json(command))
            | dict(
                preparation_id=before.preparation_id,
                binding=b1_binding(json.loads(canonical_json(before.items[index]))),
            ),
        )
    else:
        after_raw["updated_at"] = after_raw["manifest"]["reviewed_at"]
    response = parse(
        models.Schema10OperationResponse,
        dict(
            schema_version="schema10-preparation-response-v1",
            operation=command.operation,
            command_id=response.command_id,
            request_hash=command.request_hash,
            record=after_raw,
        ),
    )
    old, item = before.items[index], response.record.items[index]
    captured = before.inputs[0] if present else None
    assessment = CandidateBinding(
        preparation_id=before.preparation_id,
        item_index=index,
        source_id=item.source.source_id,
        source_revision=item.source_revision,
        source_binding_hash=item.source.binding_hash,
        candidate_revision=item.candidate_revision,
        candidate_hash=item.candidate.candidate_hash,
        review_evidence_hash=item.mapping.evidence_hash,
        attempt_id=captured.attempt_id if captured else None,
        inputs_hash=captured.inputs.evidence_hash if captured else None,
        independent=item.independent,
    )
    prefix = tuple(
        PrefixAssuranceRef(
            binding=CandidateBinding(
                preparation_id=before.preparation_id,
                item_index=n,
                source_id=row.source.source_id,
                source_revision=row.source_revision,
                source_binding_hash=row.source.binding_hash,
                candidate_revision=row.candidate_revision,
                candidate_hash=row.candidate.candidate_hash,
                review_evidence_hash=row.mapping.evidence_hash,
                attempt_id=None,
                inputs_hash=None,
                independent=row.independent,
            ),
            assurance_hash="e" * 64,
        )
        for n, row in enumerate(before.items[:index])
    )
    value = b2_signed(
        models.Schema10HumanOperation,
        dict(
            version="schema10-preparation-human-operation-v1",
            kind="HUMAN_OPERATION",
            operation=command.operation,
            preparation_id=before.preparation_id,
            item_index=index,
            source=item.source,
            source_revision=item.source_revision,
            before_revision=before.revision,
            after_revision=response.record.revision,
            before_candidate_revision=old.candidate_revision,
            before_candidate_hash=old.candidate.candidate_hash,
            before_evidence_hash=old.mapping.evidence_hash,
            after_candidate_revision=item.candidate_revision,
            after_candidate_hash=item.candidate.candidate_hash,
            after_evidence_hash=item.mapping.evidence_hash,
            attempt_id=assessment.attempt_id,
            original_input_state="PRESENT" if present else "MISSING",
            original_input_key=captured.evidence_key if captured else None,
            original_input_hash=captured.evidence_hash if captured else None,
            original_candidate=old.candidate,
            original_candidate_revision=old.candidate_revision,
            command_json=canonical_json(command),
            resolved_draft=command.update.draft if dependent else item.mapping.draft,
            resolved_mapping=command.mapping
            if kind == "correct"
            else b1_command_payload("correct")["mapping"],
            resolved_update=command.update if kind == "correct" else None,
            resolved_review=item.mapping,
            assessment_binding=assessment,
            prefix=prefix,
            prefix_hash=source_prefix_hash(prefix, assessment),
            parent_hash=prefix[-1].assurance_hash if prefix and not item.independent else None,
            independent=item.independent,
            final_frozen_hash=response.record.manifest.manifest_hash if kind == "review" else None,
            previous_human_ref=None,
            command_id=response.command_id,
            command_request_hash=response.request_hash,
            after_record_hash=response.response_hash,
            created_at=response.record.updated_at,
            authority_granted=False,
        ),
    )
    return value, dict(
        expected_key=value.evidence_key,
        expected_hash=value.evidence_hash,
        response=response,
        expected_response_hash=h("schema10-preparation-response-v1", response),
        context=before,
        expected_context_bytes=canonical_json(before).encode(),
    )


def b2_proof(record, index=0, *, prefix=(), human_hash="f" * 64):
    from trade_plan_monitor.ai.source_assurance_binding import CandidateBinding
    from trade_plan_monitor.ai.source_candidate_models import (
        AssuranceSourceRef,
        SourceCandidateAssurance,
        SourceObligationRef,
        SourceOwner,
        source_prefix_hash,
    )
    from trade_plan_monitor.ai.source_coverage import assess_source_coverage

    item = record.items[index]
    mapping = b1_command_payload("correct")["mapping"]
    assessment = assess_source_coverage(
        item.mapping.draft, mapping, item.source.text, origin="HUMAN"
    )
    assert assessment.coverage_complete
    binding = CandidateBinding(
        preparation_id=record.preparation_id,
        item_index=index,
        source_id=item.source.source_id,
        source_revision=item.source_revision,
        source_binding_hash=item.source.binding_hash,
        candidate_revision=item.candidate_revision,
        candidate_hash=item.candidate.candidate_hash,
        review_evidence_hash=item.mapping.evidence_hash,
        attempt_id=None,
        inputs_hash=None,
        independent=item.independent,
    )
    common = dict(
        source_id=item.source.source_id,
        source_hash=item.source.source_hash,
        source_binding_hash=item.source.binding_hash,
        proof_hash=assessment.evidence_hash,
    )
    proof = SourceCandidateAssurance.build(
        binding=binding,
        content_hash=daily_draft_content_sha256(item.mapping.draft),
        source_assessment=assessment,
        source_refs=(AssuranceSourceRef(**common, proof_kind="INITIAL"),),
        owners=tuple(
            SourceOwner(
                **common,
                path=bound.path,
                original_path=bound.original_path,
                origin="PRODUCT_CONTRACT"
                if bound.binding.origin == "PRODUCT_CONTRACT"
                else "HUMAN",
                obligation_ids=tuple(
                    row.obligation_id
                    for row in assessment.obligations
                    if any(
                        bound.path == path
                        or bound.path.startswith(path + ".")
                        or bound.path.startswith(path + "[")
                        for path in row.paths
                    )
                ),
                human_receipt_hash=None
                if bound.binding.origin == "PRODUCT_CONTRACT"
                else human_hash,
            )
            for bound in item.mapping.bindings
        ),
        global_obligations=tuple(
            SourceObligationRef(
                **common, obligation_id=row.obligation_id, scope=row.scope, state=row.state
            )
            for row in assessment.obligations
            if row.scope == "UNKNOWN"
            or not row.paths
            and row.kind not in {"CONTEXT", "SCOPE_EXCLUSION"}
        ),
        prefix=prefix,
        prefix_hash=source_prefix_hash(prefix, binding),
        parent_hash=prefix[-1].assurance_hash if prefix and not item.independent else None,
        issues=(),
    )
    assert proof.coverage_complete and not proof.current_automatic_fidelity_verified
    return proof


@b2_cached
def b2_review():
    human, arguments = b2_human("review")
    response = arguments["response"]
    proof = b2_proof(response.record, human_hash=human.evidence_hash)
    value = b2_signed(
        models.Schema10ReviewReceipt,
        dict(
            version="schema10-preparation-review-v1",
            kind="REVIEW",
            preparation_id=response.record.preparation_id,
            command_id=response.command_id,
            command_request_hash=response.request_hash,
            response_hash=response.response_hash,
            previous_revision=arguments["context"].revision,
            reviewed_revision=response.record.revision,
            review_revision=response.record.review_revision,
            original_review_hash=h(
                "schema10-preparation-original-review-v1", response.record.review
            ),
            frozen_manifest_hash=h("schema10-preparation-manifest-v1", response.record.manifest),
            proofs=(proof,),
            created_at=response.record.updated_at,
            authority_granted=False,
        ),
    )
    return value, arguments | dict(
        expected_key=value.evidence_key, expected_hash=value.evidence_hash, command=human.command()
    )


def test_b2_rereview_requires_same_explicit_historical_floor_for_linked_codecs():
    human, arguments = b2_human("review")
    before = parse(models.Schema10PreparationRecord,
                   arguments["context"].model_dump(mode="json") | dict(revision=4))
    command = parse(models.Schema10ReviewCommand,
                    human.command().model_dump(mode="json") | dict(expected_revision=4))
    raw = json.loads(canonical_json(arguments["response"].record))
    raw.update(revision=5, review_revision=2)
    raw["manifest"]["revision"] = 5
    after = parse(models.Schema10OperationResponse,
                  arguments["response"].model_dump(mode="json") | dict(
                      request_hash=command.request_hash, record=raw,
                  ))
    human = b2_signed(type(human), human.model_dump(mode="json") | dict(
        before_revision=4, after_revision=5, command_json=canonical_json(command),
        command_request_hash=command.request_hash, after_record_hash=after.response_hash,
        final_frozen_hash=after.record.manifest.manifest_hash,
    ))
    receipt, _ = b2_review()
    receipt = b2_signed(type(receipt), receipt.model_dump(mode="json") | dict(
        command_request_hash=command.request_hash, response_hash=after.response_hash,
        previous_revision=4, reviewed_revision=5, review_revision=2,
        frozen_manifest_hash=after.record.manifest.manifest_hash,
        proofs=(b2_proof(after.record, human_hash=human.evidence_hash),),
    ))
    linked = dict(response=after, expected_response_hash=after.response_hash, context=before,
                  expected_context_bytes=canonical_json(before).encode())
    response_arguments = dict(expected_hash=after.response_hash, command=command,
                              context=before,
                              expected_context_bytes=canonical_json(before).encode())
    for floor in (None, 0, 2):
        with pytest.raises(ValueError, match="reviewed revision"):
            codec().encode_synthetic_response(
                after, **response_arguments, previous_review_revision=floor,
            )
    encoded = codec().encode_synthetic_response(
        after, **response_arguments, previous_review_revision=1,
    )
    assert codec().decode_synthetic_response(
        encoded, **response_arguments, previous_review_revision=1,
    ) == after
    for kind, value, extra in (("human", human, {}), ("review", receipt, dict(command=command))):
        pinned = linked | extra | dict(expected_key=value.evidence_key,
                                       expected_hash=value.evidence_hash)
        with pytest.raises(ValueError, match="reviewed revision"):
            getattr(codec(), "encode_synthetic_" + kind)(value, **pinned)
        encoded = getattr(codec(), "encode_synthetic_" + kind)(
            value, **pinned, previous_review_revision=1,
        )
        assert getattr(codec(), "decode_synthetic_" + kind)(
            encoded, **pinned, previous_review_revision=1,
        ) == value


@pytest.mark.parametrize(
    "kind,present,dependent",
    [
        ("correct", False, False),
        ("correct", True, False),
        ("correct", False, True),
        ("review", False, False),
    ],
)
def test_b2_human_exact_new_operation_roundtrip_preserves_checkpoint(kind, present, dependent):
    from trade_plan_monitor.domain.daily_hash import daily_hash

    value, arguments = b2_human(kind, present=present, dependent=dependent)
    arguments["expected_key"] = daily_hash(
        "schema10-preparation-human-key-v1",
        dict(
            preparation_id=value.preparation_id,
            item_index=value.item_index,
            after_revision=value.after_revision,
        ),
    )
    arguments["expected_hash"] = daily_hash(
        value.version, value.model_dump(mode="json", exclude={"evidence_hash"})
    )
    encoded = codec().encode_synthetic_human(value, **arguments)
    reread = codec().decode_synthetic_human(encoded, **arguments)
    assert reread == value and encoded == canonical_json(value).encode()
    assert reread.authority_granted is False
    assert reread.after_candidate_revision == reread.before_candidate_revision + (kind == "correct")
    assert reread.original_candidate == arguments["context"].items[value.item_index].candidate
    if present:
        captured = arguments["context"].inputs[0]
        assert reread.original_input_hash == captured.evidence_hash
        assert reread.assessment_binding.inputs_hash == captured.inputs.evidence_hash
        assert reread.original_input_hash != reread.assessment_binding.inputs_hash


def test_b2_review_receipt_keeps_complete_native_signed_proofs_and_distinct_hashes():
    value, arguments = b2_review()
    encoded = codec().encode_synthetic_review(value, **arguments)
    reread = codec().decode_synthetic_review(encoded, **arguments)
    assert reread == value and reread.authority_granted is False
    assert reread.proofs[0].evidence_hash == value.proofs[0].evidence_hash
    assert reread.proofs[0].source_assessment.automatic_fidelity_verified is False
    assert reread.original_review_hash != reread.evidence_hash != reread.response_hash


@pytest.mark.parametrize("kind", ["human", "review"])
@pytest.mark.parametrize("mutation", ["key", "hash", "response", "bytes", "actual"])
def test_b2_independently_pinned_sidecar_boundaries_reject_changes(kind, mutation):
    value, arguments = b2_human() if kind == "human" else b2_review()
    if mutation in {"key", "hash"}:
        arguments["expected_" + mutation] = "0" * 64
    elif mutation == "response":
        arguments["expected_response_hash"] = "0" * 64
    elif mutation == "bytes":
        arguments["expected_context_bytes"] += b"\n"
    else:
        raw = json.loads(canonical_json(arguments["context"]))
        raw["evidence_class"] = "ACTUAL_SOURCE"
        arguments["context"] = parse(models.Schema10PreparationRecord, raw)
        arguments["expected_context_bytes"] = canonical_json(arguments["context"]).encode()
    with pytest.raises(ValueError):
        getattr(codec(), "encode_synthetic_" + kind)(value, **arguments)


@b2_cached
def b2_lineage(kind="create", *, reused=False):
    from trade_plan_monitor.ai.source_candidate_models import SourceCandidateAssurance
    from trade_plan_monitor.domain.daily_hash import daily_hash

    receipt, review_arguments = b2_review()
    owner = review_arguments["response"].record
    proof = receipt.proofs[0]
    if reused:
        raw = proof.model_dump(mode="json")
        raw["reuse_ref"] = dict(
            original_owner_binding=raw["binding"]
            | dict(preparation_id="original-legacy-leaf", item_index=511),
            original_assurance_hash="1" * 64,
            original_current_review_hash="2" * 64,
            original_manifest_hash="3" * 64,
            lineage_hash="4" * 64,
        )
        raw.pop("evidence_hash")
        raw["evidence_hash"] = daily_hash(raw["version"], raw)
        proof = parse(SourceCandidateAssurance, raw)
        receipt = b2_signed(
            models.Schema10ReviewReceipt, receipt.model_dump(mode="json") | dict(proofs=(proof,))
        )
    reference = dict(
        preparation_id=owner.preparation_id, manifest_hash=owner.manifest.manifest_hash
    )
    raw = json.loads(canonical_json(owner))
    raw.update(
        preparation_id="synthetic-b2-" + kind,
        revision=1,
        created_at="2026-11-17T12:01:00+08:00",
        updated_at="2026-11-17T12:01:00+08:00",
        review=None,
        review_revision=0,
    )
    if kind == "create":
        source = parse(
            PreparationSource,
            dict(
                source_id="synthetic-b2-tail",
                text="Synthetic ordinary successor.",
                effective_trade_date="2026-10-09",
            ),
        )
        command = parse(
            models.Schema10CreateCommand,
            dict(
                schema_version="schema10-preparation-create-v1",
                preparation_id=raw["preparation_id"],
                source=source,
                auxiliary_sources=(),
                reviewed_base=reference,
                evidence_class="SYNTHETIC_CONTRACT",
            ),
        )
        raw.update(status="DRAFT", manifest=None, reviewed_base=reference)
        raw["items"].append(
            dict(
                source=source,
                source_revision=1,
                candidate_revision=0,
                candidate=None,
                mapping=None,
                base_hash=owner.items[-1].candidate.candidate_hash,
                independent=False,
                attempts=(),
                status="DRAFT",
            )
        )
    else:
        command = parse(
            models.Schema10ComposeCommand,
            dict(
                schema_version="schema10-preparation-compose-v1",
                preparation_id=raw["preparation_id"],
                plans=(reference,),
                evidence_class="SYNTHETIC_CONTRACT",
            ),
        )
        raw.update(workflow="COMPOSITION", reviewed_base=None)
        raw["manifest"].update(
            preparation_id=raw["preparation_id"], revision=1, reviewed_at=raw["updated_at"]
        )
    response = parse(
        models.Schema10OperationResponse,
        dict(
            schema_version="schema10-preparation-response-v1",
            operation=command.operation,
            command_id="synthetic-b2-command-" + kind,
            request_hash=command.request_hash,
            record=raw,
        ),
    )
    leaf = proof.reuse_ref
    placement = dict(
        consumer_item_index=0,
        owner_binding=proof.binding,
        owner_revision=owner.revision,
        owner_review_revision=owner.review_revision,
        owner_review_hash=receipt.evidence_hash,
        owner_manifest_hash=owner.manifest.manifest_hash,
        owner_proof_hash=proof.evidence_hash,
        leaf_owner_binding=proof.binding if leaf is None else leaf.original_owner_binding,
        leaf_assurance_hash=proof.evidence_hash if leaf is None else leaf.original_assurance_hash,
        leaf_current_review_hash=receipt.evidence_hash
        if leaf is None
        else leaf.original_current_review_hash,
        leaf_manifest_hash=owner.manifest.manifest_hash
        if leaf is None
        else leaf.original_manifest_hash,
    )
    value = b2_signed(
        models.Schema10Lineage,
        dict(
            version="schema10-preparation-lineage-v1",
            kind="LINEAGE",
            operation=command.operation,
            preparation_id=command.preparation_id,
            command_id=response.command_id,
            command_request_hash=command.request_hash,
            command_json=canonical_json(command),
            created_revision=1,
            creation_response_hash=response.response_hash,
            selection_order=(0,),
            placements=(placement,),
            created_at=response.record.updated_at,
            authority_granted=False,
        ),
    )
    return value, dict(
        expected_key=value.evidence_key,
        expected_hash=value.evidence_hash,
        response=response,
        expected_response_hash=h("schema10-preparation-response-v1", response),
        selected_records=(owner,),
        expected_selected_bytes=(canonical_json(owner).encode(),),
        selected_reviews=(receipt,),
        expected_selected_review_hashes=(receipt.evidence_hash,),
    )


@pytest.mark.parametrize("kind", ["create", "compose"])
@pytest.mark.parametrize("reused", [False, True])
def test_b2_lineage_roundtrip_binds_selected_single_own_review_and_separate_leaf(kind, reused):
    value, arguments = b2_lineage(kind, reused=reused)
    encoded = codec().encode_synthetic_lineage(value, **arguments)
    reread = codec().decode_synthetic_lineage(encoded, **arguments)
    assert reread == value and reread.authority_granted is False
    assert reread.placements[0].owner_review_hash == arguments["selected_reviews"][0].evidence_hash
    if reused:
        assert reread.placements[0].leaf_owner_binding.item_index == 511
        assert reread.placements[0].owner_binding.item_index == 0
        assert (
            reread.placements[0].leaf_current_review_hash != reread.placements[0].owner_review_hash
        )
    if kind == "compose":
        record = arguments["response"].record
        assert record.review is None and record.review_revision == 0
        assert (
            record.manifest.items[0].version
            == arguments["selected_records"][0].manifest.items[0].version
        )


@pytest.mark.parametrize("kind", ["human", "review", "lineage"])
@pytest.mark.parametrize(
    "field,value",
    [
        ("authority_granted", 0),
        ("authority_granted", True),
        ("authority_granted", "false"),
        ("version", "preparation-lineage-v1"),
        ("kind", "INPUT"),
        ("extra", None),
    ],
)
def test_b2_detached_models_reject_legacy_dispatch_and_nonexact_fields(kind, field, value):
    original, _ = {"human": b2_human, "review": b2_review, "lineage": b2_lineage}[kind]()
    raw = original.model_dump(mode="json") | {field: value}
    with pytest.raises(ValueError):
        parse(type(original), raw)


@pytest.mark.parametrize("kind", ["human", "review", "lineage"])
def test_b2_every_detached_field_is_required(kind):
    original, _ = {"human": b2_human, "review": b2_review, "lineage": b2_lineage}[kind]()
    raw = original.model_dump(mode="json")
    for field in type(original).model_fields:
        assert type(original).model_fields[field].is_required(), field
        with pytest.raises(ValueError):
            parse(type(original), {name: value for name, value in raw.items() if name != field})


@pytest.mark.parametrize("kind", ["human", "review", "lineage"])
@pytest.mark.parametrize("mutation", ["newline", "bom", "duplicate", "float", "nonfinite", "utf8"])
def test_b2_detached_wire_is_strict_and_canonical(kind, mutation):
    original, arguments = {"human": b2_human, "review": b2_review, "lineage": b2_lineage}[kind]()
    wire = canonical_json(original).encode()
    if mutation == "newline":
        wire += b"\n"
    elif mutation == "bom":
        wire = b"\xef\xbb\xbf" + wire
    elif mutation == "duplicate":
        wire = b'{"kind":"REVIEW",' + wire[1:]
    elif mutation in {"float", "nonfinite"}:
        wire = b'{"extra":' + (b"1.0" if mutation == "float" else b"NaN") + b"," + wire[1:]
    else:
        wire = b"\xff"
    with pytest.raises(ValueError):
        getattr(codec(), "decode_synthetic_" + kind)(wire, **arguments)


def b2_native(proof, changes):
    from trade_plan_monitor.domain.daily_hash import daily_hash

    raw = proof.model_dump(mode="json") | json.loads(canonical_json(changes))
    raw.pop("evidence_hash", None)
    raw["evidence_hash"] = daily_hash(raw["version"], raw)
    return parse(type(proof), raw)


@b2_cached
def b2_next_human(*, present=False, dependent=False):
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    previous, arguments = b2_human(present=present, dependent=dependent)
    before = arguments["response"].record
    item = before.items[previous.item_index]
    command = parse(
        models.Schema10CorrectCommand,
        json.loads(previous.command_json)
        | dict(
            expected_revision=before.revision, binding=b1_binding(json.loads(canonical_json(item)))
        ),
    )
    raw = json.loads(canonical_json(before))
    raw["revision"] += 1
    raw["items"][-1]["candidate_revision"] += 1
    response = parse(
        models.Schema10OperationResponse,
        dict(
            schema_version="schema10-preparation-response-v1",
            operation="CORRECT_ITEM",
            command_id="synthetic-b2-second-correction",
            request_hash=command.request_hash,
            record=raw,
        ),
    )
    raw = previous.model_dump(mode="json")
    raw.update(
        command_json=canonical_json(command),
        before_revision=before.revision,
        after_revision=response.record.revision,
        before_candidate_revision=previous.after_candidate_revision,
        after_candidate_revision=previous.after_candidate_revision + 1,
        before_candidate_hash=previous.after_candidate_hash,
        before_evidence_hash=previous.after_evidence_hash,
        previous_human_ref=previous.evidence_hash,
        command_id=response.command_id,
        command_request_hash=command.request_hash,
        after_record_hash=response.response_hash,
        created_at=response.record.updated_at,
    )
    raw["assessment_binding"]["candidate_revision"] += 1
    binding = parse(models.CandidateBinding, raw["assessment_binding"])
    raw["prefix_hash"] = source_prefix_hash(previous.prefix, binding)
    value = b2_signed(models.Schema10HumanOperation, raw)
    return value, dict(
        expected_key=value.evidence_key,
        expected_hash=value.evidence_hash,
        response=response,
        expected_response_hash=h("schema10-preparation-response-v1", response),
        context=before,
        expected_context_bytes=canonical_json(before).encode(),
        previous_human=previous,
        expected_previous_hash=previous.evidence_hash,
    )


@pytest.mark.parametrize("present,dependent", [(True, False), (False, True)])
def test_b2_subsequent_human_preserves_original_checkpoint_and_previous_signed_identity(
    present, dependent
):
    value, arguments = b2_next_human(present=present, dependent=dependent)
    wire = codec().encode_synthetic_human(value, **arguments)
    reread = codec().decode_synthetic_human(wire, **arguments)
    previous = arguments["previous_human"]
    assert reread.original_candidate == previous.original_candidate
    assert reread.original_input_hash == previous.original_input_hash
    assert reread.previous_human_ref == previous.evidence_hash
    assert reread.evidence_key != previous.evidence_key


def test_b2_subsequent_dependent_human_rejects_rehashed_changed_prefix_and_parent():
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    value, arguments = b2_next_human(dependent=True)
    raw = value.model_dump(mode="json")
    raw["prefix"][0]["assurance_hash"] = "a" * 64
    prefix = tuple(parse(models.PrefixAssuranceRef, row) for row in raw["prefix"])
    raw.update(
        parent_hash="a" * 64, prefix_hash=source_prefix_hash(prefix, value.assessment_binding)
    )
    changed = b2_signed(type(value), raw)
    with pytest.raises(ValueError, match="previous checkpoint"):
        codec().encode_synthetic_human(
            changed, **(arguments | dict(expected_hash=changed.evidence_hash))
        )


@pytest.mark.parametrize(
    "mutation", ["missing", "input_hash", "inputs_hash", "input_key", "response"]
)
def test_b2_human_rehashed_input_and_response_tampering_is_locally_rejected(mutation):
    value, arguments = b2_human(present=True)
    raw = value.model_dump(mode="json")
    if mutation == "missing":
        raw.update(
            original_input_state="MISSING", original_input_key=None, original_input_hash=None
        )
        raw["assessment_binding"]["inputs_hash"] = None
    elif mutation == "input_hash":
        raw["original_input_hash"] = value.assessment_binding.inputs_hash
    elif mutation == "inputs_hash":
        raw["assessment_binding"]["inputs_hash"] = value.original_input_hash
    elif mutation == "input_key":
        raw["original_input_key"] = "a" * 64
    else:
        raw["after_record_hash"] = "a" * 64
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    raw["prefix_hash"] = source_prefix_hash(
        value.prefix, parse(models.CandidateBinding, raw["assessment_binding"])
    )
    changed = b2_signed(type(value), raw)
    with pytest.raises(ValueError):
        codec().encode_synthetic_human(
            changed, **(arguments | dict(expected_hash=changed.evidence_hash))
        )


@pytest.mark.parametrize(
    "field,new",
    [
        ("after_candidate_revision", 99),
        ("after_revision", 99),
        ("final_frozen_hash", "a" * 64),
        ("source_revision", 2),
        ("original_candidate_revision", 99),
        ("item_index", 256),
        ("before_revision", True),
        ("after_candidate_revision", True),
        ("independent", 1),
        ("parent_hash", "a" * 64),
    ],
)
def test_b2_human_intrinsic_invariants_reject_even_rehashed_values(field, new):
    original, arguments = b2_human()
    with pytest.raises(ValueError):
        changed = b2_signed(type(original), original.model_dump(mode="json") | {field: new})
        codec().encode_synthetic_human(
            changed, **(arguments | dict(expected_hash=changed.evidence_hash))
        )


@pytest.mark.parametrize(
    "mutation",
    ["revision", "original_review", "manifest", "response", "proof_binding", "proof_raw_source"],
)
def test_b2_review_rehashed_local_identity_and_native_proof_substitution_rejects(mutation):
    value, arguments = b2_review()
    raw = value.model_dump(mode="json")
    if mutation == "revision":
        raw["review_revision"] += 1
    elif mutation in {"original_review", "manifest", "response"}:
        raw[
            dict(
                original_review="original_review_hash",
                manifest="frozen_manifest_hash",
                response="response_hash",
            )[mutation]
        ] = "a" * 64
    elif mutation == "proof_binding":
        proof = value.proofs[0]
        binding = proof.binding.model_copy(
            update={"candidate_revision": proof.binding.candidate_revision + 1}
        )
        from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

        raw["proofs"] = [
            b2_native(
                proof,
                dict(
                    binding=binding.model_dump(mode="json"),
                    prefix_hash=source_prefix_hash((), binding),
                ),
            )
        ]
    else:
        proof = value.proofs[0]
        obligations, identities = [], {}
        for row in proof.source_assessment.obligations:
            changed = type(row).build(
                **(
                    row.model_dump(mode="python", exclude={"obligation_id"})
                    | dict(source_hash="a" * 64)
                )
            )
            obligations.append(changed)
            identities[row.obligation_id] = changed.obligation_id
        assessment = b2_native(
            proof.source_assessment,
            dict(
                source_hash="a" * 64,
                obligations=[row.model_dump(mode="json") for row in obligations],
            ),
        )
        proof_raw = proof.model_dump(mode="json")
        for row in (
            *proof_raw["source_refs"],
            *proof_raw["owners"],
            *proof_raw["global_obligations"],
        ):
            row.update(source_hash="a" * 64, proof_hash=assessment.evidence_hash)
            if "obligation_ids" in row:
                row["obligation_ids"] = [identities[key] for key in row["obligation_ids"]]
            if "obligation_id" in row:
                row["obligation_id"] = identities[row["obligation_id"]]
        proof_raw["source_assessment"] = assessment
        raw["proofs"] = [b2_native(proof, proof_raw)]
    changed = b2_signed(type(value), raw)
    with pytest.raises(ValueError):
        codec().encode_synthetic_review(
            changed,
            **(
                arguments
                | dict(expected_key=changed.evidence_key, expected_hash=changed.evidence_hash)
            ),
        )


@pytest.mark.parametrize("attempt", [None, "invented-attempt"])
def test_b2_review_cannot_drop_unique_original_input_by_swapping_attempt(attempt):
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash

    value, arguments = b2_review()
    # The separately retained B1 input is an original observation, not a field
    # fabricated by the candidate proof or the new receipt.
    raw = json.loads(canonical_json(arguments["context"]))
    observed = b1_record_payload()["inputs"]
    raw["inputs"] = observed
    before = parse(models.Schema10PreparationRecord, raw)
    raw = json.loads(canonical_json(arguments["response"]))
    raw["record"]["inputs"] = raw["record"]["manifest"]["inputs"] = observed
    response = parse(models.Schema10OperationResponse, raw)
    binding = value.proofs[0].binding.model_copy(
        update={"attempt_id": attempt, "inputs_hash": None}
    )
    proof = b2_native(
        value.proofs[0],
        dict(binding=binding.model_dump(mode="json"), prefix_hash=source_prefix_hash((), binding)),
    )
    value = b2_signed(
        type(value),
        value.model_dump(mode="json")
        | dict(
            response_hash=response.response_hash,
            frozen_manifest_hash=response.record.manifest.manifest_hash,
            proofs=(proof,),
        ),
    )
    with pytest.raises(ValueError, match="attempt"):
        codec().encode_synthetic_review(
            value,
            **(
                arguments
                | dict(
                    expected_key=value.evidence_key,
                    expected_hash=value.evidence_hash,
                    response=response,
                    expected_response_hash=response.response_hash,
                    context=before,
                    expected_context_bytes=canonical_json(before).encode(),
                )
            ),
        )


@pytest.mark.parametrize(
    "mutation",
    [
        "selected_bytes",
        "selected_receipt",
        "leaf",
        "own_review",
        "response",
        "selection",
        "consumer",
        "owner_index",
        "version",
    ],
)
def test_b2_lineage_rejects_self_consistent_selected_owner_leaf_and_permutation_changes(mutation):
    value, arguments = b2_lineage("compose", reused=True)
    raw = value.model_dump(mode="json")
    if mutation == "selected_bytes":
        arguments["expected_selected_bytes"] = (b"{}",)
    elif mutation == "selected_receipt":
        arguments["expected_selected_review_hashes"] = ("a" * 64,)
    elif mutation == "leaf":
        raw["placements"][0]["leaf_owner_binding"]["item_index"] = 510
    elif mutation == "own_review":
        raw["placements"][0]["owner_review_hash"] = raw["placements"][0]["leaf_current_review_hash"]
    elif mutation == "response":
        raw["creation_response_hash"] = "a" * 64
    elif mutation == "selection":
        raw["selection_order"] = [1]
    elif mutation == "consumer":
        raw["placements"][0]["consumer_item_index"] = 256
    elif mutation == "owner_index":
        raw["placements"][0]["owner_binding"]["item_index"] = 256
    else:
        raw["created_revision"] = True
    with pytest.raises(ValueError):
        if mutation == "version":
            parse(type(value), raw)
        changed = b2_signed(type(value), raw)
        codec().encode_synthetic_lineage(
            changed, **(arguments | dict(expected_hash=changed.evidence_hash))
        )


@pytest.mark.parametrize("kind", ["create", "compose"])
def test_b2_lineage_never_selects_a_composition_as_the_own_reviewed_single(kind):
    value, arguments = b2_lineage(kind, reused=True)
    raw = json.loads(canonical_json(arguments["selected_records"][0]))
    raw.update(workflow="COMPOSITION", review=None, review_revision=0, reviewed_base=None)
    substituted = parse(models.Schema10PreparationRecord, raw)
    arguments.update(
        selected_records=(substituted,),
        expected_selected_bytes=(canonical_json(substituted).encode(),),
    )
    with pytest.raises(ValueError, match="own reviewed SINGLE"):
        codec().encode_synthetic_lineage(value, **arguments)


@pytest.mark.parametrize("kind", ["input", "auxiliary", "lost_auxiliary"])
def test_b2_composition_preserves_exact_original_dependency_union_without_extras(kind):
    value, arguments = b2_lineage("compose")
    raw = json.loads(canonical_json(arguments["response"]))
    record = raw["record"]
    if kind == "input":
        record["inputs"] = record["manifest"]["inputs"] = b1_record_payload()["inputs"]
    else:
        rows = record["auxiliary_sources"]
        if kind == "lost_auxiliary":
            rows = []
        else:
            extra = copy.deepcopy(rows[0])
            extra["source"]["source_id"] = "unselected-auxiliary"
            rows.append(extra)
        record["auxiliary_sources"] = record["manifest"]["auxiliary_sources"] = rows
    response = parse(models.Schema10OperationResponse, raw)
    changed = b2_signed(
        type(value),
        value.model_dump(mode="json") | dict(creation_response_hash=response.response_hash),
    )
    with pytest.raises(ValueError, match="dependencies"):
        codec().encode_synthetic_lineage(
            changed,
            **(
                arguments
                | dict(
                    expected_hash=changed.evidence_hash,
                    response=response,
                    expected_response_hash=response.response_hash,
                )
            ),
        )


@pytest.mark.parametrize("kind", ["human", "lineage"])
@pytest.mark.parametrize("document", ["legacy", "noncanonical", "unicode_bytes", "depth", "nodes"])
def test_b2_embedded_command_exact_new_dispatch_and_independent_bounds(kind, document):
    original, _ = b2_human() if kind == "human" else b2_lineage()
    raw = original.model_dump(mode="json")
    if document == "legacy":
        command = json.loads(original.command_json)
        command.pop("schema_version")
        raw["command_json"] = canonical_json(command)
    elif document == "noncanonical":
        raw["command_json"] += "\n"
    elif document == "unicode_bytes":
        raw["command_json"] = canonical_json(dict(extra="\u8bc1" * 350000))
    elif document == "depth":
        raw["command_json"] = "[" * 64 + "0" + "]" * 64
    else:
        raw["command_json"] = "[" + ",".join(["0"] * 10000) + "]"
    with pytest.raises(ValueError):
        b2_signed(type(original), raw)


@pytest.mark.parametrize("kind", ["human", "review", "lineage"])
def test_b2_sidecar_file_budget_and_mutated_nested_native_evidence_are_rechecked(kind):
    value, arguments = {"human": b2_human, "review": b2_review, "lineage": b2_lineage}[kind]()
    with pytest.raises(ValueError, match="byte limit"):
        getattr(codec(), "decode_synthetic_" + kind)(b" " * (models.FILE_BYTES + 1), **arguments)
    if kind == "human":
        object.__setattr__(value.resolved_review, "issues", ("changed nested evidence",))
    elif kind == "review":
        object.__setattr__(value.proofs[0], "evidence_hash", "a" * 64)
    else:
        object.__setattr__(value.placements[0].owner_binding, "source_revision", 2)
    with pytest.raises(ValueError):
        getattr(codec(), "encode_synthetic_" + kind)(value, **arguments)


def test_b2_review_human_uses_record_revision_key_and_cannot_increment_candidate_revision():
    value, _ = b2_human("review")
    assert value.after_revision == value.before_revision + 1
    assert value.after_candidate_revision == value.before_candidate_revision
    assert value.after_revision != value.after_candidate_revision
    changed = value.model_dump(mode="json")
    changed["after_candidate_revision"] += 1
    with pytest.raises(ValueError, match="revision transition"):
        b2_signed(type(value), changed)


@b2_cached
def b2_claimed_automatic_review(capture):
    """A rehashed automatic claim, not regenerated or authenticated semantics.

    Reuse the original synthetic raw capture unchanged where requested. This
    fixture never reconstructs provider JSON from a review or creates authority.
    """
    from trade_plan_monitor.ai.source_candidate_models import source_prefix_hash
    from trade_plan_monitor.backtest.preparation_assurance_store import PreparationInputEvidence
    from trade_plan_monitor.state.source_coverage_values import CoverageInputs

    value, arguments = b2_review()
    original = parse(PreparationInputEvidence, b1_record_payload()["inputs"][0])
    captured = original
    if capture == "without_raw":
        inputs = CoverageInputs.build(
            source_hash=original.inputs.source_hash,
            source_binding_hash=original.inputs.source_binding_hash,
            initial_coverage=original.inputs.initial_coverage,
            normalization=original.inputs.normalization,
            derivation=None,
            derivation_issues=original.inputs.derivation_issues,
        )
        captured = PreparationInputEvidence.build(
            preparation_id=original.preparation_id,
            item_index=original.item_index,
            attempt_id=original.attempt_id,
            source_binding_hash=original.source_binding_hash,
            candidate_hash=original.candidate_hash,
            candidate_json=original.candidate_json,
            inputs=inputs,
            created_at=original.created_at,
        )
    entries = () if capture == "absent" else (captured,)
    before = parse(
        models.Schema10PreparationRecord,
        json.loads(canonical_json(arguments["context"])) | dict(inputs=entries),
    )
    response_raw = json.loads(canonical_json(arguments["response"]))
    response_raw["record"]["inputs"] = response_raw["record"]["manifest"]["inputs"] = entries
    response = parse(models.Schema10OperationResponse, response_raw)
    proof = value.proofs[0]
    binding = proof.binding.model_copy(
        update=dict(
            attempt_id=None if capture == "absent" else captured.attempt_id,
            inputs_hash=None if capture == "absent" else captured.inputs.evidence_hash,
        )
    )
    assessment = b2_native(
        proof.source_assessment,
        dict(
            origin="AI_NEW",
            normalization_hash=original.inputs.normalization.evidence_hash,
            obligations=[
                row.model_dump(mode="json") | dict(state="MAPPED")
                for row in proof.source_assessment.obligations
            ],
        ),
    )
    proof_raw = proof.model_dump(mode="json")
    for row in (*proof_raw["source_refs"], *proof_raw["owners"], *proof_raw["global_obligations"]):
        row["proof_hash"] = assessment.evidence_hash
        if row.get("origin") == "HUMAN":
            row.update(origin="CURRENT", human_receipt_hash=None)
    changed_proof = b2_native(
        proof,
        proof_raw
        | dict(
            binding=binding,
            source_assessment=assessment,
            prefix_hash=source_prefix_hash((), binding),
        ),
    )
    assert changed_proof.current_automatic_fidelity_verified
    changed = b2_signed(
        type(value),
        value.model_dump(mode="json")
        | dict(
            response_hash=response.response_hash,
            frozen_manifest_hash=response.record.manifest.manifest_hash,
            proofs=(changed_proof,),
        ),
    )
    return changed, arguments | dict(
        expected_key=changed.evidence_key,
        expected_hash=changed.evidence_hash,
        context=before,
        expected_context_bytes=canonical_json(before).encode(),
        response=response,
        expected_response_hash=response.response_hash,
    )


@pytest.mark.parametrize("capture", ["absent", "without_raw"])
def test_b2_rehashed_automatic_fidelity_requires_retained_original_raw_capture(capture):
    value, arguments = b2_claimed_automatic_review(capture)
    assert value.proofs[0].current_automatic_fidelity_verified
    if capture == "without_raw":
        assert arguments["response"].record.inputs[0].inputs.derivation is None
    with pytest.raises(ValueError, match="automatic fidelity requires original raw capture"):
        codec().encode_synthetic_review(value, **arguments)


def test_b2_automatic_claim_preserves_retained_raw_bytes_without_semantic_replay_or_authority():
    value, arguments = b2_claimed_automatic_review("present")
    captured = arguments["response"].record.inputs[0]
    original = b1_record_payload()["inputs"][0]
    assert canonical_json(captured) == canonical_json(original)
    wire = codec().encode_synthetic_review(value, **arguments)
    reread = codec().decode_synthetic_review(wire, **arguments)
    assert reread == value and reread.authority_granted is False
    assert reread.proofs[0].evidence_hash == value.proofs[0].evidence_hash
    assert captured.inputs.derivation.raw_json == original["inputs"]["derivation"]["raw_json"]


@b2_cached
def actual_initial_review_control(
    *, candidate_revision=1, review_revision=1, without_coverage=False,
):
    """Build the actual record shape from a disposable, complete mock capture."""
    from tests.unit.test_schema10_initial_derivation import _case, _checkpoint, _resign_input

    from trade_plan_monitor.backtest.schema10_initial_derivation import (
        _regenerate_initial_assurance,
    )
    from trade_plan_monitor.backtest.schema10_preparation_models import content_bytes
    from trade_plan_monitor.domain.plan_hash import plan_sha256

    item, evidence, _ = _case(defaults=True, exclusion=True)
    if without_coverage:
        evidence = _resign_input(evidence, initial_coverage=None)
    item = item.model_copy(update={"candidate_revision": candidate_revision})
    proof = _regenerate_initial_assurance(item, evidence, checkpoint=_checkpoint(item, evidence))
    assert proof.current_automatic_fidelity_verified and proof.authority_granted is False
    attempt = item.attempts[0]
    source = item.source
    before = parse(models.Schema10PreparationRecord, dict(
        schema_version="schema10-preparation-record-v1", preparation_id=evidence.preparation_id,
        evidence_class="ACTUAL_SOURCE", workflow="SINGLE", revision=2, review_revision=0,
        status="CANDIDATE", review=None, manifest=None, reviewed_base=None, auxiliary_sources=(),
        items=(item.model_dump(mode="json") | dict(status="CANDIDATE"),), inputs=(evidence,),
        created_at=attempt.started_at, updated_at=evidence.created_at,
    ))
    command = parse(models.Schema10ReviewCommand, dict(
        schema_version="schema10-preparation-review-command-v1",
        preparation_id=before.preparation_id, expected_revision=2,
        items=(models.item_review_binding(before.items[0]),), confirmed=True,
        evidence="Offline mock control", account=None, account_origin="ABSENT",
        opening_evidence=None, continuity=(),
    ))
    reviewed_at = before.updated_at + timedelta(minutes=1)
    plan = item.mapping.draft.to_executable()
    evidence_hash = item.mapping.evidence_hash
    source_hashes = (source.binding_hash,)
    version = parse(models.Schema10PreparedVersion, dict(
        version_id="schema10-prepared-" + h("schema10-prepared-version-id-v1", dict(
            source_id=source.source_id, source_binding_hash=source.binding_hash,
            candidate_hash=item.candidate.candidate_hash, reviewed_at=reviewed_at,
        )),
        plan_hash=plan_sha256(plan), snapshot=plan, source_hashes=source_hashes,
        evidence_hash=evidence_hash, authored_at=None, authored_date=None,
        available_at=source.execution_available_at, information_cutoff=reviewed_at,
        account_context=None, review=dict(
            content_hash=daily_draft_content_sha256(item.mapping.draft), reviewed_at=reviewed_at,
            confirmed=True, evidence=command.evidence, source_hashes=source_hashes,
            evidence_hash=evidence_hash,
        ),
    ))
    response = parse(models.Schema10OperationResponse, dict(
        schema_version="schema10-preparation-response-v1", operation=command.operation,
        command_id="mock-actual-initial-review", request_hash=command.request_hash,
        record=before.model_dump(mode="json") | dict(
            revision=3, status="REVIEWED", review_revision=review_revision, updated_at=reviewed_at,
            review=dict(items=command.items, confirmed=True, evidence=command.evidence,
                        reviewed_at=reviewed_at),
            manifest=dict(
                schema_version="schema10-preparation-manifest-v1", evidence_class="ACTUAL_SOURCE",
                preparation_id=before.preparation_id, revision=3,
                items=(item.model_dump(mode="json") | dict(version=version),),
                auxiliary_sources=(), inputs=before.inputs, account=None, account_origin="ABSENT",
                opening_evidence=None, continuity=(), reviewed_at=reviewed_at,
                authority_granted=False,
                schedule=(dict(effective_trade_date=source.effective_trade_date, item_index=0,
                               version_hash=version.version_hash),),
            ),
        ),
    ))
    receipt = b2_signed(models.Schema10ReviewReceipt, dict(
        version="schema10-preparation-review-v1", kind="REVIEW",
        preparation_id=before.preparation_id, command_id=response.command_id,
        command_request_hash=command.request_hash, response_hash=response.response_hash,
        previous_revision=2, reviewed_revision=3, review_revision=review_revision,
        original_review_hash=response.record.original_review_hash,
        frozen_manifest_hash=response.record.manifest.manifest_hash, proofs=(proof,),
        created_at=reviewed_at, authority_granted=False,
    ))
    return receipt, dict(
        expected_key=receipt.evidence_key, expected_hash=receipt.evidence_hash,
        command=command, expected_request_hash=command.request_hash,
        response=response, expected_response_hash=response.response_hash,
        context=before, expected_context_bytes=content_bytes(before),
        expected_proof_bytes=canonical_json(proof).encode("utf-8"),
    )


def test_actual_initial_review_codec_accepts_exact_first_offline_control():
    receipt, arguments = actual_initial_review_control()
    encoded = codec()._encode_actual_initial_review(receipt, **arguments)
    assert encoded == canonical_json(receipt).encode("utf-8")
    assert receipt.authority_granted is False


@pytest.mark.parametrize(("revision_change", "message"), [
    ({"candidate_revision": 2}, "review command item bindings differ"),
    ({"review_revision": 2}, "current reviewed revision must advance by one"),
])
def test_actual_initial_review_codec_rejects_rehashed_revision(revision_change, message):
    original, pinned = actual_initial_review_control()
    receipt, arguments = actual_initial_review_control(**revision_change)
    assert receipt.evidence_hash != original.evidence_hash
    assert arguments["expected_response_hash"] != pinned["expected_response_hash"]
    arguments.update(
        context=pinned["context"], expected_context_bytes=pinned["expected_context_bytes"],
        expected_proof_bytes=pinned["expected_proof_bytes"],
    )
    with pytest.raises(ValueError, match=message):
        codec()._encode_actual_initial_review(receipt, **arguments)


def test_actual_initial_review_codec_rejects_coherent_noninitial_candidate():
    receipt, arguments = actual_initial_review_control(candidate_revision=2)
    with pytest.raises(ValueError, match="one independent automatic candidate"):
        codec()._encode_actual_initial_review(receipt, **arguments)


def test_actual_initial_review_codec_requires_the_registered_coverage_capture():
    receipt, arguments = actual_initial_review_control(without_coverage=True)
    assert receipt.proofs[0].current_automatic_fidelity_verified
    with pytest.raises(ValueError, match="requires recorded complete initial coverage"):
        codec()._encode_actual_initial_review(receipt, **arguments)


def test_actual_initial_review_codec_rejects_proof_missing_registered_risk_line_obligation():
    original, arguments = actual_initial_review_control()
    proof = original.proofs[0]
    captured = arguments["context"].inputs[0].inputs.initial_coverage
    assert captured == proof.source_assessment
    (risk_line,) = (row for row in captured.obligations if row.paths == ("levels.risk_line_fen",))
    reduced = b2_native(captured, {
        "obligations": tuple(row for row in captured.obligations if row != risk_line),
    })
    proof_ref = {"proof_hash": reduced.evidence_hash}
    changed = b2_native(proof, {
        "source_assessment": reduced,
        "source_refs": tuple(row.model_copy(update=proof_ref) for row in proof.source_refs),
        "owners": tuple(row.model_copy(update=proof_ref | {
            "obligation_ids": tuple(
                key for key in row.obligation_ids if key != risk_line.obligation_id
            ),
        }) for row in proof.owners),
        "global_obligations": tuple(
            row.model_copy(update=proof_ref) for row in proof.global_obligations
            if row.obligation_id != risk_line.obligation_id
        ),
    })
    assert reduced.coverage_complete and changed.current_automatic_fidelity_verified
    assert changed.binding == proof.binding
    receipt = b2_signed(type(original), original.model_dump(mode="json") | {"proofs": (changed,)})
    arguments.update(
        expected_hash=receipt.evidence_hash, expected_proof_bytes=canonical_json(changed).encode(),
    )
    with pytest.raises(
        ValueError, match="source assessment differs from registered initial coverage",
    ):
        codec()._encode_actual_initial_review(receipt, **arguments)


def test_actual_initial_review_codec_rejects_rehashed_incomplete_ownership():
    original, arguments = actual_initial_review_control()
    proof = original.proofs[0]
    reduced = b2_native(proof, {"owners": proof.owners[1:]})
    assert reduced.binding == proof.binding and reduced.current_automatic_fidelity_verified
    receipt = b2_signed(type(original), original.model_dump(mode="json") | {"proofs": (reduced,)})
    assert receipt.evidence_key == original.evidence_key
    assert receipt.evidence_hash != original.evidence_hash
    arguments["expected_hash"] = receipt.evidence_hash
    with pytest.raises(ValueError, match="independently regenerated complete automatic"):
        codec()._encode_actual_initial_review(receipt, **arguments)


def test_b2_lineage_cannot_select_automatic_review_without_original_capture():
    review, _ = b2_claimed_automatic_review("absent")
    value, arguments = b2_lineage("compose")
    raw = value.model_dump(mode="json")
    raw["placements"][0].update(
        owner_review_hash=review.evidence_hash,
        leaf_current_review_hash=review.evidence_hash,
        owner_proof_hash=review.proofs[0].evidence_hash,
        leaf_assurance_hash=review.proofs[0].evidence_hash,
    )
    changed = b2_signed(type(value), raw)
    with pytest.raises(ValueError, match="automatic fidelity requires original raw capture"):
        codec().encode_synthetic_lineage(
            changed,
            **(
                arguments
                | dict(
                    expected_hash=changed.evidence_hash,
                    selected_reviews=(review,),
                    expected_selected_review_hashes=(review.evidence_hash,),
                )
            ),
        )
