"""Production Web configuration chooses coverage only when a draft is first saved."""

from contextlib import contextmanager, nullcontext

import pytest
from fastapi.testclient import TestClient
from tests.integration.test_current_plan_api import post
from tests.integration.test_plan_production_composition import (
    _AIService,
    _BacktestLifecycle,
    _OrderedRuntimeLifecycle,
)
from tests.unit.test_current_review_contract import FIXTURES, SOURCE, extract_response

from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.web.app import create_production_app

V1 = "source-coverage-rules-v1"
V2 = "source-coverage-rules-v2"


@pytest.fixture
def configured_client(tmp_path, monkeypatch):
    # Exercise the production service construction while replacing the SPA and live transports.
    monkeypatch.setattr("trade_plan_monitor.web.app.installed_web_assets", lambda: nullcontext())
    config = tmp_path / "app.yaml"

    @contextmanager
    def start(enabled):
        config.write_text(
            "ai: {}\n" if enabled is None else
            f"ai:\n  accept_ai_clause_treatments: {str(enabled).lower()}\n",
            encoding="utf-8",
        )
        with create_production_app(
            config_path=config, database_path=tmp_path / "monitor.sqlite3",
            monitor_contract_version=1, runtime_factory=lambda: _OrderedRuntimeLifecycle([]),
            ai_service=_AIService(), backtest_lifecycle_factory=_BacktestLifecycle,
        ) as app, TestClient(app, base_url="http://127.0.0.1:8765") as client:
            yield client

    return start


def save_extracted_draft(client):
    result = extract_response((FIXTURES / "deepseek-after.json").read_text(encoding="utf-8"))
    client.portal.call(client.app.state.plan_operation_service.record_plan_extraction, result)
    return post(client, "plan-drafts", {
        "planJson": daily_draft_json(result.draft), "sourceText": SOURCE,
        "dailyMapping": result.daily_mapping.model_dump(mode="json"),
        "extractionId": str(result.request_id), "expectedRevision": 0,
    })


def read_coverage(client, version_id):
    response = client.get(f"/api/v1/plan-versions/{version_id}/source-coverage")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(("enabled", "expected"), [(None, V1), (False, V1), (True, V2)])
def test_saved_draft_uses_v2_only_when_enabled(configured_client, enabled, expected):
    with configured_client(enabled) as client:
        saved = save_extracted_draft(client)
        page = read_coverage(client, saved["id"])
    assert saved["sourceCoverage"]["rulesVersion"] == page["summary"]["rulesVersion"] == expected
    obligations = [row["obligation"] for row in page["items"] if row["kind"] == "OBLIGATION"]
    assert obligations and all(item["rulesVersion"] == expected for item in obligations)
    assert page["summary"]["origin"] == "AI_NEW"


def test_stored_v1_assessment_rechecks_with_v1_after_enabling(configured_client):
    with configured_client(False) as client:
        saved = save_extracted_draft(client)
        original = read_coverage(client, saved["id"])
    with configured_client(True) as restarted_client:
        reread = read_coverage(restarted_client, saved["id"])
    assert reread["summary"]["rulesVersion"] == V1
    assert reread["summary"]["reason"] != "SOURCE_COVERAGE_STALE"
    assert reread["summary"] == original["summary"]
    assert reread["items"] == original["items"]
