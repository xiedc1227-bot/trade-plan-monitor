"""Complete literal sentences prove source semantics independently of AI labels."""

import copy
import json
from pathlib import Path
from time import perf_counter

import pytest
from tests.integration.test_source_treatment_review_api import (
    SOURCE,
    literal_draft,
    literal_mapping,
)
from tests.unit.test_daily_review import reviewed_mapping
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.ai.daily_review import DailyMapping
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_context import positive_context
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_literal_sentences import literal_sentences
from trade_plan_monitor.domain.unified_plan_validation import (
    BuySuspensionPlanDraft,
    UnifiedPlanDraft,
)


def _suspension_draft():
    return BuySuspensionPlanDraft.model_validate(suspension_payload())


def test_crlf_original01_price_roles_leave_inclusivity_and_risk_scope_open():
    source = (Path(__file__).parents[1] / "fixtures/shengxin_sources/01-20260924-104506.txt"
              ).read_bytes().decode("utf-8")
    rows = {row.start: row for row in literal_sentences(source)}
    assert dict(rows[589].expected) == {
        "levels.pressure.low_fen": 2730, "levels.pressure.high_fen": 2770,
    }
    assert dict(rows[654].expected) == {
        "levels.low_buy.low_fen": 2640, "levels.low_buy.high_fen": 2670,
    }
    assert dict(rows[717].expected) == {"levels.risk_line_fen": 2599}
    assert rows[746].scope == "RISK"
    assert json.loads(rows[746].constraint.semantics_json)["outcome"] == "DO_NOT_LOWER"
    no_chase = json.loads(rows[1243].constraint.semantics_json)
    assert no_chase["range_fen"] == [2730, 2770]
    assert no_chase["outcome"] == "DO_NOT_CHASE" and no_chase["include_low"] is None
    cancel = json.loads(rows[1292].constraint.semantics_json)
    assert rows[1292].scope == "BUY" and cancel["comparator"] == "LT"
    assert cancel["price_fen"] == 2599 and cancel["requires_rule_owner"]
    assert {891, 922}.isdisjoint(rows)


def test_original01_no_chase_alternative_order_is_unrecognized():
    line = "3. 如果直接反弹至**27.30—27.70**，**不追**；这是23日跌破后的反压区域。"
    assert any(row.constraint is not None for row in literal_sentences(line))
    changed = line.replace("**不追**", "**不追，除非立即买100股**")
    assert literal_sentences(changed) == ()


def test_crlf_original02_reports_an_independent_position_cap():
    original = Path(__file__).parents[1] / "fixtures/shengxin_sources/02-20260928-092555.txt"
    source = original.read_bytes().decode("utf-8")
    expected = (("position.max_qty", 300),)
    cap, = (row for row in literal_sentences(source) if row.expected == expected)
    assert source[cap.start:cap.end] == "最大计划300股**。"
    assert cap.paths_at(cap.start, cap.end) == ("position.max_qty",)
    assert cap.collection_sizes == ()


def test_crlf_original02_separates_price_roles_and_ordinary_confirmation():
    source = (Path(__file__).parents[1] / "fixtures/shengxin_sources/02-20260928-092555.txt"
              ).read_bytes().decode("utf-8")
    rows = {row.start: row for row in literal_sentences(source, draft=_suspension_draft())}
    assert dict(rows[503].expected) == {"levels.pressure.low_fen": 2640,
                                       "levels.pressure.high_fen": 2670}
    assert dict(rows[558].expected) == {"levels.low_buy": None}
    assert dict(rows[632].expected) == {"levels.risk_line_fen": 2599}
    first, second, exit = (rows[start] for start in (899, 934, 952))
    assert first.group_id == second.group_id == exit.group_id
    assert dict(first.expected) == {
        "levels.risk_line_fen": 2599, "levels.risk_comparison": "LT",
        "risk_branches[0].kind": "ORDINARY_TECHNICAL",
        "risk_branches[0].evidence_mode": "TWO_OFFICIAL_CLOSES",
    }
    assert first.paths_at(first.start, first.end) == (
        "levels.risk_comparison", "risk_branches[0].kind", "risk_branches[0].evidence_mode",
    )
    assert second.paths_at(second.start, second.end) == ("risk_branches[0].evidence_mode",)
    assert rows[929].constraint is not None and 962 not in rows


