"""Project only the reviewed additions when comparing earlier public contracts."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts.generate_frontend_types import build_openapi_document
from tests.contract.test_a1_execution_open_projection import FIELD, execution_open_projection
from tests.contract.test_trade_monitoring_projection import trade_monitoring_projection

ROUTE_NAMES = {
    "DAILY_BREAKOUT_RETEST_ROUTE": "DailyBreakoutRetestRoute",
    "DAILY_PULLBACK_ROUTE": "DailyPullbackRoute",
}
SCHEMA_DIGESTS = {
    "DailyBreakoutRetestRoute": "f419c3a91048d5484c8129c212a1beb0517cca6a9c2555a1c97be88bc678dc2b",
    "DailyBreakoutRetestRouteInput": (
        "68eb971aa286d7e260f1141f401c56f9711b8339e6e625398d139b35e289f077"
    ),
    "DailyPullbackRoute": "fc1b2c1e348f3c633f9986cd0ad6d8aa1383bb95b7e3825b25c6754937602731",
    "DailyPullbackRouteInput": "ab03b938f35062218eff1381f6143696b6cf10f53b11b1e3d5c6a8f1b6bfddc4",
}
CONDITION_SCHEMAS = (
    "LinkedDraftRisk", "LinkedDraftRiskInput",
    "MarketExceptionDraftRule", "MarketExceptionDraftRuleInput", "MarketExceptionRule",
    "MarketLinkedDraftRule", "MarketLinkedDraftRuleInput", "MarketLinkedRule",
    "P2DraftRule", "P2DraftRuleInput", "P2Rule",
    "ResearchConditionEvidence", "UnifiedAlertRule",
    "UnifiedConditionEvidence", "UnifiedConditionEvidenceInput",
    "UnifiedDraftAlertRule", "UnifiedDraftAlertRuleInput",
    "UnifiedDraftRisk", "UnifiedDraftRiskInput", "UnifiedDraftRule", "UnifiedDraftRuleInput",
    "UnifiedRiskBranch", "UnifiedRule",
)


def daily_entry_route_projection(document):
    if "MinutePriceThreshold" in document["components"]["schemas"]:
        document = trade_monitoring_projection(document)
    props = document["components"]["schemas"]["UnifiedRule"]["properties"]
    result = execution_open_projection(document) if FIELD in props else deepcopy(document)
    schemas = result["components"]["schemas"]
    for model, digest in SCHEMA_DIGESTS.items():
        encoded = json.dumps(
            schemas[model], ensure_ascii=False, separators=(",", ":"), sort_keys=True,
        )
        assert sha256(encoded.encode()).hexdigest() == digest, model
        del schemas[model]
    for model, field in (
        *((model, "condition") for model in CONDITION_SCHEMAS),
        *((model, "conditions") for model in (
            "UnifiedAll", "UnifiedAllInput", "UnifiedAny", "UnifiedAnyInput",
        )),
        ("UnifiedResetPolicy", "reset_condition"), ("UnifiedResetPolicyInput", "reset_condition"),
    ):
        schema = schemas[model]["properties"][field]
        if "items" in schema:
            schema = schema["items"]
        if "anyOf" in schema:
            schema, nullable = schema["anyOf"]
            assert nullable == {"type": "null"}
        mapping = schema["discriminator"]["mapping"]
        for tag, model_name in ROUTE_NAMES.items():
            suffix = "Input" if model.endswith("Input") else ""
            ref = "#/components/schemas/" + model_name + suffix
            assert mapping.pop(tag) == ref
            assert schema["oneOf"].count({"$ref": ref}) == 1
            schema["oneOf"].remove({"$ref": ref})
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_a1_projection_checks_only_the_reviewed_union_additions(profile):
    document = trade_monitoring_projection(build_openapi_document(monitor_contract_version=profile))
    prior = daily_entry_route_projection(document)
    assert prior["paths"] == document["paths"]
    assert not SCHEMA_DIGESTS.keys() & prior["components"]["schemas"].keys()
    component = document["components"]["schemas"]["DailyPullbackRoute"]
    component["properties"]["entry_low_max_fen"]["minimum"] = 0
    with pytest.raises(AssertionError, match="DailyPullbackRoute"):
        daily_entry_route_projection(document)
