"""Finite source evidence binds the actual rule and never supplies order authority."""

import json
from pathlib import Path

import pytest
from tests.unit.test_plan_buy_suspension_contract import suspension_payload

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailyMapping,
    DailySupplement,
    daily_source_clauses,
)
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_literal_sentences import literal_sentences
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft
from trade_plan_monitor.state.source_coverage_authority import validate_source_bound_clarifications

ORIGINAL = Path(__file__).parents[1] / "fixtures/shengxin_sources"

RECLAIM = (
    "- 若价格仍在 31.10至31.60元之间波动，暂缓买入。"
    "须确认完整日K线企稳，包括长下影线、止跌阳线或连续两日收盘不再降低，"
    "且成交量不得异常放大。\n"
    "- 若前述企稳成立，且日线收盘高于31.60元，"
    "下一交易日方可评估首笔200股。"
)
RISK = (
    "若尚有持仓，首次日线收盘低于31.20元触发普通风险："
    "暂停新增仓位，下一交易日收盘如仍低于31.20元，方可确认普通风险退出。"
)
FORWARD_WITHDRAWAL = "若日线收盘低于31.20元，则维持空仓，撤销原低吸计划。"


def _draft():
    return BuySuspensionPlanDraft.model_validate(suspension_payload())


def _owned_paths(source, draft=None):
    return {path for row in literal_sentences(source, draft=draft)
            for path in row.paths_at(row.start, row.end)}


def _constraints(source):
    return [json.loads(row.constraint.semantics_json) for row in literal_sentences(source)
            if row.constraint is not None]


def test_retired_reclaim_paraphrase_does_not_bind_the_matching_buy():
    draft = _draft()
    owner = draft.ordinary_rules[0].model_copy(update={"quantity": 200, "zone": None})
    sale = owner.model_copy(update={"side": "SELL", "rule_id": "sale"})
    draft = draft.model_copy(update={"ordinary_rules": (sale, owner)})
    assert not _owned_paths(RECLAIM, draft)
    assert not _constraints(RECLAIM)


def test_retired_original_reclaim_does_not_grant_rule_paths():
    source = (ORIGINAL / "01-20260924-104506.txt").read_bytes().decode("utf-8")
    draft = _draft()
    first = draft.ordinary_rules[0]
    second = first.model_copy(update={"rule_id": "second"})
    ambiguous = draft.model_copy(update={"ordinary_rules": (first, second)})
    for candidate in (None, draft, ambiguous):
        paths = _owned_paths(source, candidate)
        assert not any(path.startswith("ordinary_rules[") for path in paths)


def test_retired_source_bound_reclaim_does_not_remove_generic_reviewed_fact_supplements():
    values = {
        "supplement_id": "reviewed-volume",
        "candidate_content_hash": "0" * 64,
        "path": "ordinary_rules[0].condition.conditions[1].evidence_requirement",
        "value": "The criterion still requires independent human review.",
        "reason": "A generic draft supplement.",
    }
    assert DailySupplement(**values).source_hash is None
    with pytest.raises(ValueError, match="source-bound clarification needs a supported"):
        DailySupplement(**values, source_hash="1" * 64, obligation_id="2" * 64)


def test_two_close_risk_sequence_binds_nonzero_branch_and_rejects_ambiguity():
    draft = _draft()
    ordinary, severe = draft.risk_branches
    reordered = draft.model_copy(update={"risk_branches": (severe, ordinary)})
    assert "risk_branches[1].evidence_mode" in _owned_paths(RISK, reordered)
    source = (ORIGINAL / "02-20260928-092555.txt").read_bytes().decode("utf-8")
    duplicated = draft.model_copy(update={"risk_branches": (ordinary, ordinary)})
    for candidate in (None, duplicated):
        paths = _owned_paths(source, candidate)
        assert not any(path.startswith("risk_branches[") for path in paths)


def test_positive_fragments_do_not_grant_a_reclaim_or_a_risk_exit():
    draft = _draft()
    owner = draft.ordinary_rules[0].model_copy(update={"quantity": 200, "zone": None})
    draft = draft.model_copy(update={"ordinary_rules": (owner,)})
    for source in (
        RECLAIM.replace("且成交量不得异常放大。", ""),
        RECLAIM.replace("高于31.60", "高于31.20"),
        RECLAIM.replace("且日线收盘", "或者日线收盘"),
        RECLAIM.replace("方可评估首笔", "直接买入首笔"),
        RISK.replace("仍低于31.20元", "仍低于31.10元"),
        RISK.replace("方可确认普通风险退出", "立即清仓"),
    ):
        assert not _owned_paths(source, draft)