def test_crlf_original02_verifies_only_closed_document_and_reported_context():
    source = (Path(__file__).parents[1] / "fixtures/shengxin_sources/02-20260928-092555.txt"
              ).read_bytes().decode("utf-8")
    context = {r.start: r for r in literal_sentences(source) if r.context is not None}
    assert set(context) == {0, 24, 449, 467, 487, 685, 1000}
    assert all(not row.expected and not row.atoms for row in context.values())


def test_source_context_syntax_leaves_trading_suffixes_outside_the_registry():
    assert positive_context(":chatgpt-content-reference{index=\"2\"}") == "CITATION_MARKER"
    assert positive_context("**") == "MARKDOWN_EMPHASIS_MARKER"
    assert positive_context(":chatgpt-content-reference{index=\"2\"} 明天买入100股") is None
    assert positive_context("**明天买入100股") is None
    assert literal_sentences("## 4. 更新后的执行计划：明日买入100股") == ()
    assert literal_sentences("因此24日：\r\n\r\n**买入0股或加仓100股。") == ()


def test_crlf_original02_preserves_scoped_entry_constraints_as_distinct_obligations():
    file = Path(__file__).parents[1] / "fixtures/shengxin_sources/02-20260928-092555.txt"
    source = file.read_bytes().decode("utf-8")
    rules = {row.start: json.loads(row.constraint.semantics_json)
             for row in literal_sentences(source) if row.constraint is not None}
    assert set(rules) == {
        929, 1018, 1038, 1042, 1065, 1088, 1100, 1110, 1126, 1155, 1171,
        1196, 1209, 1215, 1225,
    }
    assert rules[929]["trigger"] == {"requires_existing_holdings": True,
        "event": "FIRST_OFFICIAL_DAILY_CLOSE_BELOW_RISK_LINE", "price_fen": 2599,
        "comparator": "LT"}
    assert rules[1042]["prior_low_buy_fen"] == [2640, 2670]
    assert rules[1100]["outcome"] == "RELIEF_ONLY_NO_IMMEDIATE_BUY"
    assert rules[1171]["outcome"] == "ASSESS_FIRST_LOT_ONLY" and rules[1171]["shares"] == 100
    assert rules[1171]["requires"] == [
        "RECLAIM_AND_HOLD_RANGE", "RETEST_HOLDS", "VOLUME_NOT_ABNORMAL",
    ]
    assert rules[1018]["price_fen"] == 2599 and rules[1018]["comparator"] is None
    assert rules[1038]["outcome"] == "REMAIN_FLAT_NO_ENTRY"
    assert rules[1225]["preserve_risk_line_fen"] == 2599
    assert rules[1225]["requires"] == ["NEW_LOW", "WAIT_FOR_NEW_BASE"]


def test_new_low_restriction_does_not_absorb_a_sell_or_risk_line_change():
    line = (
        "4. 如果后续继续创新低，则保持空仓，等待新的结构底形成；"
        "不把25.99风险线向下移动来制造买点。"
    )
    assert len(literal_sentences(line)) == 4
    assert literal_sentences(line.replace("则保持空仓", "则卖出100股")) == ()
    assert literal_sentences(line.replace("不把25.99", "把25.99")) == ()


def test_original02_recovery_phrase_cannot_lose_volume_or_grant_an_order():
    line = ("3. 如果进一步收回并站稳**26.40—26.70**，且出现回踩不破、成交不异常放大，"
            "再重新设置低吸区并评估第一笔**100股**。")
    assert len(literal_sentences(line)) == 3
    assert literal_sentences(line.replace("、成交不异常放大", "")) == ()
    assert literal_sentences(line.replace("评估第一笔", "买入第一笔")) == ()


