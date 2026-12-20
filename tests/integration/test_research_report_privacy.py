"""Imported news text with synthetic account, cost or key values never reaches the model."""

import json
from uuid import uuid4

import pytest
from research_report_fixture import (
    preview,
    preview_command,
    report_client,
    respond,
    submit_report,
    write_config,
)
from test_research_snapshots import API, SYMBOL, submit, wait_job
from test_research_snapshots import runtime as runtime

from trade_plan_monitor.research.report import build_report_prompt
from trade_plan_monitor.state.research_repository import canonical_json

_NESTED = json.dumps(
    {"note": "合成样本", "detail": {"brokerAccount": "SIM-ACCT-0001", "costFen": 987654321}},
    ensure_ascii=False,
)
_CHINESE = "请结合我的持仓成本约 12.35 元和三成仓位，给出 SIM-ACCT-0003 的操作建议。"
_NESTED_ZH = json.dumps(
    {"说明": "合成样本", "明细": {"账号": "SIM-ACCT-0004", "持仓成本": "12.35"}},
    ensure_ascii=False,
)
_ORDINARY = "公司公告一季度营业成本同比下降，机构持股比例升至5.2%，北向资金净流入。"
_ORDINARY_NATURAL = "公司营业成本为120亿元，A股新增账户为120万户，the access token is a concept."
_PRIVATE = ("SIM-ACCT", "SIM-KEY", "987654321", "brokerAccount", "costFen", "apiKey", "持仓成本")


def _article(title, summary=None):
    item = {
        "symbol": SYMBOL,
        "title": title,
        "assetRelevance": "direct",
        "source": "fixture",
        "publishedAt": "2026-11-02T10:00:00+08:00",
    }
    return item if summary is None else {**item, "summary": summary}


def _snapshot(client, news):
    supplement = {"schemaVersion": "research-supplement-v1", "symbol": SYMBOL, "news": news}
    job = wait_job(client, submit(client, allowFetch=True, supplement=supplement))
    assert job["status"] == "SUCCEEDED", job
    return client.get(f"{API}/snapshots/{job['resultId']}").json()


def _news(snap):
    return {
        o["value"]["title"]: o
        for o in snap["evidence"]["observations"]
        if o["category"] == "news"
    }


def test_private_news_text_is_withheld_and_preview_equals_dispatched_body(runtime, tmp_path):
    calls = []

    def handler(request):
        calls.append(request.content)
        return respond(request)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        snap = _snapshot(
            client,
            [
                _article("合成样本嵌套摘要", _NESTED),
                _article("合成样本中文说明", _CHINESE),
                _article("合成样本中文嵌套", _NESTED_ZH),
                _article("合成样本行业新闻", _ORDINARY),
                _article("合成样本自然语句", _ORDINARY_NATURAL),
                _article("账户：SIM-ACCT-0002 异动说明"),
            ],
        )
        stored = _news(snap)
        assert len(stored) == 6
        nested, chinese, nested_zh, ordinary, natural = (
            stored[t]
            for t in (
                "合成样本嵌套摘要",
                "合成样本中文说明",
                "合成样本中文嵌套",
                "合成样本行业新闻",
                "合成样本自然语句",
            )
        )
        headline = stored["账户：SIM-ACCT-0002 异动说明"]

        view = preview(client, snap)
        assert view["omissions"] == sorted(
            [
                nested["metric"] + ".summary.private_withheld",
                chinese["metric"] + ".summary.private_withheld",
                nested_zh["metric"] + ".summary.private_withheld",
                headline["metric"] + ".private_withheld",
            ]
        )
        body = view["requestBody"]
        evidence = json.loads(body["messages"][1]["content"])
        sent = {o["evidence_id"]: o for o in evidence["observations"] if o["category"] == "news"}
        assert set(sent) == {
            nested["evidenceId"],
            chinese["evidenceId"],
            nested_zh["evidenceId"],
            ordinary["evidenceId"],
            natural["evidenceId"],
        }
        assert "summary" not in sent[nested["evidenceId"]]["value"]
        assert "summary" not in sent[chinese["evidenceId"]]["value"]
        assert "summary" not in sent[nested_zh["evidenceId"]]["value"]
        assert sent[ordinary["evidenceId"]]["value"]["summary"] == _ORDINARY
        assert sent[natural["evidenceId"]]["value"]["summary"] == _ORDINARY_NATURAL
        # The API does not return evidence ids; take them from the same projection.
        ids = build_report_prompt(snap, 100_000).evidence_ids
        assert headline["evidenceId"] not in ids
        assert ordinary["evidenceId"] in ids
        for private in _PRIVATE:
            assert private not in canonical_json(view)
        assert not calls

        job = wait_job(client, submit_report(client, view))
        assert job["status"] == "SUCCEEDED", job
        # Exactly one request, byte-identical to the confirmed preview.
        assert calls == [canonical_json(body).encode()]
        for private in _PRIVATE:
            assert private not in calls[0].decode()


@pytest.mark.parametrize(
    "secret",
    [
        json.dumps(
            {"detail": {"brokerAccount": "SIM-ACCT-0001", "costFen": 1, "apiKey": "SIM-KEY-0001"}}
        ),
        json.dumps(
            {"明细": {"密码": "SIM-KEY-0002", "账号": "SIM-ACCT-0005"}}, ensure_ascii=False
        ),
        # Chinese labels written as backslash-u escapes.
        json.dumps(
            {"明细": {"密码": "SIM-KEY-0005", "账号": "SIM-ACCT-0006"}}, ensure_ascii=True
        ),
        "密钥是 SIM-KEY-0003、成本为20元、账号为12345",
        "apiKey is SIM-KEY-0004",
    ],
)
def test_pasted_key_in_nested_summary_refuses_preview_without_dispatch(
    runtime, tmp_path, secret
):
    calls = []

    def handler(request):
        calls.append(request.content)
        return respond(request)

    with report_client(runtime, write_config(tmp_path), handler) as client:
        snap = _snapshot(client, [_article("合成样本密钥摘要", secret)])
        res = client.post(
            f"{API}/report-previews",
            json=preview_command(client, snap),
            headers={"Idempotency-Key": uuid4().hex},
        )
        assert res.status_code == 422, res.text
        assert res.json()["error"]["details"][0]["code"] == "RESEARCH_EVIDENCE_INVALID"
        for private in _PRIVATE:
            assert private not in res.text
        assert not calls
