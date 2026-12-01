"""Independent literal fields from the August 13 plan report layout."""

import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from tests.integration.test_source_coverage_authority_save import state as state
from tests.unit.test_first_buy_pullback import FRIDAY, at, market
from tests.unit.test_first_buy_pullback import condition as first_buy_condition

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailyMapping,
    daily_contract_bindings,
    daily_source_clauses,
)
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment
from trade_plan_monitor.decision.first_buy_pullback import VOLUME_SESSIONS
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft

# Abbreviated report with illustrative quantities/price cells. The full archived
# reply is independently checked in the account's local research workspace.
SOURCE = """粤桂股份（000833）交易计划更新

基准：2026-08-13收盘｜现持100股｜原成本20.00元｜最大400股

3. 三个核心价格位置
位置\t新价格\t依据\t主要动作
压力区\t20.85–20.95\t某次前高\t等待突破确认
低吸区\t20.05–20.20\t附近支撑\t企稳后买100股
风险线\t19.35\t某个历史平台\t风险退出/禁止补仓

4. 现在100股仓位怎么管理

核心底仓100股：继续持有。

5. 第一笔100股什么时候买回来？

路径A：回踩低吸——优先选择

成交量没有明显放大；

→ 买回100股。

路径B：不给低吸，直接突破

放量收盘站上20.95

突破当天：

不追。

→ 买100股，恢复200股。

6. 什么时候重新满仓400股？

第二步

有效突破21.9–22.0附近中期压力 + 回踩确认不破

→ 最后买200股，200 → 400股满仓。

7. 8月14日执行规则

只有恢复200股后，又进一步突破21.9–22.0并成功回踩确认，同时固态电池板块共振，才买最后200股达到400股；收盘跌破19.35则全部加仓计划取消。
"""

FIELDS = {
    "symbol": ("000833.SZ", "TEXT", ("粤桂股份（000833）",), "SOURCE_INTERPRETATION"),
    "market": ("SZSE", "TEXT", ("粤桂股份（000833）",), "SOURCE_INTERPRETATION"),
    "position.max_qty": (400, "SHARES", ("最大400股",), "SOURCE"),
    "position.core_target_qty": (100, "SHARES", ("核心底仓100股",), "SOURCE"),
    "levels.low_buy.low_fen": (2005, "FEN_FROM_YUAN", ("低吸区\t20.05–20.20",), "SOURCE"),
    "levels.low_buy.high_fen": (2020, "FEN_FROM_YUAN", ("低吸区\t20.05–20.20",), "SOURCE"),
    "levels.pressure.low_fen": (2085, "FEN_FROM_YUAN", ("压力区\t20.85–20.95",), "SOURCE"),
    "levels.pressure.high_fen": (2095, "FEN_FROM_YUAN", ("压力区\t20.85–20.95",), "SOURCE"),
    "levels.risk_line_fen": (1935, "FEN_FROM_YUAN", ("风险线\t19.35", "收盘跌破19.35"), "SOURCE"),
    "ordinary_rules[0].side": ("BUY", "TEXT", ("→ 买回100股。", "→ 买100股，"), "SOURCE_INTERPRETATION"),
    "ordinary_rules[0].quantity": (100, "SHARES", ("→ 买回100股。", "→ 买100股，"), "SOURCE"),
    "ordinary_rules[1].side": ("BUY", "TEXT", ("→ 最后买200股，",), "SOURCE_INTERPRETATION"),
    "ordinary_rules[1].quantity": (200, "SHARES", ("→ 最后买200股，",), "SOURCE"),
}

A_ZONE_TEXT = "如果回落至：\n\n20.05–20.20\n\n并出现："
A_ZONE_SOURCE = SOURCE.replace("成交量没有明显放大；", A_ZONE_TEXT + "\n\n成交量没有明显放大；")
A_ZONE_PATHS = tuple(
    f"ordinary_rules[0].condition.conditions[0].zone.{edge}_fen" for edge in ("low", "high")
)
B_ZONE_TEXT = "随后如果回踩：\n\n20.75–20.95"
B_ZONE_SOURCE = A_ZONE_SOURCE.replace(
    "不追。\n\n→ 买100股", f"不追。\n\n{B_ZONE_TEXT}\n\n→ 买100股",
)
B_ZONE_PATHS = tuple(
    f"ordinary_rules[0].condition.conditions[1].zone.{edge}_fen" for edge in ("low", "high")
)
B_BREAKOUT_TEXT = "放量收盘站上20.95"
B_BREAKOUT_PATH = "ordinary_rules[0].condition.conditions[1].breakout_fen"
B_QUANTITY_NOTE = "即使突破20.95，也只买100，不一次买200。"
B_QUANTITY_SOURCE = B_ZONE_SOURCE.replace(
    "→ 买100股，恢复200股。", f"→ 买100股，恢复200股。\n\n注意：\n\n{B_QUANTITY_NOTE}",
)
B_QUANTITY_PATH = "ordinary_rules[0].quantity"

_ROUTE_A_PATH = "ordinary_rules[0].condition.conditions[0]"
_V3_CONTENT = "b04a8c676b11cbd6dc52df45f2ba26a4b416fe071a170de11019fb89c9ceb2b9"
_V3_SOURCE = "e229e46fa20a6cb3530318f4992520b84bc8abaf967bda0c36afff318c51d0df"
_V3_COVERAGE = "85a73f1e7762ee6aac41be77133aee0639e6f0c33af12b74d22062426af645c0"
_AB_APPROVAL = "e6a3f006b133a20e5c2ba4fc371020ad9909604a1b5e9eecd545b4ea50bd99ec"