@pytest.mark.parametrize("before,after", [
    ("仍未收回25.99", "仍未收回26.40"),
    ("停止加仓，", "继续加仓，"),
    ("才确认普通风险退出；", "才确认严重风险退出；"),
])
def test_ordinary_confirmation_rejects_a_changed_sequence(before, after):
    line = ("如果仍有持仓，24日属于**首次普通收盘跌破25.99**：按你原定规则，"
            "停止加仓，下一交易日收盘若仍未收回25.99，才确认普通风险退出；")
    draft = _suspension_draft()
    original = literal_sentences(line, draft=draft)
    assert len(original) == 4
    assert literal_sentences(line.replace(before, after), draft=draft) == ()


@pytest.mark.parametrize("line", [
    "假如**等待。**你目前**0股持仓，最大计划300股**。",
    "**等待。**你目前**0股持仓，最大计划300股才考虑买入**。",
    "**等待。**你目前**0股持仓，最大计划300股的解释另议**。",
])
def test_reported_position_cap_cannot_consume_an_unregistered_caveat(line):
    assert literal_sentences(line) == ()


def _mapping(draft, source):
    raw = literal_mapping(draft).model_dump(mode="json")
    canonical = server_source_clauses(source)
    assert len(canonical) == len(raw["clauses"])
    ids = {}
    for current, actual in zip(raw["clauses"], canonical, strict=True):
        ids[current["clause_id"]] = actual.clause_id
        current.update(actual.model_dump(mode="json", include={
            "clause_id", "start", "end", "excerpt",
        }))
    for binding in raw["bindings"]:
        binding["clause_ids"] = [ids[value] for value in binding["clause_ids"]]
    return DailyMapping.model_validate(raw)


def test_complete_literal_source_has_independently_proven_current_coverage():
    draft = literal_draft(complete=True)
    proof = assess_source_coverage(draft, literal_mapping(draft), SOURCE)
    assert proof.coverage_complete, proof.issues
    assert proof.authority_granted is False
    assert all(row.state in {"MAPPED", "CONTEXT_VERIFIED"} for row in proof.obligations)
    assert all(row.excerpt == SOURCE[row.start:row.end] for row in proof.obligations)


@pytest.mark.parametrize("path,value", [
    (("ordinary_rules", 0, "side"), "SELL"),
    (("ordinary_rules", 0, "quantity"), 200),
    (("ordinary_rules", 0, "condition", "type"), "ANY"),
    (("ordinary_rules", 0, "condition", "conditions", 0, "low_fen"), 970),
    (("ordinary_rules", 0, "condition", "conditions", 0, "include_high"), False),
    (("ordinary_rules", 0, "condition", "conditions", 1, "window_bars"), 6),
    (("ordinary_rules", 0, "condition", "conditions", 1, "minimum_ratio"), "1.6"),
    (("ordinary_rules", 1, "condition", "include_low"), False),
    (("alert_rules", 0, "condition", "price_fen"), 940),
])
def test_literal_source_rejects_internally_consistent_candidate_mutations(path, value):
    raw = literal_draft(complete=True).model_dump(mode="json")
    parent = raw
    for part in path[:-1]:
        parent = parent[part]
    parent[path[-1]] = value
    draft = UnifiedPlanDraft.model_validate(raw)
    proof = assess_source_coverage(draft, literal_mapping(draft), SOURCE)
    assert not proof.coverage_complete
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)


@pytest.mark.parametrize("before,after", [
    ("且该根", "或该根"),
    ("不低于前5根", "低于前5根"),
    ("包含两端边界时", "不包含两端边界时"),
    ("提醒买入100股。", "提醒买入100股且等待新的批准。"),
    ("发出风险提醒。", "发出风险提醒并卖出100股。"),
    ("未登记成交时持仓不变。", "未登记成交时持仓增加100股。"),
])
def test_complete_sentence_grammar_never_discards_changed_or_unknown_remainder(before, after):
    draft = literal_draft(complete=True)
    source = SOURCE.replace(before, after)
    proof = assess_source_coverage(draft, _mapping(draft, source), source)
    assert not proof.coverage_complete
    assert any(row.state in {"UNRESOLVED", "CONFLICT"} for row in proof.obligations)


