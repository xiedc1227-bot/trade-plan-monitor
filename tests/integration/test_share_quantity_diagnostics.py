"""The Web caller can see share discrepancies without putting quantities in diagnostics."""

import json
import sqlite3
from hashlib import sha256
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from tests.integration.test_plan_extraction_diagnostics import SECRET, _response, _Runtime, _submit
from tests.unit.test_official_close_extraction import VERSION, candidate

from trade_plan_monitor.web.ai_service import ConfiguredAIWebLifecycle
from trade_plan_monitor.web.app import create_app
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle

SOURCE = """A：精简提取正文

标的：示例股份 001234.SZ 深市主板
计划生效日：2026-11-02
持仓上限：1600股；当前持仓：800股（核心仓800股、机动仓0股）
规则1（严重风险）：收盘价＜11.25元；正式收盘确认；下一交易日卖出全部持仓；仅执行日有效，不顺延。
规则2（提醒）：收盘价＜12.30元；正式收盘确认；仅提醒。
规则3（提醒）：收盘价＞15.88元且成交量≥前5日均量×1.5，两项同时满足；正式收盘确认；仅提醒。"""


def test_web_reports_each_scaled_quantity_and_keeps_diagnostics_content_free(tmp_path: Path):
    config = tmp_path / "config.yaml"
    config.write_text(
        "ai:\n"
        "  profile: DEEPSEEK\n"
        "  base_url: https://api.deepseek.com\n"
        "  model: simulated-v4-pro\n"
        f"  api_key: {SECRET}\n"
        f"  prompt_version: {VERSION}\n"
        "  accept_ai_clause_treatments: true\n"
        "  max_retries: 0\n",
        encoding="utf-8",
    )
    database = tmp_path / "monitor.sqlite3"
    diagnostic = database.with_suffix(".ai-extraction-diagnostics.jsonl")
    plans = PersistentPlanWebLifecycle(database_path=database)
    reply = candidate()
    reply.update(max_qty=160000, current_qty=80000, core_qty=80000, tactical_qty=0)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert "official-close-v1" in json.loads(request.content)["messages"][0]["content"]
        return _response(json.dumps(reply, ensure_ascii=False), model=SECRET)

    app = create_app(
        runtime_factory=_Runtime,
        plan_lifecycle_factory=lambda: plans,
        ai_lifecycle_factory=lambda: ConfiguredAIWebLifecycle(
            config_path=config,
            client_factory=lambda: httpx.AsyncClient(
                transport=httpx.MockTransport(handler), trust_env=False
            ),
            review_store=plans,
            diagnostic_path=diagnostic,
        ),
    )
    key = "private-quantity-mismatch-request"
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        provider_id = client.get("/api/v1/ai-runtime").json()["providerId"]
        outcome = _submit(client, provider_id, SOURCE, key)

    assert calls == 1 and outcome["status"] == "INVALID_OUTPUT"
    assert outcome["draftPlanJson"] is outcome["dailyMapping"] is outcome["mapping"] is None
    assert outcome["validationIssues"] == [
        {
            "code": "AI_POSITION_QTY_MISMATCH",
            "path": "position." + field,
            "severity": "ERROR",
            "activationBlocking": True,
            "message": f"{label}不一致。原文 {expected} 股，AI 提取 {actual} 股。",
        }
        for field, label, expected, actual in (
            ("max_qty", "持仓上限", 1600, 160000),
            ("current_qty", "当前持仓", 800, 80000),
            ("core_qty", "核心仓", 800, 80000),
        )
    ]
    assert SECRET not in json.dumps(outcome, ensure_ascii=False)
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM plan_extraction_review").fetchone() == (0,)
        assert connection.execute("SELECT COUNT(*) FROM plan_version").fetchone() == (0,)

    assert outcome["diagnosticStatus"] == "RECORDED"
    receipt = json.loads(diagnostic.read_text("utf-8"))
    assert receipt.pop("operationId") == outcome["id"]
    assert receipt.pop("providerId") == provider_id
    assert receipt.pop("sourceTextSha256") == sha256(SOURCE.encode()).hexdigest()
    assert receipt.pop("completedAt") == outcome["completedAt"]
    assert receipt["promptVersion"] == VERSION and receipt["status"] == "INVALID_OUTPUT"
    # Inspect decoded metadata, excluding opaque IDs and timestamps that could contain any digits.
    metadata = json.dumps(receipt, ensure_ascii=False)
    for marker in (SECRET, key, "示例股份", "001234.SZ", "持仓", "股", "1600", "800", "SELL_ALL"):
        assert marker not in metadata