def _offline_a_volume_binding(source, draft, archived, approval, *, path):
    """Bind two retained obligations for this offline witness."""
    content_hash = daily_draft_content_sha256(draft)
    source_hash = sha256(source).hexdigest()
    if (path != _ROUTE_A_PATH or source_hash != _V3_SOURCE or content_hash != _V3_CONTENT
            or (draft.plan_id, draft.version) != ("yuegui-0813-source-review", 3)
            or (archived.source_hash, archived.content_hash, archived.evidence_hash)
            != (_V3_SOURCE, _V3_CONTENT, _V3_COVERAGE)):
        raise ValueError("August 13 archive or route mismatch")

    approval_payload = {key: value for key, value in approval.items()
                        if key not in {"confirmation_record_sha256", "recorded_at"}}
    if (approval.get("confirmation_record_sha256") != _AB_APPROVAL
            or daily_hash("yuegui-0813-ab-confirmation-v1", approval_payload) != _AB_APPROVAL):
        raise ValueError("August 13 approval mismatch")
    volume = next(item for item in approval["confirmed_items"] if item["id"] == "A_VOLUME")
    rule = draft.ordinary_rules[0]
    route = rule.condition.conditions[0]
    if (volume["status"] != "CONFIRMED_BY_USER" or volume["source_sha256"] != source_hash
            or rule.side != "BUY" or route.route != "A"
            or route.timeframe_minutes != 5 or route.a_decline_volume_gt != Decimal("1.30")
            or VOLUME_SESSIONS != 5):
        raise ValueError("August 13 approved route A volume definition mismatch")

    source_text = source.decode("utf-8")
    approved_spans = {row["line"]: row for row in volume["original_spans"]}
    by_span = {(row.start, row.end): row for row in archived.obligations}
    obligations = []
    for line, span in ((88, (1394, 1411)), (90, (1413, 1418))):
        row = by_span[span]
        approved_span = approved_spans[line]
        start, end = span
        utf8_span = [len(source_text[:offset].encode("utf-8")) for offset in span]
        if ([approved_span["start"], approved_span["end"]] != [start, end]
                or row.clause_id not in approved_span["clause_ids"]
                or row.excerpt != approved_span["excerpt"]
                or source[slice(*utf8_span)] != row.excerpt.encode("utf-8")):
            raise ValueError("August 13 original obligation mismatch")
        obligations.append({
            "line": line, "span": list(span), "utf8_span": utf8_span, "excerpt": row.excerpt,
            "clause_id": row.clause_id, "obligation_id": row.obligation_id,
        })

    binding = {
        "plan_version_id": "3e32013c-29eb-466a-a302-a3e4a234773f",
        "content_hash": content_hash, "source_hash": source_hash,
        "coverage_evidence_hash": archived.evidence_hash,
        "rule_id": rule.rule_id, "route": route.route, "path": path, "obligations": obligations,
        "approval": {
            "item": volume["id"], "record_sha256": _AB_APPROVAL,
            "candidate_content_hash": approval["candidate_content_hash"],
        },
        "stock_block": {
            "symbol": draft.symbol, "timeframe_minutes": route.timeframe_minutes,
            "source_reference_fen": 2005, "scope": "ROUTE_A_ENTRY_EPISODE",
            "close_comparison": "LT_PREVIOUS_BAR_CLOSE", "volume_comparison": "GT",
            "volume_ratio": str(route.a_decline_volume_gt),
            "baseline": "PREVIOUS_FIVE_TRADING_SESSIONS_SAME_SLOT_MEAN",
            "outcome": "NO_BUY_ON_ROUTE_A_ATTEMPT", "missing_evidence": "MISSING_INPUT",
        },
        "authority_granted": False,
    }
    return {**binding, "evidence_hash": daily_hash("yuegui-0813-route-a-offline-v1", binding)}


@pytest.fixture(scope="module")
def august_13_archive():
    root = Path(__file__).resolve().parents[2] / "build" / "yuegui-0813-review"
    paths = (
        root / "audit-d8w8_1rn/source.txt",
        root / "native-board-timing-v3/candidate-v3.schema10.json",
        root / "native-board-timing-v3/full-source-coverage-v3.json",
        root / "confirmed-ab-tkgjpu3b/confirmed-ab-clarifications.json",
        root / "native-board-timing-v3/registration-result.json",
        root / "native-board-timing-v3/candidate-v3.source-mapping.json",
    )
    if not any(path.is_file() for path in paths):
        pytest.skip("local August 13 evidence archive is unavailable")
    source, draft, coverage, approval, registration, mapping = (path.read_bytes() for path in paths)
    return (
        source,
        load_daily_draft_json(draft),
        CoverageAssessment.model_validate_json(coverage),
        json.loads(approval),
        json.loads(registration),
        DailyMapping.model_validate_json(mapping),
    )


def test_archived_route_b_breakout_approval_leaves_the_l96_relation_unresolved(august_13_archive):
    source, draft, archived, approval, registration, mapping = august_13_archive
    assert sha256(source).hexdigest() == registration["source_sha256"] == _V3_SOURCE
    assert daily_draft_content_sha256(draft) == registration["v3_content_hash"] == _V3_CONTENT
    assert (draft.plan_id, draft.version, registration["v3_version_id"]) == (
        "yuegui-0813-source-review", 3, "3e32013c-29eb-466a-a302-a3e4a234773f",
    )
    assert archived.evidence_hash == registration["coverage_evidence_hash"] == _V3_COVERAGE
    payload = {key: value for key, value in approval.items()
               if key not in {"confirmation_record_sha256", "recorded_at"}}
    assert daily_hash("yuegui-0813-ab-confirmation-v1", payload) == (
        approval["confirmation_record_sha256"]
    ) == _AB_APPROVAL

    confirmation, = (item for item in approval["confirmed_items"] if item["id"] == "B_BREAKOUT")
    assert confirmation["status"] == "CONFIRMED_BY_USER"
    assert confirmation["source_sha256"] == _V3_SOURCE
    assert confirmation["candidate_content_hash"] == approval["candidate_content_hash"]
    assert confirmation["candidate_content_hash"] != _V3_CONTENT
    original, = (row for row in archived.obligations if (row.start, row.end) == (1453, 1464))
    approved, = (row for row in confirmation["original_spans"] if row["line"] == 96)
    assert (approved["start"], approved["end"], approved["excerpt"], approved["clause_ids"]) == (
        original.start, original.end, B_BREAKOUT_TEXT, [original.clause_id],
    )
    assert original.state == "UNRESOLVED"
    assert source[3155:3178].decode() == original.excerpt == B_BREAKOUT_TEXT

    rule = draft.ordinary_rules[0]
    route = rule.condition.conditions[1]
    assert (rule.rule_id, rule.side, rule.condition.type, route.route) == (
        "yuegui-0813-first-buy", "BUY", "ANY", "B",
    )
    assert (route.breakout_fen, route.breakout_volume_gte, VOLUME_SESSIONS) == (
        2095, Decimal("1.50"), 5,
    )
    for path, expected in (
        (B_BREAKOUT_PATH, 2095),
        ("ordinary_rules[0].condition.conditions[1].breakout_volume_gte", "1.50"),
    ):
        supplement, = (row for row in mapping.supplements if row.path == path)
        assert (supplement.value, supplement.source_hash, supplement.obligation_id) == (
            expected, None, None,
        )

    current = assess_source_coverage(draft, mapping, source.decode(), origin="HUMAN")
    rows = [row for row in current.obligations if 1453 <= row.start < 1464]
    assert [(row.start, row.end, row.state, row.paths) for row in rows] == [
        (1453, 1459, "UNRESOLVED", ()),
        (1459, 1464, "MAPPED", (B_BREAKOUT_PATH,)),
    ]
    assert rows[0].excerpt + rows[1].excerpt == B_BREAKOUT_TEXT
    assert current.status == "BLOCKED" and not current.authority_granted
    assert registration["review_receipt_id"] is None


