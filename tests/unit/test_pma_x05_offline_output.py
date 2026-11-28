"""Rehearse a complete diagnostic X05 envelope on the fixed offline witness."""

import json
from hashlib import sha256
from typing import Literal

import pytest
from pydantic import JsonValue, StrictInt, ValidationError
from tests.unit.test_pma_x05_sizing_order import FIXTURES
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.extraction import _parse_untrusted_output
from trade_plan_monitor.ai.source_obligations import MISSING, value_at
from trade_plan_monitor.ai.source_x05_offline import (
    analyze_x05_activation_source_offline,
    analyze_x05_asset_source_offline,
    analyze_x05_exception_no_bypass_offline,
    analyze_x05_fee_source_offline,
    analyze_x05_ordinary_routes_offline,
    analyze_x05_plan_active_validity_offline,
    analyze_x05_preview_source_offline,
    analyze_x05_sizing_source_offline,
)
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_models import DailyValue
from trade_plan_monitor.domain.plan_codec import dump_schema12_plan_json, load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.domain.x05_single_floor_plan import Schema12OfflinePlan

_PROFILE = "x05-offline-output-review-v1"
_DRAFT_WIRE_SHA256 = "ce95083aa322f45112ddc4f61a1d7c5187447a766ed9c2c4133c9c03c28a82ac"
_CROSSWALK = "pma-x05-offline-output-review.json"
_PLAN_ACTIVE_CROSSWALK = "pma-x05-plan-active-output-review.json"
_PATH_PREFIXES = (
    "ordinary_rules[0].pretrade_policy.economics.fee_schedule.",
    "ordinary_rules[0].pretrade_policy.economics.",
    "ordinary_rules[0].pretrade_policy.",
    "ordinary_rules[0].market_policy.",
    "ordinary_rules[0].quantity_policy.",
    "ordinary_rules[0].",
)


class _Evidence(DailyValue):
    span: tuple[StrictInt, StrictInt]
    paths: tuple[str, ...] = ()
    assertions: dict[str, JsonValue] | None = None


class _RuleValidityInterpretation(DailyValue):
    origin: Literal["USER_CONFIRMED"]
    path: Literal["ordinary_rules[0].validity.mode"]
    value: Literal["PLAN_ACTIVE"]
    execution_outside_plan: Literal["BLOCK"]


class _Relation(DailyValue):
    operator: Literal[
        "ALL_INDEPENDENT_BOUNDARIES", "DIRECTED_POLICY_GRAPH", "COMPLETE_APPLICABLE_SCHEDULE",
        "ORDERED_DERIVATION", "PREVIEW_ONLY_ESTIMATE",
    ]
    inputs: tuple[str, ...]
    priority: tuple[str, ...] | None = None
    extra: tuple[str, ...] | None = None
    rule_validity: _RuleValidityInterpretation | None = None


class _Unresolved(DailyValue):
    status: Literal["SOURCE_SCOPE_UNVERIFIED", "OFFLINE_ONLY"]
    path: str | None = None


class _Output(DailyValue):
    """Isolated review fixture only; no extraction, persistence or review integration."""

    profile: Literal["x05-offline-output-review-v1", "x05-plan-active-output-review-v1"]
    source_sha256: str
    draft: Schema12OfflinePlan
    evidence: dict[str, _Evidence]
    relations: dict[str, _Relation]
    unresolved: dict[str, _Unresolved]


class _CompactEvidence(_Evidence):
    paths: tuple[str | tuple[StrictInt, str], ...] = ()


class _CompactOutput(_Output):
    path_prefixes: tuple[str, ...]
    evidence: dict[str, _CompactEvidence]


@pytest.fixture(scope="module")
def review():
    return json.loads((FIXTURES / _CROSSWALK).read_bytes())