def test_literal_source_does_not_supply_missing_human_activation_or_independent_event():
    draft = literal_draft(complete=False)
    proof = assess_source_coverage(draft, literal_mapping(draft), SOURCE)
    assert not proof.coverage_complete
    assert {issue.path for issue in proof.issues} >= {
        "activation", "ordinary_rules.0.independent_signal", "ordinary_rules.1.independent_signal",
    }


@pytest.mark.parametrize("extra", ["conjunct", "alert"])
def test_registered_supplements_cannot_invent_an_extra_source_rule_or_conjunct(extra):
    raw = literal_draft(complete=True).model_dump(mode="json")
    if extra == "conjunct":
        conditions = raw["ordinary_rules"][0]["condition"]["conditions"]
        conditions.append(copy.deepcopy(conditions[0]))
    else:
        rows = raw[extra + "_rules"]
        new = copy.deepcopy(rows[0])
        new["rule_id"] += "-invented"
        rows.append(new)
    draft = UnifiedPlanDraft.model_validate(raw)
    proof = assess_source_coverage(draft, literal_mapping(draft), SOURCE)
    assert not proof.coverage_complete
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)


@pytest.mark.parametrize("context", ["", "\n# Trade plan", "\n实际持仓100股。"])
def test_complete_literal_source_cannot_gain_an_additional_supplemented_ordinary_rule(context):
    draft = literal_draft(complete=True)
    source = SOURCE.replace(
        "当已完成5分钟K线收盘价处于10.80至11.00元之间，\n"
        "包含两端边界时，提醒卖出100股。\n", "") + context
    proof = assess_source_coverage(draft, reviewed_mapping(draft, source), source)
    assert not proof.coverage_complete
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)


@pytest.mark.parametrize("context", ["# Trade plan", "实际持仓100股。"])
def test_registered_context_cannot_cancel_literal_rule_cardinality(context):
    raw = literal_draft(complete=True).model_dump(mode="json")
    extra = copy.deepcopy(raw["alert_rules"][0])
    extra["rule_id"] += "-invented"
    raw["alert_rules"].append(extra)
    draft = UnifiedPlanDraft.model_validate(raw)
    source = SOURCE + "\n" + context
    proof = assess_source_coverage(draft, reviewed_mapping(draft, source), source)
    assert not proof.coverage_complete
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)


@pytest.mark.parametrize("context", ["# Trade plan", "实际持仓100股。"])
def test_registered_context_itself_remains_permitted_alongside_literal_rules(context):
    draft = literal_draft(complete=True)
    source = SOURCE + "\n" + context
    proof = assess_source_coverage(draft, reviewed_mapping(draft, source), source)
    assert proof.coverage_complete, proof.issues


@pytest.mark.parametrize("context", ["", "\n# Trade plan", "\n实际持仓100股。"])
def test_literal_risk_reminder_cannot_gain_supplemented_liquidation_permission(context):
    raw = literal_draft(complete=True).model_dump(mode="json")
    raw["risk_branches"] = [unified_payload()["risk_branches"][1]]
    raw["risk_branches"][0]["suspension_confirmation_policy"] = None
    draft = UnifiedPlanDraft.model_validate(raw)
    source = SOURCE + context
    proof = assess_source_coverage(draft, reviewed_mapping(draft, source), source)
    assert not proof.coverage_complete
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)


@pytest.mark.parametrize("terminated", [False, True])
def test_maximum_unrecognized_source_has_linear_scan_and_retains_unknown_text(terminated):
    tail = "；最大计划持仓300股。" if terminated else ""
    source = "未知" * ((150_000 - len(tail)) // 2) + tail
    started = perf_counter()
    rows = literal_sentences(source)
    elapsed = perf_counter() - started
    assert elapsed < 2, elapsed
    if terminated:
        assert len(rows) == 1
        assert source[rows[0].start:rows[0].end] == "最大计划持仓300股。"
        assert rows[0].start > 149_000
        assert rows[0].collection_sizes == ()
    else:
        assert rows == ()