def test_archived_route_a_volume_binding_is_offline_and_excludes_line_154(august_13_archive):
    source, draft, archived, approval, registration, mapping = august_13_archive
    binding = _offline_a_volume_binding(source, draft, archived, approval, path=_ROUTE_A_PATH)

    assert binding["plan_version_id"] == registration["v3_version_id"]
    assert binding["content_hash"] == registration["v3_content_hash"]
    assert binding["source_hash"] == registration["source_sha256"]
    assert binding["coverage_evidence_hash"] == registration["coverage_evidence_hash"]
    assert binding["path"] == _ROUTE_A_PATH
    assert binding["rule_id"] == "yuegui-0813-first-buy"
    assert binding["route"] == "A"
    assert source[3014:3072].decode() == "如果20.05到了但继续放量下跌：\n\n一股不买。"
    assert [(row["span"], row["utf8_span"]) for row in binding["obligations"]] == [
        ([1394, 1411], [3014, 3055]), ([1413, 1418], [3057, 3072]),
    ]
    assert binding["approval"]["item"] == "A_VOLUME"
    assert binding["approval"]["candidate_content_hash"] == approval["candidate_content_hash"]
    assert binding["approval"]["candidate_content_hash"] != binding["content_hash"]
    assert binding["evidence_hash"] == (
        "bb2bcaa7dbd7b941fc9152e5b78b207c5c06fb3545a3dc99a917fb2c72e1059f"
    )
    assert binding["stock_block"] == {
        "symbol": "000833.SZ", "timeframe_minutes": 5, "source_reference_fen": 2005,
        "scope": "ROUTE_A_ENTRY_EPISODE",
        "close_comparison": "LT_PREVIOUS_BAR_CLOSE", "volume_comparison": "GT",
        "volume_ratio": "1.30", "baseline": "PREVIOUS_FIVE_TRADING_SESSIONS_SAME_SLOT_MEAN",
        "outcome": "NO_BUY_ON_ROUTE_A_ATTEMPT", "missing_evidence": "MISSING_INPUT",
    }
    assert binding["authority_granted"] is False
    assert registration["coverage_status"] == archived.status == "BLOCKED"
    assert registration["review_receipt_id"] is None

    current = assess_source_coverage(draft, mapping, source.decode(), origin="HUMAN")
    assert (current.status, current.authority_granted) == ("BLOCKED", False)
    indexed = {row.start: row for row in current.obligations}
    selected = {row["obligation_id"] for row in binding["obligations"]}
    assert selected == {indexed[1394].obligation_id, indexed[1413].obligation_id}
    assert indexed[2103].obligation_id not in selected
    assert {(indexed[start].state, indexed[start].paths) for start in (1394, 1413, 2103)} == {
        ("UNRESOLVED", ()),
    }


@pytest.mark.parametrize(
    "wrong", ("path", "candidate-content", "candidate-version", "source", "approval"),
)
def test_archived_route_a_volume_binding_rejects_substitution(august_13_archive, wrong):
    source, draft, archived, approval, _, _ = august_13_archive
    path = _ROUTE_A_PATH
    if wrong == "path":
        path = "ordinary_rules[0].condition.conditions[1]"
    elif wrong == "candidate-content":
        draft = draft.model_copy(update={"symbol": "000001.SZ"})
    elif wrong == "candidate-version":
        draft = draft.model_copy(update={"version": 2})
    elif wrong == "source":
        source = source.replace("一股不买。".encode(), "买一股。".encode(), 1)
    else:
        approval = {**approval, "statement": "altered statement"}
    with pytest.raises(ValueError, match="August 13"):
        _offline_a_volume_binding(source, draft, archived, approval, path=path)