@pytest.fixture(scope="module")
def source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _plan_active_case(schema12_plan, review):
    scope = json.loads((FIXTURES / _PLAN_ACTIVE_CROSSWALK).read_bytes())
    assert scope["source_sha256"] == review["source_sha256"]
    assert scope["historical_candidate_content_hash"] == review["candidate_content_hash"]
    draft = json.loads(dump_schema12_plan_json(schema12_plan))
    draft["ordinary_rules"][0]["validity"] = {"mode": scope["rule_validity"]["value"]}
    plan = load_schema12_plan_json(json.dumps(draft))
    capacity_signal = review["evidence"]["capacity_signal"]
    window_path, = scope["next_session"]["paths"]
    return plan, {
        **review,
        "profile": scope["profile"],
        "candidate_content_hash": scope["candidate_content_hash"],
        "draft_wire_sha256": scope["draft_wire_sha256"],
        "evidence": {
            **review["evidence"],
            "capacity_signal": {
                **capacity_signal,
                "paths": [path for path in capacity_signal["paths"] if path != window_path],
            },
            "next_session": scope["next_session"],
        },
        "relations": {
            **review["relations"],
            "activation": {
                **review["relations"]["activation"],
                "extra": ["next_session"],
                "rule_validity": scope["rule_validity"],
            },
        },
        "gaps": {key: gap for key, gap in review["gaps"].items() if key != "rule_validity"},
    }


@pytest.fixture(params=["retained", "plan-active"])
def output_case(schema12_plan, review, request):
    if request.param == "plan-active":
        return _plan_active_case(schema12_plan, review)
    return schema12_plan, review


def _encode_sample(plan, review):
    # Keep the independent obligation and relation indexes outside the response.
    return canonical({
        "profile": review.get("profile", _PROFILE),
        "source_sha256": review["source_sha256"],
        "draft": json.loads(dump_schema12_plan_json(plan)),
        "evidence": review["evidence"],
        "relations": review["relations"],
        "unresolved": review["gaps"],
    })


def _cover(spans, start, end, text):
    return all(
        any(a <= index < b for a, b in spans)
        for index in range(start, end) if text[index].isalnum()
    )


def _compact_paths(document):
    sample = json.loads(document)
    sample["path_prefixes"] = _PATH_PREFIXES
    for row in sample["evidence"].values():
        for index, path in enumerate(row.get("paths", ())):
            for prefix_index, prefix in enumerate(_PATH_PREFIXES):
                if path.startswith(prefix):
                    row["paths"][index] = [prefix_index, path[len(prefix):]]
                    break
    return canonical(sample)


def _expand_paths(document):
    output = _parse_untrusted_output(
        document, prompt_version=_PROFILE, output_model=_CompactOutput,
    )
    if output.path_prefixes != _PATH_PREFIXES:
        raise ValueError("unexpected path prefixes")
    sample = output.model_dump(mode="json", exclude_unset=True)
    del sample["path_prefixes"]
    for row in sample["evidence"].values():
        for index, reference in enumerate(row.get("paths", ())):
            if isinstance(reference, list):
                prefix_index, suffix = reference
                if not 0 <= prefix_index < len(_PATH_PREFIXES) or not suffix:
                    raise ValueError("invalid path prefix reference")
                row["paths"][index] = _PATH_PREFIXES[prefix_index] + suffix
    return canonical(sample)


def _read_fixed_output(document, source, review):
    output = _parse_untrusted_output(
        document, prompt_version=_PROFILE, output_model=_Output,
    )
    if sha256(source).hexdigest() != output.source_sha256:
        raise ValueError("source hash mismatch")
    if output.source_sha256 != review["source_sha256"]:
        raise ValueError("retained source hash mismatch")
    if output.profile != review.get("profile", _PROFILE):
        raise ValueError("offline profile mismatch")
    wire = dump_schema12_plan_json(output.draft).encode("utf-8")
    if (sha256(wire).hexdigest() != review.get("draft_wire_sha256", _DRAFT_WIRE_SHA256)
            or schema12_plan_content_sha256(output.draft) != review["candidate_content_hash"]):
        raise ValueError("fixed offline candidate mismatch")
    return output, json.loads(wire)


