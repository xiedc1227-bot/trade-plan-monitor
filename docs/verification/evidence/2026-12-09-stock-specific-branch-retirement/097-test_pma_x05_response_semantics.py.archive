"""Grade the retained X05 response semantics independently of its encoding."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_offline_output import (
    _PATH_PREFIXES,
    _compact_paths,
    _cover,
    _encode_sample,
    _expand_paths,
    _plan_active_case,
    _read_fixed_output,
    _reread,
)
from tests.unit.test_pma_x05_offline_output import review as review
from tests.unit.test_pma_x05_offline_output import source as source
from tests.unit.test_pma_x05_prompt_readiness import (
    _CONTEXT,
    _END,
    _INSTRUCTIONS,
    _OUTPUT_PROFILE,
    _PREFIXES,
    _SCHEMA,
    _SEMANTIC_EQUIVALENCE,
    _START,
    _assemble_offline_prompt,
    _confirmed_scope,
    _offline_response_schema,
)
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.prompt_encoding import source_clause_evidence
from trade_plan_monitor.ai.source_obligations import MISSING, value_at
from trade_plan_monitor.domain.daily_hash import canonical

_CONJUNCTION_LISTS = {
    "broken": "comparisons",
    "weak": "comparisons",
    "market_fallback": "normal_requires_false",
    "strength": "returns",
    "s2": "close_ma20",
}


def _expected_assertions(role, assertions, evidence_names):
    if role == "weak":
        return {**assertions, "requires_false": evidence_names[assertions["requires_false"]]}
    if role in {"s1", "s2"}:
        return {**assertions, "requires": evidence_names[assertions["requires"]]}
    if role == "market_fallback":
        return {
            **assertions, "normal_requires_false": [
                evidence_names[other] for other in assertions["normal_requires_false"]
            ],
        }
    if role == "routes":
        return {
            **assertions, "ordinary": [
                [state, evidence_names[other]] for state, other in assertions["ordinary"]
            ],
        }
    return assertions


def _index_comparison(term):
    if isinstance(term, list) and len(term) == 3 and term[1] == "GT":
        left, _, right = term
        return [right, "LT", left]
    return term


def _assertion_key(role, assertions):
    conjunction = _CONJUNCTION_LISTS.get(role)
    if conjunction is None or not isinstance(assertions, dict):
        return canonical(assertions)
    terms = assertions.get(conjunction)
    if not isinstance(terms, list):
        return canonical(assertions)
    if role in {"broken", "weak"}:
        terms = [_index_comparison(term) for term in terms]
    return canonical({**assertions, conjunction: sorted(terms, key=canonical)})


def _score_response(document, source, oracle):
    """Check exact source roles and typed semantics using the independent crosswalk."""
    output, draft = _read_fixed_output(document, source, oracle)
    spans_to_roles = {
        tuple(row["span"]): role for role, row in oracle["evidence"].items()
    }
    evidence_names = {}
    for name, row in output.evidence.items():
        role = spans_to_roles.get(row.span)
        if role is None:
            raise ValueError("unrecognized source span")
        if role in evidence_names:
            raise ValueError(f"duplicate evidence for {role}")
        evidence_names[role] = name
    if evidence_names.keys() != oracle["evidence"].keys():
        raise ValueError("missing required evidence")

    for role, row in oracle["evidence"].items():
        submitted = output.evidence[evidence_names[role]]
        if (sorted(submitted.paths) != sorted(row.get("paths", ()))
                or any(value_at(draft, path) is MISSING for path in submitted.paths)):
            raise ValueError(f"paths mismatch for {role}")
        expected = _expected_assertions(role, row.get("assertions"), evidence_names)
        if _assertion_key(role, submitted.assertions) != _assertion_key(role, expected):
            raise ValueError(f"assertions mismatch for {role}")

    actual_relations = {}
    for relation in output.relations.values():
        if relation.operator in actual_relations:
            raise ValueError(f"duplicate relation {relation.operator}")
        actual_relations[relation.operator] = relation.model_dump(mode="json", exclude_none=True)
    if actual_relations.keys() != {row["operator"] for row in oracle["relations"].values()}:
        raise ValueError("missing or unexpected required relation")
    for role, relation in oracle["relations"].items():
        expected = {**relation, "inputs": [evidence_names[name] for name in relation["inputs"]]}
        if "extra" in relation:
            expected["extra"] = [evidence_names[name] for name in relation["extra"]]
        actual = actual_relations[relation["operator"]]
        if relation["operator"] == "ALL_INDEPENDENT_BOUNDARIES":
            actual["inputs"].sort()
            expected["inputs"].sort()
        if canonical(actual) != canonical(expected):
            raise ValueError(f"relation mismatch for {role}")

    unresolved = output.model_dump(mode="json", exclude_none=True)["unresolved"]
    if canonical(unresolved) != canonical(oracle["gaps"]):
        raise ValueError("unresolved obligations mismatch")
    text = source.decode("utf-8")
    graded = []
    for obligation, start, end, roles in oracle["obligation_index"]:
        spans = [output.evidence[evidence_names[role]].span for role in roles]
        if not _cover(spans, start, end, text):
            raise ValueError(f"source coverage mismatch for {obligation}")
        graded.append(obligation)
    return tuple(graded), tuple(oracle["relation_index"])


@pytest.fixture
def plan_active_response(schema12_plan, review):
    plan, oracle = _plan_active_case(schema12_plan, review)
    return json.loads(_encode_sample(plan, oracle)), oracle


def _equivalent_spans_and_relationships(sample):
    evidence = sample["evidence"]
    evidence["group_a"] = evidence.pop("broken")
    evidence["group_b"] = evidence.pop("s0")
    evidence["weak"]["assertions"]["requires_false"] = "group_a"
    evidence["market_fallback"]["assertions"]["normal_requires_false"] = ["weak", "group_a"]
    evidence["s1"]["assertions"]["requires"] = "group_b"
    evidence["routes"]["assertions"]["ordinary"][0][1] = "group_b"
    evidence["asset"]["paths"].reverse()
    evidence["group_a"]["assertions"]["comparisons"] = [
        ["M60", "GT", "INDEX_CLOSE"], ["L20", "GT", "INDEX_CLOSE"],
    ]
    evidence["strength"]["assertions"]["returns"].reverse()
    evidence["s2"]["assertions"]["close_ma20"].reverse()
    relations = sample["relations"]
    graph = relations.pop("market_policy")
    graph["inputs"][1] = "group_a"
    graph["inputs"][5] = "group_b"
    relations["graph_a"] = graph
    relations["activation"]["inputs"].reverse()


def test_x05_independent_score_accepts_equivalent_references_and_conjunctions(
    plan_active_response, source,
):
    sample, oracle = plan_active_response
    required = _score_response(canonical(sample), source, oracle)
    assert required == (
        tuple(row[0] for row in oracle["obligation_index"]), tuple(oracle["relation_index"]),
    )
    assert tuple(map(len, required)) == (63, 5)

    original = canonical(sample)
    _equivalent_spans_and_relationships(sample)
    equivalent = json.dumps(sample, ensure_ascii=False, indent=2)
    assert canonical(sample) != original
    # The legacy offline byte/shape check intentionally has a tighter canonical format.
    with pytest.raises(ValueError, match="missing or unexpected evidence"):
        _reread(equivalent, source, oracle)
    assert _score_response(equivalent, source, oracle) == required


@pytest.mark.parametrize(("change", "error"), [
    ("omit_binding", "paths mismatch for next_session"),
    ("same_quote_wrong_owner", "unrecognized source span"),
    ("mirror_without_operator", "assertions mismatch for broken"),
    ("weaken_comparison", "assertions mismatch for weak"),
    ("omit_risk_condition", "assertions mismatch for s1"),
    ("wrong_ma20_day", "assertions mismatch for s2"),
    ("unknown_as_normal", "assertions mismatch for market_fallback"),
    ("reorder_priority", "relation mismatch for market_policy"),
    ("floor_before_factor", "assertions mismatch for size_order"),
    ("drop_fee_dependency", "relation mismatch for fees"),
    ("drop_preview_dependency", "relation mismatch for preview"),
    ("drop_approval_gap", "unresolved obligations mismatch"),
])
def test_x05_independent_score_rejects_semantic_errors(
    plan_active_response, source, change, error,
):
    sample, oracle = plan_active_response
    evidence = sample["evidence"]
    relations = sample["relations"]
    if change == "omit_binding":
        del evidence["next_session"]["paths"]
    elif change == "same_quote_wrong_owner":
        evidence["date"]["span"] = [1318, 1342]
    elif change == "mirror_without_operator":
        evidence["broken"]["assertions"]["comparisons"][0] = ["L20", "LT", "INDEX_CLOSE"]
    elif change == "weaken_comparison":
        evidence["weak"]["assertions"]["comparisons"][0][1] = "LTE"
    elif change == "omit_risk_condition":
        del evidence["s1"]["assertions"]["higher_priority_risk"]
    elif change == "wrong_ma20_day":
        evidence["s2"]["assertions"]["close_ma20"][0][2] = 1
    elif change == "unknown_as_normal":
        evidence["market_fallback"]["assertions"]["missing_state"] = "NORMAL_OR_TRANSITION"
    elif change == "reorder_priority":
        relations["market_policy"]["priority"].reverse()
    elif change == "floor_before_factor":
        evidence["size_order"]["assertions"]["order"][1:3] = [
            "ONE_LEGAL_FLOOR", "MARKET_MULTIPLIER",
        ]
    elif change == "drop_fee_dependency":
        relations["fees"]["inputs"].remove("fee_components")
    elif change == "drop_preview_dependency":
        relations["preview"]["inputs"].remove("entry_basis")
    else:
        del sample["unresolved"]["approval"]
    with pytest.raises(ValueError, match=error):
        _score_response(canonical(sample), source, oracle)


def test_x05_independent_score_uses_same_rules_after_compact_expansion(
    plan_active_response, source,
):
    sample, oracle = plan_active_response
    expected = _score_response(canonical(sample), source, oracle)
    _equivalent_spans_and_relationships(sample)
    full = canonical(sample)
    compact = _compact_paths(full)
    restored = _expand_paths(compact)
    assert restored == full
    assert _score_response(restored, source, oracle) == expected


@pytest.mark.parametrize(("change", "error"), [
    ("duplicate_evidence", "duplicate evidence for asset"),
    ("missing_evidence", "missing required evidence"),
    ("duplicate_path", "paths mismatch for asset"),
    ("duplicate_relation", "duplicate relation DIRECTED_POLICY_GRAPH"),
    ("missing_relation", "missing or unexpected required relation"),
    ("duplicate_activation_input", "relation mismatch for activation"),
    ("unknown_graph_reference", "relation mismatch for market_policy"),
    ("circular_s1_reference", "assertions mismatch for s1"),
    ("p0_input_placement", "relation mismatch for market_policy"),
    ("numeric_instead_of_false", "assertions mismatch for s1"),
    ("wrong_compact_prefix_path", "paths mismatch for next_session"),
])
def test_x05_independent_score_rejects_duplicates_and_bad_compact_references(
    plan_active_response, source, change, error,
):
    sample, oracle = plan_active_response
    _equivalent_spans_and_relationships(sample)
    packed = json.loads(_compact_paths(canonical(sample)))
    evidence = packed["evidence"]
    relations = packed["relations"]
    if change == "duplicate_evidence":
        evidence["asset_again"] = deepcopy(evidence["asset"])
    elif change == "missing_evidence":
        del evidence["next_session"]
    elif change == "duplicate_path":
        evidence["asset"]["paths"].append("symbol")
    elif change == "duplicate_relation":
        relations["graph_again"] = deepcopy(relations["graph_a"])
    elif change == "missing_relation":
        del relations["graph_a"]
    elif change == "duplicate_activation_input":
        relations["activation"]["inputs"] = ["date", "date"]
    elif change == "unknown_graph_reference":
        relations["graph_a"]["inputs"][1] = "nonexistent"
    elif change == "circular_s1_reference":
        evidence["s1"]["assertions"]["requires"] = "s1"
    elif change == "p0_input_placement":
        inputs = relations["graph_a"]["inputs"]
        inputs[1], inputs[2] = inputs[2], inputs[1]
    elif change == "numeric_instead_of_false":
        evidence["s1"]["assertions"]["higher_priority_risk"] = 0
    else:
        evidence["next_session"]["paths"] = [[5, "validity.mode"]]
    restored = _expand_paths(canonical(packed))
    with pytest.raises(ValueError, match=error):
        _score_response(restored, source, oracle)


def test_x05_compact_scoring_boundary_rejects_duplicate_json_keys(plan_active_response):
    sample, _ = plan_active_response
    compact = _compact_paths(canonical(sample))
    repeated = '{"profile":"x05-plan-active-output-review-v1",' + compact[1:]
    with pytest.raises(ValueError, match="JSON_DUPLICATE_KEY"):
        _expand_paths(repeated)


def test_x05_compact_scoring_boundary_rejects_forged_confirmation_origin(plan_active_response):
    sample, _ = plan_active_response
    packed = json.loads(_compact_paths(canonical(sample)))
    packed["relations"]["activation"]["rule_validity"]["origin"] = "SOURCE"
    with pytest.raises(ValidationError) as error:
        _expand_paths(canonical(packed))
    assert [issue["loc"] for issue in error.value.errors()] == [
        ("relations", "activation", "rule_validity", "origin"),
    ]


def _score_synthetic_prompt_control(prompt, response, oracle):
    header, marker, payload = prompt.partition("\n" + _START + "\n")
    if not marker or not payload.endswith("\n" + _END):
        raise ValueError("prompt source boundary mismatch")
    instructions, scope = header.split(_CONTEXT, 1)
    scope, prefixes = scope.split(_PREFIXES, 1)
    prefixes, schema = prefixes.split(_SCHEMA, 1)
    if instructions != _INSTRUCTIONS + "\n" + _SEMANTIC_EQUIVALENCE:
        raise ValueError("prompt instructions mismatch")
    if json.loads(prefixes) != list(_PATH_PREFIXES):
        raise ValueError("prompt path prefixes mismatch")
    if json.loads(schema) != _offline_response_schema():
        raise ValueError("prompt response schema mismatch")
    data = json.loads(payload.removesuffix("\n" + _END))
    text = data["source_text"]
    source_bytes = text.encode("utf-8")
    if (data["source_sha256"] != sha256(source_bytes).hexdigest()
            or data["source_sha256"] != oracle["source_sha256"]
            or data["clauses"] != source_clause_evidence(text)):
        raise ValueError("prompt source evidence mismatch")

    restored = _expand_paths(response)
    expanded = json.loads(restored)
    if expanded["profile"] != _OUTPUT_PROFILE:
        raise ValueError("prompt response profile mismatch")
    scored = _score_response(restored, source_bytes, oracle)
    activation, = (
        relation for relation in expanded["relations"].values()
        if relation["operator"] == "ALL_INDEPENDENT_BOUNDARIES"
    )
    interpretation = activation["rule_validity"]
    if interpretation != json.loads(scope):
        raise ValueError("prompt confirmed scope mismatch")
    return scored


def test_x05_prompt_v2_and_independent_scoring_agree_on_a_synthetic_control(
    plan_active_response, source,
):
    sample, oracle = plan_active_response
    prompt = _assemble_offline_prompt(source, _confirmed_scope())
    _equivalent_spans_and_relationships(sample)
    sample["relations"]["activation_a"] = sample["relations"].pop("activation")
    compact = _compact_paths(canonical(sample))
    scored = _score_synthetic_prompt_control(prompt, compact, oracle)
    assert scored == (
        tuple(row[0] for row in oracle["obligation_index"]), tuple(oracle["relation_index"]),
    )
    assert tuple(map(len, scored)) == (63, 5)


@pytest.mark.parametrize(("change", "error"), [
    ("historical_prompt", "prompt instructions mismatch"),
    ("schema_replaced", "prompt response schema mismatch"),
    ("source_with_old_hash", "prompt source evidence mismatch"),
    ("missing_clause", "prompt source evidence mismatch"),
    ("historical_output_profile", "prompt response profile mismatch"),
    ("changed_confirmation", "prompt confirmed scope mismatch"),
    ("reordered_response_prefixes", "unexpected path prefixes"),
])
def test_x05_synthetic_prompt_control_rejects_identity_or_contract_mismatches(
    plan_active_response, source, change, error,
):
    sample, oracle = plan_active_response
    _equivalent_spans_and_relationships(sample)
    packed = json.loads(_compact_paths(canonical(sample)))
    prompt = _assemble_offline_prompt(source, _confirmed_scope())
    header, marker, payload = prompt.partition("\n" + _START + "\n")
    if change == "historical_prompt":
        prompt = prompt.replace("input-preflight-v2:", "input-preflight-v1:", 1)
    elif change == "schema_replaced":
        before_schema, schema_marker, _ = header.partition(_SCHEMA)
        prompt = before_schema + schema_marker + "{}" + marker + payload
    elif change in {"source_with_old_hash", "missing_clause"}:
        data = json.loads(payload.removesuffix("\n" + _END))
        if change == "source_with_old_hash":
            data["source_text"] = data["source_text"].replace("600000.SH", "601288.SH", 1)
        else:
            data["clauses"].pop()
        prompt = header + marker + canonical(data) + "\n" + _END
    elif change == "historical_output_profile":
        packed["profile"] = "x05-offline-output-review-v1"
    elif change == "changed_confirmation":
        scope = {**_confirmed_scope(), "execution_outside_plan": "ALLOW"}
        prompt = prompt.replace(canonical(_confirmed_scope()), canonical(scope), 1)
    else:
        packed["path_prefixes"].reverse()

    with pytest.raises(ValueError, match=error):
        _score_synthetic_prompt_control(prompt, canonical(packed), oracle)
