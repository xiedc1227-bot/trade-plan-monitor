"""Offline source checks for the retained X05 estimate schedule."""

import json

import pytest
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.domain.plan_codec import load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256

IDENTITY = (1279, 1394)
TERMS = (1396, 1520)


def test_x05_fee_source_matches_retained_schedule_and_candidate(schema12_plan):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_fee_source_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    oracle = json.loads((FIXTURES / "pma-x05-fee-truth.json").read_bytes())
    result = analyze_x05_fee_source_offline(
        schema12_plan, source, identity_span=IDENTITY, terms_span=TERMS,
    )
    assert result.relation_id == oracle["relation_id"] == "X05-REL-FEE-APPLICATION"
    assert oracle["purpose"] == "NET_ECONOMICS_ESTIMATE" and oracle["authority_granted"] is False
    assert result.spans == tuple((row["start"], row["end"]) for row in oracle["evidence_spans"])
    for row in oracle["evidence_spans"]:
        assert row["source_sha256"] == SOURCE_SHA256
        assert source.decode("utf-8")[row["start"]:row["end"]] == row["quote"]
    assert result.source_sha256 == SOURCE_SHA256
    assert result.candidate_content_hash == schema12_plan_content_sha256(schema12_plan)
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False


@pytest.mark.parametrize(("path", "value"), [
    (("schedule_id",), "CORPUS_OTHER"),
    (("version",), "v2"),
    (("symbols",), ["600000.SH", "601288.SH"]),
    (("effective_from",), "2026-11-03"),
    (("effective_through",), "2026-12-30"),
    (("provenance", "as_of"), "2026-11-02"),
    (("commission_rate",), "0.0004"),
    (("minimum_commission_fen",), 501),
    (("components", 0, "side"), "BUY"),
    (("components", 0, "rate"), "0.0006"),
    (("components", 1, "rate"), "0.00002"),
    (("components", 1, "included_in"), "COMMISSION"),
    (("buy_slippage_fen",), 2),
    (("sell_slippage_fen",), 2),
])
def test_x05_fee_source_rejects_changed_schedule_values(schema12_payload, path, value):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_fee_source_offline

    fee = schema12_payload["ordinary_rules"][0]["pretrade_policy"]["economics"]["fee_schedule"]
    parent = fee
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    plan = load_schema12_plan_json(json.dumps(schema12_payload))
    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    with pytest.raises(ValueError, match="retained X05 fee schedule"):
        analyze_x05_fee_source_offline(plan, source, identity_span=IDENTITY, terms_span=TERMS)


def test_x05_fee_source_rejects_swapping_the_two_component_rates(schema12_payload):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_fee_source_offline

    fee = schema12_payload["ordinary_rules"][0]["pretrade_policy"]["economics"]["fee_schedule"]
    stamp, transfer = fee["components"]
    stamp["rate"], transfer["rate"] = transfer["rate"], stamp["rate"]
    plan = load_schema12_plan_json(json.dumps(schema12_payload))
    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    with pytest.raises(ValueError, match="retained X05 fee schedule"):
        analyze_x05_fee_source_offline(plan, source, identity_span=IDENTITY, terms_span=TERMS)


@pytest.mark.parametrize(("identity", "terms"), [
    (TERMS, IDENTITY),
    (IDENTITY, IDENTITY),
    (IDENTITY, (1181, 1197)),
    ((1278, 1394), TERMS),
], ids=["swapped", "reused", "preview-price", "shifted"])
def test_x05_fee_source_rejects_wrong_clauses(schema12_plan, identity, terms):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_fee_source_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes()
    with pytest.raises(ValueError, match="retained X05 fee spans"):
        analyze_x05_fee_source_offline(
            schema12_plan, source, identity_span=identity, terms_span=terms,
        )


def test_x05_fee_source_rejects_rewritten_original(schema12_plan):
    from trade_plan_monitor.ai.source_x05_offline import analyze_x05_fee_source_offline

    source = (FIXTURES / "pma-x05-source.txt").read_bytes().replace(b"0.0003", b"0.0004", 1)
    with pytest.raises(ValueError, match="retained X05 source bytes"):
        analyze_x05_fee_source_offline(
            schema12_plan, source, identity_span=IDENTITY, terms_span=TERMS,
        )
