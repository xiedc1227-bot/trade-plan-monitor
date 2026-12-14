"""One-response close-plan extraction, with no network, account or provider access."""

import asyncio
import json
from uuid import uuid4

import pytest
from tests.unit.test_ai_plan_extraction_v4 import _config

from trade_plan_monitor.ai.daily_review import semantic_values
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.provider import RawAIResponse
from trade_plan_monitor.ai.source_coverage import assess_source_coverage

VERSION = "plan-extract-v14"
SOURCE = """A：精简提取正文

标的：示例股份 001234.SZ 深市主板
计划生效日：2026-11-02
持仓上限：1800股；当前持仓：900股（核心仓700股、机动仓200股）
规则1（严重风险）：收盘价＜11.25元；正式收盘确认；下一交易日卖出全部持仓；仅执行日有效，不顺延。
规则2（提醒）：收盘价＜12.30元；正式收盘确认；仅提醒。
规则3（提醒）：收盘价＞15.88元且成交量≥前5日均量×1.5，两项同时满足；正式收盘确认；仅提醒。"""


def candidate():
    return {
        "format": "official-close-v1",
        "name": "示例股份",
        "symbol": "001234.SZ",
        "market": "SZSE",
        "effective_date": "2026-11-02",
        "header_clauses": [2, 3, 4, 5],
        "max_qty": 1800,
        "current_qty": 900,
        "core_qty": 700,
        "tactical_qty": 200,
        "rules": [
            {
                "number": 1,
                "clauses": [6, 7, 8, 9, 10],
                "close_fen": 1125,
                "comparator": "LT",
                "confirmation": "OFFICIAL_DAILY_CLOSE",
                "action": "SELL_ALL",
                "target_core_qty": 0,
                "target_tactical_qty": 0,
                "execution_window": "NEXT_EXCHANGE_SESSION_ONLY",
            },
            {
                "number": 2,
                "clauses": [11, 12, 13],
                "close_fen": 1230,
                "comparator": "LT",
                "confirmation": "OFFICIAL_DAILY_CLOSE",
                "action": "REMIND_ONLY",
            },
            {
                "number": 3,
                "clauses": [14, 15, 16, 17],
                "close_fen": 1588,
                "comparator": "GT",
                "confirmation": "OFFICIAL_DAILY_CLOSE",
                "action": "REMIND_ONLY",
                "volume": {
                    "combine": "ALL",
                    "baseline": "MEAN",
                    "window": 5,
                    "comparator": "GTE",
                    "ratio": "1.5",
                },
            },
        ],
    }


def simulate(content, source=SOURCE, finish="stop", version=VERSION):
    calls = []

    class Offline:
        async def extract_plan(self, request):
            calls.append(request.prompt)
            return RawAIResponse(
                request_id=request.request_id,
                provider_id=request.config.provider_id,
                model=request.config.model,
                finish_reason=finish,
                attempts=1,
                usage=None,
                content=content if isinstance(content, str) else json.dumps(content),
            )

    result = asyncio.run(
        extract_plan(
            request_id=uuid4(),
            source_text=source,
            provider=Offline(),
            config=_config().model_copy(update={"prompt_version": version}),
        )
    )
    assert len(calls) == 1
    return result


def test_typed_close_answer_replaces_duplicate_bindings_only_for_eligible_v14():
    prompt = build_plan_extraction_prompt(SOURCE, prompt_version=VERSION)
    assert "official-close-v1" in prompt and "DailyFieldBinding" not in prompt
    assert len(prompt) < 8500
    assert "official-close-v1" not in build_plan_extraction_prompt(
        SOURCE, prompt_version="plan-extract-v12"
    )
    mixed = SOURCE + "\n盘中触发时再买入100股。"
    assert "official-close-v1" not in build_plan_extraction_prompt(mixed, prompt_version=VERSION)


