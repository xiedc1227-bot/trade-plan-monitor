"""Replay one pinned X02 candidate and measure its formal source gap offline."""

import json
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.unit.test_daily_conditions import _x09_series
from tests.unit.test_explicit_conditions import _bar
from tests.unit.test_x02_buy_condition_offline import _daily_prices
from tests.unit.test_x02_buy_volume_offline import _SESSIONS, _SHANGHAI

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailyMapping,
    daily_contract_bindings,
    daily_source_clauses,
)
from trade_plan_monitor.ai.loop_plan_extraction import OpeningAccountFacts, validate_opening_evidence
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_coverage_core import analyze_source
from trade_plan_monitor.ai.source_resolution import recover_zero_inventory
from trade_plan_monitor.ai.source_x02_buy_condition_offline import (
    evaluate_x02_buy_condition_offline,
)
from trade_plan_monitor.ai.source_x02_buy_offline import analyze_x02_buy_source_offline
from trade_plan_monitor.ai.source_x02_buy_volume_offline import evaluate_x02_buy_volume_offline
from trade_plan_monitor.ai.source_x02_risk_offline import analyze_x02_risk_source_offline
from trade_plan_monitor.ai.source_x02_sell_offline import analyze_x02_sell_source_offline
from trade_plan_monitor.decision.daily_risk import advance_daily_risks, risk_execution
from trade_plan_monitor.decision.quantity_policy import calculate_quantity
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.market_quantity_rules import official_buy_grid
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "plan_assurance"
_SOURCE_SHA = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_CANDIDATE_SHA = "217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8"
_CONTENT_SHA = "b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d"
_X02_GRID_SESSION = date(2026, 11, 6)
_X02_BUY_GRID_SPAN = (2132, 2243)
_X02_BUY_GRID_TREATMENT = "RETAINED_X02_BUY_REQUIRES_VERIFIED_GRID_INTERSECTION"
_X02_BUY_MISSING_GRID_SPAN = (2244, 2284)
_X02_BUY_MISSING_GRID_TREATMENT = "RETAINED_X02_BUY_BLOCKS_MISSING_GRID_WITHOUT_RESIZING"
_KNOWN_LOTS = {"known": True, "total_qty": 200, "core_qty": 100, "tactical_qty": 100,
               "sellable_core": 100, "sellable_tactical": 100}


@pytest.fixture(scope="module")
def pinned():
    source = (_FIXTURES / "pma-x02-source.txt").read_bytes()
    candidate = (_FIXTURES / "pma-x02-candidate.json").read_bytes()
    assert sha256(source).hexdigest() == _SOURCE_SHA
    assert sha256(candidate).hexdigest() == _CANDIDATE_SHA
    plan = load_plan_json(candidate)
    draft = load_daily_draft_json(candidate.decode("utf-8"))
    assert dump_plan_json(plan).encode("utf-8") == candidate
    assert draft.to_executable() == plan
    assert unified_plan_content_sha256(plan) == daily_draft_content_sha256(draft) == _CONTENT_SHA
    return source, plan, draft


def test_same_candidate_for_all_offline_source_bindings(pinned):
    source, plan, _ = pinned
    binders = (analyze_x02_buy_source_offline, analyze_x02_sell_source_offline,
               analyze_x02_risk_source_offline)
    proofs = tuple(bind(plan, source, source_sha256=_SOURCE_SHA) for bind in binders)
    assert tuple(proof.source_span for proof in proofs) == (
        (596, 1023), (1024, 1431), (1432, 1977),
    )
    for proof in proofs:
        assert proof.source_sha256 == _SOURCE_SHA
        assert proof.candidate_content_hash == _CONTENT_SHA
        assert proof.status == "PARTIAL_OFFLINE" and proof.authority_granted is False
    assert proofs[-1].open_checks == ("LATER_RISK_ELIGIBILITY",)


def _execution_quantities(plan, rule, dates, inventory, *, series=None, **inputs):
    signal = confirm_signal(
        plan, rule, series=series, facts=(), previous=(), session_dates=dates,
        plan_version_id="x02-synthetic", review_id="x02-synthetic", **inputs,
    )
    return tuple(check_execution(
        plan, signal, inventory=inventory, quote_fen=949,
        evaluated_at=datetime.combine(day, time(10), _SHANGHAI),
        tradable=True, risk_blocked=False, risk_known=True,
    )["executable_qty"] for day in dates)


def test_same_candidate_buy_keeps_one_D_and_next_session_only(pinned):
    source, plan, _ = pinned
    dates = _SESSIONS[:21]
    series = _daily_prices(dates, dict.fromkeys(dates, 100), prior_close=1100, current_close=1000)
    result = evaluate_x02_buy_condition_offline(plan, source, series, source_sha256=_SOURCE_SHA)
    assert result.target_session == result.volume.target_session == dates[-1]
    assert result.cutoff == result.volume.cutoff == series.cutoff
    assert result.candidate_content_hash == _CONTENT_SHA
    assert result.authority_granted is False
    assert (result.price.outcome, result.ma.outcome, result.volume.outcome, result.outcome) == (
        "SATISFIED", "UNSATISFIED", "SATISFIED", "SATISFIED",
    )

    day = dates[-1]
    execution_dates = day, *_SESSIONS[21:23]
    assert _execution_quantities(
        plan, plan.ordinary_rules[0], execution_dates, {"known": True, "total_qty": 0},
        series=series,
    ) == (0, 100, 0)


def test_x02_ma60_first_value_requires_sixty_certified_daily_observations(pinned):
    source, plan, _ = pinned
    assert source[410:425] == b"MA60 period 60,"
    assert plan.monitoring.indicator_formula_version == "daily-ta-v2"
    assert PARAMETERS["MA60"] == {"period": 60}

    series = _x09_series([1000] * 59 + [1060], 100)
    assert series.symbol == plan.symbol
    calculated = calculate_daily_ta_v2(series)
    assert len(calculated) == 60
    assert all(row["MA60"] is None for row in calculated[:59])
    assert calculated[59]["MA60"] == Decimal("10.01")


