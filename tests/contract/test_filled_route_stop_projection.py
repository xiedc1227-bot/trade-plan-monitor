"""Remove exactly the reviewed route-stop additions when comparing earlier contracts."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts.generate_frontend_types import build_openapi_document
from tests.contract.test_a1_daily_route_projection import daily_entry_route_projection
from tests.contract.test_trade_monitoring_projection import trade_monitoring_projection


def filled_route_stop_projection(document):
    result = (daily_entry_route_projection(document)
              if "DailyPullbackRoute" in document["components"]["schemas"] else deepcopy(document))
    schemas = result["components"]["schemas"]
    for name, digest in {
        "FilledRouteStop": "c216d65693c171d7b418b1ac385221da9b36aceaec4cf52f459723556f56aad7",
        "FilledRouteRiskBranch": "2b16fa7df439f03629bfeb7f674f0723b48afce1ef2439d562c8967c24c5c5b5",
    }.items():
        encoded = json.dumps(schemas[name], ensure_ascii=False, separators=(",", ":"),
                             sort_keys=True)
        assert sha256(encoded.encode()).hexdigest() == digest, name
        del schemas[name]
    for prefix in ("Unified", "MarketLinked", "MarketException", "P2", "P3"):
        draft_risk = "UnifiedDraftRisk" if prefix == "Unified" else "LinkedDraftRisk"
        for suffix, prior in (("TradePlan", "UnifiedRiskBranch"), ("PlanDraft", draft_risk),
                              ("PlanDraftInput", draft_risk + "Input")):
            prop = schemas[prefix + suffix]["properties"]["risk_branches"]
            old = {"$ref": "#/components/schemas/" + prior}
            routed = {"$ref": "#/components/schemas/FilledRouteRiskBranch"}
            assert prop["items"] == {"anyOf": [old, routed]}
            prop["items"] = old
    for name in ("OrdinaryRiskCloseObservation", "DailyRiskBirth"):
        schema = schemas[name]
        assert "entry_route_index" not in schema.get("required", ())
        assert schema["properties"].pop("entry_route_index") == {
            "anyOf": [{"type": "integer", "minimum": 0, "maximum": 1}, {"type": "null"}],
            "title": "Entry Route Index",
        }
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_only_exact_route_stop_additions_can_be_projected_for_older_plans(profile):
    document = trade_monitoring_projection(build_openapi_document(monitor_contract_version=profile))
    prior = filled_route_stop_projection(document)
    assert prior["paths"] == document["paths"]
    assert "FilledRouteStop" in document["components"]["schemas"]
    document["components"]["schemas"]["FilledRouteStop"]["properties"]["lines_fen"]["maxItems"] = 3
    with pytest.raises(AssertionError, match="FilledRouteStop"):
        filled_route_stop_projection(document)
