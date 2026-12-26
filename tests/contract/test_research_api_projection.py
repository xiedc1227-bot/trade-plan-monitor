"""Pin the M1 contract and reproduce both prior monitor profiles byte for byte."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_chart_api_projection import chart_projection

RESEARCH_PATHS = {
    "/api/v1/research/snapshots",
    "/api/v1/research/jobs/{jobId}",
    "/api/v1/research/snapshots/{snapshotId}",
}
SCHEMAS = {
    "CompanyIn",
    "FinancialIn",
    "NewsIn",
    "SupplementIn",
    "ResearchJobView",
    "ResearchReceipt",
    "ResearchSnapshotCommand",
    "ResearchSnapshotView",
}
PREVIOUS = {
    1: (
        "cec49b90cfd87f8c1df3e334b8c3be0236d2b37a0726417e3ecc03acdc0b1cdd",
        "86b3d01b8787f4d7f226548b3a1183266e66ce34857690f6a8836a7a95371370",
    ),
    2: (
        "136dbe4c0f780a58fe4c19b38aeaec159d6f9fe15df3110c8bc77f678340fca1",
        "3f420b2fe8a192e396e57f26f59153109291bebe8d4e298588a25b7e8804fce1",
    ),
}


def research_projection(document):
    result = chart_projection(document)
    schemas = result["components"]["schemas"]
    assert RESEARCH_PATHS <= result["paths"].keys() and SCHEMAS <= schemas.keys()
    delta = {
        "paths": {name: result["paths"].pop(name) for name in RESEARCH_PATHS},
        "schemas": {name: schemas.pop(name) for name in SCHEMAS},
    }
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "3dac2e3c41a6117af39c254b927455371378b80e585ce0708f18a151d991d9e9"
    )
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_research_routes_preserve_prior_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = research_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["paths"]["/api/v1/research/snapshots"]["delete"] = {}
    with pytest.raises(AssertionError):
        research_projection(document)
