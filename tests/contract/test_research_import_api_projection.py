"""Remove only the M4 fields, reproducing both complete M3 API profiles."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_review_api_projection import supplement_projection

PREVIOUS = {
    1: (
        "f43b8c1ae09ab41136d931fbfc83cff4a3f41791a2e10767cd131f6a51d40f0a",
        "242808169028615ce4f73ba7a6d39d177a98a9dc11ff5ab87777b89aada684e2",
    ),
    2: (
        "85b9d90df42cd79edd5fad63529b761c1600afd01ee10ff910c0ac129b1afa40",
        "46356c19e466a4fd1512d3c0adaf3bc088b42426bd77ba4a352f9c1fcf25fba9",
    ),
}


def research_import_projection(document):
    result = supplement_projection(document)
    schemas = result["components"]["schemas"]
    delta = {}
    for name in ("PlanDraftCommand", "PlanExtractionCommand"):
        delta[name] = schemas[name]["properties"].pop("researchImportId")
    proposal = schemas["ResearchProposal"]
    delta["ResearchProposal"] = proposal["properties"].pop("requiredInputChars")
    proposal["required"].remove("requiredInputChars")
    selection = schemas["ResearchSelection"]["properties"]
    delta["ResearchSelection"] = selection["purpose"]
    selection["purpose"] = {**selection["purpose"], "enum": ["SEVERE_EXIT", "REMINDER"]}
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "6bb56ae78eaa7f3461c21fd5af1e392d1f429daee55c030e91cbca222328fe7e"
    )
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_import_contract_preserves_previous_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = research_import_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["components"]["schemas"]["ResearchSelection"]["properties"]["purpose"]["enum"].pop()
    with pytest.raises(AssertionError):
        research_import_projection(document)