def test_x02_ma60_source_proves_only_the_registered_formula_declaration(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    row, = (row for row in analysis.obligations if (row.start, row.end) == (410, 425))
    assert (row.excerpt, row.state, row.kind, row.scope, row.paths) == (
        "MA60 period 60,", "MAPPED", "RELATION", "PLAN", (),
    )
    assert dict(json.loads(row.semantics_json)["expected"])["monitoring.indicator_formula_version"] == (
        "daily-ta-v2"
    )
    rsi, = (row for row in analysis.obligations if (row.start, row.end) == (426, 446))
    assert rsi.group_id != row.group_id and not rsi.paths
    assert not analysis.authority_granted


@pytest.mark.parametrize("change", ["source", "registry"])
def test_x02_ma60_source_rejects_period_59(pinned, monkeypatch, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if change == "source":
        source = source.replace("MA60 period 60,", "MA60 period 59,", 1)
        assert source.encode("utf-8") != raw_source
    else:
        monkeypatch.setitem(PARAMETERS, "MA60", {"period": 59})

    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    row, = (row for row in analysis.obligations if (row.start, row.end) == (410, 425))
    assert row.state == "UNRESOLVED" and not row.paths
    assert not analysis.authority_granted


def test_x02_rsi14_first_value_requires_fifteen_certified_daily_observations(pinned):
    source, plan, _ = pinned
    assert source[426:441] == b"RSI14 period 14"
    assert plan.monitoring.indicator_formula_version == "daily-ta-v2"
    assert PARAMETERS["RSI14"] == {"period": 14}

    series = _x09_series(list(range(1000, 1015)), 100)
    assert series.symbol == plan.symbol
    calculated = calculate_daily_ta_v2(series)
    assert len(calculated) == 15
    assert all(row["RSI14"] is None for row in calculated[:14])
    assert calculated[14]["RSI14"] == Decimal("100")


def test_x02_rsi14_source_proves_only_the_registered_formula_declaration(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    row, = (row for row in analysis.obligations if (row.start, row.end) == (426, 446))
    assert (row.excerpt, row.state, row.kind, row.scope, row.paths) == (
        "RSI14 period 14 and ", "MAPPED", "RELATION", "PLAN", (),
    )
    assert dict(json.loads(row.semantics_json)["expected"])["monitoring.indicator_formula_version"] == (
        "daily-ta-v2"
    )
    macd, = (row for row in analysis.obligations if (row.start, row.end) == (446, 472))
    assert macd.group_id != row.group_id and macd.paths == ("monitoring.macd_min_observations",)
    assert not analysis.authority_granted


@pytest.mark.parametrize("change", ["source", "registry"])
def test_x02_rsi14_source_rejects_period_13(pinned, monkeypatch, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if change == "source":
        source = source.replace("RSI14 period 14 and ", "RSI14 period 13 and ", 1)
        assert source.encode("utf-8") != raw_source
    else:
        monkeypatch.setitem(PARAMETERS, "RSI14", {"period": 13})

    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    row, = (row for row in analysis.obligations if row.start <= 426 < 441 <= row.end)
    assert row.state == "UNRESOLVED" and not row.paths
    if change == "registry":
        ma60, = (row for row in analysis.obligations if (row.start, row.end) == (410, 425))
        assert ma60.state == "MAPPED"
    assert not analysis.authority_granted


def test_x02_fixed_buy_quantity_matches_dated_local_grid(pinned):
    source, plan, _ = pinned
    assert source[2133:2243] == (
        b"Apply only verified official buying minimum/increment "
        b"intersected with the positive 100-share simulation grid;"
    )
    buy = next(rule for rule in plan.ordinary_rules if rule.side == "BUY")
    assert plan.symbol == "600000.SH" and buy.quantity == 100

    grid = official_buy_grid(plan.symbol, _X02_GRID_SESSION)
    assert grid is not None
    assert grid.version == "cn-equity-buy-grid-2026-07-06"
    assert grid.content_hash == "1d876e3d60ce25581263c35e9a5037933eff827943b553942aa14dfa3327daf4"
    assert (grid.minimum, grid.increment) == (100, 100)
    assert legal_quantity_floor(buy.quantity, minimum=grid.minimum,
                                increment=grid.increment) == buy.quantity


@pytest.mark.parametrize(("minimum", "blocker"), [
    (200, "MARKET_QUANTITY_BELOW_MINIMUM"),
    (50, "MARKET_QUANTITY_INCOMPATIBLE"),
    (None, "MARKET_RULES_UNKNOWN"),
])
def test_x02_ordinary_buy_execution_checks_the_whole_grid(pinned, monkeypatch, minimum, blocker):
    _, plan, _ = pinned
    buy = next(rule for rule in plan.ordinary_rules if rule.side == "BUY")
    history = (_X02_GRID_SESSION - timedelta(days=offset) for offset in range(29, 0, -1))
    sessions = tuple(day for day in history if day.weekday() < 5)[-21:]
    series = _daily_prices(sessions, dict.fromkeys(sessions, 100),
                           prior_close=1100, current_close=1000)
    signal = confirm_signal(
        plan, buy, series=series, facts=(), previous=(),
        session_dates=(*sessions, _X02_GRID_SESSION),
        plan_version_id="x02-synthetic", review_id="x02-synthetic",
    )
    assert signal is not None and signal["state"] == "CONFIRMED"
    assert signal["confirmation_kind"] == "OFFICIAL_DAILY_CLOSE"
    assert signal["confirmed_trade_date"] == "2026-11-05"
    assert signal["execution_date"] == _X02_GRID_SESSION.isoformat()
    assert signal["planned_qty"] == buy.quantity == 100

    grid = official_buy_grid(plan.symbol, _X02_GRID_SESSION)
    assert grid is not None and (grid.minimum, grid.increment) == (100, 100)
    assert legal_quantity_floor(100, minimum=grid.minimum, increment=grid.increment) == 100
    execution_inputs = dict(
        inventory=_KNOWN_LOTS, quote_fen=1000,
        evaluated_at=datetime.combine(_X02_GRID_SESSION, time(10), _SHANGHAI),
        tradable=True, risk_blocked=False, risk_known=True,
    )
    valid_grid = check_execution(plan, signal, **execution_inputs)
    assert (valid_grid["state"], valid_grid["planned_qty"], valid_grid["executable_qty"]) == (
        "READY", 100, 100,
    )
    assert not valid_grid["blockers"]

    if minimum is None:
        monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    else:
        # Change only the minimum returned by the local table, including imported getters.
        monkeypatch.setattr(market_quantity_rules, "MarketQuantityRules",
                            lambda **values: type(grid)(**dict(values, minimum=minimum)))
        changed_grid = official_buy_grid(plan.symbol, _X02_GRID_SESSION)
        assert changed_grid == grid.model_copy(update={"minimum": minimum})
        assert changed_grid.content_hash != grid.content_hash
        assert legal_quantity_floor(100, minimum=minimum, increment=changed_grid.increment) is None

    blocked = check_execution(plan, signal, **execution_inputs)
    assert (blocked["state"], blocked["planned_qty"], blocked["executable_qty"]) == (
        "CONFIRMED", 100, 0,
    )
    assert blocked["blockers"] == [blocker]


@pytest.mark.parametrize(("execution_day", "expected_quantity"), [
    (date(2026, 7, 3), 100),
    (date(2026, 7, 6), 0),
])
def test_ordinary_buy_unavailable_grid_at_effective_date(
    pinned, monkeypatch, execution_day, expected_quantity,
):
    _, plan, _ = pinned
    preceding = (execution_day - timedelta(days=offset) for offset in range(35, 0, -1))
    history = tuple(day for day in preceding if day.weekday() < 5)[-21:]
    plan = plan.model_copy(update={
        "activation": plan.activation.model_copy(update={"start_date": history[0]}),
    })
    series = _daily_prices(history, dict.fromkeys(history, 100),
                           prior_close=1100, current_close=1000)
    assert (official_buy_grid(plan.symbol, execution_day) is None) == (expected_quantity == 100)
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    assert _execution_quantities(plan, plan.ordinary_rules[0], (history[-1], execution_day),
                                 _KNOWN_LOTS, series=series) == (0, expected_quantity)


@pytest.mark.parametrize("missing", ["minimum", "increment"])
def test_x02_buy_grid_missing_input_blocks_without_resizing(pinned, missing):
    source, plan, _ = pinned
    assert source[slice(*_X02_BUY_MISSING_GRID_SPAN)] == b"missing data blocks instead of resizing."
    buy = next(rule for rule in plan.ordinary_rules if rule.side == "BUY")
    grid = official_buy_grid(plan.symbol, _X02_GRID_SESSION)
    assert grid is not None
    grid_inputs = {"minimum": grid.minimum, "increment": grid.increment}
    grid_inputs[missing] = None

    result = calculate_quantity(
        base_quantity=buy.quantity, regime="NORMAL_TRANSITION", capacity=plan.position.max_qty,
        condition="SATISFIED", risk="UNSATISFIED", route_blocker=None, **grid_inputs,
    )
    assert result.blockers == ("MARKET_RULES_UNKNOWN",)
    assert result.base_quantity == buy.quantity == 100
    assert result.candidate_quantity is None and result.authorized_quantity == 0


def test_same_candidate_sell_keeps_both_leaves_on_the_current_bar(pinned):
    _, plan, _ = pinned
    sell = plan.ordinary_rules[1]
    target = datetime(2026, 11, 5, 9, 50, tzinfo=_SHANGHAI)
    later = target + timedelta(minutes=5)
    history = tuple(_bar(target - timedelta(minutes=i), 100, symbol=plan.symbol)
                    for i in (15, 10, 5))
    matching = (*history, _bar(target, 150, close=949, symbol=plan.symbol))
    price_only = (*history, _bar(target, 100, close=949, symbol=plan.symbol))
    volume_only = (*price_only, _bar(later, 150, close=950, symbol=plan.symbol))

    match = evaluate_unified_condition(sell.condition, None, bars=matching, target=target)
    assert match.outcome == "SATISFIED"
    assert match.children[0].bar_ids[-1] == match.children[1].bar_ids[-1]
    for bars, at, expected in (
        (price_only, target, ("SATISFIED", "UNSATISFIED")),
        (volume_only, later, ("UNSATISFIED", "SATISFIED")),
    ):
        result = evaluate_unified_condition(sell.condition, None, bars=bars, target=at)
        assert result.outcome == "UNSATISFIED"
        assert tuple(leaf.outcome for leaf in result.children) == expected

    dates = target.date(), target.date() + timedelta(days=1)
    assert _execution_quantities(
        plan, sell, dates, _KNOWN_LOTS, bars=matching, target=target,
    ) == (100, 0)


@pytest.mark.parametrize(("sellable", "executable", "blockers"), [
    (None, 0, ["SELLABLE_QUANTITY_UNKNOWN"]),
    (0, 0, ["TACTICAL_SELLABLE_INSUFFICIENT"]),
    (100, 100, []),
], ids=["unknown", "verified-zero", "verified-100"])
def test_x02_sell_requires_verified_sellable_holdings(pinned, sellable, executable, blockers):
    source, plan, _ = pinned
    assert source[572:595] == b" and sellableinventory."
    sell = next(rule for rule in plan.ordinary_rules if rule.side == "SELL")
    target = datetime(2026, 11, 5, 9, 50, tzinfo=_SHANGHAI)
    history = tuple(_bar(target - timedelta(minutes=i), 100, symbol=plan.symbol)
                    for i in (15, 10, 5))
    bars = (*history, _bar(target, 150, close=949, symbol=plan.symbol))
    signal = confirm_signal(
        plan, sell, series=None, facts=(), previous=(), session_dates=(target.date(),),
        plan_version_id="x02-synthetic", review_id="x02-synthetic", bars=bars, target=target,
    )
    assert signal is not None and signal["state"] == "CONFIRMED"

    result = check_execution(
        plan, signal, inventory=dict(_KNOWN_LOTS, sellable_tactical=sellable),
        quote_fen=949, evaluated_at=target, tradable=True, risk_blocked=False, risk_known=True,
    )
    assert result["planned_qty"] == signal["planned_qty"] == 100
    assert (result["executable_qty"], result["blockers"]) == (executable, blockers)


def test_same_candidate_risk_requires_two_verified_strict_closes(pinned):
    _, plan, _ = pinned
    dates = tuple(date(2026, 11, day) for day in (5, 6, 9, 10))

    def advance(previous, session, price, suspended=()):
        return advance_daily_risks(
            plan, previous=previous, close_date=dates[session], close_fen=price,
            basis_id="x02-synthetic", session_dates=dates, suspended_dates=suspended, facts=(),
        )

    first = advance((), 0, 899)
    paired = advance(first, 1, 898)
    assert first[0]["status"] == "PENDING"
    assert advance(first, 1, 900)[0]["status"] == "OBSERVATION"
    (gap,) = advance(first, 2, 898)
    assert gap["status"] == "PENDING"
    assert gap["blockers"] == ["NEXT_OFFICIAL_CLOSE_UNVERIFIED"]
    (resumed,) = advance(first, 2, 898, dates[1:2])
    assert resumed["status"] == "CONFIRMED"
    assert resumed["earliest_execution_date"] == str(dates[3])
    assert paired[0]["status"] == "CONFIRMED"
    assert paired[0]["earliest_execution_date"] == str(dates[2])
    assert (paired[0]["target_core_qty"], paired[0]["target_tactical_qty"]) == (0, 0)
    for state, at, expected in (
        (first, datetime.combine(dates[1], time(10), _SHANGHAI), ("NONE", 0, 0)),
        (paired, datetime.combine(dates[1], time(16), _SHANGHAI), ("WAITING", 0, 0)),
        (paired, datetime(2026, 11, 7, 10, tzinfo=_SHANGHAI), ("WAITING", 0, 0)),
        (paired, datetime.combine(dates[2], time(10), _SHANGHAI), ("RISK_EXIT", 100, 100)),
    ):
        result = risk_execution(state, plan=plan, inventory=_KNOWN_LOTS, tradable=True,
                                evaluated_at=at)
        assert (result["status"], result["core_qty"], result["tactical_qty"]) == expected


_CAP_PATH = "position.max_qty"
_CAP_CLAUSE = (120, 186)
_CAP_SENTENCE = "The maximum total position is 3000 shares;"
_ALLOCATION_SPAN = (187, 227)
_ALLOCATION_EXCERPT = "no CORE/TACTICAL allocation is supplied."
_ALLOCATION_FIELDS = (
    "core_target_qty", "tactical_target_qty", "allocation_provenance", "allocation_evidence",
)
_DAILY_SOURCE_CLAUSE = (228, 343)
_DAILY_SOURCE_SPAN = (267, 343)
_DAILY_SOURCE_FIELDS = (
    ("monitoring.price_basis", "QFQ"),
    ("monitoring.source_requirement", "ONE_VERIFIED_PROVIDER"),
)
_MONITORING_CLAUSE = (344, 393)
_MONITORING_FIELDS = (
    ("monitoring.comparability_requirement", "CURRENT_QUOTE_BASIS"),
    ("monitoring.indicator_formula_version", "daily-ta-v2"),
)
_MACD_CLAUSE = (426, 510)
_MACD_SPAN = (446, 472)
_MACD_PATH = "monitoring.macd_min_observations"
_PLAN_DECLARATION_PATHS = {
    (0, 67): ("symbol", "market"),
    (68, 119): ("activation.mode", "activation.start_date", "activation.end_date"),
    (228, 343): ("trading_rules.tick_size_fen",),
    (511, 557): ("trading_rules.special_state_restrictions",),
    (558, 595): ("trading_rules.settlement",),
}


def _position_mapping(draft, source, *, claimed_span=None):
    clauses = daily_source_clauses(source)
    bindings = ()
    if claimed_span is not None:
        cap, = (clause for clause in clauses if (clause.start, clause.end) == claimed_span)
        clauses = tuple(
            clause.model_copy(update={"disposition": "POLICY", "paths": (_CAP_PATH,)})
            if clause == cap else clause for clause in clauses
        )
        bindings = (DailyFieldBinding(
            path=_CAP_PATH, value=3000, origin="SOURCE", unit="SHARES",
            clause_ids=(cap.clause_id,), supplement_id=None,
        ),)
    return DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=clauses, bindings=bindings, supplements=(),
    )


@pytest.mark.parametrize("claimed_span", [None, _CAP_CLAUSE], ids=["unbound", "exact-binding"])
def test_same_candidate_proves_plan_and_sell_declarations_and_stays_blocked(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source, claimed_span=claimed_span)
    analysis = analyze_source(draft, mapping, source)
    (cap_clause,) = (clause for clause in mapping.clauses
                     if (clause.start, clause.end) == _CAP_CLAUSE)
    expected = {
        path: frozenset({row.clause_id})
        for row in mapping.clauses
        for path in _PLAN_DECLARATION_PATHS.get((row.start, row.end), ())
    }
    expected[_CAP_PATH] = frozenset({cap_clause.clause_id})
    priority_clause, = (row for row in mapping.clauses
                        if (row.start, row.end) == _RISK_PRIORITY_CLAUSE)
    expected[_RISK_PRIORITY_PATH] = frozenset({priority_clause.clause_id})
    conflict_clause, = (row for row in mapping.clauses
                        if (row.start, row.end) == _ORDINARY_CONFLICT_CLAUSE)
    expected[_ORDINARY_CONFLICT_PATH] = frozenset({conflict_clause.clause_id})
    monitoring, = (row for row in mapping.clauses if (row.start, row.end) == _MONITORING_CLAUSE)
    expected.update((path, frozenset({monitoring.clause_id})) for path, _ in _MONITORING_FIELDS)
    expected[_BUY_REFERENCE_FORMULA_PATH] = frozenset({monitoring.clause_id})
    daily_source, = (row for row in mapping.clauses
                      if (row.start, row.end) == _DAILY_SOURCE_CLAUSE)
    expected.update((path, frozenset({daily_source.clause_id})) for path, _ in _DAILY_SOURCE_FIELDS)
    macd, = (row for row in mapping.clauses if (row.start, row.end) == _MACD_CLAUSE)
    expected[_MACD_PATH] = frozenset({macd.clause_id})
    assert analysis.proven_paths == (
        expected | _sell_source_owners(mapping.clauses) | _buy_execution_owners(mapping.clauses)
        | _buy_ma20_owner(mapping.clauses)
        | _buy_d_offset_owners(mapping.clauses)
        | _buy_declaration_owners(mapping.clauses)
        | _buy_range_owners(mapping.clauses)
        | _buy_ma_owners(mapping.clauses)
        | _buy_volume_owners(mapping.clauses)
        | _buy_trigger_owners(mapping.clauses)
        | _buy_confirmation_owner(mapping.clauses)
        | _risk_pair_owners(mapping.clauses)
        | _risk_zone_owners(mapping.clauses)
        | _risk_resumption_owner(mapping.clauses)
        | _risk_retained_target_owners(mapping.clauses)
        | _risk_exclusions_owner(mapping.clauses)
        | _risk_exit_owner(mapping.clauses)
        | {_RISK_SCOPE_EVIDENCE_PATH: frozenset(
            row.clause_id for row in mapping.clauses
            if (row.start, row.end) in _RISK_SCOPE_EVIDENCE_CLAUSES
        )}
    )
    assert len(analysis.proven_paths) == 84
    prefix, cap = sorted(
        (row for row in analysis.obligations if row.clause_id == cap_clause.clause_id),
        key=lambda row: row.start,
    )
    assert (cap.start, cap.end, cap.excerpt, cap.state, cap.paths) == (
        144, 186, _CAP_SENTENCE, "MAPPED", (_CAP_PATH,),
    )
    assert (prefix.start, prefix.end, prefix.excerpt, prefix.state, prefix.paths) == (
        120, 144, "with manual activation. ", "MAPPED", (),
    )
    assert prefix.kind == "RELATION" and prefix.scope == "PLAN"
    assert json.loads(prefix.semantics_json)["treatment"] == (
        "EXPLICIT_REVIEWED_ACTIVATION_REQUIRED"
    )
    rules = {
        (row.start, row.end): (row.paths, row.state)
        for row in analysis.obligations if 228 <= row.start < 596
    }
    assert rules[228, 267] == (("trading_rules.tick_size_fen",), "MAPPED")
    assert rules[_DAILY_SOURCE_SPAN] == (tuple(path for path, _ in _DAILY_SOURCE_FIELDS), "MAPPED")
    assert rules[_MACD_SPAN] == ((_MACD_PATH,), "MAPPED")
    assert rules[_D_DEFINITION_SPAN] == ((), "MAPPED")
    assert rules[_D_OFFSET_SPAN] == (_D_OFFSET_PATHS, "MAPPED")
    assert rules[521, 557] == (("trading_rules.special_state_restrictions",), "MAPPED")
    assert rules[558, 572] == (("trading_rules.settlement",), "MAPPED")
    assert rules[410, 425] == ((), "MAPPED")
    assert rules[426, 446] == ((), "MAPPED")
    assert rules[572, 595] == ((), "MAPPED")
    assert Counter(row.state for row in analysis.obligations) == {
        "MAPPED": 41, "CONTEXT_VERIFIED": 5,
    }

    result = assess_source_coverage(draft, mapping, source)
    assert result.source_hash == _SOURCE_SHA and result.content_hash == _CONTENT_SHA
    assert result.status == "BLOCKED" and result.authority_granted is False
    assert not result.coverage_complete
    assert "SOURCE_RELATION_MISMATCH" not in {issue.code for issue in result.issues}
    issues = Counter(issue.code for issue in result.issues)
    assert issues["SOURCE_CONTEXT_UNVERIFIED"] == 0
    assert issues["DAILY_SOURCE_BINDING_REQUIRED"] == (94 if claimed_span is None else 93)
    assert issues["DAILY_SOURCE_CLAUSE_REQUIRED"] == (31 if claimed_span is None else 30)


def test_same_candidate_cap_binding_rejects_the_wrong_clause(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source, claimed_span=_ALLOCATION_SPAN)
    result = assess_source_coverage(draft, mapping, source)
    assert any(issue.path == _CAP_PATH and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


def test_x02_unspecified_allocation_verifies_nulls_as_context(pinned):
    raw_source, plan, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    result = assess_source_coverage(draft, mapping, source)
    row, = (row for row in result.obligations if (row.start, row.end) == _ALLOCATION_SPAN)
    assert (row.excerpt, row.state, row.kind, row.scope, row.paths, row.relation_ids) == (
        _ALLOCATION_EXCERPT, "CONTEXT_VERIFIED", "CONTEXT", "PLAN", (), (),
    )
    expected = dict(json.loads(row.semantics_json)["expected"])
    assert expected == {
        "symbol": plan.symbol, "market": plan.market,
        **dict.fromkeys(f"position.{field}" for field in _ALLOCATION_FIELDS),
    }
    assert all(getattr(plan.position, field) is None for field in _ALLOCATION_FIELDS)
    account = OpeningAccountFacts(inventory_quantity=None, lots=(), cash_fen=None, snapshot_at=None)
    assert recover_zero_inventory(account, source).inventory_quantity is None
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("changes", [
    {"core_target_qty": 0}, {"tactical_target_qty": 0},
    {"core_target_qty": 0, "tactical_target_qty": 0},
    {"allocation_provenance": "PROPOSED"}, {"allocation_evidence": "Proposed allocation."},
], ids=["core-zero", "tactical-zero", "both-zero", "claimed-provenance", "claimed-evidence"])
def test_x02_unspecified_allocation_rejects_values_in_place_of_nulls(pinned, changes):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    raw["position"].update(changes)
    changed = type(draft).model_validate(raw)
    assert changed.to_executable() is not None
    result = assess_source_coverage(changed, _position_mapping(changed, source), source)
    row, = (row for row in result.obligations if (row.start, row.end) == _ALLOCATION_SPAN)
    assert row.state == "CONFLICT" and not row.paths
    assert any(issue.code == "SOURCE_RELATION_MISMATCH"
               and (issue.start, issue.end) == _ALLOCATION_SPAN for issue in result.issues)
    assert not result.authority_granted


def test_x02_rewritten_allocation_cannot_inherit_the_context_proof(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(
        _ALLOCATION_EXCERPT, "CORE and TACTICAL are each allocated 0 shares.", 1,
    )
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(row.state == "CONTEXT_VERIFIED" and "TACTICAL" in row.excerpt
                   for row in result.obligations)
    assert not result.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("3000 shares;", "3100 shares;"),
    ("600000.SH", "600001.SH"),
    ("on SSE,", "on SZSE,"),
    (_CAP_SENTENCE, "If approved, the maximum total position is 3000 shares;"),
    (_CAP_SENTENCE, "The maximum total position is 3000 shares if approved;"),
    (_CAP_SENTENCE, '"The maximum total position is 3000 shares";'),
    ("This independent", "Historical example: This independent"),
    ("allocation is supplied.", "allocation is supplied. This cap is pending review."),
])
def test_cap_proof_requires_matching_value_identity_and_complete_preamble(
    pinned, original, replacement,
):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    mapping = _position_mapping(draft, source)
    analysis = analyze_source(draft, mapping, source)
    assert _CAP_PATH not in analysis.proven_paths
    if original in {"600000.SH", "on SSE,"}:
        assert not {"symbol", "market"} & analysis.proven_paths.keys()
    assert not analysis.authority_granted


@pytest.mark.parametrize("replacement", [
    "with automatic activation.",
    "with optional manual activation.",
    "with manual activation unless a scheduler starts it.",
    "\"with manual activation.\"",
])
def test_simulated_plan_does_not_prove_changed_activation_requirement(pinned, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace("with manual activation.", replacement, 1)
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(
        row.semantics_json and "EXPLICIT_REVIEWED_ACTIVATION_REQUIRED" in row.semantics_json
        for row in analysis.obligations
    )
    assert not analysis.authority_granted


def test_same_candidate_exact_plan_bindings_pass_the_source_relation_gate(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    trial = _position_mapping(draft, source, claimed_span=_CAP_CLAUSE)
    values = {
        "symbol": "600000.SH", "market": "SSE", "activation.mode": "DATE_RANGE",
        "activation.start_date": "2026-11-02", "activation.end_date": "2026-12-31",
        "trading_rules.tick_size_fen": 1,
        "trading_rules.special_state_restrictions": "BLOCK_UNVERIFIED",
        "trading_rules.settlement": "NEXT_EXCHANGE_SESSION",
    }
    clauses = []
    bindings = list(trial.bindings)
    for row in trial.clauses:
        paths = _PLAN_DECLARATION_PATHS.get((row.start, row.end))
        if paths is not None:
            row = row.model_copy(update={"disposition": "POLICY", "paths": paths})
            bindings.extend(DailyFieldBinding(
                path=path, value=values[path], origin="SOURCE", unit="JSON",
                clause_ids=(row.clause_id,), supplement_id=None,
            ) for path in paths)
        clauses.append(row)
    trial = trial.model_copy(update={"clauses": tuple(clauses), "bindings": tuple(bindings)})
    result = assess_source_coverage(draft, trial, source)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.source_hash == _SOURCE_SHA and result.content_hash == _CONTENT_SHA
    assert not any(issue.path in values for issue in result.issues)
    assert "SOURCE_RELATION_MISMATCH" not in {issue.code for issue in result.issues}


@pytest.mark.parametrize(("original", "replacement"), [
    ("2026-11-02", "2026-11-03"),
    ("2026-12-31", "2026-12-30"),
    (" inclusive,", " exclusive,"),
    ("valid from", "suggested from"),
])
def test_preamble_date_proof_rejects_changed_bounds_and_qualifications(
    pinned, original, replacement,
):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(path.startswith("activation.") for path in result.proven_paths)
    assert not result.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("one-fen ticks", "two-fen ticks"),
    ("Unknown special market states block", "Unknown special market states are allowed"),
    ("sales obey T+1", "sales obey T+0"),
])
def test_plan_trading_declarations_reject_unsupported_alternatives(pinned, original, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(path.startswith("trading_rules.") for path in result.proven_paths)
    assert not result.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _DAILY_SOURCE_CLAUSE, _MONITORING_CLAUSE, (394, 409),
], ids=["daily-source", "quote-and-formula", "ma20"])
def test_x02_daily_source_declarations_require_their_own_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = tuple(path for path, _ in _DAILY_SOURCE_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=value, origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(owner.clause_id,), supplement_id=None,
        ) for path, value in _DAILY_SOURCE_FIELDS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == owner else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    row, = (row for row in result.obligations if (row.start, row.end) == _DAILY_SOURCE_SPAN)
    assert (row.excerpt, row.state, row.scope, row.paths) == (
        " Daily conditions use complete official QFQ bars from one verified provider,",
        "MAPPED", "PLAN", fields,
    )
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set() if claimed_span == _DAILY_SOURCE_CLAUSE else set(fields))
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("complete official QFQ", "partial official QFQ"),
    ("complete official QFQ", "complete unofficial QFQ"),
    ("complete official QFQ", "complete official HFQ"),
    ("one verified provider", "two verified providers"),
    ("one verified provider", "one unverified provider"),
], ids=["partial", "unofficial", "other-basis", "multiple-providers", "unverified-provider"])
def test_x02_daily_source_declarations_reject_rewritten_source(pinned, original, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_DAILY_SOURCE_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _MONITORING_CLAUSE, _DAILY_SOURCE_CLAUSE, (394, 409),
], ids=["quote-and-formula", "provider", "ma20"])
def test_x02_monitoring_declarations_require_their_own_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = tuple(path for path, _ in _MONITORING_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=value, origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(owner.clause_id,), supplement_id=None,
        ) for path, value in _MONITORING_FIELDS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == owner else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    row, = (row for row in result.obligations if (row.start, row.end) == _MONITORING_CLAUSE)
    assert (row.excerpt, row.state, row.scope, row.paths) == (
        "comparable to the current quote. Use daily-ta-v2,", "MAPPED", "PLAN",
        (*fields, _BUY_REFERENCE_FORMULA_PATH),
    )
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set() if claimed_span == _MONITORING_CLAUSE else set(fields))
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("comparable to the current quote", "comparable to the prior quote"),
    ("Use daily-ta-v2", "Use daily-ta-v3"),
    ("missing data blocks instead of resizing.", "missing data prevents resizing."),
], ids=["prior-quote", "other-formula", "different-retained-source"])
def test_x02_monitoring_declarations_reject_rewritten_source(pinned, original, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_MONITORING_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _MACD_CLAUSE, (410, 425), (511, 557),
], ids=["macd", "ma60", "d-offset"])
def test_x02_macd_observations_require_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == _MACD_CLAUSE)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    binding = DailyFieldBinding(
        path=_MACD_PATH, value=500, origin="SOURCE", unit="JSON",
        clause_ids=(claimed.clause_id,), supplement_id=None,
    )
    trial = mapping.model_copy(update={
        "bindings": (binding,),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (_MACD_PATH,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    rows = sorted((row for row in result.obligations if row.clause_id == owner.clause_id),
                  key=lambda row: row.start)
    assert [(row.start, row.end, row.excerpt, row.state, row.paths) for row in rows] == [
        (426, 446, "RSI14 period 14 and ", "MAPPED", ()),
        (*_MACD_SPAN, "500 observations for MACD.", "MAPPED", (_MACD_PATH,)),
        (*_D_DEFINITION_SPAN, " D means the latest completed session,", "MAPPED", ()),
    ]
    assert any(issue.path == _MACD_PATH and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in result.issues) is (claimed != owner)
    if claimed == owner:
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("rewrite", [False, True], ids=["candidate", "source"])
def test_x02_macd_observations_reject_changed_value(pinned, rewrite):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if rewrite:
        source = source.replace("500 observations for MACD.", "499 observations for MACD.", 1)
        assert source.encode("utf-8") != raw_source
    else:
        raw = draft.model_dump(mode="json")
        raw["monitoring"]["macd_min_observations"] = 499
        draft = type(draft).model_validate(raw)
        assert draft.to_executable() is not None
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert _MACD_PATH not in result.proven_paths
    assert not result.authority_granted


_SELL_RULE = "ordinary_rules[1]"
_SELL_DECLARATION_CLAUSE = (1024, 1094)
_SELL_CONFIRMATION_CLAUSE = (1095, 1181)
_SELL_DECLARATION_REVIEW_FIELDS = (
    ("side", "SELL", "SOURCE", "JSON"),
    ("quantity", 100, "SOURCE", "SHARES"),
    ("bucket", "TACTICAL", "SOURCE", "JSON"),
)
_SELL_CONFIRMATION_REVIEW_FIELDS = (
    ("confirmation.kind", "COMPLETED_BAR_CLOSE", "SOURCE_SEMANTIC", "JSON"),
    ("confirmation.timeframe_minutes", 5, "SOURCE", "JSON"),
    ("condition.conditions[0].timeframe_minutes", 5, "SOURCE", "JSON"),
    ("condition.conditions[1].timeframe_minutes", 5, "SOURCE", "JSON"),
)
_SELL_PRICE_REVIEW_FIELDS = (
    ("condition.conditions[0].type", "MINUTE_CLOSE_BELOW", "SOURCE_SEMANTIC", "JSON"),
    ("condition.conditions[0].price_fen", 950, "SOURCE", "FEN_FROM_YUAN"),
)
_SELL_VOLUME_REVIEW_FIELDS = (
    ("condition.conditions[1].type", "MINUTE_VOLUME_TO_MEAN_GTE", "SOURCE_SEMANTIC", "JSON"),
    ("condition.conditions[1].window_bars", 3, "SOURCE", "JSON"),
    ("condition.conditions[1].minimum_ratio", "1.5", "SOURCE", "RATIO"),
    ("condition.conditions[1].history_scope", "CONTIGUOUS_TRADING_BARS", "SOURCE_SEMANTIC", "JSON"),
)
_SELL_SAME_BAR_REVIEW_FIELDS = (
    ("condition", "ALL", "SOURCE_SEMANTIC", "STRUCTURE"),
    ("condition.type", "ALL", "SOURCE_SEMANTIC", "JSON"),
)
_SELL_EXECUTION_REVIEW_FIELDS = (
    ("execution_window", "CURRENT_SESSION", "SOURCE", "JSON"),
    ("independent_signal.mode", "ONCE_PER_RULE", "SOURCE", "JSON"),
)
_SELL_CLAUSE_PATHS = {
    _SELL_DECLARATION_CLAUSE: ("side", "quantity", "bucket"),
    _SELL_CONFIRMATION_CLAUSE: (
        "confirmation.kind", "confirmation.timeframe_minutes",
        "condition.conditions[0].timeframe_minutes", "condition.conditions[1].timeframe_minutes",
    ),
    (1182, 1391): (
        "condition", "condition.type", "condition.conditions[0].type",
        "condition.conditions[0].price_fen", "condition.conditions[1].type",
        "condition.conditions[1].window_bars", "condition.conditions[1].minimum_ratio",
        "condition.conditions[1].history_scope", "execution_window", "independent_signal.mode",
    ),
    (1392, 1431): ("confirmation.kind",),
}


def _sell_source_owners(clauses, paths_by_span=_SELL_CLAUSE_PATHS):
    owners = {}
    for row in clauses:
        for suffix in paths_by_span.get((row.start, row.end), ()):
            owners.setdefault(f"{_SELL_RULE}.{suffix}", set()).add(row.clause_id)
    return {path: frozenset(ids) for path, ids in owners.items()}


def _assert_sell_source_ownership(draft, source, paths_by_span):
    mapping = _position_mapping(draft, source)
    analysis = analyze_source(draft, mapping, source)
    clause_ids = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    expected = _sell_source_owners(mapping.clauses, paths_by_span)
    obligations = {(row.start, row.end): row for row in analysis.obligations
                   if 1024 <= row.start < 1431}
    assert obligations.keys() == paths_by_span.keys()
    for span, suffixes in paths_by_span.items():
        row = obligations[span]
        assert (row.state, row.kind, row.scope) == ("MAPPED", "RELATION", "SELL")
        assert row.excerpt == source[slice(*span)] and row.clause_id == clause_ids[span]
        paths = {_SELL_RULE + "." + suffix for suffix in suffixes}
        assert set(row.paths) == paths
    assert {p: ids for p, ids in analysis.proven_paths.items()
            if p.startswith(_SELL_RULE + ".")} == expected
    assert len({row.group_id for row in obligations.values()}) == 1
    assert all(row.group_id and row.relation_ids == (row.group_id,)
               for row in obligations.values())


def test_x02_same_candidate_formally_owns_only_exact_sell_clauses(pinned):
    source, _, draft = pinned
    _assert_sell_source_ownership(draft, source.decode(), _SELL_CLAUSE_PATHS)


def _with_sell_review_bindings(mapping, span, fields):
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == span)
    bindings = tuple(DailyFieldBinding(
        path=f"{_SELL_RULE}.{suffix}", value=value, unit=unit, origin=origin,
        clause_ids=(claimed.clause_id,), supplement_id=None,
    ) for suffix, value, origin, unit in fields)
    paths = (*claimed.paths, *(binding.path for binding in bindings))
    trial = mapping.model_copy(update={
        "clauses": tuple(row.model_copy(update={"disposition": "POLICY", "paths": paths})
                         if row == claimed else row for row in mapping.clauses),
        "bindings": (*mapping.bindings, *bindings),
    })
    return trial, claimed


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["sell-clause", "buy-clause"])
def test_x02_sell_declaration_review_mapping_requires_its_own_clause(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed_span = _BUY_DECLARATION_CLAUSE if wrong_owner else _SELL_DECLARATION_CLAUSE
    trial, claimed = _with_sell_review_bindings(
        mapping, claimed_span, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    paths = {binding.path for binding in trial.bindings}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        baseline = assess_source_coverage(draft, mapping, source)
        before = {(issue.code, issue.path) for issue in baseline.issues}
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in before) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 94, "DAILY_SOURCE_CLAUSE_REQUIRED": 31,
        }
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 91, "DAILY_SOURCE_CLAUSE_REQUIRED": 30,
        }
        resolved = {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
        resolved.add(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{claimed.clause_id}"))
        assert after == before - resolved
        assert result.obligations == baseline.obligations


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["five-minute-clause", "adjacent"])
def test_x02_sell_five_minute_review_mapping_requires_its_own_clause(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 91, "DAILY_SOURCE_CLAUSE_REQUIRED": 30,
    }
    span = (1182, 1391) if wrong_owner else _SELL_CONFIRMATION_CLAUSE
    trial, claimed = _with_sell_review_bindings(mapping, span, _SELL_CONFIRMATION_REVIEW_FIELDS)
    paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_CONFIRMATION_REVIEW_FIELDS}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 87, "DAILY_SOURCE_CLAUSE_REQUIRED": 29,
        }
        resolved = {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
        resolved.add(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{claimed.clause_id}"))
        assert after == before - resolved


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["price-clause", "daily-fallback"])
def test_x02_sell_strict_price_review_mapping_requires_its_own_clause(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, _SELL_CONFIRMATION_CLAUSE, _SELL_CONFIRMATION_REVIEW_FIELDS,
    )
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 87, "DAILY_SOURCE_CLAUSE_REQUIRED": 29,
    }

    span = (1392, 1431) if wrong_owner else (1182, 1391)
    trial, claimed = _with_sell_review_bindings(mapping, span, _SELL_PRICE_REVIEW_FIELDS)
    paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_PRICE_REVIEW_FIELDS}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 85, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
        }
        resolved = {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
        resolved.add(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{claimed.clause_id}"))
        assert after == before - resolved


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["volume-clause", "daily-fallback"])
def test_x02_sell_volume_review_mapping_keeps_the_existing_price_bindings(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, _SELL_CONFIRMATION_CLAUSE, _SELL_CONFIRMATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(mapping, (1182, 1391), _SELL_PRICE_REVIEW_FIELDS)
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 85, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
    }

    span = (1392, 1431) if wrong_owner else (1182, 1391)
    trial, claimed = _with_sell_review_bindings(mapping, span, _SELL_VOLUME_REVIEW_FIELDS)
    assert trial.bindings[:len(mapping.bindings)] == mapping.bindings
    paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_VOLUME_REVIEW_FIELDS}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        price_paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_PRICE_REVIEW_FIELDS}
        bound, = (row for row in trial.clauses if row.clause_id == claimed.clause_id)
        assert set(bound.paths) == price_paths | paths
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 81, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
        }
        assert after == before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["same-bar-clause", "daily-fallback"])
