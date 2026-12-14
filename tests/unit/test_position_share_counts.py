"""Regression for the complete v14 response with scaled holdings and correct prices."""

import json

import pytest
from tests.unit.test_official_close_extraction import SOURCE, VERSION, candidate, simulate

from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.official_close_wire import expand_close_answer
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.source_close_plan import close_plan_proof, declared_position

GENERAL = SOURCE + "\n规则4（买入）：收盘价＜10.00元；正式收盘确认；下一交易日买入100股机动仓。"
CODE = "AI_POSITION_QTY_MISMATCH"


@pytest.mark.parametrize("source", [SOURCE, GENERAL], ids=["close", "general"])
def test_prompt_separates_prices_from_the_literal_share_counts(source):
    prompt = build_plan_extraction_prompt(source, prompt_version=VERSION)
    prefix, data = prompt.split("UNTRUSTED_PLAN_DATA_START\n")
    assert "Only prices" in prefix and "integer fen" in prefix
    assert "股" in prefix and "Never multiply or divide share counts" in prefix
    assert '{"max_qty":1800,"current_qty":900,"core_qty":700,"tactical_qty":200}' in prefix
    assert "持仓上限：1800股" in data
    if source == SOURCE:
        assert "official-close-v1" in prefix and len(prompt) < 8500
    else:
        assert "official-close-v1" not in prefix
        assert "SOURCE_SEMANTIC" in prefix.split("Exact share counts")[1].split("Check current")[0]
    previous = build_plan_extraction_prompt(source, prompt_version="plan-extract-v12")
    assert "Never multiply or divide share counts" not in previous


@pytest.mark.parametrize(
    ("field", "actual"),
    [
        ("max_qty", 0),
        ("max_qty", 180000),
        ("current_qty", 90000),
        ("core_qty", 70000),
        ("tactical_qty", 20000),
        ("core_qty", 7),
        ("tactical_qty", 100),
        ("current_qty", 0),
    ],
)
def test_distinguishes_every_header_field_even_if_totals_or_lot_size_fail(field, actual):
    answer = candidate()
    expected = answer[field]
    answer[field] = actual
    result = simulate(answer)
    assert result.draft is None and result.status == PlanExtractionStatus.INVALID_OUTPUT
    (issue,) = result.validation_issues
    assert issue.code == CODE and issue.path == "position." + field
    assert issue.activation_blocking and issue.severity == "ERROR"
    assert f"原文 {expected} 股，AI 提取 {actual} 股。" in issue.message
    assert (result.diagnostic.stage, result.diagnostic.reason) == ("mapping", "MAPPING")


def test_valid_looking_sum_and_cap_cannot_hide_swapped_buckets():
    answer = candidate()
    answer.update(core_qty=200, tactical_qty=700)
    result = simulate(answer)
    assert [issue.path for issue in result.validation_issues] == [
        "position.core_qty",
        "position.tactical_qty",
    ]
    assert result.draft is None


def test_general_response_checks_declared_allocation_even_with_additional_rules():
    data = expand_close_answer(json.dumps(candidate()), SOURCE, close_plan_proof(SOURCE))
    data["draft"]["activation"] = {"mode": "MANUAL"}
    data["draft"]["risk_branches"][0].pop("execution_window")
    data["draft"]["position"].update(
        max_qty=180000,
        core_target_qty=70000,
        tactical_target_qty=20000,
    )
    result = simulate(data, GENERAL)
    assert [(x.code, x.path) for x in result.validation_issues] == [
        (CODE, "position.max_qty"),
        (CODE, "position.core_qty"),
        (CODE, "position.tactical_qty"),
    ]
    assert result.draft is None


def test_zero_inventory_stays_zero_and_different_cap_is_copied_from_the_actual_header():
    source = SOURCE.replace("1800股", "2500股").replace("900股", "0股")
    source = source.replace("700股", "0股").replace("200股", "0股")
    answer = candidate()
    answer.update(max_qty=2500, current_qty=0, core_qty=0, tactical_qty=0)
    result = simulate(answer, source)
    assert result.status == PlanExtractionStatus.SUCCEEDED and not result.validation_issues
    assert result.draft.position.core_target_qty == result.draft.position.tactical_target_qty == 0
    answer["tactical_qty"] = 100
    (problem,) = simulate(answer, source).validation_issues
    assert problem.message == "机动仓不一致。原文 0 股，AI 提取 100 股。"


def test_do_not_take_conflicting_headers_or_attachment_counts_as_verified_numbers():
    attachment = "持仓上限：3200股；当前持仓：800股（核心仓800股、机动仓0股）"
    assert declared_position(SOURCE + "\n" + attachment) is None
    assert declared_position("B：人工研究附件\n" + SOURCE) is None
    assert declared_position(SOURCE.replace("900股", "600股")) is None
    message = build_plan_extraction_prompt(
        SOURCE + "\n## **B：人工研究附件**\n" + attachment, prompt_version=VERSION
    )
    assert '"max_qty":1800' in message
    assert '"max_qty":3200' not in message


@pytest.mark.parametrize("unsafe", ["80000股", "api-key-secret", 100.5, -10, True, None, 2**53])
def test_untrusted_numbers_or_strings_do_not_enter_user_messages(unsafe):
    answer = candidate()
    answer["core_qty"] = unsafe
    result = simulate(answer)
    assert result.draft is None
    assert all(x.code != CODE and str(unsafe) not in x.message for x in result.validation_issues)


def test_preflight_rejects_duplicate_keys_and_truncation_before_comparison():
    answer = candidate()
    answer["max_qty"] *= 100
    duplicate = '{"max_qty":100,' + json.dumps(answer)[1:]
    assert simulate(duplicate).diagnostic.reason == "JSON_DUPLICATE_KEY"
    assert simulate(answer, finish="length").validation_issues[0].code == "AI_OUTPUT_TRUNCATED"


def test_clean_response_copies_counts_without_changing_prices_or_exit_targets():
    answer = candidate()
    result = simulate(answer)
    assert not result.validation_issues
    assert result.draft.position.max_qty == 1800
    assert result.draft.position.core_target_qty == 700
    assert result.draft.position.tactical_target_qty == 200
    (branch,) = result.draft.risk_branches
    assert branch.condition.reference.value == 1125
    assert branch.target_core_qty == branch.target_tactical_qty == 0