def _reread(document, source, review):
    output, data = _read_fixed_output(document, source, review)
    # Match exact source slots and explicit data fields, not approximate clause IDs.
    text = source.decode("utf-8")
    if set(output.evidence) != set(review["evidence"]):
        raise ValueError("missing or unexpected evidence")
    for name, evidence in output.evidence.items():
        expected = review["evidence"][name]
        start, end = evidence.span
        if not 0 <= start < end <= len(text) or list(evidence.span) != expected["span"]:
            raise ValueError("source span mismatch")
        if (list(evidence.paths) != expected.get("paths", [])
                or any(value_at(data, path) is MISSING for path in evidence.paths)):
            raise ValueError("candidate path mismatch")
        if canonical(evidence.assertions) != canonical(expected.get("assertions")):
            raise ValueError("semantic assertion mismatch")
    if output.model_dump(mode="json", exclude_none=True)["relations"] != review["relations"]:
        raise ValueError("relation order or membership mismatch")
    if output.model_dump(mode="json", exclude_none=True)["unresolved"] != review["gaps"]:
        raise ValueError("unresolved obligation mismatch")
    return output


@pytest.fixture
def x05_output_draft(output_case, source):
    plan, review = output_case
    return _reread(_encode_sample(plan, review), source, review).draft


def test_x05_offline_output_reconstructs_the_reviewed_shape(schema12_plan, source, review):
    sample = _encode_sample(schema12_plan, review)
    sample_bytes = sample.encode("utf-8")
    assert len(sample_bytes) == 11_090
    assert sha256(sample_bytes).hexdigest() == (
        "8247d567112c6cdddcec09f33d260d644b4fb3054541a04a8f5ed77bc09dece1"
    )
    output = _reread(sample, source, review)
    assert canonical(output.model_dump(mode="json", exclude_unset=True)) == sample
    assert output.draft == schema12_plan
    assert len(output.evidence) == 48 and len(output.relations) == 5
    assert output.unresolved["rule_validity"].path == "ordinary_rules[0].validity"
    assert output.unresolved["rule_validity"].status == "SOURCE_SCOPE_UNVERIFIED"
    _assert_reviewed_shape(sample, output, source, review)


def _assert_reviewed_shape(sample, output, source, review):
    assert set(json.loads(sample)) == {"profile", "source_sha256", "draft", "evidence",
                                       "relations", "unresolved"}
    obligation_index = review["obligation_index"]
    assert len(obligation_index) == len({row[0] for row in obligation_index}) == 63
    text = source.decode("utf-8")
    for _, start, end, groups in obligation_index:
        assert 0 <= start < end <= len(text)
        assert _cover([output.evidence[group].span for group in groups], start, end, text)
    assert set(review["relation_index"].values()) == set(output.relations)
    for relation in output.relations.values():
        for group in (*relation.inputs, *(relation.extra or ())):
            assert group in output.evidence
    p0 = json.loads((FIXTURES / "pma-x05-p0-composition-truth.json").read_bytes())
    by_obligation = {key: groups for key, _, _, groups in obligation_index}
    assert output.relations["market_policy"].inputs == tuple(
        by_obligation[obligation][0] for obligation in p0["inputs"]
    )
    assert output.relations["market_policy"].priority == tuple(p0["evaluation_order"])


