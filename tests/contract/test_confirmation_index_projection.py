"""Verify the public index request without changing older contract assertions."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts.generate_frontend_types import build_openapi_document

FIELD = "confirmation_index_gate"
GATE = "DailyConfirmationIndexGate"
RULES = ("UnifiedDraftRule", "UnifiedDraftRuleInput", "UnifiedRule")


def confirmation_index_projection(document):
    result = deepcopy(document)
    schemas = result["components"]["schemas"]
    encoded = json.dumps(
        schemas.pop(GATE), ensure_ascii=False, separators=(",", ":"), sort_keys=True,
    )
    assert sha256(encoded.encode()).hexdigest() == (
        "665892940c8faa5adf28c5a95a167e1147cca6316c2a78fb072e89e78391ce13"
    ), GATE
    for name in RULES:
        schema = schemas[name]
        assert FIELD not in schema.get("required", ()), name
        assert schema["properties"].pop(FIELD) == {
            "anyOf": [{"$ref": "#/components/schemas/" + GATE}, {"type": "null"}],
        }, name
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_index_projection_verifies_the_optional_public_gate(profile):
    document = build_openapi_document(monitor_contract_version=profile)
    prior = confirmation_index_projection(document)
    assert prior["paths"] == document["paths"]
    assert GATE not in prior["components"]["schemas"]
    schemas = document["components"]["schemas"]
    schemas[GATE]["properties"]["mode"]["const"] = "ALLOW_WEAK"
    with pytest.raises(AssertionError, match=GATE):
        confirmation_index_projection(document)
