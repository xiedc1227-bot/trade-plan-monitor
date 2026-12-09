from pathlib import Path

import pytest
from tests.unit.test_plan_buy_suspension_contract import suspension_payload

from trade_plan_monitor.ai.daily_review import DailyMapping, daily_source_clauses
from trade_plan_monitor.ai.source_carried_levels import carried_report_context
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_report_context import (
    benchmark_report_context,
    dated_report_context,
)
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft

SOURCE = (
    Path(__file__).parents[1] / "fixtures/shengxin_sources/01-20260924-104506.txt"
).read_bytes().decode("utf-8")

RECAP_HEADING = "1. 8月13日复盘"
RECAP_QUOTE = (
    "8月13日示例股份 20.50开、20.88高、20.34低、20.48收，+0.34%，成交2156万股。"
    "盘中已经突破原来的20.55–20.75压力区，但最终重新收回20.75下方，也没有突破20.95趋势确认线。"
)
RECAP_SOURCE = (
    "示例股份（000692）交易计划更新\n\n"
    "基准：2026-08-13收盘｜现持100股｜原成本20.18元｜最大300股\n\n"
    f"{RECAP_HEADING}\n\n{RECAP_QUOTE}\ncn.investing.com\n\n"
    "你在 20.41元卖出100股。\n\n"
    "东方财富IND001页面目前仍无法稳定返回8月13日具体收盘数据，"
    "因此继续按你的规则：不虚构板块涨跌、不拿其他电池指数替代。\n\n"
    "次日继续等待。\n\n"
    "2. 当前结论：等待\n\n"
    "7. 8月14日执行规则\n\n等待回踩。\n"
)
RECAP_SPANS = {(73, 111), (111, 118), (118, 127)}
RECAP_PRICE_ASSESSMENTS = {(127, 151), (151, 166), (166, 182)}
MARKET = "DATED_REPORT_MARKET_OBSERVATION"
ASSESSMENT = "DATED_REPORT_REPORTED_ASSESSMENT"
ACCOUNT = "DATED_REPORT_ACCOUNT_ASSERTION"
RECAP_BENCHMARK_FRAGMENTS = (
    "8月13日深证成指最终 -0.87%至14289.44点，",
    "全市场超过4300只股票下跌；",
    "示例股份反而收涨0.34%，",
)
RECAP_BENCHMARK = "".join(RECAP_BENCHMARK_FRAGMENTS) + "所以当天个股相对宽基明显偏强。"
RECAP_WITH_BENCHMARK = RECAP_SOURCE.replace(
    "东方财富IND001页面", f"{RECAP_BENCHMARK}\n东方财富网\n+1\n\n东方财富IND001页面",
)
RECAP_ACCOUNT_REPORT = (
    "你在 20.41元卖出100股，我认为这笔操作符合计划，可以接受。"
    "卖价并不漂亮——当天最高到了20.88——但我们事前制定的条件本来就是“压力区反复不能站稳则减机动仓”，"
    "而不是追求卖在最高点。更重要的是，目前仍保留100股底仓，没有因为一次减仓失去上涨参与权。"
)
RECAP_WITH_ACCOUNT = RECAP_SOURCE.replace("你在 20.41元卖出100股。", RECAP_ACCOUNT_REPORT)
RECAP_ACCOUNT_SPANS = {(201, 217), (303, 315)}


def test_only_complete_dated_or_account_report_fragments_are_recognized():
    recognized = dated_report_context(SOURCE)
    assert len(recognized) == 27
    assert recognized[(1045, 1053)] == "DATED_REPORT_ACCOUNT_ASSERTION"
    assert recognized[(1053, 1064)] == "DATED_REPORT_ACCOUNT_ASSERTION"
    assert recognized[(133, 153)] == "DATED_REPORT_MARKET_OBSERVATION"
    for start in (11, 20, 746, 935, 987, 1086, 1112, 1243, 1292, 1400, 1488, 1493):
        assert all(begin != start for begin, _ in recognized)


