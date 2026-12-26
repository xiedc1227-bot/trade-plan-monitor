"""Pin the M1C contract and reproduce both prior monitor profiles byte for byte."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_report_api_projection import report_projection

CHART_PATHS = {
    "/api/v1/charts/capabilities",
    "/api/v1/symbols/{symbol}/chart-series",
}
SCHEMAS = {"ChartCapabilities", "ChartGap", "ChartSeriesItem", "ChartSeriesView"}
PREVIOUS = {
    1: (
        "1184aacc25c5c8c5b1ed9a673a1ec84f8d6db390196399e3edf61e358f85caf4",
        "5b609ff4ad25ed796ec35db4a4f988c1b6c96b1d62fda8dc08e009ffdb5e9a16",
    ),
    2: (
        "a6e7ce5d5457b52c027257a452832d15e823b4434616b00f8486738c547b54e7",
        "49139d1328086511f0c5a7c2f15818a99a7d78d76419bd731c4c338e66587c0f",
    ),
}


def chart_projection(document):
    result = report_projection(document)
    schemas = result["components"]["schemas"]
    assert CHART_PATHS <= result["paths"].keys() and SCHEMAS <= schemas.keys()
    delta = {
        "paths": {name: result["paths"].pop(name) for name in CHART_PATHS},
        "schemas": {name: schemas.pop(name) for name in SCHEMAS},
    }
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "79bc6ffd83cc1da1c3b6c3381df5cb0edcbd166bf98e3dfaf9f4e62a32986aba"
    )
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_chart_routes_preserve_prior_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = chart_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["paths"]["/api/v1/symbols/{symbol}/chart-series"]["delete"] = {}
    with pytest.raises(AssertionError):
        chart_projection(document)
