"""Exercise reviewed A1 routes, certified daily history and manual fills end to end."""

from datetime import date, datetime, time, timedelta

import pytest
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.integration.test_filled_route_stop import route_plan

from trade_plan_monitor.decision.unified_conditions import entry_route_index, frozen_signal_root
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.daily_data import (
    CertifiedDailyBar,
    DailyExecutionQuote,
    DailySeries,
)
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.runtime.daily_service import DailyRuntimeInputs
from trade_plan_monitor.state.models import TradingCalendar

SESSIONS = tuple(date.fromisoformat(day) for day in (
    "2026-09-28", "2026-09-29", "2026-09-30", "2026-10-08", "2026-10-09",
    "2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16",
    "2026-10-19", "2026-10-20", "2026-10-21",
))
REFERENCE, START = SESSIONS[3:5]
BREAKOUT, DAY_1, DAY_2, DAY_3, DAY_4, DAY_5, DAY_6, DAY_7 = SESSIONS[5:]
BASE = (1950, 1970, 1940, 1960, 1000)
BULLISH = (1900, 1980, 1900, 1920, 700)
BREAKOUT_BAR = (2010, 2050, 2000, 2010, 1500)
HOLD = (2000, 2008, 1997, 2000, 1000)
RETEST = (1997, 2000, 1995, 1997, 900)
STRONGER = (1998, 2030, 1997, 2001, 1000)
BREAKOUT_HISTORY = {
    BREAKOUT: BREAKOUT_BAR, DAY_1: HOLD, DAY_2: HOLD, DAY_3: HOLD, DAY_4: RETEST, DAY_5: STRONGER,
}


def _plan():
    raw = route_plan().model_dump(mode="json")
    raw["ordinary_rules"][0]["condition"]["conditions"] = [
        {
            "type": "DAILY_PULLBACK_ROUTE", "start_date": str(START),
            "volume_reference_date": str(REFERENCE), "entry_low_max_fen": 1920,
            "close_floor_fen": 1900, "max_volume_ratio": "0.7", "min_lower_wick_ratio": "0.6",
        },
        {
            "type": "DAILY_BREAKOUT_RETEST_ROUTE", "start_date": str(START),
            "breakout_close_fen": 2005, "breakout_volume_window": 5,
            "min_breakout_volume_ratio": "1.5", "retest_sessions": 5,
            "retest_low_max_fen": 1995, "retest_close_floor_fen": 1970,
            "max_retest_volume_ratio": "0.6", "confirmation_close_floor_fen": 1995,
        },
    ]
    return UnifiedTradePlan.model_validate(raw)


def _calendar(chain, sessions=SESSIONS):
    previous = (sessions[0] - timedelta(days=3), *sessions[:-1])
    calendar = tuple(TradingDay(exchange=chain.plan.market, cal_date=day, is_open=True,
                               previous_trade_date=prior)
                     for prior, day in zip(previous, sessions, strict=True))
    with chain.plans._unit_of_work() as work:
        for day in calendar:
            work.daily.session.add(TradingCalendar(**day.model_dump()))
        work.commit()
    return calendar


def _evaluate(chain, calendar, *, through, overrides, official=True, price=None,
              first=SESSIONS[0], suspended=(), session_open=None, confirmation_index=None):
    symbol = chain.plan.symbol
    cutoff = datetime.combine(through, time(16), SH)
    bars = []
    sessions = tuple(day.cal_date for day in calendar)
    for day in sessions:
        if not first <= day <= through or day in suspended:
            continue
        open_, high, low, close, volume = overrides.get(day, BASE)
        known = datetime.combine(day, time(16), SH)
        bars.append(CertifiedDailyBar(
            bar_id=f"certified-{day}", symbol=symbol, trade_date=day, open=open_, high=high,
            low=low, close=close, volume_shares=volume, official=True, provider="offline",
            basis_id="offline-qfq", adjustment_as_of=through, received_at=known,
            available_at=known,
        ))
    return chain.runtime.run_inputs(
        plan=chain.plan,
        inputs=DailyRuntimeInputs(
            evaluated_at=chain.now, official_trade_date=through if official else None,
            series=DailySeries(symbol=symbol, bars=tuple(bars), basis_id="offline-qfq",
                               adjustment_as_of=through, provider="offline", quote_comparable=True,
                               session_dates=sessions, suspended_dates=suspended, cutoff=cutoff),
            session_dates=sessions, suspended_dates=suspended, trading_calendar=calendar,
            quote=None if price is None else DailyExecutionQuote(
                symbol=symbol, price_fen=price, quote_at=chain.now, available_at=chain.now,
                evaluated_at=chain.now, tradable=True, special_state_verified=True,
                liquidity_available=True,
            ),
            data_blockers=(),
            **({"session_open": session_open} if session_open is not None else {}),
            confirmation_index=confirmation_index,
        ),
    ).snapshot


