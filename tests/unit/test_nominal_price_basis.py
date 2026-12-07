"""Use only whole-plan dates from the exact reviewed source for nominal prices."""

from datetime import UTC, datetime

import pytest

from trade_plan_monitor.decision import nominal_price_basis as nominal
from trade_plan_monitor.market_data.sessions import SHANGHAI


@pytest.mark.parametrize(("source", "basis_date", "origin"), [
    ("编制日期：2026年10月8日\nA1 自 2026-10-09 起监控。", "2026-10-08", "SOURCE_WRITTEN_DATE"),
    (
        "编制日期：2026-10-08\n本计划自2026年10月9日起生效。",
        "2026-10-09",
        "SOURCE_EFFECTIVE_DATE",
    ),
    ("**Plan effective date:** 2026-10-09", "2026-10-09", "SOURCE_EFFECTIVE_DATE"),
    (
        "# 粤桂交易计划\n报告日期：2026-10-08\n"
        "## 附录：历史报告\n报告日期：2026-10-07\n计划生效日期：2026-10-09",
        "2026-10-08",
        "SOURCE_WRITTEN_DATE",
    ),
    (
        "# 粤桂交易计划\n## A1 条件\n生效日：2026-10-09\n"
        "B. 背景说明\n报告日期：2026-10-08",
        "2026-10-10",
        "REVIEW_CONFIRMED_AT",
    ),
    *(
        (f"# 粤桂交易计划\n{heading}\n生效日：2026-10-09", "2026-10-10", "REVIEW_CONFIRMED_AT")
        for heading in ("A1 条件", "A2 买入", "一、首仓规则")
    ),
    *(
        (f"{heading}\n生效日：2026-10-09", "2026-10-10", "REVIEW_CONFIRMED_AT")
        for heading in (
            "## A1 条件", "# A2 买入", "## 一、首仓规则", "## 交易规则",
            "A1条件", "# （一）首仓",
        )
    ),
    (
        "## 粤桂交易计划\n报告日期：2026-10-08",
        "2026-10-08",
        "SOURCE_WRITTEN_DATE",
    ),
    (
        "# 粤桂交易计划\n背景说明：这是历史分析。\n报告日期：2026-10-05\n"
        "A. 执行计划\n生效日期：2026-10-09\n"
        "B. 背景说明\n计划生效日期：2026-10-07",
        "2026-10-09",
        "SOURCE_EFFECTIVE_DATE",
    ),
    (
        "## A. 执行计划\n计划生效日：2026-10-09\n"
        "## B. 原始研究报告\n计划生效日：2026-10-10",
        "2026-10-09",
        "SOURCE_EFFECTIVE_DATE",
    ),
    (
        "# 背景说明\n报告日期：2026-10-05\n"
        "# 三、A：精简提取正文\n生效日期：2026-10-09\n"
        "# 四、B：按需人工研究附件\n计划生效日期：2026-10-07",
        "2026-10-09",
        "SOURCE_EFFECTIVE_DATE",
    ),
    (
        "# 粤桂交易计划\n## 交易条件\n报告日期：2026-10-08\n计划生效日：2026-10-09",
        "2026-10-09",
        "SOURCE_EFFECTIVE_DATE",
    ),
    (
        'ordinary_rules[0].condition.start_date = "2026-10-08"\n'
        'ordinary_rules[0].condition.volume_reference_date = "2026-10-09"',
        "2026-10-10",
        "REVIEW_CONFIRMED_AT",
    ),
    (
        "计划生效日期：2026-10-07\n计划生效日期：2026-10-09",
        "2026-10-10",
        "REVIEW_CONFIRMED_AT",
    ),
    ("编制日期：2026-02-30", "2026-10-10", "REVIEW_CONFIRMED_AT"),
])
def test_nominal_price_basis_uses_explicit_unambiguous_source_or_shanghai_review_day(
    source, basis_date, origin
):
    proof = {"blocker": None, "corporate_action_dates": [
        "2026-10-07", "2026-10-08", "2026-10-09", "2026-10-10", "2026-10-11",
    ]}
    evidence = nominal.build_nominal_price_basis_evidence(
        proof,
        plan_activation=None,
        source_text=source,
        source_hash="a" * 64,
        review_id="exact-review",
        review_confirmed_at=datetime(2026, 10, 9, 16, 0, tzinfo=UTC),
        evaluated_at=datetime(2026, 10, 12, 16, 0, tzinfo=SHANGHAI),
    )
    assert evidence["basis_date"] == basis_date
    assert evidence["basis_origin"] == origin
    assert evidence["corporate_action_dates"] == [
        day for day in proof["corporate_action_dates"] if day > basis_date
    ]
    assert evidence["source_hash"] == "a" * 64
    assert evidence["review_id"] == "exact-review"
    assert evidence["review_confirmed_at"] == "2026-10-10T00:00:00+08:00"
    if origin == "REVIEW_CONFIRMED_AT":
        assert evidence["source_span"] is None
    else:
        start, end = evidence["source_span"]
        declaration = source[start:end]
        assert "\n" not in declaration and ("日期" in declaration or "生效" in declaration
                                             or "effective date" in declaration)