def test_forward_qualifier_or_undated_account_sentence_does_not_gain_context():
    text = SOURCE.replace("也不存在实际卖出动作。", "从明天起也不得实际卖出。")
    recognized = dated_report_context(text)
    assert all(begin != 1045 for begin, _ in recognized)
    assert not dated_report_context("你本身已经0股，也不存在实际卖出动作。")
    assert not dated_report_context("如果你仍持仓，明日继续0股。")


def test_benchmark_comparison_requires_dated_stock_paragraph_and_full_historical_line():
    spans = benchmark_report_context(SOURCE)
    assert sorted(spans) == [(277, 295), (295, 304), (304, 326), (326, 333), (333, 341)]
    assert not benchmark_report_context(SOURCE[SOURCE.index("同期深证成指"):])
    assert not benchmark_report_context(SOURCE.replace("但个股弱得更多。", "次日继续空仓。"))
    assert not benchmark_report_context(SOURCE.replace("同期深证成指", "次日深证成指"))


def test_context_labels_cannot_spread_from_report_into_forward_fragments():
    neutral_source = SOURCE.replace("盛新锂能", "示例科技").replace("盛新", "示例")
    draft = BuySuspensionPlanDraft.model_validate({
        **suspension_payload(), "name": "示例科技", "symbol": "000692.SZ", "market": "SZSE",
    })
    clauses = daily_source_clauses(neutral_source)
    old = DailyMapping(mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=clauses, bindings=(), supplements=())
    claims = old.model_copy(update={"clauses": tuple(row.model_copy(update={
        "disposition": "CONTEXT", "semantic_role": "HISTORICAL",
    }) for row in clauses)})
    before = {row.start: row.state for row in assess_source_coverage(
        draft, old, neutral_source
    ).obligations}
    after = {row.start: row.state for row in assess_source_coverage(
        draft, claims, neutral_source
    ).obligations}
    assert before[133] == before[1045] == "UNRESOLVED"
    assert after[133] == after[1045] == "CONTEXT_VERIFIED"
    for start in (277, 295, 304, 326, 333):
        assert before[start] == "UNRESOLVED" and after[start] == "CONTEXT_VERIFIED"
    for start in (11, 20, 44, 90, 746, 935, 942, 987, 1086, 1112, 1400, 1488, 1493):
        assert after[start] == "UNRESOLVED"


def test_numbered_report_recap_classifies_exact_observations_and_consistent_assessments():
    spans = dated_report_context(RECAP_SOURCE)
    assert spans == dict.fromkeys(RECAP_SPANS, MARKET) | dict.fromkeys(
        RECAP_PRICE_ASSESSMENTS, ASSESSMENT,
    )
    assert [RECAP_SOURCE[start:end] for start, end in sorted(RECAP_SPANS)] == [
        "8月13日示例股份 20.50开、20.88高、20.34低、20.48收，", "+0.34%，", "成交2156万股。",
    ]


@pytest.mark.parametrize(("old", "new"), (
    ("20.88高", "20.75高"),
    ("20.48收", "20.75收"),
    ("20.88高", "20.96高"),
    ("收回20.75下方", "收回20.74下方"),
))
def test_numbered_report_price_assessments_require_consistent_reported_numbers(old, new):
    source = RECAP_SOURCE.replace(old, new)
    assert dated_report_context(source) == dict.fromkeys(RECAP_SPANS, MARKET)


@pytest.mark.parametrize("source", (
    RECAP_SOURCE.replace(RECAP_HEADING, "行情摘录"),
    RECAP_SOURCE.replace(RECAP_HEADING, "1. 8月12日复盘"),
    RECAP_SOURCE.replace(RECAP_HEADING, f"{RECAP_HEADING}\n\n{RECAP_HEADING}"),
    RECAP_SOURCE.replace(RECAP_QUOTE, f"{RECAP_QUOTE}\n\n{RECAP_QUOTE}"),
    RECAP_SOURCE.replace(RECAP_QUOTE + "\n", "") + RECAP_QUOTE + "\n",
    RECAP_SOURCE.replace(RECAP_QUOTE, RECAP_QUOTE + "次日继续买入。"),
), ids=("missing_heading", "wrong_date", "duplicate_heading", "duplicate_quote", "execution",
        "forward_tail"))
