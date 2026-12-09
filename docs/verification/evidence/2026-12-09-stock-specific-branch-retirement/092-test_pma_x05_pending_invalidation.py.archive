"""Verify the retained X05 clause on synthetic pending and filled signals."""

import json

import pytest
from pydantic import ValidationError
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_next_session_validity import _FRIDAY, _MONDAY
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_pending_invalidation_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json
from trade_plan_monitor.state.daily_state_models import DailySignalState

_SPAN = (302, 316)
_TRUE = "SATISFIED"
_FALSE = "UNSATISFIED"
_UNKNOWN = "MISSING_INPUT"


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def _signal(plan, state="READY"):
    rule, = plan.ordinary_rules
    return DailySignalState(
        signal_id="x05-isolated-invalidation", rule_id=rule.rule_id, side=rule.side,
        bucket=rule.bucket, lineage=plan.plan_id, state=state, planned_qty=100,
        simulated_qty=100 if state == "SIMULATED" else 0,
        confirmed_trade_date=_FRIDAY, execution_date=_MONDAY, evidence_fingerprint="a" * 64,
        evidence=(), plan_version_id="isolated-version", review_id="isolated-review",
        basis_id="isolated-basis", executable_qty=100 if state == "READY" else 0, blockers=(),
    )


def _analyze(plan, source, signal, **changes):
    evidence = {
        "invalidation_span": _SPAN, "risk_outcome": _TRUE, "reviewed_outcome": _FALSE,
    }
    return analyze_x05_pending_invalidation_offline(plan, source, signal, **(evidence | changes))


@pytest.mark.parametrize(("state", "risk", "reviewed"), [
    ("READY", _TRUE, _FALSE),
    ("CONFIRMED", _FALSE, _TRUE),
    ("READY", _TRUE, _TRUE),
    ("READY", _TRUE, _UNKNOWN),
    ("READY", _UNKNOWN, _TRUE),
], ids=["risk", "reviewed", "both", "risk-with-review-missing", "review-with-risk-missing"])
def test_x05_pending_invalidation_cancels_pending_signal_for_either_confirmed_cause(
    schema12_plan, retained_source, state, risk, reviewed,
):
    truth = json.loads((FIXTURES / "pma-x05-pending-invalidation-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert span["quote"] == "风险或复核失效取消待执行信号"
    rule, = schema12_plan.ordinary_rules
    assert rule.invalidation == truth["semantic_assertion"]["pending_signal_invalidation"]
    assert rule.invalidation == "RISK_OR_REVIEWED_INVALIDATION"

    original = _signal(schema12_plan, state)
    proof, outcome, observed = _analyze(
        schema12_plan, retained_source, original, risk_outcome=risk, reviewed_outcome=reviewed,
    )
    assert outcome == _TRUE
    assert observed == original.model_copy(update={"state": "INVALIDATED", "executable_qty": 0})
    assert original.state == state
    assert proof.relation_id == truth["atom_id"] == "X05-R-CONFLICT-PRIORITY-INVALIDATION"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


@pytest.mark.parametrize(("risk", "reviewed", "expected"), [
    (_FALSE, _FALSE, _FALSE),
    (_FALSE, _UNKNOWN, _UNKNOWN),
    (_UNKNOWN, _FALSE, _UNKNOWN),
    (_UNKNOWN, _UNKNOWN, _UNKNOWN),
], ids=["neither", "review-missing", "risk-missing", "both-missing"])
def test_x05_pending_invalidation_keeps_missing_cause_unknown(
    schema12_plan, retained_source, risk, reviewed, expected,
):
    original = _signal(schema12_plan, "CONFIRMED")
    proof, outcome, observed = _analyze(
        schema12_plan, retained_source, original, risk_outcome=risk, reviewed_outcome=reviewed,
    )
    assert outcome == expected
    assert observed is original
    assert proof.authority_granted is False


@pytest.mark.parametrize(("risk", "reviewed", "expected"), [
    (_TRUE, _FALSE, _TRUE),
    (_FALSE, _TRUE, _TRUE),
    (_UNKNOWN, _FALSE, _UNKNOWN),
], ids=["risk", "reviewed", "missing"])
def test_x05_pending_invalidation_preserves_the_full_filled_record(
    schema12_plan, retained_source, risk, reviewed, expected,
):
    original = _signal(schema12_plan, "SIMULATED")
    saved_record = original.model_dump()
    proof, outcome, observed = _analyze(
        schema12_plan, retained_source, original, risk_outcome=risk, reviewed_outcome=reviewed,
    )
    assert outcome == expected
    assert observed is original and observed.model_dump() == saved_record
    assert observed.simulated_qty == 100 and observed.state == "SIMULATED"
    assert proof.authority_granted is False


def test_x05_pending_invalidation_rejects_a_different_rule(schema12_plan, retained_source):
    signal = _signal(schema12_plan).model_copy(update={"rule_id": "another-x05-rule"})
    with pytest.raises(ValueError, match="retained X05 signal owner"):
        _analyze(schema12_plan, retained_source, signal)


def test_x05_pending_invalidation_rejects_a_changed_candidate_policy(schema12_payload):
    schema12_payload["ordinary_rules"][0]["invalidation"] = "RISK_ONLY"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    cause = error.value.__cause__
    assert isinstance(cause, ValidationError)
    assert [item["loc"] for item in cause.errors()] == [("ordinary_rules", 0, "invalidation")]


def test_x05_pending_invalidation_rejects_a_changed_source_policy(schema12_plan, retained_source):
    changed = retained_source.replace("风险或复核失效".encode(), "风险且复核失效".encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        _analyze(schema12_plan, changed, _signal(schema12_plan))


@pytest.mark.parametrize("span", [(291, 301), (318, 329), (277, 316), (302, 317), (302.0, 316)])
def test_x05_pending_invalidation_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 pending invalidation span"):
        _analyze(schema12_plan, retained_source, _signal(schema12_plan), invalidation_span=span)