@pytest.mark.parametrize(("volume", "close", "missing", "stock_outcome", "stock_reason"), (
    (130, 2010, False, "SATISFIED", None),
    (131, 2010, False, "UNSATISFIED", "A_DECLINING_WITH_VOLUME"),
    (131, 2018, False, "SATISFIED", None),
    (131, 2010, True, "MISSING_INPUT", "FIRST_BUY_MINUTE_HISTORY_REQUIRED"),
))
def test_archived_route_a_stock_block_is_independent_of_bk0968(
    august_13_archive, volume, close, missing, stock_outcome, stock_reason,
):
    _, draft, *_ = august_13_archive
    route_a = draft.ordinary_rules[0].condition.conditions[0]
    target = at(FRIDAY, 9, 45)
    preceding = tuple(date(2026, 8, day) for day in (7, 10, 11, 12, 13))
    changes = {
        at(day, 9, 40): (2100, 2101, 2099, 2100, qty)
        for day, qty in zip(preceding, (90, 95, 100, 105, 110), strict=True)
    }
    changes.update({
        at(date(2026, 8, 6), 9, 40): (2100, 2101, 2099, 2100, 10000),
        at(date(2026, 8, 13), 9, 35): (2100, 2101, 2099, 2100, 10000),
        at(FRIDAY, 9, 35): (2030, 2035, 2005, 2018, 100),
        at(FRIDAY, 9, 40): (2018, 2019, 2007, close, volume),
        target: (close, 2020, 2007, 2020, 99),
    })
    series, bars, calendar = market(target, changes=changes)
    if missing:
        bars = tuple(bar for bar in bars if bar.bar_end != at(preceding[0], 9, 40))
    args = dict(bars=bars, target=target, trading_calendar=calendar)
    stock_only = route_a.model_copy(update={"board_gate": None})
    result = evaluate_unified_condition(stock_only, series, **args)
    assert (result.outcome, result.reason) == (stock_outcome, stock_reason)

    assert route_a.board_gate.index_code == "90.BK0968"
    result = evaluate_unified_condition(route_a, series, **args)
    expected = ("MISSING_INPUT", "BK0968_UNVERIFIED") if stock_outcome == "SATISFIED" else (
        stock_outcome, stock_reason,
    )
    assert (result.outcome, result.reason) == expected


def test_archived_route_a_volume_veto_does_not_release_route_b(august_13_archive):
    from tests.unit.test_first_buy_board_gate import board_bar
    from tests.unit.test_first_buy_pullback import MONDAY

    source, draft, archived, approval, _, _ = august_13_archive
    _offline_a_volume_binding(source, draft, archived, approval, path=_ROUTE_A_PATH)
    route_a, route_b = draft.ordinary_rules[0].condition.conditions

    # Synthetic prices and volumes isolate the approved order of the two paths.
    veto_target = at(FRIDAY, 9, 45)
    vetoed_a = {
        at(FRIDAY, 9, 35): (2030, 2035, 2005, 2018, 100),
        at(FRIDAY, 9, 40): (2018, 2019, 2007, 2010, 131),
        veto_target: (2010, 2020, 2007, 2020, 99),
    }
    series, bars, calendar = market(veto_target, changes=vetoed_a)
    veto = evaluate_unified_condition(
        route_a, series, bars=bars, target=veto_target, trading_calendar=calendar,
    )
    assert (veto.outcome, veto.reason) == ("UNSATISFIED", "A_DECLINING_WITH_VOLUME")

    retest = at(MONDAY, 9, 40)
    retest_bar = {retest: (2100, 2101, 2075, 2095, 80)}
    board = (
        board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
        board_bar(at(MONDAY, 9, 35)),
        board_bar(retest),
    )
    for past_bars, expected in (
        ({}, ("SATISFIED", None)),
        (vetoed_a, ("UNSATISFIED", "B_BLOCKED_BY_A_ENTRY")),
    ):
        series, bars, calendar = market(
            retest, daily_changes={FRIDAY: (2096, 150)}, changes={**retest_bar, **past_bars},
        )
        result = evaluate_unified_condition(
            route_b, series, bars=bars, target=retest, trading_calendar=calendar,
            first_buy_board_bars=board,
        )
        assert (result.outcome, result.reason) == expected


@pytest.mark.parametrize(
    ("breakout_volume", "calendar_conflict", "stock_suspended", "expected"),
    [
        (149, False, False, ("UNSATISFIED", "B_PRIOR_BREAKOUT_NOT_CONFIRMED")),
        (149, True, False, ("MISSING_INPUT", "FIRST_BUY_CALENDAR_HISTORY_REQUIRED")),
        (150, False, True, ("SATISFIED", None)),
    ],
    ids=("matching-volume-below-threshold", "conflicting-open-date", "matching-with-suspension"),
)
def test_archived_route_b_requires_agreeing_historical_calendars(
    august_13_archive, breakout_volume, calendar_conflict, stock_suspended, expected,
):
    from tests.unit.test_first_buy_board_gate import board_bar
    from tests.unit.test_first_buy_pullback import MONDAY

    _, draft, *_ = august_13_archive
    assert daily_draft_content_sha256(draft) == _V3_CONTENT
    route_b = draft.ordinary_rules[0].condition.conditions[1]
    target = at(MONDAY, 9, 40)
    low_volume_day = date(2026, 8, 6)
    disputed_day = date(2026, 8, 13)
    suspended_day = date(2026, 8, 5)
    # All market observations are synthetic. Dropping August 13 would insert the
    # lower-volume August 6 into the breakout's five-session baseline.
    series, bars, calendar = market(
        target, daily_changes={FRIDAY: (2096, breakout_volume), low_volume_day: (2010, 50)},
        changes={target: (2100, 2101, 2075, 2095, 80)},
    )
    series = type(series).model_validate({
        **series.model_dump(),
        "session_dates": tuple(day for day in series.session_dates if day <= FRIDAY),
        "suspended_dates": (suspended_day,) if stock_suspended else (),
        "bars": tuple(bar for bar in series.bars
                      if not stock_suspended or bar.trade_date != suspended_day),
    })
    assert series.session_dates[-1] == series.bars[-1].trade_date == FRIDAY
    assert disputed_day in series.session_dates
    if stock_suspended:
        assert suspended_day in series.session_dates
        assert any(row.cal_date == suspended_day and row.is_open for row in calendar)
    if calendar_conflict:
        changes = {
            disputed_day: {"is_open": False},
            FRIDAY: {"previous_trade_date": date(2026, 8, 12)},
        }
        calendar = tuple(
            row.model_copy(update=changes[row.cal_date]) if row.cal_date in changes else row
            for row in calendar
        )
    board = (
        board_bar(at(FRIDAY, 15), interval="OFFICIAL_DAILY"),
        board_bar(at(MONDAY, 9, 35)),
        board_bar(target),
    )
    result = evaluate_unified_condition(
        route_b, series, bars=bars, target=target, trading_calendar=calendar,
        first_buy_board_bars=board,
    )
    assert (result.outcome, result.reason) == expected


