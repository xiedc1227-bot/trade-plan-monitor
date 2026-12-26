"""Verify and remove only the reviewed additions before earlier snapshot checks."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from scripts import generate_frontend_types as generator


def _digest(delta):
    encoded = json.dumps(delta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sha256(encoded.encode()).hexdigest()


def continuity_projection(document):
    result = deepcopy(document)
    schemas = result["components"]["schemas"]
    canonical = "RuntimeStatusView" in schemas
    review = {name: schemas.pop(name) for name in (
        "InterruptionReviewCommand", "InterruptionReviewResponse", "InterruptionReviewResult",
    )}
    review["path"] = result["paths"].pop("/api/v1/system/interruption-review")
    assert _digest(review) == (
        "a7e493c64c4462e7eb7bc9070193b4ed1ed418fcc8ec7e534dc1814a1968d520"
        if canonical else
        "6d9c6704dcafc3f30960165f1fb138f0e78d4dbf3c939eb6fef7b35bd55e232e"
    )
    names = (
        "CalendarScopeView", "IndexScopeView", "PlanScopeView", "ProviderScopeView",
        "RuntimeStatusView", "UnavailablePlanEntryView",
    ) if canonical else ("RuntimeHealthResponse",)
    for name in names:
        prop = schemas[name]["properties"]["reasonCode" if canonical else "blockReason"]
        values = prop["anyOf"][0]["enum"] if "anyOf" in prop else prop["enum"]
        assert values.pop(-2 if canonical else -1) == "INTERRUPTION_REVIEW_REQUIRED"
    delta = {name: schemas.pop(name) for name in ("CloseHistoryRow", "CloseHistoryResponse")}
    delta["path"] = result["paths"].pop("/api/v1/system/close-history")
    assert _digest(delta) == "4af77f8d456a8f0d885a6a96d4f66e65f370ed75eb253ab315e33db296030f8d"
    return result


@pytest.mark.parametrize("version,original", [
    (1, "cec49b90cfd87f8c1df3e334b8c3be0236d2b37a0726417e3ecc03acdc0b1cdd"),
    (2, "136dbe4c0f780a58fe4c19b38aeaec159d6f9fe15df3110c8bc77f678340fca1"),
])
def test_history_preserves_prior_contract_and_detects_drift(version, original):
    document = generator.build_openapi_document(monitor_contract_version=version)
    # Strip the continuity delta before replaying the full QuantDinger chain.
    from tests.contract.test_research_api_projection import research_projection

    quantdinger = continuity_projection(document)
    assert sha256(generator.render_openapi_snapshot(quantdinger).encode()).hexdigest() == (
        "18de3ac63d4ba62fbe4478e59a3738bf680e5c2c174e637fdf5ed67042372422"
        if version == 1 else
        "d9d2cea8d996ee3f339a499eef6805ada3aaf6001ddb7df9eb36df5303ff6195"
    )
    prior = research_projection(document)
    assert sha256(generator.render_openapi_snapshot(prior).encode()).hexdigest() == original
    document["components"]["schemas"]["CloseHistoryRow"]["properties"]["authority"] = {}
    with pytest.raises(AssertionError):
        continuity_projection(document)
