"""Exercise native admission, risk, and evidence boundaries on retained test data."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from tests.unit.test_daily_conditions import _x09_series
from tests.unit.test_explicit_conditions import _bar

from trade_plan_monitor.ai.daily_review import DailyFieldBinding, DailyMapping, daily_source_clauses
from trade_plan_monitor.ai.loop_plan_extraction import (
    OpeningAccountFacts,
    validate_opening_evidence,
)
from trade_plan_monitor.ai.source_resolution import recover_zero_inventory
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
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "plan_assurance"
_SOURCE_SHA = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_CANDIDATE_SHA = "217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8"
_CONTENT_SHA = "b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d"
_X02_GRID_SESSION = date(2026, 11, 6)
_KNOWN_LOTS = {"known": True, "total_qty": 200, "core_qty": 100, "tactical_qty": 100,
               "sellable_core": 100, "sellable_tactical": 100}
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_SESSIONS = tuple(
    date(2026, 11, 2) + timedelta(days=offset) for offset in range(35) if offset % 7 < 5
)
_CAP_CLAUSE = (120, 186)
_CAP_PATH = "position.max_qty"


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


def _daily_prices(sessions, volumes, *, prior_close, current_close, cutoff=None):
    if cutoff is None:
        cutoff = datetime.combine(sessions[-1], time(16), _SHANGHAI)
    template = _x09_series([1000] * len(volumes), 100).model_dump()
    for bar, session in zip(template["bars"], sorted(volumes), strict=True):
        available = datetime.combine(session, time(15), _SHANGHAI)
        price = current_close if session == sessions[-1] else prior_close
        bar.update(
            trade_date=session, adjustment_as_of=cutoff.date(), bar_id=f"official-close-{session}",
            volume_shares=volumes[session], available_at=available, received_at=available,
            open=price, high=price, low=price, close=price,
        )
    template.update(cutoff=cutoff, adjustment_as_of=cutoff.date(), session_dates=sessions)
    return DailySeries.model_validate(template)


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


def test_same_candidate_buy_keeps_one_D_and_next_session_only(pinned):
    _, plan, _ = pinned
    dates = _SESSIONS[:21]
    series = _daily_prices(dates, dict.fromkeys(dates, 100), prior_close=1100, current_close=1000)
    result = evaluate_unified_condition(plan.ordinary_rules[0].condition, series)
    price, alternatives = result.children
    moving_average, volume = alternatives.children
    assert price.session_dates == moving_average.session_dates == (dates[-1],)
    assert volume.session_dates == (dates[-1], *dates[:-1])
    assert (price.outcome, moving_average.outcome, volume.outcome, result.outcome) == (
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
    _, plan, _ = pinned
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


def test_x02_buy_volume_comparison_accepts_equality_without_using_d_in_the_mean(pinned):
    _, plan, _ = pinned
    sessions = _SESSIONS[:22]
    # Including D by replacing the oldest of the 20 prior sessions gives a mean below 100.
    volumes = dict(zip(sessions, [1000, 119, *([99] * 19), 100], strict=True))
    series = _daily_prices(sessions, volumes, prior_close=1000, current_close=1000)
    volume = plan.ordinary_rules[0].condition.conditions[1].conditions[1]
    result = evaluate_unified_condition(volume, series)
    assert result.outcome == "SATISFIED"
    assert result.session_dates == (sessions[-1], *sessions[1:-1])
    assert result.bar_ids == (series.bars[-1].bar_id,
                              *(bar.bar_id for bar in series.bars[1:-1]))


@pytest.mark.parametrize((
    "prior_close", "close", "volume", "range_ok", "ma_ok", "volume_ok", "trigger",
), [
    (1000, 1050, 101, True, True, False, True),
    (1100, 1050, 100, True, False, True, True),
    (1100, 1050, 101, True, False, False, False),
    (900, 999, 101, False, True, False, False),
    (1150, 1101, 100, False, False, True, False),
], ids=["ma-only", "volume-only", "neither", "out-of-range-ma", "out-of-range-volume"])
def test_x02_buy_trigger_needs_range_and_either_alternative(
    pinned, prior_close, close, volume, range_ok, ma_ok, volume_ok, trigger,
):
    _, plan, _ = pinned
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 100)
    volumes[sessions[-1]] = volume
    series = _daily_prices(sessions, volumes, prior_close=prior_close, current_close=close)
    result = evaluate_unified_condition(plan.ordinary_rules[0].condition, series)
    price, alternatives = result.children
    assert price.session_dates == (sessions[-1],)
    assert tuple(leaf.outcome for leaf in (price, *alternatives.children)) == tuple(
        "SATISFIED" if satisfied else "UNSATISFIED" for satisfied in (range_ok, ma_ok, volume_ok)
    )
    assert result.outcome == ("SATISFIED" if trigger else "UNSATISFIED")


def test_x02_buy_confirmation_requires_a_certified_close_for_d(pinned):
    _, plan, _ = pinned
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
    assert confirm_signal(
        plan, rule, series=None, bars=(minute,), target=before_close, **inputs,
    ) is None

    missing = series.model_copy(update={"bars": series.bars[:-1]})
    earlier = confirm_signal(plan, rule, series=missing, **inputs)
    assert earlier is None or earlier["confirmed_trade_date"] == str(sessions[-2])
    evaluated = evaluate_unified_condition(rule.condition, missing, ma20_sessions=sessions)
    earlier_close, _alternatives = evaluated.children
    assert earlier_close.session_dates == (sessions[-2],)
    assert series.bars[-1].bar_id not in evaluated.bar_ids

    raw = series.model_dump()
    raw["bars"][-1]["official"] = False
    with pytest.raises(ValidationError) as rejected:
        type(series).model_validate(raw)
    assert rejected.value.errors()[0]["loc"] == ("bars", len(sessions) - 1, "official")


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
