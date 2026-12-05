"""Public API keeps sizing authority on the server and reads without mutations."""

from copy import deepcopy
from datetime import datetime, time, timedelta

import pytest
from tests.integration import test_market_linkage_runtime as linkage_fixture
from tests.integration.test_daily_plan_chain import SH, TUESDAY
from tests.integration.test_market_linkage_runtime import (
    index_snapshot,
    linked_inputs,
)

linked_chain = linkage_fixture.linked_chain


def minimal_closed_loop_projection(document):
    """Restore only the approved additive contracts before historical comparisons."""
    result = deepcopy(document)
    schemas = result["components"]["schemas"]
    origin = schemas["DailyFieldBinding"]["properties"]["origin"]
    assert origin == {"type": "string", "title": "Origin", "enum": [
        "SOURCE", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC", "HUMAN_SUPPLEMENT",
        "PRODUCT_CONTRACT", "AI_PROPOSED",
    ]}
    origin["enum"].remove("AI_PROPOSED")

    rules = ["source-coverage-rules-v1", "source-coverage-rules-v2"]
    summary = schemas["SourceCoverageSummaryView"]["properties"]["rulesVersion"]
    obligation = schemas["SourceObligationView"]["properties"]["rulesVersion"]
    assert summary == {"title": "Rulesversion", "anyOf": [
        {"type": "string", "enum": rules}, {"type": "null"},
    ]}
    assert obligation == {"title": "Rulesversion", "type": "string", "enum": rules}
    for node in (summary["anyOf"][0], obligation):
        node["enum"].remove("source-coverage-rules-v2")
        # Pydantic rendered the original single literal as a JSON Schema const.
        node["const"], = node.pop("enum")

    command = schemas["DailySimulationCommand"]
    assert "actualPriceFen" not in command["required"]
    assert command["properties"]["actualPriceFen"] == {
        "anyOf": [{"exclusiveMinimum": 0.0, "type": "integer"}, {"type": "null"}],
        "title": "Actualpricefen",
    }
    del command["properties"]["actualPriceFen"]
    return result


