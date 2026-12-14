"""Verify M10 activation and execution windows before projecting older contracts."""

from copy import deepcopy
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_plan_calendar_projection import calendar_projection

PRIOR = {
    1: ("3dd66a74901d29d3d8415b5eaa95b42002306e28e3047c80ba02bce50cc01771",
        "12b44f24bf7d84a1ef3bed67c18fabe6795c40e30ad9c22462bd01ab45d4b6a1"),
    2: ("6bb4225b3730bb43c0eac9f7c31485be557cde0f411da69913c38e91e4559fe8",
        "d9edc32cbfe65e7fdb8391177fab6aef9d2b11b33de33a91b63fd0dcbb73eebe"),
}


def m10_projection(document):
    result = calendar_projection(document)
    schemas = result["components"]["schemas"]
    activation = "UnifiedFromDayActivation"
    reference = "#/components/schemas/" + activation
    expected = deepcopy(schemas["DailyDayActivation"])
    expected["title"] = activation
    expected["description"] = "An inclusive start date with no automatic end to monitoring."
    expected["properties"]["mode"]["const"] = "FROM_TRADING_DAY"
    assert schemas.pop(activation, None) == expected, activation
    for prefix in ("Unified", "MarketLinked", "MarketException", "P2", "P3"):
        for suffix in ("PlanDraft", "PlanDraftInput", "TradePlan"):
            field = schemas[prefix + suffix]["properties"]["activation"]
            union = field if suffix == "TradePlan" else field["anyOf"][0]
            assert union["discriminator"]["mapping"].pop("FROM_TRADING_DAY") == reference
            assert union["oneOf"].pop() == {"$ref": reference}
    for name in (
        "UnifiedDraftRisk", "UnifiedDraftRiskInput", "LinkedDraftRisk", "LinkedDraftRiskInput",
        "UnifiedRiskBranch", "DailyRiskState", "DailyRiskApiView",
    ):
        api = name == "DailyRiskApiView"
        key = "executionWindow" if api else "execution_window"
        assert key not in schemas[name].get("required", ()), name
        assert schemas[name]["properties"].pop(key, None) == {
            "anyOf": [
                {"type": "string", "const": "NEXT_EXCHANGE_SESSION_ONLY"}, {"type": "null"},
            ],
            "title": "Executionwindow" if api else "Execution Window",
        }, name
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_severe_risk_window_is_optional_and_preserves_both_monitoring_profiles(profile):
    document = generator.build_openapi_document(monitor_contract_version=profile)
    projected = m10_projection(document)
    api = generator.render_openapi_snapshot(projected)
    ts = generator.render_typescript_contracts(projected, monitor_contract_version=profile)
    assert (sha256(api.encode()).hexdigest(), sha256(ts.encode()).hexdigest()) == PRIOR[profile]
    schemas = document["components"]["schemas"]
    assert "execution_window" not in schemas["FilledRouteRiskBranch"]["properties"]
    window = schemas["UnifiedRiskBranch"]["properties"]["execution_window"]
    window["anyOf"][0]["const"] = "CURRENT_SESSION"
    with pytest.raises(AssertionError, match="UnifiedRiskBranch"):
        m10_projection(document)
    schemas["UnifiedFromDayActivation"]["properties"]["mode"]["const"] = "TRADING_DAY"
    with pytest.raises(AssertionError, match="UnifiedFromDayActivation"):
        m10_projection(document)