def test_x02_sell_same_bar_and_review_mapping_requires_its_own_clause(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, _SELL_CONFIRMATION_CLAUSE, _SELL_CONFIRMATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, (1182, 1391), (*_SELL_PRICE_REVIEW_FIELDS, *_SELL_VOLUME_REVIEW_FIELDS),
    )
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 81, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
    }

    span = (1392, 1431) if wrong_owner else (1182, 1391)
    trial, claimed = _with_sell_review_bindings(mapping, span, _SELL_SAME_BAR_REVIEW_FIELDS)
    assert trial.bindings[:len(mapping.bindings)] == mapping.bindings
    paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_SAME_BAR_REVIEW_FIELDS}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        assert "Both predicates refer to the same completedbar." in claimed.excerpt
        bound, = (row for row in trial.clauses if row.clause_id == claimed.clause_id)
        assert set(bound.paths) == set(claimed.paths) | paths
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 79, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
        }
        assert after == before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["execution-clause", "daily-fallback"])
def test_x02_sell_execution_review_mapping_requires_its_own_clause(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, _SELL_CONFIRMATION_CLAUSE, _SELL_CONFIRMATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(mapping, (1182, 1391), (
        *_SELL_PRICE_REVIEW_FIELDS, *_SELL_VOLUME_REVIEW_FIELDS, *_SELL_SAME_BAR_REVIEW_FIELDS,
    ))
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 79, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
    }

    span = (1392, 1431) if wrong_owner else (1182, 1391)
    trial, claimed = _with_sell_review_bindings(mapping, span, _SELL_EXECUTION_REVIEW_FIELDS)
    assert trial.bindings[:len(mapping.bindings)] == mapping.bindings
    paths = {f"{_SELL_RULE}.{suffix}" for suffix, _, _, _ in _SELL_EXECUTION_REVIEW_FIELDS}
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        assert claimed.excerpt.endswith(
            "Its execution window is CURRENT_SESSION and it is ONCE_PER_RULE;"
        )
        bound, = (row for row in trial.clauses if row.clause_id == claimed.clause_id)
        assert set(bound.paths) == set(claimed.paths) | paths
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 77, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
        }
        assert after == before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}


def _x02_sell_review_mapping(draft, source):
    mapping, _ = _with_sell_review_bindings(
        _position_mapping(draft, source), _SELL_DECLARATION_CLAUSE, _SELL_DECLARATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(
        mapping, _SELL_CONFIRMATION_CLAUSE, _SELL_CONFIRMATION_REVIEW_FIELDS,
    )
    mapping, _ = _with_sell_review_bindings(mapping, (1182, 1391), (
        *_SELL_PRICE_REVIEW_FIELDS, *_SELL_VOLUME_REVIEW_FIELDS,
        *_SELL_SAME_BAR_REVIEW_FIELDS, *_SELL_EXECUTION_REVIEW_FIELDS,
    ))
    return mapping


def _with_sell_no_daily_fallback_evidence(mapping, path):
    confirmation, = (row for row in mapping.clauses
                     if (row.start, row.end) == _SELL_CONFIRMATION_CLAUSE)
    tail, = (row for row in mapping.clauses if (row.start, row.end) == (1392, 1431))
    assert tail.excerpt == "daily confirmation is not a substitute."
    binding, = (row for row in mapping.bindings if row.path == path)
    assert binding.clause_ids == (confirmation.clause_id,)
    supplemented = binding.model_copy(update={
        "clause_ids": (*binding.clause_ids, tail.clause_id),
    })
    trial = mapping.model_copy(update={
        "clauses": tuple(row.model_copy(update={"disposition": "POLICY", "paths": (path,)})
                         if row == tail else row for row in mapping.clauses),
        "bindings": tuple(supplemented if row.path == path else row for row in mapping.bindings),
    })
    assert len(trial.bindings) == len(mapping.bindings) == 17
    return trial, tail


@pytest.mark.parametrize("wrong_path", [False, True], ids=["confirmation-kind", "timeframe"])
def test_x02_sell_no_daily_fallback_review_mapping_supplements_confirmation(pinned, wrong_path):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_sell_review_mapping(draft, source)
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 77, "DAILY_SOURCE_CLAUSE_REQUIRED": 28,
    }

    suffix = "timeframe_minutes" if wrong_path else "kind"
    path = f"{_SELL_RULE}.confirmation.{suffix}"
    trial, tail = _with_sell_no_daily_fallback_evidence(mapping, path)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    after = {(issue.code, issue.path) for issue in result.issues}
    expected = before - {("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{tail.clause_id}")}
    if wrong_path:
        expected.add(("SOURCE_RELATION_MISMATCH", path))
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 77
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 27


def test_x02_sellable_inventory_owns_only_its_exact_source_span(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    analysis = analyze_source(draft, mapping, source)
    settlement, sellable = (row for row in analysis.obligations if 558 <= row.start < 595)
    assert (settlement.start, settlement.end, settlement.excerpt, settlement.paths) == (
        558, 572, "sales obey T+1", ("trading_rules.settlement",),
    )
    assert (sellable.start, sellable.end, sellable.excerpt, sellable.paths) == (
        572, 595, " and sellableinventory.", (),
    )
    assert (sellable.state, sellable.kind, sellable.scope) == ("MAPPED", "RELATION", "SELL")
    assert sellable.group_id != settlement.group_id
    assert sellable.relation_ids == (sellable.group_id,)
    assert json.loads(sellable.semantics_json)["treatment"] == (
        "RETAINED_X02_ORDINARY_SELL_REQUIRES_SELLABLE_INVENTORY"
    )

    # The two spans share one mapping clause. It cannot claim the SELL quantity.
    quantity = f"{_SELL_RULE}.quantity"
    trial = mapping.model_copy(update={
        "clauses": tuple(row.model_copy(update={"disposition": "POLICY", "paths": (quantity,)})
                         if row.clause_id == settlement.clause_id else row
                         for row in mapping.clauses),
        "bindings": (DailyFieldBinding(
            path=quantity, value=100, origin="SOURCE", unit="SHARES",
            clause_ids=(settlement.clause_id,), supplement_id=None,
        ),),
    })
    result = assess_source_coverage(draft, trial, source)
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" and issue.path == quantity
               for issue in result.issues)
    assert not result.authority_granted


