"""Real application lifecycle and frozen synthetic market inputs, offline chat transport."""

import json
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from test_research_snapshots import API, URL, submit, wait_job

from trade_plan_monitor.web.ai_service import ConfiguredAIWebLifecycle
from trade_plan_monitor.web.app import create_app


def write_config(tmp_path: Path, model="local-report") -> Path:
    path = tmp_path / "research-app.yaml"
    path.write_text(
        f"""research:
  enabled: true
ai:
  profile: DEEPSEEK
  model: {model}
  base_url: https://offline.invalid
  api_key: fixture-secret-value
  max_input_chars: 50000
  max_retries: 2
""",
        encoding="utf-8",
    )
    return path


def report_client(runtime, config_path, handler):
    def lifecycle():
        return ConfiguredAIWebLifecycle(
            config_path=config_path,
            client_factory=lambda: httpx.AsyncClient(
                transport=httpx.MockTransport(handler),
                trust_env=False,
            ),
        )

    app = create_app(runtime_factory=lambda: runtime, ai_lifecycle_factory=lifecycle)
    return TestClient(app, base_url=URL)


def prepare(client):
    path = Path(__file__).parents[1] / "fixtures/research/supplement.json"
    supplement = json.loads(path.read_text("utf-8"))
    # Date-only observations on the day of the close are deferred until the next day.
    supplement["company"]["asOf"] = "2026-10-30"
    for row in supplement["financials"]:
        if row["metric"] == "market_cap":
            row["asOf"] = "2026-10-30"
    job = wait_job(client, submit(client, allowFetch=True, supplement=supplement))
    assert job["status"] == "SUCCEEDED", job
    return client.get(f"{API}/snapshots/{job['resultId']}").json()


def post(client, path, body, key=None, status=200):
    res = client.post(f"{API}/{path}", json=body, headers={"Idempotency-Key": key or uuid4().hex})
    assert res.status_code == status, res.text
    return res.json()


def preview_command(client, snap):
    capabilities = client.get(f"{API}/capabilities").json()
    model = next(op for op in capabilities["operations"] if op["operation"] == "RESEARCH_REPORT")
    return {
        "snapshotId": snap["snapshotId"],
        "snapshotHash": snap["snapshotHash"],
        "providerId": model["providerId"],
        "modelBindingHash": model["modelBindingHash"],
    }


def preview(client, snap, key=None):
    return post(client, "report-previews", preview_command(client, snap), key)


def report_command(view):
    return {k: view[k] for k in ("previewId", "previewHash", "providerId", "modelBindingHash")}


def submit_report(client, view, key=None, status=202):
    return post(client, "reports", report_command(view), key, status)


def respond(request, *, bad_reference=False):
    body = json.loads(request.content)
    evidence = json.loads(body["messages"][1]["content"])
    quote = next(o for o in evidence["observations"] if o["metric"] == "quote.price")
    ref = "ev_wrong" if bad_reference else quote["evidence_id"]
    content = {
        "summary": "合成样本收盘数据仅用于核对。",
        "analysis": {
            "technical": "已核验正式收盘数据。",
            "fundamental": "财务项请核对原始披露。",
            "sentiment": "新闻与公告仅作补充。",
        },
        "risks": ["单一报价无法推断下一交易日走势。"],
        "decision": "BUY",
        "confidence": 90,
        "evidence_claims": [
            {"kind": "thesis", "text": "存在正式收盘报价。", "evidence_refs": [ref]},
            {"kind": "counter_argument", "text": "报价仅涵盖过去。", "evidence_refs": [ref]},
        ],
    }
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-report",
            "model": body["model"],
            "object": "chat.completion",
            "created": 1,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(content, ensure_ascii=False),
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        },
    )