@pytest.mark.parametrize(("source", "treatment", "count"), [
    ("若收盘重新站稳31.20元，只说明风险减轻，仍须等待；"
     "还需新的企稳结构和量价确认。", "BUY_RECOVERY_OBSERVATION", 4),
    ("若再次出现新低，保持空仓，等待新的底部结构；"
     "不得下移31.20元风险线来制造入场点。", "NEW_LOW_REMAIN_FLAT", 4),
])
def test_separate_phrasings_keep_restrictions_non_authorizing(source, treatment, count):
    assert [item["treatment"] for item in _constraints(source)] == [treatment] * count
    assert not _owned_paths(source, _draft())


def test_reported_zero_trading_does_not_cover_an_executable_suffix():
    source = "当日结果：实际买入0股。"
    rows = literal_sentences(source)
    assert len(rows) == 1 and rows[0].context == "DATED_ZERO_BUY_REPORT"
    assert not rows[0].expected and not rows[0].atoms
    assert literal_sentences(source + "明日立即买入100股。") == ()


def test_price_roles_and_reported_position_limit_are_independent_of_report_layout():
    source = (
        "| 价位 | 价格 | 说明 |\n"
        "| --- | ---: | --- |\n"
        "| 反压区 | 31.10至31.60元 |\n"
        "| 低吸区 | 未设定 |\n"
        "| 风险线 | 30.80元 | 不得下移 |\n"
        "当前账户为空仓，持仓上限450股。"
    )
    rows = literal_sentences(source)
    expected = {key: value for row in rows for key, value in row.expected}
    assert expected == {"levels.pressure.low_fen": 3110, "levels.pressure.high_fen": 3160,
                        "levels.low_buy": None, "levels.risk_line_fen": 3080,
                        "position.max_qty": 450}
    assert any(row.context == "OBSERVATION_TABLE_FRAME" for row in rows)
    assert any(json.loads(row.constraint.semantics_json)["treatment"] == "PRESERVE_RISK_LINE"
               for row in rows if row.constraint is not None)


def test_historical_prior_buy_cancellation_does_not_prove_forward_withdrawal():
    source = "6月8日首次日线收盘低于31.20元核心风险线，原30.70到31.00元买入计划撤销。"
    constraints = _constraints(source)
    assert len(constraints) == 1
    assert constraints[0]["treatment"] == "CANCEL_PRIOR_LOW_BUY"
    assert constraints[0]["prior_low_buy_fen"] == [3070, 3100]
    assert not _owned_paths(source, _draft())


@pytest.mark.parametrize("source", [
    FORWARD_WITHDRAWAL.replace("低于", "不高于"),
    FORWARD_WITHDRAWAL.replace("，撤销原低吸计划。", "。"),
    FORWARD_WITHDRAWAL.replace("则维持空仓，", ""),
    FORWARD_WITHDRAWAL + "随后立即买入100股。",
], ids=["non-strict", "missing-cancellation", "missing-flat", "executable-suffix"])
def test_forward_withdrawal_needs_the_complete_strict_close_statement(source):
    complete = _constraints(FORWARD_WITHDRAWAL)
    assert [item["treatment"] for item in complete] == ["LEFT_SIDE_BUY_CANCELLATION"] * 3
    assert not _constraints(source)
    assert not _owned_paths(source, _draft())