def test_x02_sellable_inventory_rejects_a_source_without_the_requirement(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    rewritten = source.replace(" and sellableinventory.", "; inventory is optional.", 1)
    assert rewritten != source
    result = assess_source_coverage(draft, _position_mapping(draft, rewritten), rewritten)
    assert not any("RETAINED_X02_ORDINARY_SELL_REQUIRES_SELLABLE_INVENTORY"
                   in (row.semantics_json or "") for row in result.obligations)
    assert any(row.state == "UNRESOLVED" and "inventory is optional." in row.excerpt
               for row in result.obligations)
    assert result.status == "BLOCKED" and not result.authority_granted


def test_x02_formal_sell_owns_the_actual_leaf_path_after_equivalent_reordering(pinned):
    source, plan, _ = pinned
    data = json.loads(dump_plan_json(plan))
    leaves = data["ordinary_rules"][1]["condition"]["conditions"]
    leaves[1]["minimum_ratio"] = "1.50"
    leaves.reverse()
    draft = load_daily_draft_json(json.dumps(data))
    swapped = {span: tuple(path.translate(str.maketrans({"0": "1", "1": "0"}))
                           if ".conditions[" in path else path for path in paths)
               for span, paths in _SELL_CLAUSE_PATHS.items()}
    _assert_sell_source_ownership(draft, source.decode(), swapped)


@pytest.mark.parametrize("wrong_owner", [False, True])
def test_x02_formal_sell_price_rejects_claiming_another_clause(pinned, wrong_owner):
    source, _, draft = pinned
    source = source.decode()
    trial = _position_mapping(draft, source)
    price = _SELL_RULE + ".condition.conditions[0].price_fen"
    claimed = {(1182, 1391), (1095, 1181)} if wrong_owner else {(1182, 1391)}
    clauses = tuple(row.model_copy(update={"disposition": "POLICY", "paths": (price,)})
                    if (row.start, row.end) in claimed else row for row in trial.clauses)
    binding = DailyFieldBinding(
        path=price, value=950, origin="SOURCE", unit="FEN_FROM_YUAN", supplement_id=None,
        clause_ids=tuple(row.clause_id for row in clauses if (row.start, row.end) in claimed),
    )
    trial = trial.model_copy(update={"clauses": clauses, "bindings": (binding,)})
    result = assess_source_coverage(draft, trial, source)
    assert any(i.code == "SOURCE_RELATION_MISMATCH" and i.path == price
               for i in result.issues) is wrong_owner
    assert not any(i.code == "SOURCE_COVERAGE_REQUIRED" for i in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("mutation", [
    "another_bar", "any", "inclusive_price", "price", "ratio", "lookback",
    "daily_window", "pressure_zone", "rule_validity", "rearm", "quantity", "duplicate_sell",
    "another_asset", "different_source_bytes",
])
def test_x02_formal_sell_rejects_mutated_candidates_or_replaced_source(pinned, mutation):
    source, plan, _ = pinned
    data = json.loads(dump_plan_json(plan))
    rule = data["ordinary_rules"][1]
    price, volume = rule["condition"]["conditions"]
    if mutation == "another_bar":
        rule["condition"]["conditions"][0] = {
            "type": "DAILY_PRICE_COMPARE", "field": "close", "offset": 1, "comparator": "LT",
            "reference": {"mode": "FIXED", "value": "950", "unit": "FEN",
                          "as_of": None, "source": "Different session"},
        }
    elif mutation == "any":
        rule["condition"]["type"] = "ANY"
    elif mutation == "inclusive_price":
        rule["condition"]["conditions"][0] = {
            "type": "MINUTE_CLOSE_IN_RANGE", "timeframe_minutes": 5,
            "low_fen": 1, "high_fen": 950, "include_low": True, "include_high": True,
        }
    elif mutation == "price":
        price["price_fen"] = 951
    elif mutation == "ratio":
        volume["minimum_ratio"] = "1.49"
    elif mutation == "lookback":
        volume["window_bars"] = 4
    elif mutation == "daily_window":
        rule.update(confirmation={"kind": "OFFICIAL_DAILY_CLOSE"},
                    execution_window="NEXT_EXCHANGE_SESSION_ONLY")
    elif mutation == "pressure_zone":
        rule["zone"] = "PRESSURE"
    elif mutation == "rule_validity":
        rule["validity"] = {"mode": "DATE_RANGE", "start_date": "2026-11-10",
                            "end_date": "2026-12-31"}
    elif mutation == "rearm":
        rule["independent_signal"] = {"mode": "REVIEWED_INDEPENDENT_EVENT",
                                      "evidence_requirement": "Reviewed independent signal"}
    elif mutation == "quantity":
        rule["quantity"] = 200
    elif mutation == "duplicate_sell":
        data["ordinary_rules"][0] = {**rule, "rule_id": "another-sell"}
    elif mutation == "another_asset":
        data["symbol"] = "600001.SH"
    else:
        alternate = source.replace(b"3000 shares", b"4000 shares")
        assert alternate != source and alternate[1024:1431] == source[1024:1431]
        source = alternate
    draft = load_daily_draft_json(json.dumps(data))
    source_text = source.decode()
    mapping = _position_mapping(draft, source_text)
    analysis = analyze_source(draft, mapping, source_text)
    assert analysis.source_hash == sha256(source).hexdigest()
    sell_paths = tuple(f"ordinary_rules[{index}]." for index, rule in enumerate(
        draft.ordinary_rules
    ) if rule.side == "SELL")
    assert not any(path.startswith(sell_paths) for path in analysis.proven_paths)
    assert not any(row.scope == "SELL" and row.state == "MAPPED" for row in analysis.obligations)
    rows = [row for row in analysis.obligations if 1024 <= row.start < 1431]
    assert len(rows) == 4 and all(row.state == "UNRESOLVED" and not row.paths for row in rows)


_BUY_EXECUTION_SPAN = (871, 1023)
_BUY_DECLARATION_CLAUSE = (596, 688)
_BUY_DECLARATION_SPAN = (596, 653)
_BUY_DECLARATION_FIELDS = (
    ("ordinary_rules[0].side", "BUY"),
    ("ordinary_rules[0].quantity", 100),
    ("ordinary_rules[0].bucket", "TACTICAL"),
)
_BUY_RANGE_PATH = "ordinary_rules[0].condition.conditions[0].range"
_BUY_RANGE_LEFT = (653, 688)
_BUY_RANGE_RIGHT = (688, 704)
_BUY_TRIGGER_CLAUSE = (688, 870)
_BUY_OUTER_CONNECTOR_SPAN = (704, 716)
_BUY_INNER_CONNECTOR_SPAN = (739, 743)
_BUY_RELATIONSHIP_SPAN = (800, 838)
_BUY_CONFIRMATION_SPAN = (838, 870)
_BUY_CONFIRMATION_PATH = "ordinary_rules[0].confirmation.kind"
_BUY_ROOT = "ordinary_rules[0].condition"
_BUY_ALTERNATIVES = f"{_BUY_ROOT}.conditions[1]"
_BUY_TRIGGER_FIELDS = (
    (_BUY_ROOT, "ALL"), (f"{_BUY_ROOT}.type", "ALL"),
    (_BUY_ALTERNATIVES, "ANY"), (f"{_BUY_ALTERNATIVES}.type", "ANY"),
)
_BUY_RANGE_FIELDS = (
    (f"{_BUY_RANGE_PATH}.low_fen", 1000, _BUY_DECLARATION_CLAUSE),
    (f"{_BUY_RANGE_PATH}.high_fen", 1100, _BUY_TRIGGER_CLAUSE),
    (f"{_BUY_RANGE_PATH}.include_low", True, _BUY_TRIGGER_CLAUSE),
    (f"{_BUY_RANGE_PATH}.include_high", True, _BUY_TRIGGER_CLAUSE),
)
_BUY_INCLUSIVE_REVIEW_FIELDS = (
    (f"{_BUY_RANGE_PATH}.include_low", True, "JSON"),
    (f"{_BUY_RANGE_PATH}.include_high", True, "JSON"),
)
_BUY_OUTER_AND_REVIEW_FIELDS = (
    (_BUY_ROOT, "ALL", "STRUCTURE"),
    (f"{_BUY_ROOT}.type", "ALL", "JSON"),
)
_BUY_INNER_OR_REVIEW_FIELDS = (
    (_BUY_ALTERNATIVES, "ANY", "STRUCTURE"),
    (f"{_BUY_ALTERNATIVES}.type", "ANY", "JSON"),
)
_BUY_MA_SPAN = (716, 739)
_BUY_MA_PREFIX = "ordinary_rules[0].condition.conditions[1].conditions[0]"
_BUY_MA_FIELDS = (
    (f"{_BUY_MA_PREFIX}.field", "close"),
    (f"{_BUY_MA_PREFIX}.comparator", "GTE"),
    (f"{_BUY_MA_PREFIX}.reference.indicator", "MA20"),
)
_BUY_MA_COMPARATOR_REVIEW_FIELDS = ((f"{_BUY_MA_PREFIX}.comparator", "GTE", "JSON"),)
_BUY_MA_CLOSE_REVIEW_FIELDS = ((f"{_BUY_MA_PREFIX}.field", "close", "JSON"),)
_BUY_VOLUME_SPAN = (743, 800)
_BUY_VOLUME_PREFIX = "ordinary_rules[0].condition.conditions[1].conditions[1]"
_BUY_VOLUME_FIELDS = (
    (f"{_BUY_VOLUME_PREFIX}.baseline", "MEAN"),
    (f"{_BUY_VOLUME_PREFIX}.window", 20),
    (f"{_BUY_VOLUME_PREFIX}.comparator", "LTE"),
    (f"{_BUY_VOLUME_PREFIX}.ratio", "1"),
)
_BUY_RANGE_MODEL_FIELDS = (
    ("ordinary_rules[0].condition.conditions[0].type", "DAILY_PRICE_IN_RANGE"),
    ("ordinary_rules[0].condition.conditions[0].field", "close"),
)
_BUY_MA_MODEL_FIELDS = (
    (f"{_BUY_MA_PREFIX}.type", "DAILY_PRICE_COMPARE"),
    (f"{_BUY_MA_PREFIX}.reference.mode", "DYNAMIC"),
)
_BUY_VOLUME_MODEL_FIELDS = ((f"{_BUY_VOLUME_PREFIX}.type", "DAILY_VOLUME_RATIO"),)
_MA20_DECLARATION = (394, 409)
_MA20_PATH = "ordinary_rules[0].condition.conditions[1].conditions[0].reference.parameters.period"
_D_DEFINITION_SPAN = (472, 510)
_D_OFFSET_SPAN = (511, 521)
_D_OFFSET_CLAUSE = (511, 557)
_D_OFFSET_PATHS = (
    "ordinary_rules[0].condition.conditions[0].offset",
    "ordinary_rules[0].condition.conditions[1].conditions[0].offset",
    "ordinary_rules[0].condition.conditions[1].conditions[0].reference.offset",
    "ordinary_rules[0].condition.conditions[1].conditions[1].offset",
)
_BUY_EXECUTION_PATHS = (
    "ordinary_rules[0].execution_window",
    "ordinary_rules[0].independent_signal.mode",
    "ordinary_rules[0].invalidation",
)


def _buy_execution_owners(clauses):
    identity, = (c.clause_id for c in clauses if (c.start, c.end) == _BUY_EXECUTION_SPAN)
    return dict.fromkeys(_BUY_EXECUTION_PATHS, frozenset({identity}))


def _buy_declaration_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _BUY_DECLARATION_CLAUSE)
    return {path: frozenset({owner}) for path, _ in _BUY_DECLARATION_FIELDS}


def _buy_range_owners(clauses):
    ids = {(row.start, row.end): row.clause_id for row in clauses}
    return (
        {path: frozenset({ids[span]}) for path, _, span in _BUY_RANGE_FIELDS}
        | dict.fromkeys(dict(_BUY_RANGE_MODEL_FIELDS), frozenset({ids[_BUY_DECLARATION_CLAUSE]}))
    )


def _buy_ma_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    return {path: frozenset({owner}) for path, _ in (*_BUY_MA_FIELDS, *_BUY_MA_MODEL_FIELDS)}


def _buy_volume_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    return {path: frozenset({owner}) for path, _ in (*_BUY_VOLUME_FIELDS, *_BUY_VOLUME_MODEL_FIELDS)}


def _buy_trigger_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    return {path: frozenset({owner}) for path, _ in _BUY_TRIGGER_FIELDS}


def _buy_confirmation_owner(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    return {_BUY_CONFIRMATION_PATH: frozenset({owner})}


def _buy_ma20_owner(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _MA20_DECLARATION)
    return {_MA20_PATH: frozenset({owner})}


def _buy_d_offset_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _D_OFFSET_CLAUSE)
    return dict.fromkeys(_D_OFFSET_PATHS, frozenset({owner}))


def test_x02_formal_buy_policy_maps_its_exact_clauses(pinned):
    source, _, draft = pinned
    source = source.decode()
    mapping = _position_mapping(draft, source, claimed_span=_CAP_CLAUSE)
    analysis = analyze_source(draft, mapping, source)
    buy = [row for row in analysis.obligations if 596 <= row.start < row.end <= 1023]
    assert [(row.start, row.end, row.state) for row in buy] == [
        (*_BUY_DECLARATION_SPAN, "MAPPED"), (*_BUY_RANGE_LEFT, "MAPPED"),
        (*_BUY_RANGE_RIGHT, "MAPPED"), (*_BUY_OUTER_CONNECTOR_SPAN, "MAPPED"),
        (*_BUY_MA_SPAN, "MAPPED"), (*_BUY_INNER_CONNECTOR_SPAN, "MAPPED"),
        (*_BUY_VOLUME_SPAN, "MAPPED"), (*_BUY_RELATIONSHIP_SPAN, "MAPPED"),
        (*_BUY_CONFIRMATION_SPAN, "MAPPED"), (871, 1023, "MAPPED"),
    ]
    assert buy[-1].kind == "RELATION" and buy[-1].scope == "BUY"
    assert set(buy[-1].paths) == set(_BUY_EXECUTION_PATHS)
    formula, = (row for row in mapping.clauses if (row.start, row.end) == _MONITORING_CLAUSE)
    assert {path: owners for path, owners in analysis.proven_paths.items()
            if path.startswith("ordinary_rules[0].")} == (
        _buy_execution_owners(mapping.clauses) | _buy_ma20_owner(mapping.clauses)
        | _buy_d_offset_owners(mapping.clauses)
        | _buy_declaration_owners(mapping.clauses)
        | _buy_range_owners(mapping.clauses)
        | _buy_ma_owners(mapping.clauses)
        | _buy_volume_owners(mapping.clauses)
        | _buy_trigger_owners(mapping.clauses)
        | _buy_confirmation_owner(mapping.clauses)
        | {_BUY_REFERENCE_FORMULA_PATH: frozenset({formula.clause_id})}
    )
    assert not analysis.authority_granted


@pytest.mark.parametrize("span", [
    _BUY_DECLARATION_CLAUSE, (688, 870), _BUY_EXECUTION_SPAN,
], ids=["declaration", "trigger", "execution"])
def test_x02_buy_declaration_requires_the_owning_clause(pinned, span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owner, = (c for c in mapping.clauses if (c.start, c.end) == _BUY_DECLARATION_CLAUSE)
    claimed, = (c for c in mapping.clauses if (c.start, c.end) == span)
    paths = tuple(path for path, _ in _BUY_DECLARATION_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=value, origin="SOURCE", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ) for path, value in _BUY_DECLARATION_FIELDS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": paths})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    parts = sorted((row for row in result.obligations if row.clause_id == owner.clause_id),
                   key=lambda row: row.start)
    assert [(row.start, row.end, row.state, row.paths) for row in parts] == [
        (*_BUY_DECLARATION_SPAN, "MAPPED", paths),
        (*_BUY_RANGE_LEFT, "MAPPED", (f"{_BUY_RANGE_PATH}.low_fen", *dict(_BUY_RANGE_MODEL_FIELDS))),
    ]
    assert parts[0].excerpt == "There is exactly one ordinary BUY of 100 TACTICAL shares."
    assert parts[0].scope == "BUY"
    mismatched = {i.path for i in result.issues
                  if i.code == "SOURCE_RELATION_MISMATCH" and i.path in paths}
    assert mismatched == (set() if claimed == owner else set(paths))
    if claimed == owner:
        assert not any(i.code == "SOURCE_COVERAGE_REQUIRED" for i in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


def _with_buy_declaration_review_bindings(mapping, span):
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == span)
    bindings = tuple(DailyFieldBinding(
        path=path, value=value, origin="SOURCE",
        unit="SHARES" if path.endswith(".quantity") else "JSON",
        clause_ids=(claimed.clause_id,), supplement_id=None,
    ) for path, value in _BUY_DECLARATION_FIELDS)
    paths = tuple(binding.path for binding in bindings)
    trial = mapping.model_copy(update={
        "clauses": tuple(row.model_copy(update={"disposition": "POLICY", "paths": paths})
                         if row == claimed else row for row in mapping.clauses),
        "bindings": (*mapping.bindings, *bindings),
    })
    return trial, claimed


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["declaration", "trigger"])
def test_x02_buy_declaration_review_mapping_builds_on_accepted_sell_mapping(pinned, wrong_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_no_daily_fallback_evidence(
        _x02_sell_review_mapping(draft, source), f"{_SELL_RULE}.confirmation.kind",
    )
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 77, "DAILY_SOURCE_CLAUSE_REQUIRED": 27,
    }

    span = _BUY_TRIGGER_CLAUSE if wrong_owner else _BUY_DECLARATION_CLAUSE
    trial, claimed = _with_buy_declaration_review_bindings(mapping, span)
    paths = {path for path, _ in _BUY_DECLARATION_FIELDS}
    assert trial.bindings[:17] == mapping.bindings
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if wrong_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == paths
    else:
        assert claimed.excerpt.startswith(source[slice(*_BUY_DECLARATION_SPAN)])
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 74, "DAILY_SOURCE_CLAUSE_REQUIRED": 26,
        }
        assert ("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_RANGE_PATH}.low_fen") in after
        resolved = {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
        resolved.add(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{claimed.clause_id}"))
        assert after == before - resolved


def _with_buy_price_review_binding(mapping, path, value, clause_ids):
    binding = DailyFieldBinding(
        path=path, value=value, origin="SOURCE", unit="FEN_FROM_YUAN",
        clause_ids=clause_ids, supplement_id=None,
    )
    return mapping.model_copy(update={
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (*row.paths, path)})
            if row.clause_id in binding.clause_ids else row for row in mapping.clauses
        ),
        "bindings": (*mapping.bindings, binding),
    })


@pytest.mark.parametrize("extra_owner", [False, True], ids=["lower-only", "also-upper"])
def test_x02_buy_price_floor_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_no_daily_fallback_evidence(
        _x02_sell_review_mapping(draft, source), f"{_SELL_RULE}.confirmation.kind",
    )
    mapping, declaration = _with_buy_declaration_review_bindings(mapping, _BUY_DECLARATION_CLAUSE)
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 74, "DAILY_SOURCE_CLAUSE_REQUIRED": 26,
    }

    assert declaration.excerpt.endswith(source[slice(*_BUY_RANGE_LEFT)])
    adjacent, = (row for row in mapping.clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    owners = (declaration, adjacent) if extra_owner else (declaration,)
    path = f"{_BUY_RANGE_PATH}.low_fen"
    trial = _with_buy_price_review_binding(
        mapping, path, 1000, tuple(row.clause_id for row in owners),
    )
    assert trial.bindings[:20] == mapping.bindings
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    if extra_owner:
        assert {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH"} == {path}
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    else:
        after = {(issue.code, issue.path) for issue in result.issues}
        assert Counter(code for code, _ in after) == {
            "DAILY_SOURCE_BINDING_REQUIRED": 73, "DAILY_SOURCE_CLAUSE_REQUIRED": 26,
        }
        assert after == before - {("DAILY_SOURCE_BINDING_REQUIRED", path)}
        assert all(("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_RANGE_PATH}.{suffix}") in after
                   for suffix in ("high_fen", "include_low", "include_high"))


@pytest.mark.parametrize("extra_owner", [False, True], ids=["upper-only", "also-lower"])
def test_x02_buy_price_ceiling_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _ = _with_sell_no_daily_fallback_evidence(
        _x02_sell_review_mapping(draft, source), f"{_SELL_RULE}.confirmation.kind",
    )
    mapping, declaration = _with_buy_declaration_review_bindings(mapping, _BUY_DECLARATION_CLAUSE)
    mapping = _with_buy_price_review_binding(
        mapping, f"{_BUY_RANGE_PATH}.low_fen", 1000, (declaration.clause_id,),
    )
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 73, "DAILY_SOURCE_CLAUSE_REQUIRED": 26,
    }

    owner, = (row for row in mapping.clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    assert owner.excerpt.startswith(source[slice(*_BUY_RANGE_RIGHT)])
    clause_ids = (owner.clause_id, declaration.clause_id) if extra_owner else (owner.clause_id,)
    path = f"{_BUY_RANGE_PATH}.high_fen"
    trial = _with_buy_price_review_binding(mapping, path, 1100, clause_ids)
    assert trial.bindings[:21] == mapping.bindings
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    after = {(issue.code, issue.path) for issue in result.issues}
    expected = before - {
        ("DAILY_SOURCE_BINDING_REQUIRED", path),
        ("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{owner.clause_id}"),
    }
    if extra_owner:
        expected.add(("SOURCE_RELATION_MISMATCH", path))
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 72
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25
    assert all(("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_RANGE_PATH}.{suffix}") in after
               for suffix in ("include_low", "include_high"))


def _x02_buy_price_bounds_review_mapping(draft, source):
    mapping, _ = _with_sell_no_daily_fallback_evidence(
        _x02_sell_review_mapping(draft, source), f"{_SELL_RULE}.confirmation.kind",
    )
    mapping, declaration = _with_buy_declaration_review_bindings(mapping, _BUY_DECLARATION_CLAUSE)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == _BUY_TRIGGER_CLAUSE)
    mapping = _with_buy_price_review_binding(
        mapping, f"{_BUY_RANGE_PATH}.low_fen", 1000, (declaration.clause_id,),
    )
    mapping = _with_buy_price_review_binding(
        mapping, f"{_BUY_RANGE_PATH}.high_fen", 1100, (owner.clause_id,),
    )
    return mapping, declaration, owner


def _with_buy_review_bindings(mapping, fields, clause_ids):
    bindings = tuple(DailyFieldBinding(
        path=path, value=value, origin=origin, unit=unit,
        clause_ids=clause_ids, supplement_id=None,
    ) for path, value, origin, unit in fields)
    paths = tuple(binding.path for binding in bindings)
    return mapping.model_copy(update={
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (*row.paths, *paths)})
            if row.clause_id in clause_ids
            else row for row in mapping.clauses
        ),
        "bindings": (*mapping.bindings, *bindings),
    })


def _with_buy_semantic_review_bindings(mapping, fields, clause_ids):
    return _with_buy_review_bindings(
        mapping, ((path, value, "SOURCE_SEMANTIC", unit) for path, value, unit in fields), clause_ids,
    )


@pytest.mark.parametrize("extra_owner", [False, True], ids=["upper-only", "also-lower"])
def test_x02_buy_inclusive_range_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, declaration, owner = _x02_buy_price_bounds_review_mapping(draft, source)
    assert source[slice(*_BUY_RANGE_RIGHT)] == "11.00] inclusive"
    assert owner.excerpt.startswith(source[slice(*_BUY_RANGE_RIGHT)])
    assert len(mapping.bindings) == 22
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 72, "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    clause_ids = (owner.clause_id, declaration.clause_id) if extra_owner else (owner.clause_id,)
    paths = tuple(path for path, _, _ in _BUY_INCLUSIVE_REVIEW_FIELDS)
    trial = _with_buy_semantic_review_bindings(mapping, _BUY_INCLUSIVE_REVIEW_FIELDS, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path in paths)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 70
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25


@pytest.mark.parametrize("extra_owner", [False, True], ids=["trigger-only", "also-declaration"])
def test_x02_buy_outer_and_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, declaration, owner = _x02_buy_price_bounds_review_mapping(draft, source)
    outer_text = source[slice(*_BUY_OUTER_CONNECTOR_SPAN)]
    assert outer_text == " AND either " and outer_text in owner.excerpt
    mapping = _with_buy_semantic_review_bindings(
        mapping, _BUY_INCLUSIVE_REVIEW_FIELDS, (owner.clause_id,),
    )
    assert len(mapping.bindings) == 24
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 70, "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    fields = _BUY_OUTER_AND_REVIEW_FIELDS
    clause_ids = (owner.clause_id, declaration.clause_id) if extra_owner else (owner.clause_id,)
    trial = _with_buy_semantic_review_bindings(mapping, fields, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path, _, _ in fields}
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path, _, _ in fields)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 68
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25
    assert ("DAILY_SOURCE_BINDING_REQUIRED", _BUY_ALTERNATIVES) in after
    assert ("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_ALTERNATIVES}.type") in after


@pytest.mark.parametrize("extra_owner", [False, True], ids=["trigger-only", "also-declaration"])
def test_x02_buy_inner_or_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, declaration, owner = _x02_buy_price_bounds_review_mapping(draft, source)
    inner_text = source[slice(*_BUY_INNER_CONNECTOR_SPAN)]
    assert inner_text == " OR " and inner_text in owner.excerpt
    owner_ids = (owner.clause_id,)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_INCLUSIVE_REVIEW_FIELDS, owner_ids)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_OUTER_AND_REVIEW_FIELDS, owner_ids)
    assert len(mapping.bindings) == 26
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 68, "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    fields = _BUY_INNER_OR_REVIEW_FIELDS
    clause_ids = (*owner_ids, declaration.clause_id) if extra_owner else owner_ids
    trial = _with_buy_semantic_review_bindings(mapping, fields, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path, _, _ in fields}
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path, _, _ in fields)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 66
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25


def _x02_buy_trigger_review_mapping(draft, source):
    mapping, declaration, owner = _x02_buy_price_bounds_review_mapping(draft, source)
    owner_ids = (owner.clause_id,)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_INCLUSIVE_REVIEW_FIELDS, owner_ids)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_OUTER_AND_REVIEW_FIELDS, owner_ids)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_INNER_OR_REVIEW_FIELDS, owner_ids)
    return mapping, declaration, owner


@pytest.mark.parametrize("extra_owner", [False, True], ids=["trigger-only", "also-declaration"])
def test_x02_buy_ma_comparator_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, declaration, owner = _x02_buy_trigger_review_mapping(draft, source)
    ma_text = source[slice(*_BUY_MA_SPAN)]
    assert ma_text == "close>=its own day MA20" and ma_text in owner.excerpt
    owner_ids = (owner.clause_id,)
    assert len(mapping.bindings) == 28
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 66, "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    path = f"{_BUY_MA_PREFIX}.comparator"
    clause_ids = (*owner_ids, declaration.clause_id) if extra_owner else owner_ids
    trial = _with_buy_semantic_review_bindings(mapping, _BUY_MA_COMPARATOR_REVIEW_FIELDS, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path)}
    if extra_owner:
        expected.add(("SOURCE_RELATION_MISMATCH", path))
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 65
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25
    assert ("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_MA_PREFIX}.field") in after
    assert ("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_MA_PREFIX}.reference.indicator") in after


@pytest.mark.parametrize("extra_owner", [False, True], ids=["trigger-only", "also-declaration"])
def test_x02_buy_ma_close_review_mapping_checks_every_claimed_clause(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, declaration, owner = _x02_buy_trigger_review_mapping(draft, source)
    ma_text = source[slice(*_BUY_MA_SPAN)]
    assert ma_text == "close>=its own day MA20" and ma_text in owner.excerpt
    assert "daily close" in declaration.excerpt
    owner_ids = (owner.clause_id,)
    mapping = _with_buy_semantic_review_bindings(mapping, _BUY_MA_COMPARATOR_REVIEW_FIELDS, owner_ids)
    assert len(mapping.bindings) == 29
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 65, "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    path = f"{_BUY_MA_PREFIX}.field"
    clause_ids = (*owner_ids, declaration.clause_id) if extra_owner else owner_ids
    trial = _with_buy_semantic_review_bindings(mapping, _BUY_MA_CLOSE_REVIEW_FIELDS, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path)}
    if extra_owner:
        expected.add(("SOURCE_RELATION_MISMATCH", path))
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == 64
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25
    assert ("DAILY_SOURCE_BINDING_REQUIRED", f"{_BUY_MA_PREFIX}.reference.indicator") in after


_BUY_TRIGGER_REVIEW_GROUPS = (
    (
        _BUY_MA_SPAN, "close>=its own day MA20", _BUY_DECLARATION_CLAUSE,
        ((f"{_BUY_MA_PREFIX}.reference.indicator", "MA20", "SOURCE_SEMANTIC", "JSON"),),
    ),
    (
        _BUY_VOLUME_SPAN, "volume<=the mean of the previous 20 sessions excluding D.",
        _BUY_DECLARATION_CLAUSE,
        tuple((path, value, "SOURCE_INTERPRETATION", "RATIO") if path.endswith(".ratio")
              else (path, value, "SOURCE_SEMANTIC", "JSON") for path, value in _BUY_VOLUME_FIELDS),
    ),
    (
        _BUY_CONFIRMATION_SPAN, "Confirm at official daily close;", (1392, 1431),
        ((_BUY_CONFIRMATION_PATH, "OFFICIAL_DAILY_CLOSE", "SOURCE_SEMANTIC", "JSON"),),
    ),
)


