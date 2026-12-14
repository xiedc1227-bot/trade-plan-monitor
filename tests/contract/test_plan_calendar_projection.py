"""Check the draft calendar operation before projecting the frozen M10 contracts."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator

CALENDAR_PATH = "/api/v1/plan-calendar-preparations"
PRIOR = {
    1: (
        "893c50002e7ca821f6374a59cf26e256c44cd08390cc6e7d5d45746f4a7b00b0",
        "23a4936180acd5c33a2a5df1caa64dab4970f484eb58682cef5c64d2dfd0bc59",
    ),
    2: (
        "b85f0eebae53fd1420701780bb0c58596e3be72f00a9c33bf39c03e3677111a1",
        "e989d80860c21cfa2ddab84605a8e3bb8d812f1121bbdc436faaec9d2e7f588a",
    ),
}


def calendar_projection(document):
    result = deepcopy(document)
    schemas = result["components"]["schemas"]
    delta = {
        CALENDAR_PATH: result["paths"].pop(CALENDAR_PATH),
        "PlanCalendarCommand": schemas.pop("PlanCalendarCommand"),
        "PlanCalendarReceipt": schemas.pop("PlanCalendarReceipt"),
    }
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "553ffed682ff2522b40bd865f0bda2f80bf3a3546abdb8b84987ac74268057a9"
    )
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_calendar_preparation_preserves_both_m10_contracts(profile):
    document = generator.build_openapi_document(monitor_contract_version=profile)
    projected = calendar_projection(document)
    api = generator.render_openapi_snapshot(projected)
    ts = generator.render_typescript_contracts(projected, monitor_contract_version=profile)
    assert (sha256(api.encode()).hexdigest(), sha256(ts.encode()).hexdigest()) == PRIOR[profile]

    path = document["paths"][CALENDAR_PATH]
    assert set(path) == {"post"}
    operation = path["post"]
    header, = operation["parameters"]
    assert (header["name"], header["in"], header["required"]) == ("Idempotency-Key", "header", True)
    schemas = document["components"]["schemas"]
    for message, name, fields in (
        (operation["requestBody"], "PlanCalendarCommand", {"planVersionId", "contentHash"}),
        (operation["responses"]["200"], "PlanCalendarReceipt", {
            "planVersionId", "symbol", "exchange", "asOf", "previousOpen", "firstOpen",
            "nextOpen", "source",
        }),
    ):
        assert message["content"]["application/json"]["schema"] == {
            "$ref": f"#/components/schemas/{name}"
        }
        assert schemas[name]["additionalProperties"] is False
        assert set(schemas[name]["properties"]) == set(schemas[name]["required"]) == fields
    receipt = schemas["PlanCalendarReceipt"]["properties"]
    assert receipt["source"]["enum"] == ["CACHE", "PROVIDER"]
    for field in ("asOf", "previousOpen", "firstOpen", "nextOpen"):
        assert receipt[field]["format"] == "date"

    schemas["PlanCalendarCommand"]["properties"]["activate"] = {"type": "boolean"}
    with pytest.raises(AssertionError):
        calendar_projection(document)