def schema5_projection(document):
    """Remove only the approved additive fields/union variants for legacy comparisons."""
    from tests.contract.test_source_coverage_api_projection import source_coverage_projection

    result = source_coverage_projection(minimal_closed_loop_projection(document))
    schemas = result["components"]["schemas"]
    additions = {
        "DailyEditorSchemaView": (
            "supportedSchemaVersions",
            "linkedCandidateSchema",
            "linkedPolicyDefinitions",
            "exceptionCandidateSchema",
            "exceptionPolicyDefinitions",
            "pretradeCandidateSchema",
            "capitalCandidateSchema",
        ),
        "DailyEvaluationApiView": (
            "marketLinkage", "linkedIndexSource", "exceptionCandidates", "pretrade"),
        "DailySignalApiView": (
            "marketLinkage", "pretrade", "pretradeExecution", "capitalExecution"),
        "DailySignalState": (
            "market_linkage", "pretrade", "pretrade_execution", "capital_execution"),
        "ExplicitPlanCapabilityView": (
            "supportedSchemaVersions", "linkedExecutionVersion", "exceptionExecutionVersion",
            "pretradeExecutionVersion", "capitalExecutionVersion"),
        "LoopEvaluation": ("market_linkage",),
        "ResearchDecisionEvent": (
            "market_linkage", "exception_outcomes", "signal_linkage", "signal_pretrade",
            "capital_outcomes", "signal_capital"),
        "PreparedBacktestRunCommand": ("exceptionProgram", "capitalProgram"),
        "ScheduledPreparedBacktestRunCommand": ("exceptionProgram", "capitalProgram"),
        "WorkbenchBacktestRunCommand": ("exceptionProgram", "capitalProgram"),
        "MonitorLoopReport": (
            "exception_outcomes", "exception_requests", "exception_provenance", "capital_outcomes"),
        "BacktestScheduledReportHeader": (
            "exception_outcomes", "exception_requests", "exception_provenance", "capital_outcomes"),
        "LoopRequest": ("source_operation",),
        "DailyAlertCenterView": ("pretradeMode", "capitalMode"),
    }
    for name, fields in additions.items():
        for field in fields:
            assert field in schemas[name]["properties"]
            del schemas[name]["properties"][field]
        if "required" in schemas[name]:
            schemas[name]["required"] = [f for f in schemas[name]["required"] if f not in fields]
    for name in (
        "CollectionCandidateView",
        "CollectionCorrectionDeclaration",
        "PlanCandidateReview",
        "PlanUpdateExtractionOutput",
        "PlanUpdateExtractionOutputInput",
        "PreparationExtractionCandidate",
        "PreparationReviewDeclaration",
        "LoopPlanVersion",
    ):
        field = "snapshot" if name == "LoopPlanVersion" else "draft"
        node = schemas[name]["properties"][field]
        nullable = {"type": "null"} in node.get("anyOf", [])
        union = node["anyOf"][0] if nullable else node
        variants = union.get("oneOf", union.get("anyOf"))
        assert len(variants) == 5
        assert variants[0]["$ref"].startswith("#/components/schemas/P3")
        assert variants[-4]["$ref"].startswith("#/components/schemas/P2")
        assert variants[-3]["$ref"].startswith("#/components/schemas/MarketException")
        assert variants[-2]["$ref"].startswith("#/components/schemas/MarketLinked")
        assert variants[-1]["$ref"].startswith("#/components/schemas/Unified")
        schemas[name]["properties"][field] = (
            {"anyOf": [variants[-1], {"type": "null"}]} if nullable else variants[-1]
        )
    for path in ("previews", "decisions", "revocations"):
        del result["paths"]["/api/v1/plan-exception-" + path]
    del result["paths"]["/api/v1/plan-economics-previews"]
    for path in ("/api/v1/plan-capital-previews", "/api/v1/simulation-capital-openings",
                 "/api/v1/simulation-capital-books/{symbol}"):
        del result["paths"][path]
    for name in ("DailyAlertPayload", "DailyAlertEvent"):
        if name in schemas:
            del schemas[name]["properties"]["pretrade_mode"]
            del schemas[name]["properties"]["capital_mode"]
            node = schemas[name]["properties"]["alert_kind"]["anyOf"][0]
            assert node.pop("enum") == ["RISK_ALERT", "EXCEPTION_REVIEW"]
            node["const"] = "RISK_ALERT"
    node = schemas["DailyAlertCenterView"]["properties"]["alertKind"]["anyOf"][0]
    assert node.pop("enum") == ["RISK_ALERT", "EXCEPTION_REVIEW"]
    node["const"] = "RISK_ALERT"
    research = schemas["BacktestRunCommand"]["properties"]["researchInput"]
    assert research.pop("title") == "Researchinput"
    node = research["anyOf"]
    assert node[0]["$ref"].endswith("/CapitalResearchInput")
    assert node[1]["$ref"].endswith("/ExceptionResearchInput")
    assert node[-1] == {"type": "null"} and len(node) == 4
    del node[:2]
    for field in ("signals", "resulting_signals"):
        node = schemas["ResearchDecisionEvent"]["properties"][field]
        variants = node["items"]["anyOf"]
        assert variants == [{"$ref": "#/components/schemas/CapitalSignalReference"},
                            {"$ref": "#/components/schemas/ResearchSignalReference"},
                            {"$ref": "#/components/schemas/DailySignalState"}]
        node["items"] = variants[2]
    return result


@pytest.mark.parametrize("profile", [1, 2])
def test_all_pre_linkage_schema_shapes_and_routes_are_preserved(profile):
    import json
    import subprocess
    from pathlib import Path

    from scripts import generate_frontend_types as generator

    root = Path(__file__).resolve().parents[2]
    path = "openapi.json" if profile == 1 else "openapi.runtime-status.json"
    prior = json.loads(subprocess.check_output(["git", "show", "c7378a4:" + path], cwd=root))
    current = schema5_projection(generator.build_openapi_document(monitor_contract_version=profile))
    assert current["paths"] == prior["paths"]
    for name, schema in prior["components"]["schemas"].items():
        assert current["components"]["schemas"][name] == schema, name