def coverage(source=SOURCE, *, quantities=(100, 200), max_qty=400, omitted=(),
             first_condition=None, evidence_source=None):
    rule = dict(status=None, side="BUY", rule_id=None, bucket=None, condition=None,
                confirmation=None, execution_window=None, zone=None, validity=None,
                invalidation=None, independent_signal=None)
    draft = BuySuspensionPlanDraft(
        plan_id="august-13-review-test", version=1, symbol="000833.SZ", name="粤桂股份", market="SZSE",
        activation=None, metadata={}, monitoring=None, execution_policy=None, risk_branches=(),
        ordinary_rules=(dict(rule, quantity=quantities[0], condition=first_condition),
                        dict(rule, quantity=quantities[1])),
        position={"max_qty": max_qty, "core_target_qty": 100},
        levels={"low_buy": dict(low_fen=2005, high_fen=2020, include_low=None, include_high=None),
                "pressure": dict(low_fen=2085, high_fen=2095, include_low=None, include_high=None),
                "risk_line_fen": 1935, "risk_comparison": None},
    )
    clauses = daily_source_clauses(source if evidence_source is None else evidence_source)
    paths_by_clause = defaultdict(list)
    bindings = list(daily_contract_bindings(draft))
    for path, (value, unit, excerpts, origin) in FIELDS.items():
        if path in omitted:
            continue
        ids = tuple(next(clause.clause_id for clause in clauses if excerpt in clause.excerpt)
                    for excerpt in excerpts)
        for identity in ids:
            paths_by_clause[identity].append(path)
        bindings.append(DailyFieldBinding(path=path, value=value, origin=origin, unit=unit,
                                         clause_ids=ids, supplement_id=None))
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1", candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=tuple(c.model_copy(update={"disposition": "POLICY", "paths": tuple(paths_by_clause[c.clause_id])})
                      if c.clause_id in paths_by_clause else c for c in clauses),
        bindings=tuple(bindings), supplements=(),
    )
    return assess_source_coverage(draft, mapping, source, origin="HUMAN")


def test_august_13_proves_thirteen_fields_without_resolving_pending_trading_rules():
    proof = coverage()
    assert {path for row in proof.obligations if row.state == "MAPPED" for path in row.paths} == FIELDS.keys()
    assert not any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in proof.issues)
    assert not proof.coverage_complete
    unresolved = [row.excerpt for row in proof.obligations if row.state == "UNRESOLVED"]
    for instruction in ("继续持有", "等待突破确认", "企稳后买100股", "风险退出/禁止补仓",
                        "成交量没有明显放大", "不追", "全部加仓计划取消"):
        assert any(instruction in excerpt for excerpt in unresolved)


def test_august_13_rejects_draft_substitution_and_ambiguous_source_ownership():
    proof = coverage(quantities=(200, 100), max_qty=500,
                     omitted={"position.max_qty", "ordinary_rules[0].quantity", "ordinary_rules[1].quantity"})
    conflicts = {path for row in proof.obligations if row.state == "CONFLICT" for path in row.paths}
    assert {"position.max_qty", "ordinary_rules[0].quantity", "ordinary_rules[1].quantity"} <= conflicts

    changed = SOURCE.replace("→ 买100股，恢复200股。", "→ 买100股，恢复200股。\n→ 买200股，恢复300股。")
    proof = coverage(changed)
    mapped = {path for row in proof.obligations if row.state == "MAPPED" for path in row.paths}
    assert "ordinary_rules[0].quantity" not in mapped
    assert "position.max_qty" in mapped


def a_zone_coverage(source=A_ZONE_SOURCE, *, low=2005, high=2020, swap_routes=False,
                    evidence_source=None):
    route_a = first_buy_condition("A")
    route_b = first_buy_condition("B")
    zone = dict(low_fen=low, high_fen=high, include_low=True, include_high=True)
    route_a = dict(route_a.model_dump(), zone=zone, a_entry_zone=zone)
    if swap_routes:
        route_b = dict(route_b.model_dump(), zone=zone)
    leaves = (route_b, route_a) if swap_routes else (route_a, route_b)
    return coverage(source, first_condition=dict(type="ANY", conditions=leaves),
                    evidence_source=evidence_source)


@pytest.mark.parametrize(("price_text", "low", "high"), (("20.05–20.20", 2005, 2020),
                                                         ("20.06–20.21", 2006, 2021)))
def test_august_13_maps_only_the_route_a_source_prices(price_text, low, high):
    source = A_ZONE_SOURCE.replace(A_ZONE_TEXT, A_ZONE_TEXT.replace("20.05–20.20", price_text))
    start = source.index(price_text, source.index("如果回落至："))
    span = (start, start + len(price_text))
    proof = a_zone_coverage(source, low=low, high=high)
    row, = (row for row in proof.obligations if (row.start, row.end) == span)
    assert (row.excerpt, row.state, row.paths) == (price_text, "MAPPED", A_ZONE_PATHS)
    assert {path for row in proof.obligations if row.state == "MAPPED" for path in row.paths} == (
        set(FIELDS) | set(A_ZONE_PATHS)
    )
    assert proof.status == "BLOCKED"


@pytest.mark.parametrize("overrides", ({"low": 2006}, {"high": 2021}, {"swap_routes": True}))
def test_august_13_rejects_wrong_route_a_prices_or_route_b_in_its_slot(overrides):
    proof = a_zone_coverage(**overrides)
    row, = (row for row in proof.obligations if row.excerpt == "20.05–20.20")
    assert (row.state, row.paths) == ("CONFLICT", A_ZONE_PATHS)


@pytest.mark.parametrize("change", ("duplicate", "move_to_b", "incomplete_context"))
def test_august_13_requires_a_unique_zone_in_the_complete_route_a_context(change):
    if change == "duplicate":
        source = A_ZONE_SOURCE.replace(A_ZONE_TEXT, A_ZONE_TEXT + "\n\n20.05–20.20")
    elif change == "move_to_b":
        source = A_ZONE_SOURCE.replace(A_ZONE_TEXT + "\n\n", "").replace(
            "放量收盘站上20.95", A_ZONE_TEXT + "\n\n放量收盘站上20.95")
    else:
        source = A_ZONE_SOURCE.replace("并出现：", "继续观察。")
    rows = [row for row in a_zone_coverage(source).obligations if row.excerpt == "20.05–20.20"]
    assert len(rows) == (2 if change == "duplicate" else 1)
    assert all(row.state == "UNRESOLVED" and not row.paths for row in rows)


