"""Pin the M2 API delta and reproduce both pre-report contracts byte for byte."""

import json
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator
from tests.contract.test_notification_api_projection import notification_projection

REPORT_PATHS = {
    "/api/v1/research/capabilities",
    "/api/v1/research/report-previews",
    "/api/v1/research/reports",
    "/api/v1/research/reports/{reportId}",
}
SCHEMAS = {
    "ResearchAnalysis",
    "ResearchCapabilities",
    "ResearchClaim",
    "ResearchModelCapability",
    "ResearchPreviewCommand",
    "ResearchReport",
    "ResearchReportCommand",
    "ResearchReportPage",
    "ResearchReportPreview",
    "ResearchReportSummary",
}
PREVIOUS = {
    1: (
        "b998a732b62dc88f202799a142a82d319fc3300316144089b3930e7f27ce6831",
        "e04a4ffb50fe17a6aa8cb30d4b7c585d2ba3aac072526cf15a5de3269b8f1aeb",
    ),
    2: (
        "b6761043f1582ab1be92fb6e265df71475178c783d387ebce921350ca1f6e9f4",
        "1033bf9a01a03429725629811f1d3f125cd8de9b6cfd85d3b3078610ec8a994c",
    ),
}


def report_projection(document):
    result = notification_projection(document)
    schemas = result["components"]["schemas"]
    assert REPORT_PATHS <= result["paths"].keys() and SCHEMAS <= schemas.keys()
    delta = {
        "paths": {name: result["paths"].pop(name) for name in REPORT_PATHS},
        "schemas": {name: schemas.pop(name) for name in SCHEMAS},
    }
    delta["schemas"]["ResearchJobView"] = schemas["ResearchJobView"]
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    assert sha256(encoded.encode()).hexdigest() == (
        "eaaaaf3cb7eacf8d7d818688e1e9ca7ef773727b150a2b4e4f090d4f9af15b76"
    )
    props = schemas["ResearchJobView"]["properties"]
    props["status"]["enum"].remove("RECONFIRM_REQUIRED")
    props["stage"]["enum"].remove("MODEL")
    return result


@pytest.mark.parametrize("version", [1, 2])
def test_report_routes_preserve_prior_contracts(version):
    document = generator.build_openapi_document(monitor_contract_version=version)
    prior = report_projection(document)
    snapshot = generator.render_openapi_snapshot(prior)
    types = generator.render_typescript_contracts(prior, monitor_contract_version=version)
    assert (sha256(snapshot.encode()).hexdigest(), sha256(types.encode()).hexdigest()) == (
        PREVIOUS[version]
    )
    document["paths"]["/api/v1/research/reports"]["delete"] = {}
    with pytest.raises(AssertionError):
        report_projection(document)
