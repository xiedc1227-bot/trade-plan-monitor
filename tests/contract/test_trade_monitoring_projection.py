"""Check the exact whole-trade API and alert-only extension before prior contract gates."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_severe_risk_window_projection import m10_projection

MTS_PATHS = {
    "/api/v1/inventory-reviews", "/api/v1/inventory-reviews/{plan_version_id}",
    "/api/v1/trade-reconciliations", "/api/v1/trade-reconciliations/{plan_version_id}",
}
MTS_TYPES = {
    "InventoryReviewCommand", "InventoryReviewView", "MinutePriceThreshold",
    "OneMinuteConfirmation", "TradeReconciliationCommand", "TradeReconciliationOption",
    "TradeReconciliationReceipt",
}
PRIOR = {
    1: ("73d2c2867cfb842d8d1d21762b099b316ffc991cc299c492f0deb1b82f87b7f7",
        "9baf38b15e4720cee4a412312f669ce376f163cefc47b1600c29f8292fa01a15"),
    2: ("6d1e2e7c9f482c1707733ee7d2fe08106551482c84dcde30fa5917baff1d84c1",
        "195e83d25b6f358b8c7bbf739ad2c82d7992ea8a05ccfee5907bad41c24b49bf"),
}


def trade_monitoring_projection(document):
    result = m10_projection(document)
    schemas = result["components"]["schemas"]
    delta = {name: result["paths"].pop(name) for name in MTS_PATHS}
    delta.update({name: schemas.pop(name) for name in MTS_TYPES})
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "633c48ebc4a1183b830b137f3c9505edc3e2cce2ff91351f79be2332cb3c0877"
    )
    for model in ("UnifiedAlertRule", "UnifiedDraftAlertRule", "UnifiedDraftAlertRuleInput"):
        for key, name in (("condition", "MinutePriceThreshold"),
                          ("confirmation", "OneMinuteConfirmation")):
            field = schemas[model]["properties"][key]
            assert field["anyOf"].pop(1) == {"$ref": "#/components/schemas/" + name}
            if model == "UnifiedAlertRule":
                previous, = field.pop("anyOf")
                assert not field.keys() & previous.keys()
                field.update(previous)
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_whole_trade_and_minute_projection_preserves_both_prior_contracts(profile):
    document = generator.build_openapi_document(monitor_contract_version=profile)
    projected = trade_monitoring_projection(document)
    api = generator.render_openapi_snapshot(projected)
    ts = generator.render_typescript_contracts(projected, monitor_contract_version=profile)
    assert (sha256(api.encode()).hexdigest(), sha256(ts.encode()).hexdigest()) == PRIOR[profile]
    schemas = document["components"]["schemas"]
    schemas["TradeReconciliationCommand"]["properties"]["quantity"]["minimum"] = 0
    with pytest.raises(AssertionError):
        trade_monitoring_projection(document)