def test_august_13_rejects_price_coverage_evidence_from_the_old_source():
    source = A_ZONE_SOURCE.replace(A_ZONE_TEXT, A_ZONE_TEXT.replace("20.05–20.20", "20.06–20.21"))
    with pytest.raises(ValueError, match="source clause differs from exact original source"):
        a_zone_coverage(source, low=2006, high=2021, evidence_source=A_ZONE_SOURCE)


def b_zone_coverage(source=B_ZONE_SOURCE, *, low=2075, high=2095, swap_routes=False,
                    evidence_source=None, breakout_fen=2095, quantities=(100, 200)):
    route_a = first_buy_condition("A")
    zone = dict(low_fen=low, high_fen=high, include_low=True, include_high=True)
    route_b = dict(first_buy_condition("B").model_dump(), zone=zone, breakout_fen=breakout_fen)
    if swap_routes:
        route_a = dict(route_a.model_dump(), zone=zone, a_entry_zone=zone)
    leaves = (route_b, route_a) if swap_routes else (route_a, route_b)
    return coverage(source, first_condition=dict(type="ANY", conditions=leaves),
                    evidence_source=evidence_source, quantities=quantities)


@pytest.mark.parametrize(("price_text", "low", "high"), (
    ("20.75–20.95", 2075, 2095), ("20.76–20.96", 2076, 2096),
))
def test_august_13_maps_only_the_route_b_retest_prices(price_text, low, high):
    source = B_ZONE_SOURCE.replace("20.75–20.95", price_text)
    start = source.index(price_text, source.index("随后如果回踩："))
    span = (start, start + len(price_text))
    proof = b_zone_coverage(source, low=low, high=high)
    row, = (row for row in proof.obligations if (row.start, row.end) == span)
    assert (row.excerpt, row.state, row.paths) == (price_text, "MAPPED", B_ZONE_PATHS)
    assert {path for row in proof.obligations if row.state == "MAPPED" for path in row.paths} == (
        set(FIELDS) | set(A_ZONE_PATHS) | set(B_ZONE_PATHS) | {B_BREAKOUT_PATH}
    )
    assert proof.status == "BLOCKED"


@pytest.mark.parametrize("overrides", ({"low": 2076}, {"high": 2096}, {"swap_routes": True}))
def test_august_13_rejects_wrong_route_b_prices_or_route_a_in_its_slot(overrides):
    proof = b_zone_coverage(**overrides)
    row, = (row for row in proof.obligations if row.excerpt == "20.75–20.95")
    assert (row.state, row.paths) == ("CONFLICT", B_ZONE_PATHS)


@pytest.mark.parametrize("source", (
    B_ZONE_SOURCE.replace(B_ZONE_TEXT, B_ZONE_TEXT + "\n\n20.75–20.95"),
    B_ZONE_SOURCE.replace(B_ZONE_TEXT + "\n\n", "").replace(
        "成交量没有明显放大；", B_ZONE_TEXT + "\n\n成交量没有明显放大；"),
    B_ZONE_SOURCE.replace(B_ZONE_TEXT + "\n\n", "").replace(
        "→ 买100股，恢复200股。", "→ 买100股，恢复200股。\n\n" + B_ZONE_TEXT),
    B_ZONE_SOURCE.replace("随后如果回踩：\n\n", ""),
), ids=("duplicate", "wrong_route", "after_buy", "missing_intro"))
def test_august_13_requires_a_unique_retest_zone_before_the_route_b_buy(source):
    rows = [row for row in b_zone_coverage(source).obligations if row.excerpt == "20.75–20.95"]
    assert len(rows) == source.count("20.75–20.95")
    assert all(row.state == "UNRESOLVED" and not row.paths for row in rows)


def test_august_13_rejects_retest_coverage_evidence_from_the_old_source():
    source = B_ZONE_SOURCE.replace("20.75–20.95", "20.76–20.96")
    with pytest.raises(ValueError, match="source clause differs from exact original source"):
        b_zone_coverage(source, low=2076, high=2096, evidence_source=B_ZONE_SOURCE)


@pytest.mark.parametrize(("price_text", "price_fen"), (("20.95", 2095), ("21.05", 2105)))
def test_august_13_maps_only_the_route_b_breakout_price_literal(price_text, price_fen):
    line = "放量收盘站上" + price_text
    source = B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT, line)
    start = source.index(line)
    proof = b_zone_coverage(source, breakout_fen=price_fen)
    rows = [row for row in proof.obligations if start <= row.start < start + len(line)]
    assert [(row.excerpt, row.state, row.paths) for row in rows] == [
        ("放量收盘站上", "UNRESOLVED", ()), (price_text, "MAPPED", (B_BREAKOUT_PATH,)),
    ]
    assert proof.status == "BLOCKED" and not proof.authority_granted


@pytest.mark.parametrize("overrides", ({"breakout_fen": 2096}, {"swap_routes": True}))
def test_august_13_breakout_price_requires_the_right_value_and_route_b_owner(overrides):
    proof = b_zone_coverage(**overrides)
    row, = (row for row in proof.obligations if B_BREAKOUT_PATH in row.paths)
    assert (row.excerpt, row.state, row.paths) == ("20.95", "CONFLICT", (B_BREAKOUT_PATH,))


