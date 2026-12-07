"""A2 requires its exact exchange sessions for both MA20 comparisons."""

from datetime import date, datetime, time, timedelta

import pytest
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT,
    BULLISH,
    DAY_1,
    DAY_2,
    DAY_3,
    DAY_4,
    DAY_5,
    DAY_6,
    DAY_7,
    REFERENCE,
    SESSIONS,
    START,
    _calendar,
    _evaluate,
)
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.integration.test_plan_risk_exit_buy_lock import _versioned_plan
from tests.unit.test_buy_lifecycle_contract import lifecycle_payload

from trade_plan_monitor.decision.unified_conditions import frozen_signal_root
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

WARMUP_START = date(2026, 8, 17)
WARMUP = tuple(
    day for offset in range((SESSIONS[0] - WARMUP_START).days)
    if (day := WARMUP_START + timedelta(days=offset)).weekday() < 5
)
CALENDAR = (*WARMUP, *SESSIONS)
HISTORY = {
    REFERENCE: (1900, 1920, 1900, 1910, 1000),
    START: BULLISH,
    BREAKOUT: (1940, 1980, 1930, 1970, 1000),
    DAY_1: (1970, 1990, 1960, 1980, 1000),
    DAY_2: (1980, 2000, 1970, 1990, 1000),
    DAY_3: (1990, 2010, 1980, 2000, 1000),
    DAY_4: (2000, 2020, 1990, 2010, 1000),
    DAY_5: (2010, 2030, 2000, 2020, 1000),
    DAY_6: (2020, 2060, 2010, 2050, 1000),
}


def _ma20_plan(*, opt_in):
    raw = _versioned_plan(opt_in=opt_in).model_dump(mode="json")
    condition = lifecycle_payload()["ordinary_rules"][1]["condition"]
    condition["conditions"][0]["reference"]["source"] = "Synthetic threshold"
    raw["ordinary_rules"][1]["condition"] = condition
    return UnifiedTradePlan.model_validate(raw)


def _session(chain, target, hour):
    chain.now = datetime.combine(target, time(hour), SH)


@pytest.mark.parametrize(("opt_in", "suspended", "confirmed"), [
    pytest.param(True, (), True, id="calendar-normal-includes-weekend"),
    pytest.param(True, (DAY_5,), False, id="preceding-exchange-session-suspended"),
    pytest.param(True, (DAY_1,), False, id="fifth-exchange-session-suspended"),
    pytest.param(True, (DAY_2,), True, id="irrelevant-session-suspended"),
    pytest.param(False, (DAY_5,), True, id="legacy-streak-skips-suspension"),
    pytest.param(False, (DAY_1,), True, id="legacy-fifth-bar-skips-suspension"),
])
def test_a2_ma20_confirmation_uses_exchange_dates_only_for_opted_in_plans(
    tmp_path, opt_in, suspended, confirmed,
):
    chain = Chain(tmp_path)
    chain.plan = _ma20_plan(opt_in=opt_in)
    with chain.client:
        _session(chain, START, 8)
        chain.activate()
        calendar = _calendar(chain, CALENDAR)
        chain.position(core=100, tactical=0)
        _session(chain, START, 16)
        _evaluate(chain, calendar, through=START, overrides=HISTORY, first=WARMUP_START)
        _session(chain, BREAKOUT, 10)
        first, = _evaluate(chain, calendar, through=START, overrides=HISTORY,
                           first=WARMUP_START, official=False, price=1920)["signals"]
        chain.simulate(first, actual_price_fen=1920)

        _session(chain, DAY_6, 16)
        closed = _evaluate(chain, calendar, through=DAY_6, overrides=HISTORY,
                           first=WARMUP_START, suspended=suspended)
        second = next((row for row in closed["signals"] if row["rule_id"] == "A2"), None)
        assert (second is not None) is confirmed
        if opt_in and confirmed:
            rule = chain.plan.ordinary_rules[1]
            root = frozen_signal_root(rule, second)
            assert set(root.children[1].session_dates) == {str(DAY_6), str(DAY_5), str(DAY_4)}
            assert root.children[2].session_dates == (str(DAY_6), str(DAY_1))
            _session(chain, DAY_7, 10)
            opened = _evaluate(chain, calendar, through=DAY_6, overrides=HISTORY,
                               first=WARMUP_START, suspended=suspended, official=False, price=2050)
            ready = next(s for s in opened["signals"] if s["rule_id"] == "A2")
            assert ready["executable_qty"] == 100


@pytest.mark.parametrize("confirmed_close_suspended", [True, False], ids=["suspended", "missing"])
def test_a2_does_not_backfill_a_missing_current_official_close(
    tmp_path, confirmed_close_suspended,
):
    chain = Chain(tmp_path)
    chain.plan = _ma20_plan(opt_in=True)
    # The previous session would qualify if it were substituted for the missing close.
    history = {**HISTORY, DAY_5: (2020, 2050, 2010, 2040, 1000)}
    with chain.client:
        _session(chain, START, 8)
        chain.activate()
        calendar = _calendar(chain, CALENDAR)
        chain.position(core=100, tactical=0)
        _session(chain, START, 16)
        _evaluate(chain, calendar, through=START, overrides=history, first=WARMUP_START)
        _session(chain, BREAKOUT, 10)
        first, = _evaluate(chain, calendar, through=START, overrides=history,
                           first=WARMUP_START, official=False, price=1920)["signals"]
        chain.simulate(first, actual_price_fen=1920)

        _session(chain, DAY_6, 16)
        closed = _evaluate(
            chain, calendar, through=DAY_6 if confirmed_close_suspended else DAY_5,
            overrides=history, first=WARMUP_START,
            suspended=(DAY_6,) if confirmed_close_suspended else (),
        )
        assert not any(row["rule_id"] == "A2" for row in closed["signals"])

        _session(chain, DAY_7, 16)
        recovered = _evaluate(
            chain, calendar, through=DAY_7,
            overrides={**history, DAY_7: (2050, 2070, 2040, 2060, 1000)},
            first=WARMUP_START,
            suspended=(DAY_6,) if confirmed_close_suspended else (),
        )
        assert any(row["rule_id"] == "A2" for row in recovered["signals"]) is (
            not confirmed_close_suspended
        )
