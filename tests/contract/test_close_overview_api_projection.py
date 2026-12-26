"""Check the exact read-only v2 addition before replaying earlier API contracts."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_continuity_api_projection import continuity_projection

VIEWS = ("CloseOverviewView", "OfficialCloseView", "CloseScheduleView")
ENTRIES = ("UnavailablePlanEntryView", "ConditionPlanEntryView")


def close_overview_projection(document):
    result = continuity_projection(document)
    schemas = result["components"]["schemas"]
    if "ConditionPlanEntryView" not in schemas:
        assert not set(VIEWS).intersection(schemas)
        return result
    delta = {name: schemas.pop(name) for name in VIEWS}
    for name in ENTRIES:
        assert "closeOverview" not in schemas[name]["required"]
        delta[name] = schemas[name]["properties"].pop("closeOverview")
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "146bc26687b8c730f28021d9eca0e80d993754580d25c02e84147b697b79745e"
    )
    return result


def test_close_overview_preserves_previous_v2_and_rejects_extra_fields():
    document = generator.build_openapi_document(monitor_contract_version=2)
    prior = close_overview_projection(document)
    assert sha256(generator.render_openapi_snapshot(prior).encode()).hexdigest() == (
        "aa1b84cbbcb89df030c1490c633dfceef0027fefb47eecdea66c34ad3b48a20b"
    )
    types = generator.render_typescript_contracts(prior, monitor_contract_version=2)
    assert sha256(types.encode()).hexdigest() == (
        "ece0e5deebe95599ca9801051019113082212cb3f0a18d0577b69adbcd8e80ba"
    )
    schemas = document["components"]["schemas"]
    schemas["CloseOverviewView"]["properties"]["currentActionable"] = {"type": "boolean"}
    with pytest.raises(AssertionError):
        close_overview_projection(document)
