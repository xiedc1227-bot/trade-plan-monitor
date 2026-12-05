"""Schema10 report treatments are independent of the selected AI-adoption policy."""

import json

import pytest
from tests.unit.test_market_exception_contract import exception_payload
from tests.unit.test_market_linkage_contract import linked_payload
from tests.unit.test_p2_policy_contract import p2_payload
from tests.unit.test_p3_policy_contract import p3_payload
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_source_change_attacks import _two_rule_parent
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.ai.daily_review import DailyMapping, daily_source_clauses
from trade_plan_monitor.ai.source_controls import parse_source_controls
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_literal_sentences import literal_sentences
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.market_linkage_validation import (
    MarketExceptionPlanDraft,
    MarketLinkedPlanDraft,
    P2PlanDraft,
    P3PlanDraft,
)
from trade_plan_monitor.domain.unified_plan_validation import (
    BuySuspensionPlanDraft,
    UnifiedPlanDraft,
)

REPORT = (
    '## 2. 三个位置更新\n**\n:chatgpt-content-reference{index="7"}\n'
    "3. 如果直接反弹至**32.30—32.70**，**不追**；这是24日跌破后的反压区域。"
)


def report_review(draft, version):
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(REPORT),
        bindings=(),
        supplements=(),
    )
    return assess_source_coverage(draft, mapping, REPORT, rules_version=version)


@pytest.mark.parametrize("version", ["source-coverage-rules-v1", "source-coverage-rules-v2"])
@pytest.mark.parametrize(
    "model,payload",
    [
        (UnifiedPlanDraft, unified_payload),
        (MarketLinkedPlanDraft, linked_payload),
        (MarketExceptionPlanDraft, exception_payload),
        (P2PlanDraft, p2_payload),
        (P3PlanDraft, p3_payload),
    ],
    ids=("schema5", "schema6", "schema7", "schema8", "schema9"),
)
def test_ordinary_source_never_gains_schema10_report_coverage(model, payload, version):
    draft = model.model_validate(payload() | {"risk_branches": []})
    review = report_review(draft, version)
    assert review.status == "BLOCKED" and not review.authority_granted
    assert {"## 2. 三个位置更新", "**", "**不追**；"} <= {row.excerpt for row in review.obligations}
    assert all(
        row.state == "UNRESOLVED" and row.semantics_json is None for row in review.obligations
    )


@pytest.mark.parametrize("version", ["source-coverage-rules-v1", "source-coverage-rules-v2"])
def test_schema10_accepts_formatting_and_preserves_the_no_chase_obligation(version):
    review = report_review(BuySuspensionPlanDraft.model_validate(suspension_payload()), version)
    assert review.status == "BLOCKED" and not review.authority_granted
    by_text = {row.excerpt: row for row in review.obligations}
    for markup, treatment in (
        ("## 2. 三个位置更新", "REPORT_SECTION_HEADING"),
        ("**", "MARKDOWN_EMPHASIS_MARKER"),
        (':chatgpt-content-reference{index="7"}', "CITATION_MARKER"),
    ):
        row = by_text[markup]
        assert row.state == "CONTEXT_VERIFIED"
        assert json.loads(row.semantics_json)["treatment"] == treatment
    no_chase = by_text["**不追**；"]
    assert no_chase.state == "UNRESOLVED" and no_chase.scope == "BUY"
    meaning = json.loads(no_chase.semantics_json)
    assert meaning["treatment"] == "PRESSURE_NO_CHASE"
    assert meaning["outcome"] == "DO_NOT_CHASE" and meaning["range_fen"] == [3230, 3270]
    assert any(
        issue.code == "SOURCE_COVERAGE_REQUIRED" and issue.start == no_chase.start
        for issue in review.issues
    )


@pytest.mark.parametrize("marker", ["**", ':chatgpt-content-reference{index="7"}'])
def test_report_markup_cannot_delimit_a_predecessor_control(marker):
    source = marker + "\n取消原来的买入规则。"
    base, parent = _two_rule_parent()
    parsed = parse_source_controls(source, base, parent)
    assert parsed.controls == ()
    assert [span.excerpt for span in parsed.unresolved] == [source]
    assert not parsed.authority_granted


@pytest.mark.parametrize("changed", [
    "3. 如果直接反弹至**32.70—32.30**，**不追**；这是24日跌破后的反压区域。",
    "3. 如果直接反弹至**32.30—32.70**，**不追，除非立即买100股**；这是24日跌破后的反压区域。",
])
def test_changed_range_or_instruction_cannot_inherit_no_chase(changed):
    assert literal_sentences(changed) == ()