def test_numbered_report_recap_requires_an_exact_unique_dated_paragraph(source):
    assert not dated_report_context(source)


@pytest.mark.parametrize("recognizable", (True, False))
def test_numbered_report_context_claims_require_independent_source_recognition(recognizable):
    source = (RECAP_SOURCE if recognizable
              else RECAP_SOURCE.replace("1. 8月13日复盘", "1. 8月12日复盘"))
    draft = BuySuspensionPlanDraft.model_validate({
        **suspension_payload(), "name": "示例股份", "symbol": "000692.SZ", "market": "SZSE",
    })
    clauses = daily_source_clauses(source)
    unmarked = DailyMapping(mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=clauses, bindings=(), supplements=())
    marked = unmarked.model_copy(update={"clauses": tuple(row.model_copy(update={
        "disposition": "CONTEXT", "semantic_role": "HISTORICAL", "reason": "历史行情或复盘陈述",
    }) for row in clauses)})
    before = assess_source_coverage(draft, unmarked, source)
    after = assess_source_coverage(draft, marked, source)
    assert not any(row.state == "CONTEXT_VERIFIED" for row in before.obligations)
    verified = [row for row in after.obligations if row.state == "CONTEXT_VERIFIED"]
    expected = RECAP_SPANS | RECAP_PRICE_ASSESSMENTS if recognizable else set()
    assert {(row.start, row.end) for row in verified} == expected
    assert all(not row.paths for row in verified)
    assert not after.authority_granted and after.status == "BLOCKED"


@pytest.mark.parametrize("gain", ("0.34", "0.41"))
def test_numbered_report_recap_recognizes_same_day_benchmark_observations_and_assessment(gain):
    source = RECAP_WITH_BENCHMARK.replace("0.34%", f"{gain}%")
    start = source.index("8月13日深证成指")
    expected = set(RECAP_SPANS)
    for text in RECAP_BENCHMARK_FRAGMENTS:
        expected.add((start, start + len(text)))
        start += len(text)
    assessment = (start, start + len("所以当天个股相对宽基明显偏强。"))
    assert dated_report_context(source) == dict.fromkeys(expected, MARKET) | dict.fromkeys(
        RECAP_PRICE_ASSESSMENTS | {assessment}, ASSESSMENT,
    )


@pytest.mark.parametrize("source", (
    RECAP_WITH_BENCHMARK.replace("8月13日深证成指", "8月12日深证成指"),
    RECAP_WITH_BENCHMARK.replace(RECAP_BENCHMARK + "\n", "") + RECAP_BENCHMARK + "\n",
    RECAP_WITH_BENCHMARK.replace(RECAP_BENCHMARK, RECAP_BENCHMARK + "次日继续买入。"),
    RECAP_WITH_BENCHMARK.replace("反而收涨0.34%", "反而收涨0.35%"),
    RECAP_WITH_BENCHMARK.replace("+0.34%", "-0.34%"),
    RECAP_WITH_BENCHMARK.replace(RECAP_BENCHMARK, f"{RECAP_BENCHMARK}\n{RECAP_BENCHMARK}"),
), ids=("wrong_date", "execution", "forward_tail", "different_gain", "opposite_sign", "duplicate"))
def test_numbered_report_benchmark_conflicts_leave_the_independent_stock_report(source):
    assert dated_report_context(source) == dict.fromkeys(RECAP_SPANS, MARKET) | dict.fromkeys(
        RECAP_PRICE_ASSESSMENTS, ASSESSMENT,
    )