def ready(chain):
    chain.runtime.run_inputs(plan=chain.plan, inputs=linked_inputs(chain))
    chain.now = datetime.combine(TUESDAY, time(9, 35), SH)
    result = chain.runtime.run_inputs(plan=chain.plan, inputs=linked_inputs(chain))
    with chain.plans._unit_of_work() as work:
        revision = work.daily.get("simulation-position-" + chain.plan.symbol)["revision"]
    signal = result.snapshot["signals"][0]
    return {
        "planVersionId": chain.version["id"],
        "causeId": signal["signal_id"],
        "expectedCauseRevision": signal["revision"],
        "expectedInventoryRevision": revision,
        "quantity": 300,
    }


def test_generated_numeric_discriminator_and_fixed_tuple_keep_their_types():
    from tests.integration.test_openapi_snapshot import _load_generator

    document = {
        "components": {
            "schemas": {
                "Linked": {
                    "type": "object",
                    "properties": {"schema_version": {"const": 6}},
                    "required": ["schema_version"],
                },
                "Candidate": {
                    "oneOf": [{"$ref": "#/components/schemas/Linked"}],
                    "discriminator": {
                        "propertyName": "schema_version",
                        "mapping": {"6": "#/components/schemas/Linked"},
                    },
                },
                "Pair": {
                    "type": "array",
                    "prefixItems": [{"type": "string"}, {"type": "number"}],
                    "minItems": 2,
                    "maxItems": 2,
                },
            }
        },
        "paths": {},
    }
    typescript = _load_generator().render_typescript_contracts(document)
    assert "schema_version: 6" in typescript
    assert 'schema_version: "6"' not in typescript
    assert "[string, number]" in typescript


@pytest.mark.parametrize(
    "change",
    [
        {"quantity": 100},
        {"quantity": 400},
        {"expectedCauseRevision": 0},
        {"expectedInventoryRevision": 0},
    ],
)
def test_public_simulation_rejects_partial_override_and_stale_revision(linked_chain, change):
    chain = linked_chain
    command = ready(chain)
    chain.post(
        "simulated-trades", {**command, **change}, status=422 if "quantity" in change else 409
    )
    response = chain.client.get(
        "/api/v1/simulation-position-inventory",
        params={"symbol": chain.plan.symbol, "asOfTradeDate": str(TUESDAY)},
    )
    assert response.status_code == 200
    assert response.json()["snapshot"]["totalQty"] == 100


def test_public_schema_and_read_projection_preserve_linked_authority(linked_chain):
    chain = linked_chain
    command = ready(chain)
    contract = chain.client.get("/api/v1/plan-editor-schema").json()
    assert contract["supportedSchemaVersions"] == [5, 6, 7, 8, 9]
    assert len(contract["linkedPolicyDefinitions"]) == 8
    first = chain.client.get("/api/v1/plan-runtime/" + chain.plan.symbol).json()
    assert first["snapshot"]["marketLinkage"][0]["calculation"]["authorized_quantity"] == 300
    with chain.plans._unit_of_work() as work:
        changed, _ = index_snapshot(chain.plan, correction=True)
        chain.now += timedelta(seconds=1)
        work.projections.put_market_index_snapshot(changed, provider_content_revision=2)
        work.projections.advance_market_index_head(
            changed, provider_content_revision=2, observed_at=chain.now
        )
        work.commit()
    with chain.plans._engine.connect() as connection:
        before = tuple(connection.connection.driver_connection.iterdump())
    blocked = chain.client.get("/api/v1/plan-runtime/" + chain.plan.symbol)
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["reason"] == "MARKET_LINKAGE_SOURCE_CHANGED"
    assert blocked.json()["snapshot"]["signals"][0]["executableQty"] == 0
    with chain.plans._engine.connect() as connection:
        assert tuple(connection.connection.driver_connection.iterdump()) == before
    # A subsequent evaluation with an old cached input cannot restore the head.
    chain.now += timedelta(seconds=1)
    stale = chain.runtime.run_inputs(plan=chain.plan, inputs=linked_inputs(chain))
    assert stale.snapshot["signals"][0]["state"] == "INVALIDATED"
    chain.post("simulated-trades", command, status=409)
