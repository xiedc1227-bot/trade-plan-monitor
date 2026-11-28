"""Verify X05 asset identity, date eligibility and separate human enablement."""

import json
from datetime import date

import pytest
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import (
    analyze_x05_activation_source_offline,
    analyze_x05_asset_source_offline,
)
from trade_plan_monitor.domain.plan_codec import PlanDocumentError, load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256

ACTIVATION_SPAN = (31, 70)
_ASSET_SPAN = (13, 30)
CANDIDATE_SHA256 = "e20561ecc02e17243e40f52507675c435d54783c33bd17cc663d3d645e2a315b"


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


def test_x05_asset_binds_the_retained_security_and_market(schema12_plan, retained_source):
    truth = json.loads((FIXTURES / "pma-x05-asset-truth.json").read_bytes())
    span = truth["evidence_span"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert truth["semantic_assertion"] == {
        "symbol": schema12_plan.symbol, "market": schema12_plan.market,
    }
    proof = analyze_x05_asset_source_offline(schema12_plan, retained_source, asset_span=_ASSET_SPAN)
    assert proof.spans == ((span["start"], span["end"]),) == (_ASSET_SPAN,)
    assert proof.relation_id == truth["atom_id"] == "X05-ASSET"
    assert proof.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert proof.candidate_content_hash == CANDIDATE_SHA256
    assert proof.status == "PARTIAL_OFFLINE"
    assert proof.authority_granted is truth["authority_granted"] is False


def test_x05_asset_rejects_same_board_different_security(schema12_payload, retained_source):
    schema12_payload["symbol"] = "601288.SH"
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    assert changed.market == "SSE"
    assert changed.reference_market.index_code == "000001.SH"
    with pytest.raises(ValueError, match="retained X05 security and market"):
        analyze_x05_asset_source_offline(changed, retained_source, asset_span=_ASSET_SPAN)


def test_x05_asset_codec_rejects_a_market_inconsistent_with_the_symbol(schema12_payload):
    schema12_payload["market"] = "SZSE"
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"
    assert "symbol/market mismatch" in str(error.value.__cause__)


def test_x05_asset_rejects_rewritten_source(schema12_plan, retained_source):
    changed = retained_source.replace(b"600000.SH", b"601288.SH", 1)
    assert changed != retained_source
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_asset_source_offline(schema12_plan, changed, asset_span=_ASSET_SPAN)


@pytest.mark.parametrize("span", [(0, 12), (31, 55), (12, 30), (13, 31), (13.0, 30)])
def test_x05_asset_rejects_misbound_spans(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 asset span"):
        analyze_x05_asset_source_offline(schema12_plan, retained_source, asset_span=span)


def test_x05_activation_binds_the_retained_dates_and_explicit_enablement(
    schema12_plan, retained_source,
):
    oracle = json.loads((FIXTURES / "pma-x05-activation-truth.json").read_bytes())
    result = analyze_x05_activation_source_offline(
        schema12_plan, retained_source, activation_span=ACTIVATION_SPAN,
    )
    span, = oracle["evidence_spans"]
    assert retained_source.decode("utf-8")[span["start"]:span["end"]] == span["quote"]
    assert result.spans == ((span["start"], span["end"]),) == (ACTIVATION_SPAN,)
    assert result.source_sha256 == span["source_sha256"] == SOURCE_SHA256
    assert result.candidate_content_hash == schema12_plan_content_sha256(schema12_plan)
    assert result.candidate_content_hash == CANDIDATE_SHA256
    assert result.relation_id == oracle["relation_id"] == "X05-REL-DATE-AND-HUMAN"
    assert oracle["operator"] == "ALL_INDEPENDENT_BOUNDARIES"
    assert result.date_range.model_dump(mode="json") == oracle["activation"]
    assert oracle["human_enable_required"] is True
    assert oracle["auto_activate"] is oracle["creates_order"] is False
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is oracle["authority_granted"] is False


@pytest.mark.parametrize(("day", "explicitly_enabled", "expected"), [
    (date(2026, 11, 1), True, False),
    (date(2026, 11, 2), True, True),
    (date(2026, 11, 2), False, False),
    (date(2026, 11, 3), True, True),
    (date(2026, 11, 3), False, False),
    (date(2026, 12, 31), True, True),
    (date(2026, 12, 31), False, False),
    (date(2027, 1, 1), True, False),
])
def test_x05_activation_requires_both_date_eligibility_and_explicit_enablement(
    schema12_plan, retained_source, day, explicitly_enabled, expected,
):
    result = analyze_x05_activation_source_offline(
        schema12_plan, retained_source, activation_span=ACTIVATION_SPAN,
    )
    assert result.meets_prerequisites_on(day, explicitly_enabled=explicitly_enabled) is expected
    assert result.authority_granted is False


@pytest.mark.parametrize("activation", [
    {"mode": "DATE_RANGE", "start_date": "2026-11-03", "end_date": "2026-12-31"},
    {"mode": "DATE_RANGE", "start_date": "2026-11-02", "end_date": "2026-12-30"},
    {"mode": "MANUAL"},
    {"mode": "TRADING_DAY", "trading_day": "2026-11-02"},
])
def test_x05_activation_rejects_changed_or_omitted_dates(
    schema12_payload, retained_source, activation,
):
    schema12_payload["activation"] = activation
    changed = load_schema12_plan_json(json.dumps(schema12_payload))
    with pytest.raises(ValueError, match="retained X05 activation dates"):
        analyze_x05_activation_source_offline(
            changed, retained_source, activation_span=ACTIVATION_SPAN,
        )


@pytest.mark.parametrize("change", [{"mode": "AUTO"}, {"auto_activate": True}])
def test_x05_schema12_does_not_admit_automatic_activation(schema12_payload, change):
    schema12_payload["activation"].update(change)
    with pytest.raises(PlanDocumentError) as error:
        load_schema12_plan_json(json.dumps(schema12_payload))
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("span", [(31, 69), (31.0, 70), (1279, 1394)])
def test_x05_activation_rejects_the_wrong_source_span(schema12_plan, retained_source, span):
    with pytest.raises(ValueError, match="retained X05 activation span"):
        analyze_x05_activation_source_offline(schema12_plan, retained_source, activation_span=span)


def test_x05_activation_rejects_same_length_automatic_enable_source(
    schema12_plan, retained_source,
):
    rewritten = retained_source.replace(
        "须人工显式启用".encode(), "须系统自动启用".encode(), 1,
    )
    assert rewritten != retained_source and len(rewritten) == len(retained_source)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_activation_source_offline(
            schema12_plan, rewritten, activation_span=ACTIVATION_SPAN,
        )