def test_numbered_report_benchmark_requires_a_complete_independent_stock_quote():
    prefix = RECAP_QUOTE.split("盘中已经突破", 1)[0]
    assert not dated_report_context(RECAP_WITH_BENCHMARK.replace(RECAP_QUOTE, prefix))


def test_numbered_report_account_classification_covers_only_the_two_reported_assertions():
    spans = dated_report_context(RECAP_WITH_ACCOUNT)
    assert spans == (dict.fromkeys(RECAP_SPANS, MARKET)
                     | dict.fromkeys(RECAP_PRICE_ASSESSMENTS, ASSESSMENT)
                     | dict.fromkeys(RECAP_ACCOUNT_SPANS, ACCOUNT))


@pytest.mark.parametrize("source", (
    RECAP_WITH_ACCOUNT.replace(RECAP_HEADING, "1. 8月12日复盘"),
    RECAP_WITH_ACCOUNT.replace("你在 20.41元卖出", "次日要在 20.41元卖出"),
    RECAP_WITH_ACCOUNT.replace("目前仍保留", "次日须保留"),
    RECAP_WITH_ACCOUNT.replace(RECAP_ACCOUNT_REPORT + "\n", "") + RECAP_ACCOUNT_REPORT + "\n",
    RECAP_WITH_ACCOUNT.replace("当天最高到了20.88", "当天最高到了20.89"),
), ids=("wrong_date", "future_sale", "future_holding", "execution", "wrong_high"))
def test_numbered_report_reported_account_assertions_require_the_same_dated_recap(source):
    assert ACCOUNT not in dated_report_context(source).values()


@pytest.mark.parametrize("recognizable", (True, False))
def test_numbered_report_account_labels_do_not_grant_coverage_or_authority(recognizable):
    source = RECAP_WITH_ACCOUNT
    if not recognizable:
        source = source.replace("你在 20.41元卖出", "应在 20.41元卖出")
    draft = BuySuspensionPlanDraft.model_validate({
        **suspension_payload(), "name": "示例股份", "symbol": "000692.SZ", "market": "SZSE",
    })
    mapping = DailyMapping(mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source), bindings=(), supplements=())
    claimed = tuple(row.model_copy(update={
        "disposition": "CONTEXT", "semantic_role": "ACCOUNT", "reason": "同日报告的账户陈述",
    }) if "20.41元卖出" in row.excerpt or row.excerpt.startswith("目前仍保留") else row
        for row in mapping.clauses)
    assessment = assess_source_coverage(draft, mapping.model_copy(update={"clauses": claimed}),
                                        source)
    verified = [row for row in assessment.obligations if row.state == "CONTEXT_VERIFIED"]
    assert {(row.start, row.end) for row in verified} == (
        RECAP_ACCOUNT_SPANS if recognizable else set()
    )
    assert all(not row.paths for row in verified)
    assert not assessment.authority_granted and assessment.status == "BLOCKED"


def test_a_carried_report_keeps_price_cells_unproven_until_predecessor_review():
    source = "\n".join((
        "1. 截至12日的当前结论",
        "11日示例股份收19.35元，开19.40、高19.55、低19.20，跌0.65%，"
        "成交102万股；同期深证成指上涨0.12%，个股明显弱于宽基。",
        "2. 核心价格位置沿用",
        "位置\t价格\t当前含义",
        "主要压力区\t20.00—20.50\t沿用",
        "低吸观察区\t18.50—19.00\t沿用",
        "核心风险线\t17.50\t沿用",
        "",
        "3. 12日有没有买点、卖点",
        "4. 下一交易日安排",
    ))
    bound = carried_report_context(source, instrument="示例股份", symbol="000692.SZ")
    assert any(source[a:b].startswith("11日示例股份") for a, b in bound)
    assert not any("20.00" in source[a:b] or "17.50" in source[a:b] for a, b in bound)
    wrong = carried_report_context(source, instrument="另一标的", symbol="000692.SZ")
    assert MARKET not in wrong.values()
