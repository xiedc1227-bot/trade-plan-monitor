"""Bind only the retained X05 broad-index identity to the Schema12 candidate."""

import json

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import analyze_x05_board_source_offline
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.market_index.identity import Board, resolve_board_reference

BOARD_SPAN = (331, 413)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_board_source_binds_retained_auto_board_mapping(schema12_plan, retained_source):
    oracle = json.loads((FIXTURES / "pma-x05-board-truth.json").read_bytes())
    result = analyze_x05_board_source_offline(
        schema12_plan, retained_source, board_span=BOARD_SPAN,
    )
    span = oracle["evidence_span"]
    source_text = retained_source.decode("utf-8")
    assert (span["start"], span["end"]) == BOARD_SPAN
    assert source_text[span["start"]:span["end"]] == span["quote"]
    start, end = oracle["identity_span"]
    assert source_text[start:end] == span["quote"].split("；", 1)[0]
    assert result.spans == ((start, end),) == ((331, 402),)
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == schema12_plan_content_sha256(schema12_plan)
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.relation_id == oracle["atom_id"] == "X05-R-BOARD-INDEX"
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False

    identity = oracle["identity_assertion"]
    resolved = resolve_board_reference(schema12_plan.symbol)
    assert resolved.symbol == identity["stock"]
    assert resolved.board is Board.SSE_MAIN
    assert resolved.binding == schema12_plan.reference_market
    assert resolved.binding.model_dump(mode="json") == {
        "selection": identity["mode"],
        "mapping_version": identity["map_version"],
        "index_code": identity["index"],
    }
    assert identity["industry_substitution"] is False


@pytest.mark.parametrize(("field", "value"), [
    ("mapping_version", "board-index-map-v2"),
    ("index_code", "801780.SI"),
    ("selection", "INDUSTRY"),
    ("index_code", "000688.SH"),
], ids=["changed-version", "industry-code", "industry-selection", "other-broad-index"])
def test_x05_schema12_rejects_replacing_the_board_mapping(schema12_payload, field, value):
    schema12_payload["reference_market"][field] = value
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


def test_x05_board_source_rejects_a_valid_mapping_for_another_stock(
    schema12_payload, retained_source,
):
    schema12_payload["symbol"] = "688001.SH"
    schema12_payload["reference_market"]["index_code"] = "000688.SH"
    other_stock = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 security and market"):
        analyze_x05_board_source_offline(other_stock, retained_source, board_span=BOARD_SPAN)


@pytest.mark.parametrize("span", [(414, 477), (331, 412), (331.0, 413)])
def test_x05_board_source_rejects_the_wrong_source_span(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 board span"):
        analyze_x05_board_source_offline(schema12_plan, retained_source, board_span=span)


def test_x05_board_source_rejects_replacing_the_index_in_the_original(
    schema12_plan, retained_source,
):
    changed = retained_source.replace(b"000001.SH", b"801780.SI", 1)
    assert changed != retained_source and len(changed) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_board_source_offline(schema12_plan, changed, board_span=BOARD_SPAN)
