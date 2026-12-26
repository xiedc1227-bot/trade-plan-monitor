"""Pin M3 proposal contracts independently and reproduce both M2N profiles exactly."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_research_import_api_projection import research_import_projection

PROPOSAL_PATHS = {
    "/api/v1/research/plan-inputs",
    "/api/v1/research/plan-inputs/{inputId}/confirm",
    "/api/v1/research/proposals",
    "/api/v1/research/proposals/{proposalId}",
    "/api/v1/research/proposals/{proposalId}/prepare-import",
}
SCHEMAS = {
    "PlanInputCommand",
    "ResearchConfirmation",
    "ResearchImportCommand",
    "ResearchImportSource",
    "ResearchPlanInput",
    "ResearchProposal",
    "ResearchProposalCommand",
    "ResearchSelection",
}
PREVIOUS = {
    1: (
        "88d82a8d921a5d38c0656ab87e774b29e3e2a2b162e7400569e68615d0134792",
        "f949ea15e15f8c49b07c595bd71611964aded131373208be12b498a6f2790f2c",
    ),
    2: (
        "b9081f1ffd4f6e80c38132c3a329f081996fa2a0a18e497b2b0b8db02d414c66",
        "6b5b4ed616d692f3d2a8c7c0bc1990cccb1d16fd56517dda2cd6d779037dd3c6",
    ),
}


def proposal_projection(document):
    result = research_import_projection(document)
    schemas = result["components"]["schemas"]
    assert PROPOSAL_PATHS <= result["paths"].keys() and SCHEMAS <= schemas.keys()
    delta = {
        "paths": {name: result["paths"].pop(name) for name in PROPOSAL_PATHS},
        "schemas": {name: schemas.pop(name) for name in SCHEMAS},
    }
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "ac3a8edfcca2b01e54ac9053916653af28bacb3d970abfca372e791c5c7bccee"
    )
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_proposal_routes_preserve_previous_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = proposal_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["paths"]["/api/v1/research/proposals"]["delete"] = {}
    with pytest.raises(AssertionError):
        proposal_projection(document)