def test_x05_reread_reuses_the_existing_source_checks(output_case, source):
    candidate, review = output_case
    output = _reread(_encode_sample(candidate, review), source, review)
    plan = output.draft
    evidence = output.evidence
    asset = analyze_x05_asset_source_offline(plan, source, asset_span=evidence["asset"].span)
    route = analyze_x05_ordinary_routes_offline(plan, source, routes_span=evidence["routes"].span)
    activation = analyze_x05_activation_source_offline(
        plan, source, activation_span=(evidence["date"].span[0], evidence["human_enable"].span[1]),
    )
    fee = analyze_x05_fee_source_offline(
        plan, source,
        identity_span=(evidence["fee_identity"].span[0], evidence["fee_provenance"].span[1]),
        terms_span=(evidence["commission"].span[0], evidence["slippage"].span[1]),
    )
    sizing = analyze_x05_sizing_source_offline(plan, source)
    preview = analyze_x05_preview_source_offline(plan, source)
    disabled = analyze_x05_exception_no_bypass_offline(plan, source, bypass_span=(947, 961))
    proofs = (
        (asset, ("asset",)),
        (route, ("routes",)),
        (disabled, ("exceptions",)),
        (activation, output.relations["activation"].inputs),
        (fee, output.relations["fees"].inputs),
        (sizing, output.relations["sizing"].inputs),
        (preview, output.relations["preview"].inputs),
    )
    text = source.decode("utf-8")
    for proof, groups in proofs:
        assert (proof.source_sha256, proof.candidate_content_hash) == (
            output.source_sha256, review["candidate_content_hash"],
        )
        assert proof.status == "PARTIAL_OFFLINE" and proof.authority_granted is False
        spans = [evidence[group].span for group in groups]
        for start, end in proof.spans:
            assert _cover(spans, start, end, text)


def test_x05_plan_active_output_keeps_the_confirmed_interpretation_distinct(
    schema12_plan, source, review,
):
    plan, active_review = _plan_active_case(schema12_plan, review)
    sample = _encode_sample(plan, active_review)
    sample_bytes = sample.encode("utf-8")
    assert len(sample_bytes) == 11_165
    assert sha256(sample_bytes).hexdigest() == (
        "7f43fb2f2330edf5423e76ff1dc5e647f5c00a372f27e8a945f798eeda1d18cf"
    )
    output = _reread(sample, source, active_review)
    assert canonical(output.model_dump(mode="json", exclude_unset=True)) == sample
    assert len(output.evidence) == 49
    assert sum(len(row.paths) for row in output.evidence.values()) == 53
    assert len(output.relations) == 5
    assert set(output.unresolved) == {"approval"}
    assert output.unresolved["approval"].status == "OFFLINE_ONLY"
    _assert_reviewed_shape(sample, output, source, active_review)
    relation = output.relations["activation"]
    assert relation.extra == ("next_session",)
    interpretation = relation.rule_validity
    assert interpretation is not None
    assert value_at(json.loads(dump_schema12_plan_json(output.draft)), interpretation.path) == (
        interpretation.value
    )
    assert all(interpretation.path not in row.paths for row in output.evidence.values())
    proof = analyze_x05_plan_active_validity_offline(
        output.draft, source, activation_date_span=output.evidence["date"].span,
        window_span=output.evidence["next_session"].span,
        user_confirmed=interpretation.origin == "USER_CONFIRMED",
    )
    assert proof.relation_id == "X05-REL-DATE-AND-HUMAN"
    assert proof.spans == ((31, 55), (809, 820))
    assert proof.source_sha256 == active_review["source_sha256"]
    assert proof.candidate_content_hash == active_review["candidate_content_hash"]
    assert proof.status == "PARTIAL_OFFLINE" and proof.authority_granted is False
    assert source.decode("utf-8")[31:55] == source.decode("utf-8")[1318:1342]


def test_x05_plan_active_reread_rejects_crossed_candidate_hashes(schema12_plan, source, review):
    plan, active_review = _plan_active_case(schema12_plan, review)
    with pytest.raises(ValueError, match="fixed offline candidate mismatch"):
        _reread(_encode_sample(plan, review), source, review)
    with pytest.raises(ValueError, match="fixed offline candidate mismatch"):
        _reread(_encode_sample(schema12_plan, active_review), source, active_review)


@pytest.mark.parametrize(("change", "error"), [
    ({"user_confirmed": False}, "requires the confirmed X05 rule validity interpretation"),
    ({"activation_date_span": (1318, 1342)}, "retained X05 rule validity spans"),
    ({"window_span": (821, 838)}, "retained X05 rule validity spans"),
])
def test_x05_confirmed_plan_active_rejects_unconfirmed_or_misbound_scope(
    schema12_plan, source, review, change, error,
):
    plan, _ = _plan_active_case(schema12_plan, review)
    inputs = {"activation_date_span": (31, 55), "window_span": (809, 820),
              "user_confirmed": True}
    with pytest.raises(ValueError, match=error):
        analyze_x05_plan_active_validity_offline(plan, source, **(inputs | change))


