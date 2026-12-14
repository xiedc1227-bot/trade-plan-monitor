"""Independent source checks must survive edits after the model response."""

import json

import pytest

from trade_plan_monitor.ai.official_close_wire import expand_close_answer
from trade_plan_monitor.ai.plan_extraction import CurrentPlanExtractionOutput
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_resolution import interpretation_matches

HEADER = """标的：测试股份 601000.SH 沪市主板
计划生效日：2026-11-13
持仓上限：1200股；当前持仓：600股（核心仓400股、机动仓200股）
"""
REMINDER = ("规则7（提醒）：收盘价>12.35元且成交量≥前7日均量×1.20，"
            "两项同时满足；正式收盘确认；仅提醒。")
EXIT = ("规则9（严重风险）：收盘价＜8.05元；正式收盘确认；"
        "下一交易日卖出全部持仓；仅执行日有效，不顺延。")
SOURCE = HEADER + REMINDER + "\n" + EXIT
ROOT = "risk_branches[0]."


def expanded():
    data = {
        "format": "official-close-v1", "name": "测试股份", "symbol": "601000.SH", "market": "SSE",
        "effective_date": "2026-11-13", "header_clauses": [1, 2, 3, 4],
        "max_qty": 1200, "current_qty": 600, "core_qty": 400, "tactical_qty": 200,
        "rules": [
            {"number": 7, "clauses": [5, 6, 7, 8], "action": "REMIND_ONLY", "close_fen": 1235,
             "confirmation": "OFFICIAL_DAILY_CLOSE", "comparator": "GT",
             "volume": {"combine": "ALL", "baseline": "MEAN", "window": 7,
                        "comparator": "GTE", "ratio": "1.2"}},
            {"number": 9, "clauses": [9, 10, 11, 12, 13], "action": "SELL_ALL", "close_fen": 805,
             "confirmation": "OFFICIAL_DAILY_CLOSE", "comparator": "LT",
             "target_core_qty": 0, "target_tactical_qty": 0,
             "execution_window": "NEXT_EXCHANGE_SESSION_ONLY"},
        ],
    }
    return expand_close_answer(json.dumps(data), SOURCE, close_plan_proof(SOURCE))


def review(data):
    output = CurrentPlanExtractionOutput.model_validate_json(json.dumps(data))
    return output.draft, output.review(SOURCE)


@pytest.mark.parametrize("version", ["source-coverage-rules-v1", "source-coverage-rules-v2"])
def test_all_contracts_prove_the_whole_close_plan(version):
    draft, snapshot = review(expanded())
    assert not snapshot.issues
    result = assess_source_coverage(draft, snapshot.mapping, SOURCE, rules_version=version)
    assert result.coverage_complete and not result.issues
    assert len(result.obligations) == 13
    assert [x.scope for x in result.obligations] == ["PLAN"] * 4 + ["ALERT"] * 4 + ["RISK"] * 5


@pytest.mark.parametrize("before, after", [
    ("沪市主板", "深市主板"), ("2026-11-13", "2026-11-31"),
    ("600股", "500股"), ("1200股", "500股"),
    ("＞", "≥"), ("＜", "≤"), ("7日均量", "500日均量"),
    ("1.20", "0"), ("两项同时满足", "任意一项满足"),
    ("规则7", "规则9"), ("正式收盘确认", "连续两个收盘确认"),
    ("卖出全部持仓", "不卖出全部持仓"), ("仅执行日有效", "执行日后也有效"),
    ("不顺延", "顺延"), ("仅提醒", "提醒并买入100股"),
    ("", "\nB：人工研究附件\n下一交易日买入100股。"),
])
def test_an_unknown_or_conflicting_source_cannot_use_the_closed_grammar(before, after):
    source = SOURCE.replace(">", "＞")
    assert close_plan_proof(source)
    mutated = source.replace(before, after, 1) if before else source + after
    assert close_plan_proof(mutated) is None


@pytest.mark.parametrize("source", [HEADER + EXIT, HEADER + REMINDER,
                                   "## **A：精简提取正文**\r\n" + SOURCE.replace("\n", "\r\n")])
def test_no_assumed_rule_order_or_requirement_for_both_actions(source):
    assert close_plan_proof(source) is not None


def test_current_holdings_cannot_authorize_retaining_core_on_full_exit():
    data = expanded()
    # A superficially valid candidate cites the genuine inventory for the wrong purpose.
    key = ROOT + "target_core_qty"
    data["draft"]["risk_branches"][0]["target_core_qty"] = 400
    inventory, sale = data["clauses"][3], data["clauses"][10]
    inventory["paths"].append(key)
    sale["paths"].remove(key)
    binding = next(b for b in data["bindings"] if b["path"] == key)
    binding.update(value=400, origin="SOURCE", clause_ids=[inventory["clause_id"]])
    draft, snapshot = review(data)
    assert draft.to_executable() is not None
    assert any(i.code == "FULL_EXIT_TARGET_MISMATCH" for i in snapshot.issues)
    assert not assess_source_coverage(draft, snapshot.mapping, SOURCE).coverage_complete


def test_retiring_deadline_by_removing_citations_cannot_turn_a_single_day_into_a_latch():
    data = expanded()
    field = ROOT + "execution_window"
    del data["draft"]["risk_branches"][0]["execution_window"]
    data["bindings"] = [b for b in data["bindings"] if b["path"] != field]
    for c in data["clauses"][-2:]:
        c.update(disposition="CONTEXT", semantic_role="COMMENTARY", paths=[])
    draft, snapshot = review(data)
    assert any(i.code == "FULL_EXIT_WINDOW_REQUIRED" for i in snapshot.issues)
    assert not assess_source_coverage(draft, snapshot.mapping, SOURCE).coverage_complete


@pytest.mark.parametrize("field, value", [
    ("involves_core", True), ("target_core_qty", 0), ("target_tactical_qty", 0),
])
def test_only_a_positive_full_exit_supports_the_zero_remainder(field, value):
    instruction = "下一交易日卖出全部持仓；"
    assert interpretation_matches(ROOT + field, value, instruction, None)
    for bad in ("是否" + instruction, "不" + instruction, instruction.replace("持仓", "机动仓")):
        assert not interpretation_matches(ROOT + field, value, bad, None)