@pytest.mark.parametrize("source", (
    B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT, f"{B_BREAKOUT_TEXT}\n\n{B_BREAKOUT_TEXT}"),
    B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT + "\n\n", "").replace(
        "成交量没有明显放大；", B_BREAKOUT_TEXT + "\n\n成交量没有明显放大；"),
    B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT + "\n\n", "").replace(
        B_ZONE_TEXT, B_ZONE_TEXT + "\n\n" + B_BREAKOUT_TEXT),
    B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT + "\n\n", "") + B_BREAKOUT_TEXT + "\n",
    B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT + "\n\n", "").replace(
        "第二步", "原先‘突破20.95回踩确认后加到300’的规则，现在取消。\n\n第二步")
    + "如果放量站稳20.95，突破当天不追；随后缩量回踩20.75–20.95确认成功。\n",
), ids=("duplicate", "route_a", "after_retest", "execution_section", "revocation_and_summary"))
def test_august_13_requires_a_unique_route_b_breakout_before_retest_and_buy(source):
    assert all(B_BREAKOUT_PATH not in row.paths for row in b_zone_coverage(source).obligations)


def test_august_13_rejects_breakout_price_evidence_from_another_source():
    source = B_ZONE_SOURCE.replace(B_BREAKOUT_TEXT, "放量收盘站上21.05")
    with pytest.raises(ValueError, match="source clause differs from exact original source"):
        b_zone_coverage(source, breakout_fen=2105, evidence_source=B_ZONE_SOURCE)


def test_august_13_maps_only_the_route_b_quantity_literal_in_its_note():
    start = B_QUANTITY_SOURCE.index(B_QUANTITY_NOTE)
    proof = b_zone_coverage(B_QUANTITY_SOURCE)
    rows = [row for row in proof.obligations if start <= row.start < start + len(B_QUANTITY_NOTE)]
    assert [(row.excerpt, row.state, row.paths) for row in rows] == [
        ("即使突破20.95，", "UNRESOLVED", ()), ("也只买", "UNRESOLVED", ()),
        ("100", "MAPPED", (B_QUANTITY_PATH,)), ("不一次买200。", "UNRESOLVED", ()),
    ]
    assert proof.status == "BLOCKED" and not proof.authority_granted


@pytest.mark.parametrize("overrides", ({"quantities": (200, 100)}, {"swap_routes": True}))
def test_august_13_requires_the_first_buy_quantity_and_route_b_owner(overrides):
    proof = b_zone_coverage(B_QUANTITY_SOURCE, **overrides)
    row, = (row for row in proof.obligations if row.excerpt == "100")
    assert (row.state, row.paths) == ("CONFLICT", (B_QUANTITY_PATH,))


@pytest.mark.parametrize("source", (
    B_QUANTITY_SOURCE.replace(B_QUANTITY_NOTE, f"{B_QUANTITY_NOTE}\n\n{B_QUANTITY_NOTE}"),
    B_QUANTITY_SOURCE.replace(f"注意：\n\n{B_QUANTITY_NOTE}\n\n", "").replace(
        "成交量没有明显放大；", f"注意：\n\n{B_QUANTITY_NOTE}\n\n成交量没有明显放大；"),
    B_QUANTITY_SOURCE.replace(f"注意：\n\n{B_QUANTITY_NOTE}\n\n", "").replace(
        "第二步", f"注意：\n\n{B_QUANTITY_NOTE}\n\n第二步"),
    B_QUANTITY_SOURCE.replace("注意：\n\n", ""),
    B_QUANTITY_SOURCE.replace("即使突破20.95", "即使突破20.96"),
    B_QUANTITY_SOURCE.replace("也只买100", "也只买200"),
), ids=("duplicate", "route_a", "final_tranche", "no_notice", "price_mismatch", "size_mismatch"))
def test_august_13_requires_the_exact_route_b_quantity_note_after_its_buy(source):
    proof = b_zone_coverage(source)
    rows = [row for row in proof.obligations if row.excerpt.startswith("也只买")]
    assert rows and all(row.state == "UNRESOLVED" and not row.paths for row in rows)
    assert not any(row.excerpt == "100" and row.paths for row in proof.obligations)


def test_august_13_rejects_quantity_note_evidence_from_another_source():
    source = B_QUANTITY_SOURCE.replace("即使突破20.95", "即使突破20.96")
    with pytest.raises(ValueError, match="source clause differs from exact original source"):
        b_zone_coverage(source, evidence_source=B_QUANTITY_SOURCE)


_B_RETEST_SPAN = (1500, 1516)
_B_RETEST_ID = "3c19c1fe9afe2fc64a6f11b7179523553f93ec4c98519c21184f514d6bc3b1e1"
_B_RETEST_PATHS = tuple(f"ordinary_rules[0].condition.conditions[1].{name}" for name in (
    "zone.low_fen", "lower_wick_ratio", "b_retest_volume_lte",
))


def _with_retest_supplements(mapping, paths):
    return mapping.model_copy(update={"supplements": tuple(
        row.model_copy(update={"source_hash": _V3_SOURCE, "obligation_id": _B_RETEST_ID})
        if row.path in paths else row
        for row in mapping.supplements
    )})


def test_archived_route_b_retest_covers_only_the_exact_source_obligation(august_13_archive):
    from trade_plan_monitor.state.source_coverage_authority import (
        validate_source_bound_clarifications,
    )

    source, draft, _, _, _, mapping = august_13_archive
    text = source.decode()
    baseline = assess_source_coverage(draft, mapping, text, origin="HUMAN")
    assert baseline.evidence_hash == (
        "029b2ee940b8c8a3bff20f6ef0b2cbe932ec7e0291fceb3a92608cbc9e616147"
    )
    confirmed = _with_retest_supplements(mapping, _B_RETEST_PATHS)
    validate_source_bound_clarifications(draft, confirmed.supplements, text)
    current = assess_source_coverage(draft, confirmed, text, origin="HUMAN")
    restored = CoverageAssessment.model_validate_json(current.model_dump_json())
    assert restored == current
    before = {(row.start, row.end): row for row in baseline.obligations}
    after = {(row.start, row.end): row for row in current.obligations}
    original = before.pop(_B_RETEST_SPAN)
    proved = after.pop(_B_RETEST_SPAN)
    assert original.obligation_id == _B_RETEST_ID
    assert (original.state, original.paths) == ("UNRESOLVED", ())
    assert (proved.kind, proved.scope, proved.state, proved.paths) == (
        "PREDICATE", "BUY", "MAPPED_WITH_REGISTERED_SUPPLEMENT", _B_RETEST_PATHS,
    )
    meaning = json.loads(proved.semantics_json)
    assert meaning["original_obligation_id"] == original.obligation_id
    assert meaning["all"] == {
        "episode_low_fen_gte": 2075,
        "confirmation": {"any": ["LOWER_WICK_GTE_0.50", "STABILIZATION_BULLISH"]},
        "confirmation_volume_ratio_lte": "0.80",
        "volume_baseline": "PRIOR_FIVE_TRADING_SESSIONS_SAME_FIVE_MINUTE_SLOT",
    }
    assert before == after
    source_path = "source." + original.clause_id
    assert [row.code for row in baseline.issues if row.path == source_path] == [
        "SOURCE_CONTEXT_UNVERIFIED", "DAILY_SOURCE_CLAUSE_REQUIRED",
    ]
    assert tuple(row for row in baseline.issues if row.path != source_path) == current.issues
    assert current.status == "BLOCKED" and not current.authority_granted