@pytest.mark.parametrize(("step", "before_bindings", "remaining_fields"), [
    pytest.param(0, 30, 63, id="ma20-reference"),
    pytest.param(1, 31, 59, id="volume"),
    pytest.param(2, 35, 58, id="official-close"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["trigger-only", "also-wrong-clause"])
def test_x02_buy_remaining_trigger_review_mapping(pinned, step, before_bindings, remaining_fields,
                                                 extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping, _, owner = _x02_buy_trigger_review_mapping(draft, source)
    owner_ids = (owner.clause_id,)
    mapping = _with_buy_semantic_review_bindings(
        mapping, (*_BUY_MA_COMPARATOR_REVIEW_FIELDS, *_BUY_MA_CLOSE_REVIEW_FIELDS), owner_ids,
    )
    for _, _, _, accepted in _BUY_TRIGGER_REVIEW_GROUPS[:step]:
        mapping = _with_buy_review_bindings(mapping, accepted, owner_ids)
    assert len(mapping.bindings) == before_bindings
    span, excerpt, wrong_span, fields = _BUY_TRIGGER_REVIEW_GROUPS[step]
    assert source[slice(*span)] == excerpt and excerpt in owner.excerpt
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": remaining_fields + len(fields),
        "DAILY_SOURCE_CLAUSE_REQUIRED": 25,
    }

    wrong, = (row for row in mapping.clauses if (row.start, row.end) == wrong_span)
    clause_ids = (*owner_ids, wrong.clause_id) if extra_owner else owner_ids
    trial = _with_buy_review_bindings(mapping, fields, clause_ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    paths = {path for path, _, _, _ in fields}
    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path in paths)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == remaining_fields
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 25


_BUY_EXECUTION_REVIEW_FIELDS = (
    ("ordinary_rules[0].execution_window", "NEXT_EXCHANGE_SESSION_ONLY", "SOURCE_SEMANTIC", "JSON"),
    ("ordinary_rules[0].independent_signal.mode", "ONCE_PER_RULE", "SOURCE", "JSON"),
    ("ordinary_rules[0].invalidation", "RISK_OR_REVIEWED_INVALIDATION", "SOURCE_SEMANTIC", "JSON"),
)


def _x02_buy_confirmed_review_mapping(draft, source):
    mapping, _, owner = _x02_buy_trigger_review_mapping(draft, source)
    owner_ids = (owner.clause_id,)
    mapping = _with_buy_semantic_review_bindings(
        mapping, (*_BUY_MA_COMPARATOR_REVIEW_FIELDS, *_BUY_MA_CLOSE_REVIEW_FIELDS), owner_ids,
    )
    for _, _, _, fields in _BUY_TRIGGER_REVIEW_GROUPS:
        mapping = _with_buy_review_bindings(mapping, fields, owner_ids)
    return mapping


@pytest.mark.parametrize("window_only", [True, False], ids=["next-session", "once-and-invalidation"])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["buy-only", "also-sell"])
def test_x02_buy_execution_review_mapping_requires_its_own_clause(pinned, window_only, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_buy_confirmed_review_mapping(draft, source)
    owners = {(row.start, row.end): row for row in mapping.clauses}
    buy, sell = owners[_BUY_EXECUTION_SPAN], owners[1182, 1391]
    assert buy.excerpt == (
        "execute the whole quantity only in the next exchange session. "
        "This source rule is ONCE_PER_RULE and risk/review invalidation cancels its pending signal."
    )
    buy_ids = (buy.clause_id,)
    window_fields = _BUY_EXECUTION_REVIEW_FIELDS[:1]
    if window_only:
        fields = window_fields
        resolved_clause = {("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{buy.clause_id}")}
    else:
        mapping = _with_buy_review_bindings(mapping, window_fields, buy_ids)
        fields = _BUY_EXECUTION_REVIEW_FIELDS[1:]
        resolved_clause = set()
    assert len(mapping.bindings) == (36 if window_only else 37)
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 58 if window_only else 57,
        "DAILY_SOURCE_CLAUSE_REQUIRED": 25 if window_only else 24,
    }

    ids = (*buy_ids, sell.clause_id) if extra_owner else buy_ids
    trial = _with_buy_review_bindings(mapping, fields, ids)
    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    paths = {path for path, _, _, _ in fields}
    expected = before - resolved_clause - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path in paths)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert diagnostics["DAILY_SOURCE_BINDING_REQUIRED"] == (57 if window_only else 55)
    assert diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"] == 24


def _x02_buy_and_sell_review_mapping(draft, source):
    mapping = _x02_buy_confirmed_review_mapping(draft, source)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == _BUY_EXECUTION_SPAN)
    return _with_buy_review_bindings(mapping, _BUY_EXECUTION_REVIEW_FIELDS, (owner.clause_id,))


_X02_PLAN_DECLARATION_REVIEW_GROUPS = (
    ((0, 67), (
        ("symbol", "600000.SH", "SOURCE", "JSON"),
        ("market", "SSE", "SOURCE", "JSON"),
    )),
    ((68, 119), (
        ("activation.mode", "DATE_RANGE", "SOURCE_SEMANTIC", "JSON"),
        ("activation.start_date", "2026-11-02", "SOURCE", "JSON"),
        ("activation.end_date", "2026-12-31", "SOURCE", "JSON"),
    )),
    ((120, 186), (
        ("position.max_qty", 3000, "SOURCE", "SHARES"),
    )),
)


def _apply_x02_review_groups(mapping, groups):
    owners = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    for span, fields in groups:
        mapping = _with_buy_review_bindings(mapping, fields, (owners[span],))
    return mapping