def test_x05_confirmed_plan_active_does_not_relabel_the_historical_rule(schema12_plan, source):
    with pytest.raises(ValueError, match="retained X05 PLAN_ACTIVE BUY"):
        analyze_x05_plan_active_validity_offline(
            schema12_plan, source, activation_date_span=(31, 55), window_span=(809, 820),
            user_confirmed=True,
        )


@pytest.mark.parametrize(("change", "error"), [
    ("missing_asset", "missing or unexpected evidence"),
    ("wrong_span", "source span mismatch"),
    ("wrong_path", "candidate path mismatch"),
    ("wrong_index", "candidate path mismatch"),
    ("wrong_operator", "semantic assertion mismatch"),
    ("lost_risk_gate", "semantic assertion mismatch"),
    ("numeric_risk_gate", "semantic assertion mismatch"),
    ("wrong_size_order", "semantic assertion mismatch"),
    ("wrong_priority", "relation order or membership mismatch"),
    ("missing_relation", "relation order or membership mismatch"),
    ("invented_metadata", "fixed offline candidate mismatch"),
    ("changed_validity", "fixed offline candidate mismatch"),
    ("false_resolution", "unresolved obligation mismatch"),
])
def test_x05_offline_output_rejects_omission_or_semantic_change(
    schema12_plan, source, review, change, error,
):
    sample = json.loads(_encode_sample(schema12_plan, review))
    if change == "missing_asset":
        del sample["evidence"]["asset"]
    elif change == "wrong_span":
        sample["evidence"]["asset"]["span"] = [13, 31]
    elif change == "wrong_path":
        sample["evidence"]["asset"]["paths"][1] = "reference_market.index_code"
    elif change == "wrong_index":
        sample["evidence"]["tactical"]["paths"][0] = "ordinary_rules[00].side"
    elif change == "wrong_operator":
        sample["evidence"]["s1"]["assertions"]["operator"] = "ANY"
    elif change == "lost_risk_gate":
        del sample["evidence"]["s1"]["assertions"]["higher_priority_risk"]
    elif change == "numeric_risk_gate":
        sample["evidence"]["s1"]["assertions"]["higher_priority_risk"] = 0
    elif change == "wrong_size_order":
        sample["evidence"]["size_order"]["assertions"]["order"][1:3] = [
            "ONE_LEGAL_FLOOR", "MARKET_MULTIPLIER",
        ]
    elif change == "wrong_priority":
        sample["relations"]["market_policy"]["priority"].reverse()
    elif change == "missing_relation":
        del sample["relations"]["fees"]
    elif change == "invented_metadata":
        sample["draft"]["metadata"]["reference_price_fen"] = 999
    elif change == "changed_validity":
        sample["draft"]["ordinary_rules"][0]["validity"]["start_date"] = "2026-11-03"
    else:
        del sample["unresolved"]["rule_validity"]
    with pytest.raises(ValueError, match=error):
        _reread(canonical(sample), source, review)


def test_x05_offline_output_fences_original_source_and_the_current_parser(
    schema12_plan, source, review,
):
    sample = _encode_sample(schema12_plan, review)
    with pytest.raises(ValueError, match="source hash mismatch"):
        _reread(sample, source + b"\n", review)
    with pytest.raises(ValidationError):
        _parse_untrusted_output(sample, prompt_version="plan-extract-v12")


def test_x05_prefix_compaction_round_trips_the_entire_output(schema12_plan, source, review):
    plain = _encode_sample(schema12_plan, review)
    compact = _compact_paths(plain)
    compact_bytes = compact.encode("utf-8")
    assert len(compact_bytes) == 10_051
    assert len(plain.encode("utf-8")) - len(compact_bytes) == 1039
    assert sha256(compact_bytes).hexdigest() == (
        "6eef4193419634fb912b91c02ec60fe839447a9fe1b74b995e48836ae2cfb450"
    )
    restored = _expand_paths(compact)
    assert restored == plain
    assert _reread(restored, source, review).draft == schema12_plan
    with pytest.raises(ValidationError):
        _parse_untrusted_output(compact, prompt_version="plan-extract-v12")


