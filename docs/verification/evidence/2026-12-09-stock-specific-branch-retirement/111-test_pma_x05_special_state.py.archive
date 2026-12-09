"""Verify the exact X05 special-state declaration and its offline outcomes."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_special_state_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (241, 251)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _analyze(plan, source, **changes):
    evidence = {
        "special_state_span": _SPAN,
        "special_state_verified": True,
        "special_state_allowed": True,
    }
    return analyze_x05_special_state_offline(plan, source, **(evidence | changes))


@pytest.mark.parametrize(("verified", "allowed", "expected"), [
    (True, True, "SATISFIED"),
    (True, False, "UNSATISFIED"),
    (False, True, "MISSING_INPUT"),
    (False, False, "MISSING_INPUT"),
    (True, None, "MISSING_INPUT"),
    (None, None, "MISSING_INPUT"),
], ids=["verified-allowed", "verified-restricted", "unverified-allowed", "unverified-restricted",
        "missing-permission", "missing-evidence"])
def test_x05_special_state_binds_the_clause_and_preserves_unknown(
    schema12_plan, retained_source, verified, allowed, expected,
):
    truth = json.loads((FIXTURES / "pma-x05-special-state-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "特殊状态未核实则阻断"
    assert (
        schema12_plan.trading_rules.special_state_restrictions
        == truth["semantic_assertion"]["special_state_restrictions"]
        == "BLOCK_UNVERIFIED"
    )
    proof, outcome = _analyze(
        schema12_plan, retained_source,
        special_state_verified=verified, special_state_allowed=allowed,
    )
    assert outcome == expected
    assert proof.relation_id == truth["atom_id"] == "X05-R-SETTLEMENT"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_special_state_rejects_allow_unverified_in_the_candidate(schema12_payload):
    schema12_payload["trading_rules"]["special_state_restrictions"] = "ALLOW_UNVERIFIED"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [
        ("trading_rules", "special_state_restrictions"),
    ]


def test_x05_special_state_rejects_changed_source(schema12_plan, retained_source):
    changed = retained_source.replace(
        "特殊状态未核实则阻断".encode(), "特殊状态未核实仍放行".encode(), 1,
    )
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed)


@pytest.mark.parametrize("span", [(232, 240), (253, 277), (219, 251), (241, 252), (241.0, 251)])
def test_x05_special_state_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 special state span"):
        _analyze(schema12_plan, retained_source, special_state_span=span)