def test_untrusted_close_answer_has_complete_independent_evidence():
    result = simulate(candidate())
    assert result.status == PlanExtractionStatus.SUCCEEDED, result.validation_issues
    assert not result.validation_issues
    assert result.normalization_trace is not None
    mapping = result.daily_mapping
    assert len(mapping.clauses) == 17
    assert {b.path: b.value for b in mapping.bindings} == semantic_values(result.draft)
    assert not assess_source_coverage(
        result.draft,
        mapping,
        SOURCE,
        normalization=result.normalization_trace,
        origin="AI_NEW",
        rules_version="source-coverage-rules-v2",
    ).issues
    plan = result.draft.to_executable()
    assert plan and not plan.ordinary_rules
    assert plan.activation.mode == "FROM_TRADING_DAY"
    (branch,) = plan.risk_branches
    assert (branch.target_core_qty, branch.target_tactical_qty) == (0, 0)
    assert branch.involves_core and branch.execution_window == "NEXT_EXCHANGE_SESSION_ONLY"
    assert branch.condition.reference.value == 1125 and branch.condition.comparator == "LT"
    assert branch.evidence_mode == "STRUCTURE_AND_DETERIORATION" and branch.priority == 2
    first, second = plan.alert_rules
    assert first.confirmation.kind == second.confirmation.kind == "OFFICIAL_DAILY_CLOSE"
    assert second.condition.type == "ALL" and second.condition.conditions[1].comparator == "GTE"
    compact = json.dumps(candidate(), ensure_ascii=False, indent=2).encode()
    expanded = mapping.model_dump_json().encode()
    assert len(compact) < 2048 and len(compact) * 6 < len(expanded)


@pytest.mark.parametrize(
    ("index", "change"),
    [
        (0, {"target_core_qty": 700}),
        (0, {"target_tactical_qty": 200}),
        (0, {"confirmation": "TWO_OFFICIAL_CLOSES"}),
        (0, {"execution_window": "PLAN_ACTIVE"}),
        (0, {"comparator": "LTE"}),
        (0, {"close_fen": 1126}),
        (0, {"number": 2}),
        (0, {"clauses": [6, 7, 8, 9]}),
        (0, {"action": "BUY"}),
        (1, {"target_core_qty": 0}),
        (1, {"clauses": [14, 15, 16, 17]}),
        (2, {"volume": None}),
        (2, {"comparator": "LT"}),
    ],
)
def test_never_repair_wrong_directions_thresholds_dates_or_evidence(index, change):
    data = candidate()
    data["rules"][index].update(change)
    result = simulate(data)
    assert result.status == PlanExtractionStatus.INVALID_OUTPUT
    assert result.draft is None and result.validation_issues[0].activation_blocking


def test_authority_cannot_move_to_another_rules_source_group():
    data = candidate()
    risk, alert, _ = data["rules"]
    data["rules"][0], data["rules"][1] = alert, risk
    alert["clauses"], risk["clauses"] = risk["clauses"], alert["clauses"]
    assert simulate(data).draft is None
    alert["clauses"], risk["clauses"] = risk["clauses"], alert["clauses"]
    assert simulate(data).draft is None


def test_an_incorrect_retained_inventory_has_a_specific_blocking_diagnostic():
    data = candidate()
    data["rules"][0]["target_core_qty"] = data["core_qty"]
    result = simulate(data)
    issue, = result.validation_issues
    assert issue.code == "AI_FULL_EXIT_TARGET_MISMATCH" and issue.activation_blocking
    assert issue.path == "risk_branches[0].target_core_qty"
    assert result.diagnostic.stage == "mapping"
    assert result.draft is None


def test_incomplete_response_never_creates_a_candidate_even_with_readable_draft():
    result = simulate(
        '{"draft":{"risk_branches":[{"target_core_qty":700}]},"bindings":[{', finish="length"
    )
    assert result.draft is None and result.validation_issues[0].code == "AI_OUTPUT_TRUNCATED"
    assert simulate(candidate(), finish="length").draft is None
    assert simulate(candidate(), version="plan-extract-v12").draft is None
    assert simulate(candidate(), source=SOURCE + "\n盘中另买入100股。").draft is None
    data = json.dumps(candidate())
    assert simulate('{"current_qty":900,' + data[1:]).draft is None
