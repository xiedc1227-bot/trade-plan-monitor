"""Compare section 5.2 to the existing v14 extractor and live condition semantics."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest
from test_proposal import answer, sample_inputs
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate

from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.research import render
from trade_plan_monitor.research.render import render_proposal
from trade_plan_monitor.research.validation import RESEARCH_NOTES, consistent_note


def test_section_a_exact_text_and_same_local_proof_as_original_extraction():
    report, position, candidates = sample_inputs()
    choices = answer(candidates[::-1])
    result = render_proposal(report, position, candidates, choices)
    assert result["sectionA"] == SOURCE
    assert result["importable"] and not result["issues"]
    assert len(result["sectionB"].splitlines()) <= 5
    for value in ("13.21元", "Tushare", choices["researchNote"]):
        assert value in result["sectionB"] and value not in result["sectionA"]
    assert result["rules"] == [{"number": i, **c} for i, c in enumerate(candidates, 1)]
    proof = close_plan_proof(result["sectionA"])
    assert proof.position.quantities() == {
        "current_qty": 900,
        "core_qty": 700,
        "tactical_qty": 200,
        "max_qty": 1800,
    }
    assert proof.values["risk_branches[0].condition.reference.value"] == "1125"
    assert proof.values["alert_rules[0].condition.reference.value"] == "1230"
    key = "alert_rules[1].condition.conditions"
    assert proof.values[key + "[0].reference.value"] == "1588"
    assert proof.values[key + "[1].window"] == 5
    assert proof.values[key + "[1].ratio"] == "1.5"


def _series(close, volume):
    # Five preceding volumes average 1000. The latest volume is not part of that mean.
    bars = []
    days = tuple(
        map(
            date.fromisoformat,
            ("2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-11-02"),
        )
    )
    for i, day in enumerate(days):
        at = datetime.combine(day, time(16), SHANGHAI)
        price = Decimal(close if day == days[-1] else 1300)
        bars.append(
            CertifiedDailyBar(
                bar_id=f"bar-{i}",
                symbol="001234.SZ",
                trade_date=day,
                open=price,
                high=price,
                low=price,
                close=price,
                volume_shares=(800, 900, 1000, 1100, 1200, volume)[i],
                official=True,
                provider="synthetic",
                available_at=at,
                received_at=at,
                basis_id="same-basis",
                adjustment_as_of=days[-1],
            )
        )
    return DailySeries(
        symbol="001234.SZ",
        bars=tuple(bars),
        basis_id="same-basis",
        adjustment_as_of=days[-1],
        provider="synthetic",
        quote_comparable=True,
        session_dates=days,
        suspended_dates=(),
        cutoff=bars[-1].available_at,
    )


def test_v14_round_trip_and_actual_runtime_thresholds():
    report, position, candidates = sample_inputs()
    result = render_proposal(report, position, candidates, answer(candidates))
    extracted = simulate(candidate(), source=result["sectionA"])
    assert extracted.status == PlanExtractionStatus.SUCCEEDED
    plan = extracted.draft.to_executable()
    (severe,) = plan.risk_branches
    lower, upper = plan.alert_rules
    assert severe.target_core_qty == severe.target_tactical_qty == 0
    assert not plan.ordinary_rules
    for rule, price, volume, expected in (
        (severe, 1125, 1000, "UNSATISFIED"),
        (severe, 1124, 1000, "SATISFIED"),
        (lower, 1230, 1000, "UNSATISFIED"),
        (lower, 1229, 1000, "SATISFIED"),
        (upper, 1588, 1500, "UNSATISFIED"),
        (upper, 1589, 1499, "UNSATISFIED"),
        (upper, 1589, 1500, "SATISFIED"),
    ):
        evidence = evaluate_unified_condition(rule.condition, _series(price, volume))
        assert evidence.outcome == expected


def test_subset_uses_only_confirmed_rule_numbers_and_no_old_price():
    report, position, candidates = sample_inputs()
    result = render_proposal(report, position, candidates, answer(candidates[-1:]))
    assert result["importable"] and len(result["rules"]) == 1
    assert "规则1（提醒）：收盘价＞15.88元" in result["sectionA"]
    assert "11.25" not in result["sectionA"] and "12.30" not in result["sectionA"]
    assert "2 条未采用" in result["sectionB"]


@pytest.mark.parametrize("available", [True, False])
def test_no_selection_or_evidence_has_no_importable_source(available):
    report, position, candidates = sample_inputs()
    result = render_proposal(report, position, candidates if available else [], answer([]))
    assert not result["importable"] and not result["rules"]
    assert result["sectionA"] == "暂不提供可导入正文。"
    assert result["issues"][0] in result["sectionB"]


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": "非法\n规则"},
        {"name": "买入股份"},
        {"name": "非公司名" * 5},
        {"board": "创业板"},
        {"board": "沪市主板"},
        {"symbol": "001235.SZ"},
    ],
)
def test_missing_or_unsafe_identity_blocks_import(change):
    report, position, candidates = sample_inputs()
    report["snapshot"]["identity"].update(change)
    result = render_proposal(report, position, candidates, answer(candidates))
    assert not result["importable"] and result["issues"]
    assert result["sectionA"] == "暂不提供可导入正文。"


@pytest.mark.parametrize(
    ("before", "after", "number"),
    [("12.30", "12.31", 2), ("前5日", "前6日", 3), ("×1.5", "×1.4", 3), ("＜12", "＞12", 2)],
)
def test_correctly_formatted_but_changed_rule_blocks_import(monkeypatch, before, after, number):
    report, position, candidates = sample_inputs()
    original = render._rule_text
    monkeypatch.setattr(render, "_rule_text", lambda rule: original(rule).replace(before, after))
    result = render_proposal(report, position, candidates, answer(candidates))
    assert not result["importable"] and f"规则{number}" in result["issues"][0]


def test_render_revalidates_references_and_quantity_before_generating_text():
    report, position, candidates = sample_inputs()
    with pytest.raises(ValueError):
        render_proposal(report, position, candidates[1:], answer(candidates))
    with pytest.raises(ValueError):
        render_proposal(report, {**position, "maxQty": 600}, candidates, answer(candidates))
    candidates[0]["quantity"] = 200
    with pytest.raises(ValueError):
        render_proposal(report, position, candidates, answer(candidates))


def test_malformed_clause_names_the_affected_rule_and_disables_transfer(monkeypatch):
    report, position, candidates = sample_inputs()
    original = render._rule_text
    monkeypatch.setattr(
        render, "_rule_text", lambda r: original(r).replace("仅执行日有效，不顺延", "顺延")
    )
    result = render_proposal(report, position, candidates, answer(candidates))
    assert not result["importable"] and "规则1" in result["issues"][0]
    assert "顺延" not in result["sectionA"]


def test_known_zero_can_import_an_observation_without_an_exit():
    report, position, candidates = sample_inputs()
    position.update(currentQty=0, coreQty=0, tacticalQty=0, costFen=None)
    result = render_proposal(report, position, candidates[1:], answer(candidates[1:]))
    assert result["importable"] and "卖出" not in result["sectionA"]
    assert "持仓成本：无" in result["sectionB"]
    assert close_plan_proof(result["sectionA"]).position.current_qty == 0


_SCOPED = ("仅演示严重风险与观察提醒", "仅保留观察提醒", "依据不足，暂不选择")
# Selection → the only scoped note that truthfully describes it (None: none does).
_SELECTIONS = {
    "empty": (slice(0, 0), "依据不足，暂不选择"),
    "reminders": (slice(1, 3), "仅保留观察提醒"),
    "exit": (slice(0, 1), None),
    "mixed": (slice(0, 3), "仅演示严重风险与观察提醒"),
}


@pytest.mark.parametrize("note", RESEARCH_NOTES)
@pytest.mark.parametrize("selection", list(_SELECTIONS))
def test_section_b_note_never_contradicts_the_selected_actions(note, selection):
    report, position, candidates = sample_inputs()
    part, truthful = _SELECTIONS[selection]
    choices = {**answer(candidates[part]), "researchNote": note}
    result = render_proposal(report, position, candidates, choices)
    first = result["sectionB"].splitlines()[1]
    purposes = {rule["purpose"] for rule in result["rules"]}
    expected = (truthful or "仅供人工核对") if note in _SCOPED else note
    assert result["importable"] == bool(purposes)
    assert first.startswith(f"1. {expected}。" if expected else "1. ")
    if not expected:
        assert first[3:4] in ("规", "未")
    for scoped in _SCOPED:
        assert (scoped in first) == (scoped == expected)
    # B describes exactly the rules A carries.
    assert ("严重风险退出" in first) == ("SEVERE_EXIT" in purposes)
    assert ("提醒" in first.replace("观察提醒", "")) == ("REMINDER" in purposes)
    assert ("（严重风险）" in result["sectionA"]) == ("SEVERE_EXIT" in purposes)
    assert ("（提醒）" in result["sectionA"]) == ("REMINDER" in purposes)
    if "SEVERE_EXIT" in purposes:
        assert "仅保留观察提醒" not in result["sectionB"]
    if purposes:
        assert "依据不足，暂不选择" not in result["sectionB"]


def test_reported_reminder_only_note_with_a_severe_exit_is_not_rendered():
    report, position, candidates = sample_inputs()
    choices = {**answer(candidates), "researchNote": "仅保留观察提醒"}
    result = render_proposal(report, position, candidates, choices)
    first = result["sectionB"].splitlines()[1]
    assert result["importable"]
    assert first.startswith("1. 仅演示严重风险与观察提醒。规则1为严重风险退出")
    assert "仅保留观察提醒" not in result["sectionB"]


@pytest.mark.parametrize(
    ("purposes", "note", "expected"),
    [
        ((), "仅保留观察提醒", "依据不足，暂不选择"),
        (("REMINDER",), "仅演示严重风险与观察提醒", "仅保留观察提醒"),
        (("SEVERE_EXIT",), "仅保留观察提醒", "仅供人工核对"),
        (("SEVERE_EXIT",), "依据不足，暂不选择", "仅供人工核对"),
        (("SEVERE_EXIT", "REMINDER"), "仅保留观察提醒", "仅演示严重风险与观察提醒"),
        (("SEVERE_EXIT", "REMINDER"), "依据不足，暂不选择", "仅演示严重风险与观察提醒"),
        (("SEVERE_EXIT", "REMINDER"), "仅演示严重风险与观察提醒", "仅演示严重风险与观察提醒"),
        (("SEVERE_EXIT",), "", ""),
        (("REMINDER",), "仅供人工核对", "仅供人工核对"),
    ],
)
def test_consistent_note_matches_actual_selection(purposes, note, expected):
    assert consistent_note(note, [{"purpose": p} for p in purposes]) == expected


def test_consistent_note_rejects_notes_outside_the_whitelist():
    with pytest.raises(ValueError):
        consistent_note("仅保留观察提醒。", [{"purpose": "REMINDER"}])
