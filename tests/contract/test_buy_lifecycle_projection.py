"""Project only the optional buy lifecycle out of the old public contract."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts.generate_frontend_types import build_openapi_document

POLICY = "DailyBuyLifecycle"
FIELD = "buy_lifecycle"
PLANS = (
    "MarketExceptionPlanDraft", "MarketExceptionPlanDraftInput", "MarketExceptionTradePlan",
    "MarketLinkedPlanDraft", "MarketLinkedPlanDraftInput", "MarketLinkedTradePlan",
    "P2PlanDraft", "P2PlanDraftInput", "P2TradePlan",
    "P3PlanDraft", "P3PlanDraftInput", "P3TradePlan",
    "UnifiedPlanDraft", "UnifiedPlanDraftInput", "UnifiedTradePlan",
)


def buy_lifecycle_projection(document):
    result = deepcopy(document)
    schemas = result["components"]["schemas"]
    encoded = json.dumps(schemas.pop(POLICY), ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
    assert sha256(encoded.encode()).hexdigest() == (
        "3cd8630a21e3bea426d963953ad85c48dd22ec35b5cf5050dfd2c6fab016576e"
    ), POLICY
    for name in PLANS:
        schema = schemas[name]
        assert FIELD not in schema.get("required", ()), name
        assert schema["properties"].pop(FIELD) == {
            "anyOf": [{"$ref": "#/components/schemas/" + POLICY}, {"type": "null"}],
        }, name
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_lifecycle_projection_checks_exact_opt_in_and_preserves_public_paths(profile):
    document = build_openapi_document(monitor_contract_version=profile)
    projected = buy_lifecycle_projection(document)
    assert projected["paths"] == document["paths"]
    for name in ("DailySimulationReceipt", "SimulationReceipt"):
        assert "locks_plan_buy" not in projected["components"]["schemas"][name]["properties"]
    document["components"]["schemas"][POLICY]["properties"]["after_risk_exit"][
        "const"] = "UNLOCK_SAME_VERSION"
    with pytest.raises(AssertionError, match=POLICY):
        buy_lifecycle_projection(document)