@pytest.mark.parametrize(("update", "error"), [
    (["side"], "validation error"),
    ([-1, "side"], "invalid path prefix reference"),
    ([6, "side"], "invalid path prefix reference"),
    ([5, ""], "invalid path prefix reference"),
    ([5, "bucket"], "candidate path mismatch"),
])
def test_x05_prefix_compaction_rejects_bad_references(
    schema12_plan, source, review, update, error,
):
    sample = json.loads(_compact_paths(_encode_sample(schema12_plan, review)))
    sample["evidence"]["tactical"]["paths"][0] = update
    with pytest.raises(ValueError, match=error):
        _reread(_expand_paths(canonical(sample)), source, review)


def test_x05_prefix_compaction_rejects_reordered_prefixes(schema12_plan, review):
    sample = json.loads(_compact_paths(_encode_sample(schema12_plan, review)))
    sample["path_prefixes"].reverse()
    with pytest.raises(ValueError, match="unexpected path prefixes"):
        _expand_paths(canonical(sample))


def test_x05_plan_active_compact_output_keeps_scope_and_window_distinct(
    schema12_plan, source, review,
):
    plan, active_review = _plan_active_case(schema12_plan, review)
    plain = _encode_sample(plan, active_review)
    compact = _compact_paths(plain)
    compact_bytes = compact.encode("utf-8")
    assert len(compact_bytes) == 10_126
    assert len(plain.encode("utf-8")) - len(compact_bytes) == 1039
    assert sha256(compact_bytes).hexdigest() == (
        "4ec2cfb4f5bce2edcf72fb85947b50f1a32acf2e8af795bc8428737fdef3b83a"
    )
    packed = json.loads(compact)
    assert packed["evidence"]["next_session"]["paths"] == [[5, "execution_window"]]
    assert packed["relations"]["activation"]["rule_validity"] == json.loads(plain)[
        "relations"]["activation"]["rule_validity"]
    restored = _expand_paths(compact)
    assert restored == plain
    assert _reread(restored, source, active_review).draft == plan
    for wire in (plain, compact):
        with pytest.raises(ValidationError) as legacy:
            _parse_untrusted_output(wire, prompt_version="plan-extract-v12")
        assert any(issue["loc"] == ("draft",) and issue["type"] == "union_tag_invalid"
                   for issue in legacy.value.errors())


@pytest.mark.parametrize(("change", "error"), [
    ("scope_as_window", "candidate path mismatch"),
    ("fee_as_plan_dates", "source span mismatch"),
    ("historical_profile", "offline profile mismatch"),
])
def test_x05_plan_active_compact_reread_rejects_misbound_evidence(
    schema12_plan, source, review, change, error,
):
    plan, active_review = _plan_active_case(schema12_plan, review)
    packed = json.loads(_compact_paths(_encode_sample(plan, active_review)))
    if change == "scope_as_window":
        packed["evidence"]["next_session"]["paths"] = [[5, "validity.mode"]]
    elif change == "fee_as_plan_dates":
        packed["evidence"]["date"]["span"] = [1318, 1342]
    else:
        packed["profile"] = _PROFILE
    with pytest.raises(ValueError, match=error):
        _reread(_expand_paths(canonical(packed)), source, active_review)


def test_x05_plan_active_compact_output_rejects_claiming_source_origin(schema12_plan, review):
    plan, active_review = _plan_active_case(schema12_plan, review)
    packed = json.loads(_compact_paths(_encode_sample(plan, active_review)))
    packed["relations"]["activation"]["rule_validity"]["origin"] = "SOURCE"
    with pytest.raises(ValidationError) as error:
        _expand_paths(canonical(packed))
    assert [issue["loc"] for issue in error.value.errors()] == [
        ("relations", "activation", "rule_validity", "origin"),
    ]
