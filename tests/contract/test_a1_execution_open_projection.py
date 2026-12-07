"""Verify the optional A1 opening ceiling before projecting legacy contracts."""

from copy import deepcopy

import pytest
from scripts.generate_frontend_types import build_openapi_document
from tests.contract.test_buy_lifecycle_projection import POLICY, buy_lifecycle_projection
from tests.contract.test_confirmation_index_projection import GATE, confirmation_index_projection

FIELD = "execution_open_max_fen"
RULE_SCHEMAS = ("UnifiedDraftRule", "UnifiedDraftRuleInput", "UnifiedRule")


def execution_open_projection(document):
    if POLICY in document["components"]["schemas"]:
        document = buy_lifecycle_projection(document)
    result = (confirmation_index_projection(document)
              if GATE in document["components"]["schemas"] else deepcopy(document))
    schemas = result["components"]["schemas"]
    for name in RULE_SCHEMAS:
        schema = schemas[name]
        assert FIELD not in schema.get("required", ()), name
        assert schema["properties"].pop(FIELD) == {
            "anyOf": [{"exclusiveMinimum": 0.0, "type": "integer"}, {"type": "null"}],
            "title": "Execution Open Max Fen",
        }, name
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_execution_open_projection_preserves_prior_contract_and_private_receipt(profile):
    document = build_openapi_document(monitor_contract_version=profile)
    prior = execution_open_projection(document)
    assert prior["paths"] == document["paths"]
    schemas = document["components"]["schemas"]
    assert "OfficialSessionOpen" not in schemas
    public_evaluation = schemas["DailyEvaluationApiView"]["properties"]
    assert not {"sessionOpen", "session_open"} & public_evaluation.keys()
    schemas["UnifiedRule"]["properties"][FIELD]["anyOf"][0]["exclusiveMinimum"] = -1
    with pytest.raises(AssertionError, match="UnifiedRule"):
        execution_open_projection(document)
