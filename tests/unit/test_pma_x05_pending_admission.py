"""Reproduce the X05 pending admission evidence using the offline scorer."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from tests.unit.test_pma_x05_offline_output import _compact_paths, _encode_sample, _plan_active_case
from tests.unit.test_pma_x05_offline_output import review as review
from tests.unit.test_pma_x05_offline_output import source as source
from tests.unit.test_pma_x05_prompt_readiness import (
    _PROMPT_ID,
    _SCHEMA,
    _START,
    _assemble_offline_prompt,
    _confirmed_scope,
)
from tests.unit.test_pma_x05_response_semantics import (
    _equivalent_spans_and_relationships,
    _score_synthetic_prompt_control,
)
from tests.unit.test_pma_x05_sizing_order import FIXTURES
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.prompt_encoding import source_clause_evidence
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.plan_codec import dump_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256


def _digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _observe_response(identity, prompt, response, oracle):
    schema = prompt.partition("\n" + _START + "\n")[0].partition(_SCHEMA)[2]
    obligations, relations = _score_synthetic_prompt_control(prompt, response, oracle)
    proof = {
        "case_id": "PMA-X05",
        "evidence_kind": "SYNTHETIC_OFFLINE_CONTROL",
        **identity,
        "synthetic_response_sha256": _digest(response),
        "prompt_sha256": _digest(prompt),
        "response_schema_sha256": _digest(schema),
        "obligation_ids": list(obligations),
        "relation_ids": list(relations),
    }
    return proof, {
        "prompt_sha256": proof["prompt_sha256"],
        "input_characters": len(prompt),
        "input_utf8_bytes": len(prompt.encode("utf-8")),
        "response_schema_sha256": proof["response_schema_sha256"],
        "score_evidence_sha256": _digest(canonical(proof)),
    }


@pytest.fixture
def pending_record():
    return json.loads((FIXTURES / "pma-x05-pending-admission.json").read_bytes())


@pytest.fixture
def pending_evidence(schema12_plan, review, source):
    plan, oracle = _plan_active_case(schema12_plan, review)
    scope = _confirmed_scope()
    prompt = _assemble_offline_prompt(source, scope)
    original = _encode_sample(plan, oracle)
    equivalent = json.loads(original)
    _equivalent_spans_and_relationships(equivalent)
    compact = _compact_paths(canonical(equivalent))
    identity = {
        "source_sha256": sha256(source).hexdigest(),
        "candidate_content_sha256": schema12_plan_content_sha256(plan),
        "candidate_wire_sha256": _digest(dump_schema12_plan_json(plan)),
        "confirmation_sha256": _digest(canonical(scope)),
        "truth_proposal_sha256": oracle["truth_proposal_sha256"],
        "scoring_crosswalk_sha256": _digest(canonical(oracle)),
    }
    return identity, prompt, compact, original, oracle


def _verify_pending(record, proof, observation):
    assert record["case_id"] == proof["case_id"]
    assert record["evidence_kind"] == proof["evidence_kind"]
    assert record["status"] == "PARTIAL_OFFLINE"
    assert record["frozen"] is False
    assert record["provider_calls"] == 0
    assert record["approved_extraction_version"] is None
    assert record["model_configuration"] is None
    assert (
        record["output_budget_status"] == "UNVERIFIED" and record["output_token_evidence"] is None
    ), "token budget remains unverified"
    shared_identity = {
        key: value for key, value in proof.items() if key.endswith("_sha256")
        and key not in {"prompt_sha256", "response_schema_sha256"}
    }
    assert record["identity"] == shared_identity, "shared evidence identity mismatch"
    assert len(proof["obligation_ids"]) == record["obligations"] == 63
    assert len(proof["relation_ids"]) == record["relations"] == 5
    matching = [
        entry for entry in record["snapshots"].values()
        if entry["prompt_sha256"] == observation["prompt_sha256"]
    ]
    assert len(matching) == 1, "expected one recorded prompt projection"
    assert {key: matching[0][key] for key in observation} == observation, (
        "recorded prompt projection mismatch"
    )


def test_x05_pending_record_replays_exact_offline_evidence(
    pending_record, pending_evidence, source,
):
    identity, prompt, response, _, oracle = pending_evidence
    proof, observation = _observe_response(identity, prompt, response, oracle)
    _verify_pending(pending_record, proof, observation)

    assert pending_record["expected_original"] == "PASS_FOR_HUMAN_REVIEW"
    assert pending_record["prompt_id"] == _PROMPT_ID
    assert pending_record["output_profile"] == oracle["profile"]
    assert pending_record["confirmation"] == _confirmed_scope()
    source_text = source.decode("utf-8")
    assert pending_record["source_code_points"] == len(source_text)
    assert pending_record["source_utf8_bytes"] == len(source)
    assert pending_record["source_clauses"] == len(source_clause_evidence(source_text))
    assert pending_record["synthetic_response_utf8_bytes"] == len(response.encode("utf-8"))
    assert pending_record["limits"] == {
        "max_input_chars": 50_000, "max_output_tokens": 4096,
        "timeout_seconds": 30, "max_retries": 0,
    }
    assert set(pending_record["snapshots"]) == {"clean", "working_tree_diagnostic"}
    assert all(
        entry["input_characters"] <= pending_record["limits"]["max_input_chars"]
        for entry in pending_record["snapshots"].values()
    )


@pytest.mark.parametrize("field", ["response_schema_sha256", "score_evidence_sha256"])
def test_x05_pending_record_rejects_crossed_projections(pending_record, pending_evidence, field):
    identity, prompt, response, _, oracle = pending_evidence
    proof, observation = _observe_response(identity, prompt, response, oracle)
    crossed = deepcopy(pending_record)
    current, = (
        entry for entry in crossed["snapshots"].values()
        if entry["prompt_sha256"] == observation["prompt_sha256"]
    )
    other, = (entry for entry in crossed["snapshots"].values() if entry is not current)
    assert current[field] != other[field]
    current[field] = other[field]
    with pytest.raises(AssertionError, match="recorded prompt projection mismatch"):
        _verify_pending(crossed, proof, observation)


def test_x05_pending_record_rejects_different_response_with_same_score(
    pending_record, pending_evidence,
):
    identity, prompt, response, original, oracle = pending_evidence
    proof, _ = _observe_response(identity, prompt, response, oracle)
    substitute, observation = _observe_response(identity, prompt, _compact_paths(original), oracle)
    assert substitute["obligation_ids"] == proof["obligation_ids"]
    assert substitute["relation_ids"] == proof["relation_ids"]
    assert substitute["synthetic_response_sha256"] != proof["synthetic_response_sha256"]
    with pytest.raises(AssertionError, match="shared evidence identity mismatch"):
        _verify_pending(pending_record, substitute, observation)


def test_x05_pending_record_rejects_claimed_verified_budget(pending_record, pending_evidence):
    identity, prompt, response, _, oracle = pending_evidence
    proof, observation = _observe_response(identity, prompt, response, oracle)
    pending_record["output_budget_status"] = "VERIFIED"
    with pytest.raises(AssertionError, match="token budget remains unverified"):
        _verify_pending(pending_record, proof, observation)