@pytest.mark.parametrize("invalid", (
    "one-field", "two-fields", "source", "version", "wrong-obligation",
    "field-unbound", "duplicate-binding", "duplicate-supplement-id",
))
def test_archived_route_b_retest_rejects_incomplete_or_substituted_proof(
    august_13_archive, invalid,
):
    from trade_plan_monitor.state.source_coverage_authority import (
        validate_source_bound_clarifications,
    )

    source, draft, _, _, _, mapping = august_13_archive
    text = source.decode()
    count = {"one-field": 1, "two-fields": 2}.get(invalid, 3)
    selected = _with_retest_supplements(mapping, _B_RETEST_PATHS[-count:])
    if invalid == "source":
        text = "X" + text[1:]
    elif invalid == "version":
        draft = draft.model_copy(update={"version": 2})
    elif invalid == "wrong-obligation":
        selected = selected.model_copy(update={"supplements": tuple(
            row.model_copy(update={"obligation_id": "0" * 64})
            if row.path == _B_RETEST_PATHS[0] else row
            for row in selected.supplements
        )})
    elif invalid == "field-unbound":
        selected = selected.model_copy(update={"bindings": tuple(
            binding for binding in selected.bindings if binding.path != _B_RETEST_PATHS[0]
        )})
    elif invalid == "duplicate-binding":
        duplicated = next(row for row in selected.bindings if row.path == _B_RETEST_PATHS[0])
        selected = selected.model_copy(update={"bindings": (*selected.bindings, duplicated)})
    elif invalid == "duplicate-supplement-id":
        field = next(row for row in selected.supplements if row.path == _B_RETEST_PATHS[0])
        selected = selected.model_copy(update={"supplements": (*selected.supplements, field)})
    if invalid not in {"field-unbound", "duplicate-binding"}:
        with pytest.raises(ValueError):
            validate_source_bound_clarifications(draft, selected.supplements, text)
    if invalid == "source":
        # The ordinary mapping already rejects different source bytes.
        return
    current = assess_source_coverage(draft, selected, text, origin="HUMAN")
    obligation, = (row for row in current.obligations if (row.start, row.end) == _B_RETEST_SPAN)
    assert obligation.state == "UNRESOLVED"
    assert current.status == "BLOCKED" and not current.authority_granted


def test_archived_route_b_retest_requires_registered_proof_on_draft_save(state, august_13_archive):
    from tests.integration.test_source_coverage_authority_save import _NOW

    from trade_plan_monitor.state.daily_review_store import save_daily_draft
    from trade_plan_monitor.state.source_coverage_authority import (
        SourceCoverageAuthorityError,
        read_version_coverage,
        require_current_coverage,
    )
    from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore

    source, draft, _, _, _, archived_mapping = august_13_archive
    source = source.decode()
    mapping = _with_retest_supplements(archived_mapping, _B_RETEST_PATHS)
    with pytest.raises(ValueError, match="separate registered human operation"):
        with state.work() as work:
            save_daily_draft(work, draft, mapping=mapping, source_text=source, clock=lambda: _NOW)
    digest = daily_draft_content_sha256(draft)
    registry_id = daily_hash(
        "daily-human-supplements-v1", {"symbol": draft.symbol, "content_hash": digest},
    )
    with state.work() as work:
        work.daily.save(
            registry_id, kind="DRAFT", symbol=draft.symbol, lineage=digest, expected_revision=0,
            payload={"source": "EXPLICIT_HUMAN_OPERATION", "content_hash": digest,
                     "supplements": [row.model_dump(mode="json") for row in mapping.supplements]},
        )
        identity = save_daily_draft(
            work, draft, mapping=mapping, source_text=source, clock=lambda: _NOW,
        )
        work.commit()
    with state.work() as work:
        details = work.plans.get_version_details(identity)
        proof = read_version_coverage(work, details)
        verified, = (row for row in proof.assessment.obligations
                     if (row.start, row.end) == _B_RETEST_SPAN)
        assert verified.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT"
        assert proof.assessment.status == "BLOCKED" and not proof.assessment.authority_granted
        assert details.status == "DRAFT" and details.review_id is None
        with pytest.raises(SourceCoverageAuthorityError, match="SOURCE_COVERAGE_REQUIRED"):
            require_current_coverage(work, details)

    with state.work() as work:
        registered = work.daily.get(registry_id)
        work.daily.save(
            registry_id, kind="DRAFT", symbol=draft.symbol, lineage=digest,
            expected_revision=registered["revision"],
            payload={**registered["payload"], "supplements": [
                row.model_dump(mode="json") for row in archived_mapping.supplements
            ]},
        )
        work.commit()

    with state.work() as work:
        details = work.plans.get_version_details(identity)
        conn = work.daily.session.connection()
        before_read = conn.exec_driver_sql("SELECT total_changes()").scalar_one()
        with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_REQUIRED$"):
            read_version_coverage(work, details)
        assert SourceCoverageStore(work.daily.session).latest(identity) == proof
        assert details.status == "DRAFT" and details.review_id is None
        assert conn.exec_driver_sql("SELECT total_changes()").scalar_one() == before_read