@pytest.mark.parametrize("invalid", ["source-hash", "rule-owner", "background"])
def test_forward_withdrawal_approval_requires_its_exact_source_and_buy_owner(invalid):
    value = {"trade_date": "2026-09-24", "price_fen": 3120}
    payload = suspension_payload()
    buy = {**payload["ordinary_rules"][0], "official_close_revocation": value}
    sell = {**payload["ordinary_rules"][0], "side": "SELL", "rule_id": "unrelated-sell",
            "zone": None}
    payload.update(ordinary_rules=[sell, buy], buy_suspension=None)
    draft = BuySuspensionPlanDraft.model_validate(payload)
    owner_path = "ordinary_rules[1].official_close_revocation"
    content_hash = daily_draft_content_sha256(draft)

    def source_proof(text):
        mapping = DailyMapping(
            mapping_version="daily-mapping-v1", candidate_content_hash=content_hash,
            clauses=daily_source_clauses(text), bindings=(), supplements=(),
        )
        assessment = assess_source_coverage(draft, mapping, text, origin="HUMAN")
        parts = [
            row for row in assessment.obligations if row.semantics_json is not None
            and json.loads(row.semantics_json).get("treatment") == "LEFT_SIDE_BUY_CANCELLATION"
        ]
        assert len(parts) == 3 and all(row.state == "UNRESOLVED" for row in parts)
        return mapping, assessment.source_hash, parts[0].obligation_id

    def bind(mapping, supplement):
        binding = DailyFieldBinding(path=supplement.path, value=supplement.value,
            origin="HUMAN_SUPPLEMENT", unit="JSON", clause_ids=(),
            supplement_id=supplement.supplement_id)
        return mapping.model_copy(update={"bindings": (binding,), "supplements": (supplement,)})

    source = "A. 执行计划\n" + FORWARD_WITHDRAWAL
    mapping, source_hash, obligation_id = source_proof(source)
    approval = DailySupplement(
        supplement_id="reviewed-withdrawal", candidate_content_hash=content_hash,
        path=owner_path, value=value, reason="Exact source and BUY owner reviewed.",
        source_hash=source_hash, obligation_id=obligation_id,
    )
    validate_source_bound_clarifications(draft, (approval,), source)
    covered = assess_source_coverage(draft, bind(mapping, approval), source, origin="HUMAN")
    linked = [row for row in covered.obligations if owner_path in row.paths]
    assert len(linked) == 3
    assert all(row.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT" for row in linked)

    if invalid == "source-hash":
        approval = approval.model_copy(update={"source_hash": "0" * 64})
    elif invalid == "rule-owner":
        approval = approval.model_copy(
            update={"path": "ordinary_rules[0].official_close_revocation"},
        )
    else:
        source = "A. 执行计划\nB. 背景说明\n" + FORWARD_WITHDRAWAL
        mapping, source_hash, obligation_id = source_proof(source)
        approval = approval.model_copy(update={"source_hash": source_hash,
                                              "obligation_id": obligation_id})

    error = "official close revocation differs from its source or rule"
    with pytest.raises(ValueError, match=error):
        validate_source_bound_clarifications(draft, (approval,), source)
    blocked = assess_source_coverage(draft, bind(mapping, approval), source, origin="HUMAN")
    assert blocked.status == "BLOCKED" and not blocked.authority_granted
    assert not any(owner_path in row.paths and row.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT"
                   for row in blocked.obligations)


def test_risk_line_restraint_requires_explicit_downward_direction():
    source = (
        "若再次出现新低，保持空仓，等待新的底部结构；"
        "不把31.20元风险线来制造入场点。"
    )
    assert not _constraints(source)


@pytest.mark.parametrize(("location", "risk_price", "state"), [
    ("A. 执行计划", 3120, "MAPPED"),
    ("B. 背景说明", 3120, "CONFLICT"),
    ("A. 执行计划", 3121, "CONFLICT"),
])
def test_coverage_binds_two_close_risk_to_actual_branch_only(location, risk_price, state):
    payload = suspension_payload()
    payload["levels"].update(risk_line_fen=risk_price, risk_comparison="LT")
    payload["risk_branches"] = list(reversed(payload["risk_branches"]))
    draft = BuySuspensionPlanDraft.model_validate(payload)
    source = location + "\n" + RISK
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )
    assessment = assess_source_coverage(draft, mapping, source, origin="HUMAN")
    risk_mode = "risk_branches[1].evidence_mode"
    risk_rows = [row for row in assessment.obligations if risk_mode in row.paths]
    assert len(risk_rows) == 3 and all(row.state == state for row in risk_rows)
    assert all(not any(path.startswith("risk_branches[0]") for path in row.paths)
               for row in assessment.obligations)
    treatment = "STOP_ADDING_ON_FIRST_RISK_CLOSE"
    stop, = (row for row in assessment.obligations if row.semantics_json is not None
             and json.loads(row.semantics_json).get("treatment") == treatment)
    assert stop.state == "UNRESOLVED" and not stop.paths
    assert assessment.status == "BLOCKED" and not assessment.authority_granted
