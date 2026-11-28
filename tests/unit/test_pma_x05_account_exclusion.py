"""Verify that the retained X05 source does not initialize an account."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.loop_plan_extraction import (
    OpeningAccountFacts,
    validate_opening_evidence,
)
from trade_plan_monitor.ai.source_resolution import recover_zero_inventory
from trade_plan_monitor.ai.source_x05_offline import analyze_x05_account_exclusion_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json

_SPAN = (253, 277)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_account_exclusion_keeps_holdings_cash_and_cost_unknown(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-account-exclusion-truth.json").read_bytes())
    span = truth["evidence_span"]
    text = retained_source.decode("utf-8")
    start, end = truth["independent_span"]
    assert (start, end) == (253, 276)
    assert text[start:end] + "。" == text[slice(*_SPAN)] == span["quote"]
    assert truth["semantic_assertion"] == {
        "inventory_initialized": False, "cash_initialized": False, "costs_initialized": False,
    }

    proof, account = analyze_x05_account_exclusion_offline(
        schema12_plan, retained_source, account_span=_SPAN,
    )
    assert proof.relation_id == truth["atom_id"] == "X05-R-NO-ACCOUNT-AUTHORITY"
    assert proof.spans == ((span["start"], span["end"]),) == (_SPAN,)
    assert proof.supporting_spans == ()
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False
    assert account.inventory_quantity is account.cash_fen is account.cost_basis_fen is None
    assert account.snapshot_at is None and account.lots == ()

    recovered = recover_zero_inventory(account, text)
    assert recovered == account
    assert recovered.inventory_quantity is recovered.cash_fen is recovered.cost_basis_fen is None


@pytest.mark.parametrize(("field", "label"), [
    ("inventory_quantity", "持仓"), ("cash_fen", "现金"),
])
def test_x05_account_exclusion_cannot_attest_a_zero_amount(
    schema12_plan, retained_source, field, label,
):
    _, account = analyze_x05_account_exclusion_offline(
        schema12_plan, retained_source, account_span=_SPAN,
    )
    text = retained_source.decode("utf-8")
    start = text.index(label, *_SPAN)
    claim = {"value": 0, "start": start, "end": start + len(label), "excerpt": label}
    invented = OpeningAccountFacts.model_validate({**account.model_dump(), field: claim})
    with pytest.raises(ValueError, match="explicitly labelled source amount"):
        validate_opening_evidence(invented, text)


@pytest.mark.parametrize(("section", "field", "value"), [
    ("position", "total_qty", 0),
    (None, "cash_fen", 0),
    (None, "cost_basis_fen", 0),
    (None, "inventory_initialized", True),
])
def test_x05_account_exclusion_does_not_add_candidate_account_fields(
    schema12_payload, section, field, value,
):
    target = schema12_payload if section is None else schema12_payload[section]
    target[field] = value
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize(("original", "replacement"), [
    ("本源不确认", "本源已确认"),
    ("不能初始化库存", "可以初始化库存"),
])
def test_x05_account_exclusion_rejects_changed_source(
    schema12_plan, retained_source, original, replacement,
):
    changed = retained_source.replace(original.encode(), replacement.encode(), 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_account_exclusion_offline(schema12_plan, changed, account_span=_SPAN)


@pytest.mark.parametrize("span", [(241, 251), (277, 290), (253, 276), (253, 290), (253.0, 277)])
def test_x05_account_exclusion_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 account exclusion span"):
        analyze_x05_account_exclusion_offline(schema12_plan, retained_source, account_span=span)