@pytest.mark.parametrize(("overrides", "confirm", "execute", "index"), [
    pytest.param({REFERENCE: (1900, 1920, 1900, 1910, 1000), START: BULLISH},
                 START, BREAKOUT, 0, id="dated-volume-with-bullish-pullback"),
    pytest.param(BREAKOUT_HISTORY, DAY_5, DAY_6, 1, id="breakout-volume-day-five-confirmation"),
    pytest.param({**BREAKOUT_HISTORY, START: (1900, 1900, 1899, 1899, 1000)},
                 DAY_5, DAY_6, 1, id="invalidated-pullback-does-not-invalidate-breakout"),
])
def test_reviewed_a1_route_confirms_only_at_close_and_synchronizes_next_session(
    tmp_path, overrides, confirm, execute, index,
):
    chain = Chain(tmp_path)
    chain.plan = _plan()
    with chain.client:
        chain.now = datetime.combine(START, time(8), SH)
        chain.activate()
        calendar = _calendar(chain)
        chain.position(core=100, tactical=0)
        previous = SESSIONS[SESSIONS.index(confirm) - 1]
        chain.now = datetime.combine(confirm, time(14), SH)
        intraday = _evaluate(chain, calendar, through=previous, overrides=overrides, official=False,
                             price=1900)
        assert not intraday["signals"]
        chain.now = datetime.combine(confirm, time(16), SH)
        completed = _evaluate(chain, calendar, through=confirm, overrides=overrides)
        signal, = completed["signals"]
        assert signal["state"] == "CONFIRMED" and signal["executable_qty"] == 0
        assert signal["confirmed_trade_date"] == str(confirm)
        assert signal["execution_date"] == str(execute)
        rule = chain.plan.ordinary_rules[0]
        root = frozen_signal_root(rule, signal)
        assert root is not None and entry_route_index(rule, root) == index
        if index == 0:
            assert f"certified-{REFERENCE}" in root.children[0].bar_ids
        else:
            assert {f"certified-{d}" for d in (BREAKOUT, DAY_4, DAY_5)} <= set(
                root.children[1].bar_ids)

        chain.now = datetime.combine(execute, time(10), SH)
        next_session = _evaluate(chain, calendar, through=confirm, overrides=overrides,
                                 official=False, price=1900)
        ready, = next_session["signals"]
        assert (ready["signal_id"], ready["executable_qty"]) == (signal["signal_id"], 100)
        fill = chain.simulate(ready, actual_price_fen=1900)
        assert (fill["inventory"]["coreQty"], fill["inventory"]["tacticalQty"]) == (100, 100)
        chain.now = datetime.combine(execute, time(16), SH)
        stop_close = {**overrides, execute: (1900, 1920, 1890, 1900, 1000)}
        after_entry = _evaluate(chain, calendar, through=execute, overrides=stop_close)
        risk, = after_entry["risks"]
        assert risk["status"] == ("CLEAR" if index == 0 else "CONFIRMED")
        assert after_entry["risk_action"]["tactical_qty"] == 0
        if index == 1:
            assert risk["risk_line_fen"] == 1970
            chain.now = datetime.combine(DAY_7, time(10), SH)
            stop_session = _evaluate(chain, calendar, through=execute, overrides=stop_close,
                                     official=False, price=1900)
            risk_sale = stop_session["risk_action"]
            assert (risk_sale["core_qty"], risk_sale["tactical_qty"]) == (0, 100)
            inventory = chain.simulate(risk_sale, quantity=100)["inventory"]
            assert (inventory["coreQty"], inventory["tacticalQty"]) == (100, 0)


@pytest.mark.parametrize(("overrides", "through", "first", "suspended"), [
    pytest.param({START: BULLISH}, START, START, (), id="missing-october-8-volume"),
    pytest.param({REFERENCE: (1900, 1920, 1900, 1920, 1000), START: BULLISH},
                 START, SESSIONS[0], (), id="bullish-close-equal-to-previous-close"),
    pytest.param({REFERENCE: (1900, 1920, 1900, 1910, 1000),
                  START: (1920, 1980, 1900, 1920, 700)},
                 START, SESSIONS[0], (), id="bullish-close-equal-to-open"),
    pytest.param({**BREAKOUT_HISTORY, DAY_4: (*RETEST[:4], 901)}, DAY_5, SESSIONS[0], (),
                 id="retest-above-breakout-volume-threshold"),
    pytest.param({**BREAKOUT_HISTORY, DAY_5: (*STRONGER[:3], 2000, STRONGER[4])},
                 DAY_5, SESSIONS[0], (), id="confirmation-close-equal-to-previous-high"),
    pytest.param({**BREAKOUT_HISTORY, DAY_3: RETEST}, DAY_5, SESSIONS[0], (DAY_4,),
                 id="suspension-does-not-supply-previous-high"),
    pytest.param({**BREAKOUT_HISTORY, DAY_4: HOLD, DAY_5: RETEST, DAY_6: STRONGER},
                 DAY_6, SESSIONS[0], (DAY_1,), id="suspension-counts-toward-exchange-expiry"),
    pytest.param({**BREAKOUT_HISTORY, DAY_2: (1969, 1980, 1965, 1969, 1000)},
                 DAY_5, SESSIONS[0], (), id="breakout-window-invalidated-below-floor"),
    pytest.param({REFERENCE: (1900, 1920, 1900, 1910, 1000),
                  START: (1900, 1900, 1899, 1899, 1000), BREAKOUT: BULLISH},
                 BREAKOUT, SESSIONS[0], (), id="pullback-cannot-reset-after-close-below-floor"),
])
def test_a1_does_not_emit_a_signal_when_history_cannot_support_its_routes(
    tmp_path, overrides, through, first, suspended,
):
    chain = Chain(tmp_path)
    chain.plan = _plan()
    with chain.client:
        chain.now = datetime.combine(START, time(8), SH)
        chain.activate()
        calendar = _calendar(chain)
        chain.position()
        chain.now = datetime.combine(through, time(16), SH)
        evaluated = _evaluate(chain, calendar, through=through, overrides=overrides,
                              first=first, suspended=suspended)
        assert not evaluated["signals"]