def _assert_x02_review_group(draft, source, mapping, group, wrong_span, remaining, extra_owner):
    span, fields = group
    owners = {(row.start, row.end): row for row in mapping.clauses}
    owner, wrong = owners[span], owners[wrong_span]
    assert owner.excerpt == source[slice(*span)]
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}

    ids = (owner.clause_id, wrong.clause_id) if extra_owner else (owner.clause_id,)
    result = assess_source_coverage(draft, _with_buy_review_bindings(mapping, fields, ids), source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations

    paths = {path for path, _, _, _ in fields}
    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", path) for path in paths}
    expected.discard(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{owner.clause_id}"))
    if extra_owner:
        expected.update(("SOURCE_RELATION_MISMATCH", path) for path in paths)
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert (diagnostics["DAILY_SOURCE_BINDING_REQUIRED"],
            diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"]) == remaining


@pytest.mark.parametrize(("step", "binding_count", "remaining"), [
    pytest.param(0, 39, (53, 23), id="security"),
    pytest.param(1, 41, (50, 22), id="date-range"),
    pytest.param(2, 44, (49, 21), id="position-cap"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["plan-only", "also-buy"])
def test_x02_plan_declaration_review_mapping(pinned, step, binding_count, remaining, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_buy_and_sell_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_PLAN_DECLARATION_REVIEW_GROUPS[:step])
    assert len(mapping.bindings) == binding_count
    _assert_x02_review_group(
        draft, source, mapping, _X02_PLAN_DECLARATION_REVIEW_GROUPS[step],
        _BUY_DECLARATION_CLAUSE, remaining, extra_owner,
    )


def _x02_declared_review_mapping(draft, source):
    return _apply_x02_review_groups(
        _x02_buy_and_sell_review_mapping(draft, source), _X02_PLAN_DECLARATION_REVIEW_GROUPS,
    )


_X02_MARKET_REVIEW_GROUPS = (
    ((228, 343), (
        ("monitoring.price_basis", "QFQ", "SOURCE", "JSON"),
        ("monitoring.source_requirement", "ONE_VERIFIED_PROVIDER", "SOURCE_SEMANTIC", "JSON"),
    )),
    ((344, 393), (
        ("monitoring.comparability_requirement", "CURRENT_QUOTE_BASIS", "SOURCE_SEMANTIC", "JSON"),
        ("monitoring.indicator_formula_version", "daily-ta-v2", "SOURCE", "JSON"),
    )),
    ((426, 510), (
        ("monitoring.macd_min_observations", 500, "SOURCE", "JSON"),
    )),
    ((511, 557), (
        ("trading_rules.special_state_restrictions", "BLOCK_UNVERIFIED", "SOURCE_SEMANTIC", "JSON"),
    )),
    ((558, 595), (
        ("trading_rules.settlement", "NEXT_EXCHANGE_SESSION", "SOURCE_SEMANTIC", "JSON"),
    )),
)


@pytest.mark.parametrize(("step", "remaining"), [
    pytest.param(0, (47, 20), id="official-qfq"),
    pytest.param(1, (45, 19), id="quote-basis"),
    pytest.param(2, (44, 18), id="macd-history"),
    pytest.param(3, (44, 17), id="special-states"),
    pytest.param(4, (44, 16), id="settlement"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["policy-only", "also-buy"])
def test_x02_market_declaration_review_mapping(pinned, step, remaining, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_declared_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_MARKET_REVIEW_GROUPS[:step])
    _assert_x02_review_group(
        draft, source, mapping, _X02_MARKET_REVIEW_GROUPS[step],
        _BUY_DECLARATION_CLAUSE, remaining, extra_owner,
    )


def _x02_market_review_mapping(draft, source):
    return _apply_x02_review_groups(_x02_declared_review_mapping(draft, source), _X02_MARKET_REVIEW_GROUPS)


_X02_DAILY_PARAMETER_REVIEW_GROUPS = (
    (_MA20_DECLARATION, ((_MA20_PATH, 20, "SOURCE", "JSON"),)),
    (_D_OFFSET_CLAUSE, tuple((path, 0, "SOURCE", "JSON") for path in _D_OFFSET_PATHS)),
)


@pytest.mark.parametrize(("step", "wrong_span", "remaining"), [
    pytest.param(0, (344, 393), (43, 15), id="ma20-period"),
    pytest.param(1, (426, 510), (39, 15), id="d-offset"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["parameter-only", "also-definition"])
def test_x02_daily_parameter_review_mapping(pinned, step, wrong_span, remaining, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_market_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_DAILY_PARAMETER_REVIEW_GROUPS[:step])
    _assert_x02_review_group(
        draft, source, mapping, _X02_DAILY_PARAMETER_REVIEW_GROUPS[step],
        wrong_span, remaining, extra_owner,
    )


def _x02_daily_review_mapping(draft, source):
    return _apply_x02_review_groups(
        _x02_market_review_mapping(draft, source), _X02_DAILY_PARAMETER_REVIEW_GROUPS,
    )


def _x02_risk_range_review_fields(path, low, high):
    return (
        (f"{path}.low_fen", low, "SOURCE", "FEN_FROM_YUAN"),
        (f"{path}.high_fen", high, "SOURCE", "FEN_FROM_YUAN"),
        (f"{path}.include_low", True, "SOURCE_SEMANTIC", "JSON"),
        (f"{path}.include_high", True, "SOURCE_SEMANTIC", "JSON"),
    )


_X02_RISK_REVIEW_RULE = "risk_branches[0]"
_X02_RISK_REVIEW_GROUPS = (
    ((1432, 1471), _x02_risk_range_review_fields("levels.low_buy", 1000, 1100)),
    ((1472, 1507), _x02_risk_range_review_fields("levels.pressure", 1200, 1300)),
    ((1508, 1694), (
        ("levels.risk_line_fen", 900, "SOURCE", "FEN_FROM_YUAN"),
        ("levels.risk_comparison", "LT", "SOURCE_SEMANTIC", "JSON"),
        (f"{_X02_RISK_REVIEW_RULE}.kind", "ORDINARY_TECHNICAL", "SOURCE_SEMANTIC", "JSON"),
        (f"{_X02_RISK_REVIEW_RULE}.evidence_mode", "TWO_OFFICIAL_CLOSES", "SOURCE_SEMANTIC", "JSON"),
    )),
    ((1695, 1756), ((f"{_X02_RISK_REVIEW_RULE}.involves_core", True, "SOURCE_SEMANTIC", "JSON"),)),
    ((1757, 1827), (
        (f"{_X02_RISK_REVIEW_RULE}.target_core_qty", 0, "SOURCE", "SHARES"),
        (f"{_X02_RISK_REVIEW_RULE}.target_tactical_qty", 0, "SOURCE", "SHARES"),
    )),
    ((1828, 1884), ((
        f"{_X02_RISK_REVIEW_RULE}.suspension_confirmation_policy", "RESUME_FIRST_CLOSE",
        "SOURCE_SEMANTIC", "JSON",
    ),)),
    ((1885, 1977), (("alert_rules", [], "SOURCE_SEMANTIC", "JSON"),)),
    ((1978, 2031), (("execution_policy.risk_priority", "SEVERE_THEN_ORDINARY", "SOURCE_SEMANTIC", "JSON"),)),
    ((2032, 2089), (("execution_policy.ordinary_conflict", "BLOCK_BOTH", "SOURCE_SEMANTIC", "JSON"),)),
)


@pytest.mark.parametrize(("step", "remaining"), [
    pytest.param(0, (35, 14), id="low-buy-range"),
    pytest.param(1, (31, 13), id="pressure-range"),
    pytest.param(2, (27, 12), id="double-close"),
    pytest.param(3, (26, 11), id="exit-scope"),
    pytest.param(4, (24, 10), id="retained-targets"),
    pytest.param(5, (23, 9), id="resume-first-close"),
    pytest.param(6, (22, 8), id="no-alerts"),
    pytest.param(7, (21, 7), id="severe-priority"),
    pytest.param(8, (20, 6), id="ordinary-conflict"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["risk-only", "also-sell"])
def test_x02_risk_review_mapping(pinned, step, remaining, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_daily_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_RISK_REVIEW_GROUPS[:step])
    _assert_x02_review_group(
        draft, source, mapping, _X02_RISK_REVIEW_GROUPS[step],
        _SELL_DECLARATION_CLAUSE, remaining, extra_owner,
    )


_X02_ACCOUNT_CONTEXT_SPANS = ((187, 227), (2090, 2095), (2096, 2102))
_X02_UNBOUND_CLAUSE_SPANS = ((410, 425), (2103, 2243), (2244, 2284))


def _x02_risk_review_mapping(draft, source):
    return _apply_x02_review_groups(_x02_daily_review_mapping(draft, source), _X02_RISK_REVIEW_GROUPS)


def _with_x02_contract_bindings(draft, mapping):
    bound = {binding.path for binding in mapping.bindings}
    bindings = tuple(binding for binding in daily_contract_bindings(draft)
                     if binding.path not in bound and not binding.path.startswith("trading_rules."))
    return mapping.model_copy(update={"bindings": (*mapping.bindings, *bindings)})


def _with_x02_account_context(mapping):
    return mapping.model_copy(update={
        "clauses": tuple(
            row.model_copy(update={"disposition": "CONTEXT", "semantic_role": "ACCOUNT"})
            if (row.start, row.end) in _X02_ACCOUNT_CONTEXT_SPANS else row
            for row in mapping.clauses
        ),
    })


def test_x02_contract_and_account_context_review_mapping(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_risk_review_mapping(draft, source)
    assert len(mapping.bindings) == 76
    baseline = assess_source_coverage(draft, mapping, source)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    assert Counter(code for code, _ in before) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 20, "DAILY_SOURCE_CLAUSE_REQUIRED": 6,
    }

    contract = _with_x02_contract_bindings(draft, mapping)
    bindings = contract.bindings[len(mapping.bindings):]
    assert {binding.path: binding.value for binding in bindings} == {
        "schema_version": 5, "execution_mode": "CONDITION_PLAN", "execution_version": "condition-plan-v1",
        "execution_policy.same_signal": "ONE_PLANNED_QUANTITY", "risk_branches[0].priority": 3,
        "ordinary_rules[0].validity.mode": "PLAN_ACTIVE", "ordinary_rules[1].validity.mode": "PLAN_ACTIVE",
    }
    assert all(binding.origin == "PRODUCT_CONTRACT" and not binding.clause_ids for binding in bindings)
    trial = _with_x02_account_context(contract)
    context_ids = {row.clause_id for row in trial.clauses
                   if (row.start, row.end) in _X02_ACCOUNT_CONTEXT_SPANS}
    assert len(trial.bindings) == 83
    assert len(context_ids) == 3
    assert all(row.disposition == "CONTEXT" and row.semantic_role == "ACCOUNT" and not row.paths
               for row in trial.clauses if row.clause_id in context_ids)

    result = assess_source_coverage(draft, trial, source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations
    assert Counter(row.state for row in result.obligations) == {"MAPPED": 41, "CONTEXT_VERIFIED": 5}
    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", binding.path) for binding in bindings}
    expected -= {("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{clause_id}") for clause_id in context_ids}
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    assert Counter(code for code, _ in after) == {
        "DAILY_SOURCE_BINDING_REQUIRED": 13, "DAILY_SOURCE_CLAUSE_REQUIRED": 3,
    }
    assert {path for code, path in after if code == "DAILY_SOURCE_CLAUSE_REQUIRED"} == {
        f"source.{row.clause_id}" for row in trial.clauses
        if (row.start, row.end) in _X02_UNBOUND_CLAUSE_SPANS
    }


def _x02_scope_review_mapping(draft, source):
    mapping = _x02_risk_review_mapping(draft, source)
    mapping = _with_x02_account_context(_with_x02_contract_bindings(draft, mapping))
    owners = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    fields = ((_RISK_SCOPE_EVIDENCE_PATH, source[slice(*_RISK_SCOPE_EVIDENCE_SPAN)], "SOURCE", "TEXT"),)
    ids = tuple(owners[span] for span in _RISK_SCOPE_EVIDENCE_CLAUSES)
    return _with_buy_review_bindings(mapping, fields, ids)


_X02_BUY_MODEL_REVIEW_GROUPS = tuple(
    (span, tuple((path, value, "SOURCE_SEMANTIC", "JSON") for path, value in fields))
    for span, fields in (
        (_BUY_DECLARATION_CLAUSE, _BUY_RANGE_MODEL_FIELDS),
        (_BUY_TRIGGER_CLAUSE, _BUY_MA_MODEL_FIELDS),
        (_BUY_TRIGGER_CLAUSE, _BUY_VOLUME_MODEL_FIELDS),
    )
)


@pytest.mark.parametrize(("step", "wrong_span", "remaining"), [
    pytest.param(0, _BUY_TRIGGER_CLAUSE, (10, 3), id="range-model"),
    pytest.param(1, _BUY_DECLARATION_CLAUSE, (8, 3), id="ma-model"),
    pytest.param(2, _BUY_DECLARATION_CLAUSE, (7, 3), id="volume-model"),
])
@pytest.mark.parametrize("extra_owner", [False, True], ids=["condition-only", "also-neighbor"])
def test_x02_buy_model_review_mapping(pinned, step, wrong_span, remaining, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_scope_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_BUY_MODEL_REVIEW_GROUPS[:step])
    _assert_x02_review_group(
        draft, source, mapping, _X02_BUY_MODEL_REVIEW_GROUPS[step], wrong_span, remaining, extra_owner,
    )


_BUY_REFERENCE_FORMULA_PATH = f"{_BUY_MA_PREFIX}.reference.formula_version"
_BUY_REFERENCE_FORMULA_BINDING = (
    _MONITORING_CLAUSE, ((_BUY_REFERENCE_FORMULA_PATH, "daily-ta-v2", "SOURCE", "JSON"),),
)


@pytest.mark.parametrize("extra_owner", [False, True], ids=["formula-only", "also-period"])
def test_x02_buy_reference_formula_review_mapping(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_scope_review_mapping(draft, source)
    mapping = _apply_x02_review_groups(mapping, _X02_BUY_MODEL_REVIEW_GROUPS)
    assert len(mapping.bindings) == 89
    owner, = (row for row in mapping.clauses if (row.start, row.end) == _MONITORING_CLAUSE)
    assert "Use daily-ta-v2," in owner.excerpt
    _assert_x02_review_group(
        draft, source, mapping, _BUY_REFERENCE_FORMULA_BINDING,
        _MA20_DECLARATION, (6, 3), extra_owner,
    )


def test_x02_buy_reference_formula_requires_a_matching_buy(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    payload = draft.model_dump(mode="json")
    payload["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"][0]["comparator"] = "GT"
    changed = type(draft).model_validate(payload)
    analysis = analyze_source(changed, _position_mapping(changed, source), source)
    assert _BUY_REFERENCE_FORMULA_PATH not in analysis.proven_paths
    assert "monitoring.indicator_formula_version" in analysis.proven_paths
    assert not analysis.authority_granted


def _x02_all_supported_review_mapping(draft, source):
    return _apply_x02_review_groups(
        _x02_scope_review_mapping(draft, source),
        (*_X02_BUY_MODEL_REVIEW_GROUPS, _BUY_REFERENCE_FORMULA_BINDING),
    )


def test_x02_remaining_review_gaps_after_all_supported_bindings(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_all_supported_review_mapping(draft, source)
    result = assess_source_coverage(draft, mapping, source)
    assert len(mapping.bindings) == 90
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert Counter(row.state for row in result.obligations) == {"MAPPED": 41, "CONTEXT_VERIFIED": 5}
    issues = {(issue.code, issue.path) for issue in result.issues}
    assert issues == {
        *(("DAILY_SOURCE_BINDING_REQUIRED", path) for path in (
            "ordinary_rules[0].rule_id", "ordinary_rules[1].rule_id", "risk_branches[0].rule_id",
            "ordinary_rules[0].status", "ordinary_rules[1].status", "ordinary_rules[1].invalidation",
        )),
        *(("DAILY_SOURCE_CLAUSE_REQUIRED", f"source.{row.clause_id}") for row in mapping.clauses
          if (row.start, row.end) in _X02_UNBOUND_CLAUSE_SPANS),
    }


def test_x02_current_review_accepts_only_the_three_proven_pathless_clauses(pinned):
    from trade_plan_monitor.ai.daily_review import build_daily_review
    from trade_plan_monitor.ai.source_coverage import build_current_daily_review

    source, _, draft = pinned
    source = source.decode("utf-8")
    mapping = _x02_all_supported_review_mapping(draft, source)
    old = build_daily_review(draft, mapping, source)
    current = build_current_daily_review(draft, mapping, source)
    assert current.evidence_hash != old.evidence_hash
    assert current.mapping == old.mapping
    assert (current.content_hash, current.source_hash) == (_CONTENT_SHA, _SOURCE_SHA)
    assert current.issues == tuple(
        i for i in old.issues if i.code == "DAILY_SOURCE_BINDING_REQUIRED"
    )
    assert len(current.issues) == 6
    assert build_current_daily_review(
        draft, mapping, source, evidence_hash=old.evidence_hash,
    ) == old
    assert build_current_daily_review(
        draft, mapping, source, evidence_hash=current.evidence_hash,
    ) == current

    coverage = assess_source_coverage(
        draft, mapping, source, review_evidence_hash=current.evidence_hash,
    )
    assert {issue.code for issue in coverage.issues} == {"DAILY_SOURCE_BINDING_REQUIRED"}
    assert len(coverage.issues) == 6 and coverage.status == "BLOCKED"
    legacy_coverage = assess_source_coverage(draft, mapping, source)
    assert coverage.obligations == legacy_coverage.obligations
    assert not coverage.authority_granted


@pytest.mark.parametrize(("missing", "span"), [
    ("ma60", (410, 425)),
    ("grid", (2103, 2243)),
])
def test_x02_current_review_requires_live_correspondence(pinned, monkeypatch, missing, span):
    from trade_plan_monitor.ai.source_coverage import build_current_daily_review

    source, _, draft = pinned
    source = source.decode("utf-8")
    mapping = _x02_all_supported_review_mapping(draft, source)
    accepted = build_current_daily_review(draft, mapping, source)
    if missing == "ma60":
        monkeypatch.setitem(PARAMETERS, "MA60", {"period": 59})
    else:
        monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    current = build_current_daily_review(draft, mapping, source)
    clause, = (row for row in mapping.clauses if (row.start, row.end) == span)
    assert {i.path for i in current.issues if i.code == "DAILY_SOURCE_CLAUSE_REQUIRED"} == {
        f"source.{clause.clause_id}",
    }
    with pytest.raises(ValueError, match="current daily review evidence differs"):
        build_current_daily_review(draft, mapping, source, evidence_hash=accepted.evidence_hash)
    assert build_current_daily_review(
        draft, mapping, source, evidence_hash=accepted.evidence_hash, stored_issues=accepted.issues,
    ) == accepted
    with pytest.raises(ValueError, match="current daily review evidence differs"):
        build_current_daily_review(
            draft, mapping, source, evidence_hash=accepted.evidence_hash,
            stored_issues=current.issues,
        )


@pytest.mark.parametrize("override", [
    {"disposition": "CONTEXT"},
    {"disposition": "POLICY", "paths": ("position.max_qty",)},
])
def test_x02_current_review_rejects_substitute_labels_for_pathless_proof(pinned, override):
    from trade_plan_monitor.ai.daily_review import build_daily_review
    from trade_plan_monitor.ai.source_coverage import build_current_daily_review

    source, _, draft = pinned
    source = source.decode("utf-8")
    mapping = _x02_all_supported_review_mapping(draft, source)
    substituted = mapping.model_copy(update={"clauses": tuple(
        row.model_copy(update=override) if (row.start, row.end) == (2103, 2243) else row
        for row in mapping.clauses
    )})
    historical = build_daily_review(draft, substituted, source)
    with pytest.raises(ValueError, match="original unresolved mapping"):
        build_current_daily_review(draft, substituted, source)
    assert build_current_daily_review(
        draft, substituted, source, evidence_hash=historical.evidence_hash,
        stored_issues=historical.issues,
    ) == historical


@pytest.mark.parametrize("change", ["quantity", "second-buy", "missing-buy"])
def test_x02_buy_declaration_rejects_changed_candidate(pinned, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    rules = raw["ordinary_rules"]
    if change == "quantity":
        rules[0]["quantity"] = 200
    elif change == "second-buy":
        rules[1] = dict(rules[0], rule_id="extra-buy", independent_signal={
            "mode": "AFTER_RULE_COMPLETED", "prior_rule_id": rules[0]["rule_id"],
        })
    else:
        rules.pop(0)
    changed = type(draft).model_validate(raw)
    assert changed.to_executable() is not None
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    assert all(not owners & result.proven_paths.get(path, frozenset())
               for path, owners in _buy_declaration_owners(mapping.clauses).items())
    assert not result.authority_granted


@pytest.mark.parametrize(("old", "new"), [
    ("100 TACTICAL shares.", "200 TACTICAL shares."),
    ("100 TACTICAL shares.", "100 CORE shares."),
    ("exactly one ordinary BUY", "at least one ordinary BUY"),
], ids=["quantity", "bucket", "count"])
def test_x02_buy_declaration_rejects_rewritten_source(pinned, old, new):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(old, new, 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_BUY_DECLARATION_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


def test_x02_buy_declaration_survives_reordered_rules_and_an_unproven_trigger(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    raw["ordinary_rules"][0]["condition"]["conditions"][0]["range"]["low_fen"] = 1001
    raw["ordinary_rules"].reverse()
    changed = type(draft).model_validate(raw)
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    paths = _buy_declaration_owners(mapping.clauses)
    assert all(result.proven_paths[path.replace("[0]", "[1]", 1)] == owner
               for path, owner in paths.items())
    assert all(not owners & result.proven_paths.get(path, frozenset())
               for path, owners in paths.items())
    assert {(row.start, row.end) for row in result.obligations
            if 653 <= row.start < 870 and row.state == "UNRESOLVED"} == {
        (653, 688), (688, 716), (739, 743), (800, 838),
    }


@pytest.mark.parametrize("swap", [False, True], ids=["correct-fragments", "swapped-fragments"])
def test_x02_buy_close_range_requires_the_owning_fragments(pinned, swap):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    ids = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    swapped = {_BUY_DECLARATION_CLAUSE: _BUY_TRIGGER_CLAUSE,
               _BUY_TRIGGER_CLAUSE: _BUY_DECLARATION_CLAUSE}
    bindings = tuple(DailyFieldBinding(
        path=path, value=value, origin="SOURCE_SEMANTIC" if type(value) is bool else "SOURCE",
        unit="JSON" if type(value) is bool else "FEN_FROM_YUAN",
        clause_ids=(ids[swapped[span] if swap else span],), supplement_id=None,
    ) for path, value, span in _BUY_RANGE_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": bindings,
        "clauses": tuple(row.model_copy(update={
            "disposition": "POLICY",
            "paths": tuple(b.path for b in bindings if row.clause_id in b.clause_ids),
        }) if (row.start, row.end) in swapped else row for row in mapping.clauses),
    })
    result = assess_source_coverage(draft, trial, source)
    rows = {(row.start, row.end): row for row in result.obligations}
    left, right = rows[_BUY_RANGE_LEFT], rows[_BUY_RANGE_RIGHT]
    assert left.group_id and right.group_id == left.group_id
    assert left.excerpt == " Its daily close must be in [10.00,"
    assert right.excerpt == "11.00] inclusive"
    assert left.scope == right.scope == "BUY" and left.state == right.state == "MAPPED"
    fields = tuple(path for path, _, _ in _BUY_RANGE_FIELDS)
    assert left.paths == (*fields[:1], *dict(_BUY_RANGE_MODEL_FIELDS)) and right.paths == fields[1:]
    assert _BUY_CONFIRMATION_PATH not in left.paths + right.paths
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set(fields) if swap else set())
    if not swap:
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize(("field", "changed_value"), [
    ("low_fen", 1001), ("high_fen", 1099), ("include_low", False), ("include_high", False),
])
def test_x02_buy_close_range_rejects_changed_candidate_boundaries(pinned, field, changed_value):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    raw["ordinary_rules"][0]["condition"]["conditions"][0]["range"][field] = changed_value
    changed = type(draft).model_validate(raw)
    assert changed.to_executable() is not None
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    assert not _buy_range_owners(mapping.clauses).keys() & result.proven_paths.keys()
    assert _buy_declaration_owners(mapping.clauses).keys() <= result.proven_paths.keys()


@pytest.mark.parametrize(("old", "new"), [
    ("[10.00,11.00] inclusive", "[10.01,11.00] inclusive"),
    ("[10.00,11.00] inclusive", "[10.00,10.99] inclusive"),
    ("[10.00,11.00] inclusive", "[10.00,11.00] exclusive"),
], ids=["low", "high", "inclusion"])
def test_x02_buy_close_range_rejects_rewritten_source(pinned, old, new):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(old, new, 1)
    assert source.encode("utf-8") != raw_source
    mapping = _position_mapping(draft, source)
    result = analyze_source(draft, mapping, source)
    assert not any(path.startswith(_BUY_RANGE_PATH + ".") for path in result.proven_paths)
    assert not result.authority_granted


def test_x02_buy_close_range_follows_the_leaf_without_proving_alternatives(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    children = raw["ordinary_rules"][0]["condition"]["conditions"]
    children[1]["conditions"][0]["reference"]["parameters"]["period"] = 21
    children.reverse()
    changed = type(draft).model_validate(raw)
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    expected = _buy_range_owners(mapping.clauses)
    assert all(result.proven_paths[path.replace("conditions[0]", "conditions[1]", 1)] == owner
               for path, owner in expected.items())
    assert not expected.keys() & result.proven_paths.keys()
    tail, = (row for row in result.obligations if (row.start, row.end) == _BUY_RELATIONSHIP_SPAN)
    assert tail.state == "UNRESOLVED" and not tail.paths


@pytest.mark.parametrize("claimed_span", [
    _BUY_TRIGGER_CLAUSE, _BUY_DECLARATION_CLAUSE, _MA20_DECLARATION,
], ids=["comparison", "buy-declaration", "period"])
def test_x02_buy_ma_comparison_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = tuple(path for path, _ in _BUY_MA_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=value, origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ) for path, value in _BUY_MA_FIELDS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    rows = {(row.start, row.end): row for row in result.obligations}
    ma = rows[_BUY_MA_SPAN]
    assert (ma.excerpt, ma.state, ma.scope, ma.paths) == (
        "close>=its own day MA20", "MAPPED", "BUY", (*fields, *dict(_BUY_MA_MODEL_FIELDS)),
    )
    assert dict(json.loads(ma.semantics_json)["expected"]) == dict((*_BUY_MA_FIELDS, *_BUY_MA_MODEL_FIELDS))
    assert _BUY_CONFIRMATION_PATH not in ma.paths
    mismatch = {issue.path for issue in result.issues
                if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatch == (set() if claimed_span == _BUY_TRIGGER_CLAUSE else set(fields))
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


def test_x02_buy_ma_comparison_accepts_equality_and_rejects_strict_candidate(pinned):
    raw_source, plan, draft = pinned
    sessions = _SESSIONS[:21]
    series = _daily_prices(sessions, dict.fromkeys(sessions, 100),
                           prior_close=1000, current_close=1000)
    ma = plan.ordinary_rules[0].condition.conditions[1].conditions[0]
    proven = evaluate_unified_condition(ma, series)
    assert proven.outcome == "SATISFIED"
    assert proven.session_dates == (sessions[-1],)
    assert proven.operands == ("1000", "1000.0")

    raw = draft.model_dump(mode="json")
    raw["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"][0]["comparator"] = "GT"
    changed = type(draft).model_validate(raw)
    strict_plan = changed.to_executable()
    assert strict_plan is not None
    strict_ma = strict_plan.ordinary_rules[0].condition.conditions[1].conditions[0]
    strict = evaluate_unified_condition(strict_ma, series)
    assert strict.operands == proven.operands and strict.outcome == "UNSATISFIED"
    source = raw_source.decode("utf-8")
    result = analyze_source(changed, _position_mapping(changed, source), source)
    assert not dict(_BUY_MA_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


def test_x02_buy_ma_comparison_rejects_strict_source(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace("close>=its own day MA20", "close>its own day MA20", 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_BUY_MA_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


def test_x02_buy_ma_comparison_follows_the_leaf_without_proving_volume(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    branches = raw["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"]
    branches[1]["window"] = 19
    branches.reverse()
    changed = type(draft).model_validate(raw)
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    expected = _buy_ma_owners(mapping.clauses)
    actual = "ordinary_rules[0].condition.conditions[1].conditions[1]"
    assert all(result.proven_paths[path.replace(_BUY_MA_PREFIX, actual, 1)] == owner
               for path, owner in expected.items())
    assert not expected.keys() & result.proven_paths.keys()
    tail, = (row for row in result.obligations if (row.start, row.end) == (739, 838))
    assert tail.state == "UNRESOLVED" and not tail.paths


@pytest.mark.parametrize("claimed_span", [
    _BUY_TRIGGER_CLAUSE, _BUY_DECLARATION_CLAUSE, _MA20_DECLARATION,
], ids=["volume", "buy-declaration", "ma20-period"])
def test_x02_buy_volume_comparison_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = tuple(path for path, _ in _BUY_VOLUME_FIELDS)
    bindings = tuple(DailyFieldBinding(
        path=path, value=value,
        origin="SOURCE_INTERPRETATION" if path.endswith(".ratio") else "SOURCE_SEMANTIC",
        unit="RATIO" if path.endswith(".ratio") else "JSON",
        clause_ids=(claimed.clause_id,), supplement_id=None,
    ) for path, value in _BUY_VOLUME_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": bindings,
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    rows = {(row.start, row.end): row for row in result.obligations}
    row = rows[_BUY_VOLUME_SPAN]
    assert (row.excerpt, row.state, row.scope, row.paths) == (
        "volume<=the mean of the previous 20 sessions excluding D.", "MAPPED", "BUY",
        (*fields, *dict(_BUY_VOLUME_MODEL_FIELDS)),
    )
    assert dict(json.loads(row.semantics_json)["expected"]) == dict((*_BUY_VOLUME_FIELDS, *_BUY_VOLUME_MODEL_FIELDS))
    assert _BUY_CONFIRMATION_PATH not in row.paths
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set() if claimed_span == _BUY_TRIGGER_CLAUSE else set(fields))
    if claimed_span == _BUY_TRIGGER_CLAUSE:
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


def test_x02_buy_volume_comparison_accepts_equality_without_using_d_in_the_mean(pinned):
    raw_source, plan, _ = pinned
    sessions = _SESSIONS[:22]
    # Including D by replacing the oldest of the 20 prior sessions gives a mean below 100.
    volumes = dict(zip(sessions, [1000, 119, *([99] * 19), 100], strict=True))
    series = _daily_prices(sessions, volumes, prior_close=1000, current_close=1000)
    result = evaluate_x02_buy_volume_offline(plan, raw_source, series, source_sha256=_SOURCE_SHA)
    assert result.outcome == "SATISFIED" and result.prior_sum_shares == 2000
    assert result.target_session == sessions[-1] and result.prior_sessions == sessions[1:-1]
    assert result.target_observation.volume_shares == 100
    assert tuple(row.trade_date for row in result.prior_observations) == sessions[1:-1]


@pytest.mark.parametrize(("field", "value"), [("comparator", "LT"), ("window", 19), ("ratio", "0.9")])
def test_x02_buy_volume_comparison_rejects_changed_candidate(pinned, field, value):
    raw_source, _, draft = pinned
    raw = draft.model_dump(mode="json")
    volume = raw["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"][1]
    volume[field] = value
    changed = type(draft).model_validate(raw)
    changed_plan = changed.to_executable()
    assert changed_plan is not None
    with pytest.raises(ValueError, match="X02 BUY prior-volume"):
        analyze_x02_buy_source_offline(changed_plan, raw_source, source_sha256=_SOURCE_SHA)
    source = raw_source.decode("utf-8")
    result = analyze_source(changed, _position_mapping(changed, source), source)
    assert not dict(_BUY_VOLUME_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


@pytest.mark.parametrize(("old", "new"), [
    ("volume<=the mean", "volume<the mean"),
    ("previous 20 sessions", "previous 19 sessions"),
    ("excluding D", "including D"),
], ids=["strict-lt", "window", "include-d"])
def test_x02_buy_volume_comparison_rejects_rewritten_source(pinned, old, new):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(old, new, 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_BUY_VOLUME_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


def test_x02_buy_volume_comparison_follows_the_leaf_without_proving_ma(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    branches = raw["ordinary_rules"][0]["condition"]["conditions"][1]["conditions"]
    branches[0]["comparator"] = "GT"
    branches[1]["ratio"] = "1.00"
    branches.reverse()
    changed = type(draft).model_validate(raw)
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    expected = _buy_volume_owners(mapping.clauses)
    actual = "ordinary_rules[0].condition.conditions[1].conditions[0]"
    assert all(result.proven_paths[path.replace(_BUY_VOLUME_PREFIX, actual, 1)] == owner
               for path, owner in expected.items())
    assert not expected.keys() & result.proven_paths.keys()
    ma, = (row for row in result.obligations if (row.start, row.end) == (704, 743))
    assert ma.state == "UNRESOLVED" and not ma.paths


@pytest.mark.parametrize("claimed_span", [
    _BUY_TRIGGER_CLAUSE, _BUY_DECLARATION_CLAUSE, _BUY_EXECUTION_SPAN,
], ids=["relation", "buy-declaration", "execution"])
def test_x02_buy_trigger_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = tuple(path for path, _ in _BUY_TRIGGER_FIELDS)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=value, origin="SOURCE_SEMANTIC",
            unit="JSON" if path.endswith(".type") else "STRUCTURE",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ) for path, value in _BUY_TRIGGER_FIELDS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    rows = {(row.start, row.end): row for row in result.obligations}
    outer, inner, relationship = (rows[span] for span in (
        _BUY_OUTER_CONNECTOR_SPAN, _BUY_INNER_CONNECTOR_SPAN, _BUY_RELATIONSHIP_SPAN,
    ))
    assert (outer.excerpt, inner.excerpt, relationship.excerpt) == (
        " AND either ", " OR ", " Preserve the outer AND and inner OR. ",
    )
    assert outer.group_id and outer.group_id == inner.group_id == relationship.group_id
    assert all((row.state, row.kind, row.scope) == ("MAPPED", "RELATION", "BUY")
               for row in (outer, inner, relationship))
    assert (outer.paths, inner.paths, relationship.paths) == (fields[:2], fields[2:], ())
    assert dict(json.loads(relationship.semantics_json)["expected"]) == {
        f"{_BUY_ROOT}.type": "ALL", f"{_BUY_ALTERNATIVES}.type": "ANY",
    }
    assert _BUY_CONFIRMATION_PATH not in outer.paths + inner.paths + relationship.paths
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set() if claimed_span == _BUY_TRIGGER_CLAUSE else set(fields))
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize(("prior_close", "close", "volume", "range_ok", "ma_ok", "volume_ok", "trigger"), [
    (1000, 1050, 101, True, True, False, True),
    (1100, 1050, 100, True, False, True, True),
    (1100, 1050, 101, True, False, False, False),
    (900, 999, 101, False, True, False, False),
    (1150, 1101, 100, False, False, True, False),
], ids=["ma-only", "volume-only", "neither", "out-of-range-ma", "out-of-range-volume"])
def test_x02_buy_trigger_needs_range_and_either_alternative(
    pinned, prior_close, close, volume, range_ok, ma_ok, volume_ok, trigger,
):
    raw_source, plan, _ = pinned
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 100)
    volumes[sessions[-1]] = volume
    series = _daily_prices(sessions, volumes, prior_close=prior_close, current_close=close)
    result = evaluate_x02_buy_condition_offline(plan, raw_source, series, source_sha256=_SOURCE_SHA)
    assert result.target_session == sessions[-1]
    assert tuple(leaf.outcome for leaf in (result.price, result.ma, result.volume)) == tuple(
        "SATISFIED" if satisfied else "UNSATISFIED" for satisfied in (range_ok, ma_ok, volume_ok)
    )
    assert result.outcome == ("SATISFIED" if trigger else "UNSATISFIED")
    assert evaluate_unified_condition(plan.ordinary_rules[0].condition, series).outcome == result.outcome
    assert not result.authority_granted


@pytest.mark.parametrize("change", ["outer-or", "inner-and"])
def test_x02_buy_trigger_rejects_changed_candidate_connectors(pinned, change):
    raw_source, _, draft = pinned
    raw = draft.model_dump(mode="json")
    root = raw["ordinary_rules"][0]["condition"]
    if change == "outer-or":
        root["type"] = "ANY"
    else:
        root["conditions"][1]["type"] = "ALL"
    changed = type(draft).model_validate(raw)
    plan = changed.to_executable()
    assert plan is not None
    with pytest.raises(ValueError, match="inner ANY under ALL"):
        analyze_x02_buy_source_offline(plan, raw_source, source_sha256=_SOURCE_SHA)
    source = raw_source.decode("utf-8")
    result = analyze_source(changed, _position_mapping(changed, source), source)
    assert not dict(_BUY_TRIGGER_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


@pytest.mark.parametrize(("old", "new"), [
    ("inclusive AND either", "inclusive OR either"),
    ("MA20 OR volume", "MA20 AND volume"),
    ("outer AND and inner OR", "outer OR and inner AND"),
])
def test_x02_buy_trigger_rejects_rewritten_source(pinned, old, new):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(old, new, 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not dict(_BUY_TRIGGER_FIELDS).keys() & result.proven_paths.keys()
    assert not result.authority_granted


def test_x02_buy_trigger_follows_the_actual_alternatives_after_reordering(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    outer = raw["ordinary_rules"][0]["condition"]["conditions"]
    outer[1]["conditions"].reverse()
    outer.reverse()
    changed = type(draft).model_validate(raw)
    mapping = _position_mapping(changed, source)
    result = analyze_source(changed, mapping, source)
    owners = _buy_trigger_owners(mapping.clauses)
    actual = f"{_BUY_ROOT}.conditions[0]"
    assert all(result.proven_paths[path.replace(_BUY_ALTERNATIVES, actual, 1)] == owner
               for path, owner in owners.items())
    assert _BUY_ALTERNATIVES not in result.proven_paths


@pytest.mark.parametrize("claimed_span", [
    _BUY_TRIGGER_CLAUSE, _BUY_DECLARATION_CLAUSE, _BUY_EXECUTION_SPAN,
], ids=["official-close", "buy-declaration", "execution"])
def test_x02_buy_confirmation_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    field = _BUY_CONFIRMATION_PATH
    trial = mapping.model_copy(update={
        "bindings": (DailyFieldBinding(
            path=field, value="OFFICIAL_DAILY_CLOSE", origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ),),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    row, = (row for row in result.obligations if (row.start, row.end) == _BUY_CONFIRMATION_SPAN)
    assert (row.excerpt, row.scope, row.state, row.paths) == (
        "Confirm at official daily close;", "BUY", "MAPPED", (field,),
    )
    assert json.loads(row.semantics_json)["expected"] == [[field, "OFFICIAL_DAILY_CLOSE"]]
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in result.issues) is (claimed_span != _BUY_TRIGGER_CLAUSE)
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("rewrite", [False, True], ids=["candidate", "source"])
def test_x02_buy_confirmation_rejects_intraday_policy(pinned, rewrite):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if rewrite:
        source = source.replace("Confirm at official daily close;", "Confirm at a completed minute bar;", 1)
        assert source.encode("utf-8") != raw_source
    else:
        raw = draft.model_dump(mode="json")
        raw["ordinary_rules"][0].update(
            confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
            execution_window="CURRENT_SESSION",
        )
        draft = type(draft).model_validate(raw)
        assert draft.to_executable() is not None
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert _BUY_CONFIRMATION_PATH not in result.proven_paths
    assert not result.authority_granted


def test_x02_buy_confirmation_requires_a_certified_close_for_d(pinned):
    source, plan, _ = pinned
    dates = _SESSIONS[:22]
    sessions = dates[:-1]
    D = sessions[-1]
    series = _daily_prices(sessions, dict.fromkeys(sessions, 100),
                           prior_close=1000, current_close=1000,
                           cutoff=datetime.combine(D, time(15), _SHANGHAI))
    inputs = dict(facts=(), previous=(), session_dates=dates,
                  plan_version_id="x02-synthetic", review_id="x02-synthetic")
    rule = plan.ordinary_rules[0]
    result = confirm_signal(plan, rule, series=series, **inputs)
    assert result["state"] == "CONFIRMED" and result["confirmed_trade_date"] == str(D)
    assert result["confirmation_kind"] == "OFFICIAL_DAILY_CLOSE"

    before_close = datetime.combine(D, time(14, 55), _SHANGHAI)
    minute = _bar(before_close, 100, close=1000, symbol=plan.symbol)
    assert confirm_signal(plan, rule, series=None, bars=(minute,), target=before_close, **inputs) is None

    missing = series.model_copy(update={"bars": series.bars[:-1]})
    isolated = evaluate_x02_buy_condition_offline(plan, source, missing, source_sha256=_SOURCE_SHA)
    assert isolated.target_session == D and isolated.outcome == "MISSING_INPUT"
    assert isolated.price.reason == isolated.ma.reason == "CURRENT_DAILY_BAR_UNVERIFIED"
    assert isolated.volume.target_observation is None

    raw = series.model_dump()
    raw["bars"][-1]["official"] = False
    with pytest.raises(ValidationError) as rejected:
        type(series).model_validate(raw)
    assert rejected.value.errors()[0]["loc"] == ("bars", len(sessions) - 1, "official")


@pytest.mark.parametrize("changed", ["window", "extra-date-limit", "source-bytes"])
def test_x02_formal_buy_execution_rejects_changed_window_and_source(pinned, changed):
    source, _, draft = pinned
    source = source.decode()
    if changed == "source-bytes":
        source = source.replace("only in the next exchange session",
                                "also in later exchange sessions", 1)
    else:
        raw = draft.model_dump(mode="json")
        rule = raw["ordinary_rules"][0]
        if changed == "window":
            rule["execution_window"] = "CURRENT_SESSION"
        else:
            rule["validity"] = {
                "mode": "DATE_RANGE", "start_date": "2026-11-10", "end_date": "2026-12-30",
            }
        draft = type(draft).model_validate(raw)
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(path in analysis.proven_paths for path in _BUY_EXECUTION_PATHS)
    assert not analysis.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _MA20_DECLARATION, _MONITORING_CLAUSE, (410, 425),
], ids=["ma20", "formula-version", "ma60"])
def test_x02_ma20_period_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    binding = DailyFieldBinding(
        path=_MA20_PATH, value=20, origin="SOURCE", unit="JSON",
        clause_ids=(claimed.clause_id,), supplement_id=None,
    )
    trial = mapping.model_copy(update={
        "bindings": (binding,),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (_MA20_PATH,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    row, = (row for row in result.obligations if (row.start, row.end) == _MA20_DECLARATION)
    assert (row.excerpt, row.state, row.scope, row.paths) == (
        "MA20 period 20,", "MAPPED", "BUY", (_MA20_PATH,),
    )
    assert json.loads(row.semantics_json)["expected"] == [[_MA20_PATH, 20]]
    assert any(issue.path == _MA20_PATH and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in result.issues) is (claimed_span != _MA20_DECLARATION)
    if claimed_span == _MA20_DECLARATION:
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


def test_x02_ma20_period_uses_the_actual_leaf_after_reordering(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    outer = raw["ordinary_rules"][0]["condition"]["conditions"]
    outer[1]["conditions"].reverse()
    outer.reverse()
    reordered = type(draft).model_validate(raw)
    mapping = _position_mapping(reordered, source)
    analysis = analyze_source(reordered, mapping, source)
    actual = "ordinary_rules[0].condition.conditions[0].conditions[1].reference.parameters.period"
    assert analysis.proven_paths[actual] == _buy_ma20_owner(mapping.clauses)[_MA20_PATH]
    assert _MA20_PATH not in analysis.proven_paths


@pytest.mark.parametrize("rewrite", [False, True], ids=["candidate", "source"])
def test_x02_ma20_period_rejects_changed_period(pinned, rewrite):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if rewrite:
        source = source.replace("MA20 period 20,", "MA20 period 21,", 1)
        assert source.encode("utf-8") != raw_source
    else:
        raw = draft.model_dump(mode="json")
        outer = raw["ordinary_rules"][0]["condition"]["conditions"]
        ma = outer[1]["conditions"][0]
        ma["reference"]["parameters"]["period"] = 21
        draft = type(draft).model_validate(raw)
        assert draft.to_executable() is not None
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert _MA20_PATH not in result.proven_paths
    assert not result.authority_granted


@pytest.mark.parametrize("span", [
    _D_OFFSET_CLAUSE, _MACD_CLAUSE, _MA20_DECLARATION,
], ids=["offset", "d-definition-only", "ma20-period"])
def test_x02_d_offset_requires_the_owning_clause(pinned, span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == span)
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=path, value=0, origin="SOURCE", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ) for path in _D_OFFSET_PATHS),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": _D_OFFSET_PATHS})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    result = assess_source_coverage(draft, trial, source)
    definition, = (row for row in result.obligations if (row.start, row.end) == _D_DEFINITION_SPAN)
    offset, = (row for row in result.obligations if (row.start, row.end) == _D_OFFSET_SPAN)
    assert (definition.state, definition.scope, definition.paths) == ("MAPPED", "BUY", ())
    assert (offset.state, offset.scope, offset.paths) == ("MAPPED", "BUY", _D_OFFSET_PATHS)
    assert definition.group_id == offset.group_id and offset.group_id
    assert dict(json.loads(offset.semantics_json)["expected"]) == dict.fromkeys(_D_OFFSET_PATHS, 0)
    mismatched = {issue.path for issue in result.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in _D_OFFSET_PATHS}
    assert mismatched == (set() if span == _D_OFFSET_CLAUSE else set(_D_OFFSET_PATHS))
    if span == _D_OFFSET_CLAUSE:
        assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in result.issues)
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("change", ["range", "ma-close", "ma-reference", "volume", "offset-text", "D-text"])
def test_x02_d_offset_rejects_a_different_session_or_offset(pinned, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if change.endswith("-text"):
        old, new = {
            "offset-text": ("offset 0.", "offset 1."),
            "D-text": ("latest completed session", "earliest completed session"),
        }[change]
        source = source.replace(old, new, 1)
        assert source.encode("utf-8") != raw_source
    else:
        raw = draft.model_dump(mode="json")
        price, alternatives = raw["ordinary_rules"][0]["condition"]["conditions"]
        ma, volume = alternatives["conditions"]
        candidates = {"range": price, "ma-close": ma, "ma-reference": ma["reference"], "volume": volume}
        candidates[change]["offset"] = 1
        draft = type(draft).model_validate(raw)
        assert draft.to_executable() is not None
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not set(_D_OFFSET_PATHS) & result.proven_paths.keys()
    assert not result.authority_granted


_RISK_PAIR_CLAUSE = (1508, 1694)
_RISK_EXIT_CLAUSE = (1695, 1756)
_RISK_EXIT_PATH = "risk_branches[0].involves_core"
_RISK_RETAINED_TARGET_CLAUSE = (1757, 1827)
_RISK_SCOPE_EVIDENCE_PATH = "risk_branches[0].scope_evidence"
_RISK_SCOPE_EVIDENCE_SPAN = (1678, 1778)
_RISK_SCOPE_EVIDENCE_CLAUSES = (_RISK_PAIR_CLAUSE, _RISK_EXIT_CLAUSE, _RISK_RETAINED_TARGET_CLAUSE)
_RISK_RETAINED_TARGET_PATHS = (
    "risk_branches[0].target_core_qty", "risk_branches[0].target_tactical_qty",
)


@pytest.mark.parametrize("extra_owner", [False, True], ids=["exit-text", "also-resumption"])
def test_x02_risk_scope_evidence_review_mapping(pinned, extra_owner):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _x02_risk_review_mapping(draft, source)
    mapping = _with_x02_account_context(_with_x02_contract_bindings(draft, mapping))
    owners = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    exit_ids = tuple(owners[span] for span in _RISK_SCOPE_EVIDENCE_CLAUSES)
    value = source[slice(*_RISK_SCOPE_EVIDENCE_SPAN)]
    assert value == draft.risk_branches[0].scope_evidence
    baseline = assess_source_coverage(draft, mapping, source)
    assert analyze_source(draft, mapping, source).proven_paths[_RISK_SCOPE_EVIDENCE_PATH] == set(exit_ids)
    before = {(issue.code, issue.path) for issue in baseline.issues}
    ids = (*exit_ids, owners[_RISK_RESUMPTION_CLAUSE]) if extra_owner else exit_ids
    fields = ((_RISK_SCOPE_EVIDENCE_PATH, value, "SOURCE", "TEXT"),)
    result = assess_source_coverage(draft, _with_buy_review_bindings(mapping, fields, ids), source)
    assert (result.source_hash, result.content_hash) == (_SOURCE_SHA, _CONTENT_SHA)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert result.obligations == baseline.obligations
    expected = before - {("DAILY_SOURCE_BINDING_REQUIRED", _RISK_SCOPE_EVIDENCE_PATH)}
    if extra_owner:
        expected.add(("SOURCE_RELATION_MISMATCH", _RISK_SCOPE_EVIDENCE_PATH))
    after = {(issue.code, issue.path) for issue in result.issues}
    assert after == expected
    diagnostics = Counter(code for code, _ in after)
    assert (diagnostics["DAILY_SOURCE_BINDING_REQUIRED"], diagnostics["DAILY_SOURCE_CLAUSE_REQUIRED"]) == (12, 3)


def test_x02_risk_scope_evidence_rejects_changed_text(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    payload = draft.model_dump(mode="json")
    payload["risk_branches"][0]["scope_evidence"] = "Exit all CORE and TACTICAL immediately."
    changed = type(draft).model_validate(payload)
    analysis = analyze_source(changed, _position_mapping(changed, source), source)
    assert _RISK_SCOPE_EVIDENCE_PATH not in analysis.proven_paths
    assert _RISK_EXIT_PATH in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize(("origin", "order"), [
    pytest.param("SOURCE_SEMANTIC", (1,), id="partial-semantic"),
    pytest.param("SOURCE_INTERPRETATION", (1, 2), id="partial-interpretation"),
    pytest.param("SOURCE", (2, 1, 0), id="reversed"),
    pytest.param("SOURCE", (0, 1, 1, 2), id="duplicate"),
    pytest.param("SOURCE_SEMANTIC", (0, 1, 2), id="unquoted-origin"),
])
def test_x02_risk_scope_evidence_requires_full_ordered_quote(pinned, origin, order):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owners = {(row.start, row.end): row.clause_id for row in mapping.clauses}
    exit_ids = tuple(owners[span] for span in _RISK_SCOPE_EVIDENCE_CLAUSES)
    ids = tuple(exit_ids[index] for index in order)
    value = source[slice(*_RISK_SCOPE_EVIDENCE_SPAN)]
    fields = ((_RISK_SCOPE_EVIDENCE_PATH, value, origin, "TEXT"),)
    result = assess_source_coverage(draft, _with_buy_review_bindings(mapping, fields, ids), source)
    assert ("SOURCE_RELATION_MISMATCH", _RISK_SCOPE_EVIDENCE_PATH) in {
        (issue.code, issue.path) for issue in result.issues
    }
    assert result.status == "BLOCKED" and not result.authority_granted


_RISK_RESUMPTION_CLAUSE = (1828, 1884)
_RISK_RESUMPTION_PATH = "risk_branches[0].suspension_confirmation_policy"
_RISK_EXCLUSIONS_CLAUSE = (1885, 1977)
_RISK_EXCLUSIONS_PATH = "alert_rules"
_RISK_PRIORITY_CLAUSE = (1978, 2031)
_RISK_PRIORITY_PATH = "execution_policy.risk_priority"
_ORDINARY_CONFLICT_CLAUSE = (2032, 2089)
_ORDINARY_CONFLICT_SPAN = (2032, 2071)
_ORDINARY_CONFLICT_PATH = "execution_policy.ordinary_conflict"
_RISK_ZONE_CLAUSES = {(1432, 1471): "levels.low_buy", (1472, 1507): "levels.pressure"}
_ZONE_FIELDS = ("low_fen", "high_fen", "include_low", "include_high")
_RISK_PAIR_PATHS = (
    "levels.risk_line_fen", "levels.risk_comparison",
    "risk_branches[0].kind", "risk_branches[0].evidence_mode",
)


def _risk_pair_owners(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _RISK_PAIR_CLAUSE)
    return dict.fromkeys(_RISK_PAIR_PATHS, frozenset({owner}))


def _risk_zone_owners(clauses):
    return {
        f"{zone}.{field}": frozenset({row.clause_id})
        for row in clauses
        if (zone := _RISK_ZONE_CLAUSES.get((row.start, row.end))) is not None
        for field in _ZONE_FIELDS
    }


def _risk_resumption_owner(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _RISK_RESUMPTION_CLAUSE)
    return {_RISK_RESUMPTION_PATH: frozenset({owner})}


def _risk_retained_target_owners(clauses):
    owner, = (row.clause_id for row in clauses
              if (row.start, row.end) == _RISK_RETAINED_TARGET_CLAUSE)
    return dict.fromkeys(_RISK_RETAINED_TARGET_PATHS, frozenset({owner}))


def _risk_exclusions_owner(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _RISK_EXCLUSIONS_CLAUSE)
    return {_RISK_EXCLUSIONS_PATH: frozenset({owner})}


def _risk_exit_owner(clauses):
    owner, = (row.clause_id for row in clauses if (row.start, row.end) == _RISK_EXIT_CLAUSE)
    return {_RISK_EXIT_PATH: frozenset({owner})}


def test_x02_formal_risk_source_covers_the_seven_exact_clauses(pinned):
    source, _, draft = pinned
    source = source.decode()
    mapping = _position_mapping(draft, source)
    analysis = analyze_source(draft, mapping, source)
    risks = [row for row in analysis.obligations if 1432 <= row.start < row.end <= 1977]
    pair, = (row for row in risks if (row.start, row.end) == _RISK_PAIR_CLAUSE)
    assert pair.state == "MAPPED"
    assert (pair.start, pair.end, pair.kind, pair.scope) == (*_RISK_PAIR_CLAUSE, "RELATION", "RISK")
    assert set(pair.paths) == {*_RISK_PAIR_PATHS, _RISK_SCOPE_EVIDENCE_PATH}
    assert len(risks) == 7
    assert all(row.state == "MAPPED" for row in risks)
    assert not analysis.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _RISK_EXIT_CLAUSE, _RISK_PAIR_CLAUSE, _RISK_RETAINED_TARGET_CLAUSE, _RISK_RESUMPTION_CLAUSE,
], ids=["exit-session", "confirmation", "retained-targets", "resumption"])
def test_x02_risk_exit_requires_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    field = _RISK_EXIT_PATH
    trial = mapping.model_copy(update={
        "bindings": (DailyFieldBinding(
            path=field, value=True, origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ),),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    row, = (row for row in assessment.obligations if (row.start, row.end) == _RISK_EXIT_CLAUSE)
    assert (row.state, row.kind, row.scope, row.paths) == (
        "MAPPED", "RELATION", "RISK", (field, _RISK_SCOPE_EVIDENCE_PATH),
    )
    semantics = json.loads(row.semantics_json)
    assert semantics["treatment"] == "EARLIEST_FOLLOWING_EXCHANGE_SESSION"
    assert dict(semantics["expected"]) == {
        "risk_branches[0].evidence_mode": "TWO_OFFICIAL_CLOSES",
        field: True,
        **dict.fromkeys(_RISK_RETAINED_TARGET_PATHS, 0),
        _RISK_SCOPE_EVIDENCE_PATH: source[slice(*_RISK_SCOPE_EVIDENCE_SPAN)],
    }
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is (claimed_span != _RISK_EXIT_CLAUSE)
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in assessment.issues)
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize("override", [
    {"involves_core": False},
    {"holding_scope": {"mode": "BEFORE_TRADE_DATE", "trade_date": "2026-11-05"}},
], ids=["protect-core", "restrict-lots"])
def test_x02_risk_exit_rejects_narrowed_candidate_scope(pinned, override):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    raw["risk_branches"][0].update(override)
    changed = type(draft).model_validate(raw)
    assert changed.to_executable() is not None
    analysis = analyze_source(changed, _position_mapping(changed, source), source)
    assert _RISK_EXIT_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("Only after both,", "After the first close,"),
    ("in the following exchange session", "in the confirmation session"),
    ("in the following exchange session", "on the next calendar day"),
    ("exit all CORE and TACTICAL", "exit only TACTICAL"),
], ids=["first-close", "same-session", "calendar-day", "tactical-only"])
def test_x02_risk_exit_rejects_changed_source(pinned, original, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    assert source.encode("utf-8") != raw_source
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert _RISK_EXIT_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _RISK_RETAINED_TARGET_CLAUSE, _RISK_EXIT_CLAUSE, _RISK_RESUMPTION_CLAUSE, (1885, 1977),
], ids=["targets", "exit-session", "resumption", "right-mixed"])
def test_x02_risk_retained_targets_require_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    fields = _RISK_RETAINED_TARGET_PATHS
    trial = mapping.model_copy(update={
        "bindings": tuple(DailyFieldBinding(
            path=field, value=0, origin="SOURCE", unit="SHARES",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ) for field in fields),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": fields})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    row, = (row for row in assessment.obligations
            if (row.start, row.end) == _RISK_RETAINED_TARGET_CLAUSE)
    assert row.state == "MAPPED" and row.scope == "RISK"
    assert set(row.paths) == {*fields, _RISK_SCOPE_EVIDENCE_PATH}
    mismatched = {issue.path for issue in assessment.issues
                  if issue.code == "SOURCE_RELATION_MISMATCH" and issue.path in fields}
    assert mismatched == (set() if claimed_span == _RISK_RETAINED_TARGET_CLAUSE else set(fields))
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize("change", ["target_core_qty", "target_tactical_qty", "suspension-text"])
def test_x02_risk_retained_targets_require_both_zeros_and_the_suspension_context(pinned, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    if change == "suspension-text":
        source = source.replace("If the stock is suspended between confirmations,",
                                "If a close is missing between confirmations,", 1)
        assert source.encode("utf-8") != raw_source
    else:
        raw = draft.model_dump(mode="json")
        raw["risk_branches"][0][change] = 100
        draft = type(draft).model_validate(raw)
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert not set(_RISK_RETAINED_TARGET_PATHS) & analysis.proven_paths.keys()
    assert not analysis.authority_granted


@pytest.mark.parametrize("claimed_span", [_RISK_RESUMPTION_CLAUSE, (1757, 1827), (1885, 1977)])
def test_x02_risk_resumption_binding_requires_the_exact_clause(pinned, claimed_span):
    source, _, draft = pinned
    source = source.decode()
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    field = _RISK_RESUMPTION_PATH
    trial = mapping.model_copy(update={
        "bindings": (DailyFieldBinding(
            path=field, value="RESUME_FIRST_CLOSE", origin="SOURCE", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ),),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    obligation, = (row for row in assessment.obligations if field in row.paths)
    assert (obligation.start, obligation.end) == _RISK_RESUMPTION_CLAUSE
    assert obligation.scope == "RISK" and obligation.state == "MAPPED"
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is (claimed_span != _RISK_RESUMPTION_CLAUSE)
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize("change", ["restart-policy", "suspension-context", "restart-text"])
def test_x02_risk_resumption_proof_requires_the_complete_source_and_matching_policy(pinned, change):
    source, _, draft = pinned
    source = source.decode()
    if change == "restart-policy":
        raw = draft.model_dump(mode="json")
        raw["risk_branches"][0]["suspension_confirmation_policy"] = "RESTART_ADJACENT_PAIR"
        draft = type(draft).model_validate(raw)
    elif change == "suspension-context":
        source = source.replace("If the stock is suspended between confirmations,",
                                "If a close is missing between confirmations,", 1)
    else:
        source = source.replace("do not restart the adjacentpair.", "restart the adjacentpair.", 1)
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert _RISK_RESUMPTION_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize("claimed_span", [
    _RISK_EXCLUSIONS_CLAUSE, _RISK_RESUMPTION_CLAUSE, _RISK_RETAINED_TARGET_CLAUSE, _RISK_EXIT_CLAUSE,
], ids=["right-mixed", "resumption", "retained-targets", "exit-session"])
def test_x02_risk_exclusions_require_the_owning_clause(pinned, claimed_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    field = _RISK_EXCLUSIONS_PATH
    trial = mapping.model_copy(update={
        "bindings": (DailyFieldBinding(
            path=field, value=[], origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ),),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    row, = (row for row in assessment.obligations if (row.start, row.end) == _RISK_EXCLUSIONS_CLAUSE)
    assert (row.state, row.scope, row.paths) == ("MAPPED", "RISK", (field,))
    semantics = json.loads(row.semantics_json)
    assert dict(semantics["expected"]) == {
        _RISK_RESUMPTION_PATH: "RESUME_FIRST_CLOSE",
        "risk_branches[0].kind": "ORDINARY_TECHNICAL",
        field: [],
    }
    assert semantics["collection_sizes"] == [["risk_branches", 1]]
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is (claimed_span != _RISK_EXCLUSIONS_CLAUSE)
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in assessment.issues)
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize("change", ["restart-policy", "severe-branch", "alert-rule"])
def test_x02_risk_exclusions_reject_changed_candidate_policy(pinned, change):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    raw = draft.model_dump(mode="json")
    branch = raw["risk_branches"][0]
    close_condition = raw["ordinary_rules"][0]["condition"]["conditions"][0]
    if change == "restart-policy":
        branch["suspension_confirmation_policy"] = "RESTART_ADJACENT_PAIR"
    elif change == "severe-branch":
        raw["risk_branches"].append(dict(
            branch, rule_id="extra-severe", kind="SEVERE_TECHNICAL", priority=2,
            evidence_mode="STRUCTURE_AND_DETERIORATION", suspension_confirmation_policy=None,
            condition=close_condition,
        ))
    else:
        raw["alert_rules"].append({
            "rule_id": "extra-alert", "kind": "RISK_ALERT", "condition": close_condition,
            "confirmation": {"kind": "OFFICIAL_DAILY_CLOSE"},
        })
    changed = type(draft).model_validate(raw)
    assert changed.to_executable() is not None
    analysis = analyze_source(changed, _position_mapping(changed, source), source)
    assert _RISK_EXCLUSIONS_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize(("original", "replacement"), [
    ("do not restart the adjacentpair", "restart the adjacentpair"),
    ("no severe one-close risk branch", "a severe one-close risk branch"),
    ("and no alert rule", "and an alert rule"),
], ids=["restart-text", "severe-text", "alert-text"])
def test_x02_risk_exclusions_reject_changed_source(pinned, original, replacement):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(original, replacement, 1)
    assert source.encode("utf-8") != raw_source
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert _RISK_EXCLUSIONS_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize("wrong_owner", [False, True], ids=["priority", "buy-sell-conflict"])
def test_x02_risk_priority_requires_the_owning_clause(pinned, wrong_owner):
    raw_source, plan, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    span = _ORDINARY_CONFLICT_CLAUSE if wrong_owner else _RISK_PRIORITY_CLAUSE
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == span)
    field = _RISK_PRIORITY_PATH
    binding = DailyFieldBinding(
        path=field, value="SEVERE_THEN_ORDINARY", origin="SOURCE_SEMANTIC", unit="JSON",
        clause_ids=(claimed.clause_id,), supplement_id=None,
    )
    trial = mapping.model_copy(update={
        "bindings": (binding,),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    row, = (row for row in assessment.obligations if (row.start, row.end) == _RISK_PRIORITY_CLAUSE)
    assert (row.state, row.scope, row.paths) == ("MAPPED", "PLAN", (field,))
    assert json.loads(row.semantics_json)["expected"] == [[field, "SEVERE_THEN_ORDINARY"]]
    assert tuple(branch.kind for branch in plan.risk_branches) == ("ORDINARY_TECHNICAL",)
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is wrong_owner
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in assessment.issues)
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


def test_x02_risk_priority_rejects_reversed_source(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(
        "A severe risk would have priority over ordinary risk;",
        "An ordinary risk would have priority over severe risk;",
        1,
    )
    assert source.encode("utf-8") != raw_source
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert _RISK_PRIORITY_PATH not in analysis.proven_paths
    assert not analysis.authority_granted


@pytest.mark.parametrize("span", [
    _ORDINARY_CONFLICT_CLAUSE, _RISK_PRIORITY_CLAUSE, (2090, 2095),
], ids=["ordinary-conflict", "risk-priority", "account-context"])
def test_x02_ordinary_conflict_requires_the_owning_clause(pinned, span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == _ORDINARY_CONFLICT_CLAUSE)
    claimed, = (row for row in mapping.clauses if (row.start, row.end) == span)
    field = _ORDINARY_CONFLICT_PATH
    trial = mapping.model_copy(update={
        "bindings": (DailyFieldBinding(
            path=field, value="BLOCK_BOTH", origin="SOURCE_SEMANTIC", unit="JSON",
            clause_ids=(claimed.clause_id,), supplement_id=None,
        ),),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == claimed else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    rule, remainder = sorted(
        (row for row in assessment.obligations if row.clause_id == owner.clause_id),
        key=lambda row: row.start,
    )
    assert (rule.start, rule.end, rule.excerpt, rule.state, rule.scope, rule.paths) == (
        *_ORDINARY_CONFLICT_SPAN, "ordinary BUY/SELL conflict blocks both.",
        "MAPPED", "PLAN", (field,),
    )
    assert json.loads(rule.semantics_json)["expected"] == [[field, "BLOCK_BOTH"]]
    assert (remainder.start, remainder.end, remainder.excerpt, remainder.state, remainder.paths) == (
        2071, 2089, " No real holdings,", "CONTEXT_VERIFIED", (),
    )
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is (claimed != owner)
    assert not any(issue.code == "SOURCE_COVERAGE_REQUIRED" for issue in assessment.issues)
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


def test_x02_ordinary_conflict_rejects_changed_source(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace(
        "ordinary BUY/SELL conflict blocks both.", "ordinary BUY/SELL conflict allows BUY.", 1,
    )
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert _ORDINARY_CONFLICT_PATH not in result.proven_paths
    assert not any((row.start, row.end) == _ORDINARY_CONFLICT_SPAN for row in result.obligations)
    assert not result.authority_granted


def test_x02_undeclared_account_facts_are_context_without_policy_paths(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    result = assess_source_coverage(draft, mapping, source)
    rows = sorted((row for row in result.obligations if 2071 <= row.start < 2243),
                  key=lambda row: row.start)
    assert [(row.start, row.end, row.state) for row in rows] == [
        (2071, 2089, "CONTEXT_VERIFIED"), (2090, 2095, "CONTEXT_VERIFIED"),
        (2096, 2102, "CONTEXT_VERIFIED"), (2103, 2132, "CONTEXT_VERIFIED"),
        (*_X02_BUY_GRID_SPAN, "MAPPED"),
    ]
    context = rows[:-1]
    assert tuple(row.excerpt.strip() for row in context) == (
        "No real holdings,", "cash,", "costs,", "approval or fill is declared.",
    )
    assert context[0].group_id and {row.group_id for row in context} == {context[0].group_id}
    assert all(row.kind == "CONTEXT" and not row.relation_ids and not row.paths for row in context)
    assert all(json.loads(row.semantics_json)["expected"] == [] for row in context)
    grid = rows[-1]
    assert grid.excerpt == source[slice(*_X02_BUY_GRID_SPAN)]
    assert (grid.kind, grid.scope, grid.paths) == ("RELATION", "BUY", ())
    assert grid.group_id != context[-1].group_id and grid.relation_ids == (grid.group_id,)
    assert json.loads(grid.semantics_json)["treatment"] == _X02_BUY_GRID_TREATMENT
    assert result.status == "BLOCKED" and not result.authority_granted


@pytest.mark.parametrize("wrong_span", [(2103, 2243), _X02_BUY_MISSING_GRID_SPAN],
                         ids=["account-and-grid", "missing-data"])
def test_x02_buy_grid_relations_keep_separate_spans_and_do_not_own_quantity(pinned, wrong_span):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    mapping = _position_mapping(draft, source)
    wrong, = (row for row in mapping.clauses if (row.start, row.end) == wrong_span)
    quantity = "ordinary_rules[0].quantity"
    trial = mapping.model_copy(update={
        "clauses": tuple(row.model_copy(update={"disposition": "POLICY", "paths": (quantity,)})
                         if row == wrong else row for row in mapping.clauses),
        "bindings": (DailyFieldBinding(
            path=quantity, value=100, origin="SOURCE", unit="SHARES",
            clause_ids=(wrong.clause_id,), supplement_id=None,
        ),),
    })
    result = assess_source_coverage(draft, trial, source)
    grid, = (row for row in result.obligations if (row.start, row.end) == _X02_BUY_GRID_SPAN)
    missing, = (row for row in result.obligations
                if (row.start, row.end) == _X02_BUY_MISSING_GRID_SPAN)
    assert grid.state == "MAPPED" and not grid.paths
    assert (missing.state, missing.kind, missing.scope, missing.paths) == (
        "MAPPED", "RELATION", "BUY", (),
    )
    assert missing.excerpt == "missing data blocks instead of resizing."
    assert missing.group_id != grid.group_id and missing.relation_ids == (missing.group_id,)
    assert json.loads(missing.semantics_json)["treatment"] == _X02_BUY_MISSING_GRID_TREATMENT
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" and issue.path == quantity
               for issue in result.issues)


@pytest.mark.parametrize("change", ["wording", "incompatible-grid", "pre-effective-window"])
def test_x02_buy_grid_rejects_changed_evidence(pinned, monkeypatch, change):
    raw_source, plan, draft = pinned
    source = raw_source.decode("utf-8")
    if change == "wording":
        source = source.replace("only verified official buying", "only reported official buying", 1)
        assert source.encode("utf-8") != raw_source
    elif change == "incompatible-grid":
        grid = official_buy_grid(plan.symbol, plan.activation.start_date)
        assert grid is not None
        monkeypatch.setattr(market_quantity_rules, "official_buy_grid",
                            lambda *_: grid.model_copy(update={"minimum": 200}))
    else:
        payload = json.loads(dump_plan_json(plan))
        payload["activation"]["start_date"] = "2026-07-03"
        draft = load_daily_draft_json(json.dumps(payload))

    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    start, end = _X02_BUY_GRID_SPAN
    grid_row, = (row for row in analysis.obligations if row.start <= start < end <= row.end)
    assert grid_row.state == "UNRESOLVED" and not grid_row.paths and not grid_row.relation_ids


@pytest.mark.parametrize("change", ["wording", "pre-effective-window"])
def test_x02_buy_missing_grid_rejects_changed_evidence(pinned, change):
    raw_source, plan, draft = pinned
    source = raw_source.decode("utf-8")
    if change == "wording":
        start, end = _X02_BUY_MISSING_GRID_SPAN
        source = source[:start] + "missing data permits a partial buy." + source[end:]
    else:
        payload = json.loads(dump_plan_json(plan))
        payload["activation"]["start_date"] = "2026-07-03"
        draft = load_daily_draft_json(json.dumps(payload))

    result = analyze_source(draft, _position_mapping(draft, source), source)
    row, = (row for row in result.obligations if row.start == _X02_BUY_MISSING_GRID_SPAN[0])
    assert row.state == "UNRESOLVED" and not row.relation_ids and not row.paths


def test_x02_buy_missing_grid_relation_survives_unavailable_rule(pinned, monkeypatch):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8")
    monkeypatch.setattr(market_quantity_rules, "official_buy_grid", lambda *_: None)
    result = analyze_source(draft, _position_mapping(draft, source), source)
    states = {(row.start, row.end): row.state for row in result.obligations}
    assert states[_X02_BUY_GRID_SPAN] == "UNRESOLVED"
    assert states[_X02_BUY_MISSING_GRID_SPAN] == "MAPPED"


@pytest.mark.parametrize("field", ["inventory_quantity", "cash_fen"])
def test_x02_undeclared_account_facts_cannot_certify_zero(pinned, field):
    raw_source, _, _ = pinned
    source = raw_source.decode("utf-8")
    account = OpeningAccountFacts(inventory_quantity=None, lots=(), cash_fen=None, snapshot_at=None)
    recovered = recover_zero_inventory(account, source)
    assert recovered == account
    assert recovered.inventory_quantity is recovered.cash_fen is recovered.cost_basis_fen is None
    start, end = ((2072, 2089) if field == "inventory_quantity" else (2090, 2095))
    invented = OpeningAccountFacts.model_validate({
        **account.model_dump(), field: {
            "value": 0, "start": start, "end": end, "excerpt": source[start:end],
        },
    })
    with pytest.raises(ValueError, match="explicitly labelled source amount"):
        validate_opening_evidence(invented, source)


def test_x02_rewritten_account_statement_cannot_inherit_the_context_proof(pinned):
    raw_source, _, draft = pinned
    source = raw_source.decode("utf-8").replace("No real holdings,", "Zero real holdings,", 1)
    assert source.encode("utf-8") != raw_source
    result = analyze_source(draft, _position_mapping(draft, source), source)
    assert not any(row.state == "CONTEXT_VERIFIED" and "holdings" in row.excerpt
                   for row in result.obligations)
    assert not result.authority_granted


@pytest.mark.parametrize(("span", "zone"), _RISK_ZONE_CLAUSES.items())
@pytest.mark.parametrize("wrong_owner", [False, True], ids=["exact-owner", "wrong-owner"])
def test_x02_risk_zone_binding_requires_the_owning_clause(pinned, span, zone, wrong_owner):
    source, _, draft = pinned
    source = source.decode()
    mapping = _position_mapping(draft, source)
    field = f"{zone}.low_fen"
    claimed_span = span
    if wrong_owner:
        claimed_span = next(other for other in _RISK_ZONE_CLAUSES if other != span)
    owner, = (row for row in mapping.clauses if (row.start, row.end) == claimed_span)
    binding = DailyFieldBinding(
        path=field, value=getattr(draft.levels, zone.split(".")[1]).low_fen,
        origin="SOURCE", unit="FEN_FROM_YUAN", clause_ids=(owner.clause_id,), supplement_id=None,
    )
    trial = mapping.model_copy(update={
        "bindings": (binding,),
        "clauses": tuple(
            row.model_copy(update={"disposition": "POLICY", "paths": (field,)})
            if row == owner else row for row in mapping.clauses
        ),
    })
    assessment = assess_source_coverage(draft, trial, source)
    row, = (row for row in assessment.obligations if (row.start, row.end) == span)
    assert row.state == "MAPPED" and set(row.paths) == {f"{zone}.{key}" for key in _ZONE_FIELDS}
    assert any(issue.path == field and issue.code == "SOURCE_RELATION_MISMATCH"
               for issue in assessment.issues) is wrong_owner
    assert assessment.status == "BLOCKED" and not assessment.authority_granted


@pytest.mark.parametrize("zone", ["low_buy", "pressure"])
@pytest.mark.parametrize("field", _ZONE_FIELDS)
def test_x02_risk_zone_proof_rejects_changed_bounds_and_inclusiveness(pinned, zone, field):
    source, _, draft = pinned
    source = source.decode()
    raw = draft.model_dump(mode="json")
    current = raw["levels"][zone][field]
    raw["levels"][zone][field] = not current if field.startswith("include_") else current + 1
    changed = type(draft).model_validate(raw)
    analysis = analyze_source(changed, _position_mapping(changed, source), source)
    assert not any(path.startswith(f"levels.{zone}.") for path in analysis.proven_paths)
    assert not analysis.authority_granted


@pytest.mark.parametrize("change", ["inclusive-level", "risk-cutoff", "source-threshold"])
def test_x02_formal_risk_pair_rejects_mismatched_thresholds(pinned, change):
    source, _, draft = pinned
    source = source.decode()
    if change == "source-threshold":
        source = source.replace("next exchange-session official close also<9.00",
                                "next exchange-session official close also<=9.00", 1)
    else:
        raw = draft.model_dump(mode="json")
        if change == "inclusive-level":
            raw["levels"]["risk_comparison"] = "LTE"
        else:
            raw["levels"]["risk_line_fen"] = 901
        draft = type(draft).model_validate(raw)
    analysis = analyze_source(draft, _position_mapping(draft, source), source)
    assert not set(_RISK_PAIR_PATHS) & analysis.proven_paths.keys()
    assert not analysis.authority_granted
