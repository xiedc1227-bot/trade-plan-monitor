"""Verify that completed risk exits lock only the enabled version's buys."""

from datetime import date, datetime, time

import pytest
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT_HISTORY,
    BULLISH,
    DAY_5,
    DAY_6,
    DAY_7,
    SESSIONS,
    START,
    _calendar,
    _evaluate,
    _plan,
)
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.integration.test_filled_route_stop import route_plan

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

LIFECYCLE = {
    "entry_rule_id": "A1",
    "entry_paths": "RESTORE_OTHER_ON_EXPIRY",
    "after_risk_exit": "LOCK_PLAN_VERSION",
}
BLOCKER = "BUY_LOCKED_AFTER_RISK_EXIT"
DAY_8 = date(2026, 10, 22)
DAY_9 = date(2026, 10, 23)


def _at(day, hour):
    return datetime.combine(day, time(hour), SH)


def _versioned_plan(*, opt_in):
    raw = _plan().model_dump(mode="json")
    second = route_plan(with_second=True)
    raw["ordinary_rules"].append(second.ordinary_rules[1].model_dump(mode="json"))
    raw["risk_branches"][0]["route_stop"]["either_after_rule_id"] = "A2"
    if opt_in:
        raw["buy_lifecycle"] = LIFECYCLE
    return UnifiedTradePlan.model_validate(raw)


def _complete_risk_exit(chain, calendar):
    history = {**BREAKOUT_HISTORY, DAY_6: (1930, 1940, 1900, 1900, 1000)}
    chain.now = _at(DAY_5, 16)
    signal, = _evaluate(chain, calendar, through=DAY_5, overrides=history)["signals"]
    assert signal["confirmed_trade_date"] == str(DAY_5)
    chain.now = _at(DAY_6, 10)
    signal, = _evaluate(chain, calendar, through=DAY_5, overrides=history, official=False,
                        price=1995)["signals"]
    assert signal["executable_qty"] == 100
    chain.simulate(signal, actual_price_fen=1995)
    chain.now = _at(DAY_6, 16)
    confirmed = _evaluate(chain, calendar, through=DAY_6, overrides=history)
    assert confirmed["risks"][0]["status"] == "CONFIRMED"
    chain.now = _at(DAY_7, 10)
    snapshot = _evaluate(chain, calendar, through=DAY_6, overrides=history,
                         official=False, price=1900)
    assert BLOCKER not in snapshot["data_blockers"]
    action = snapshot["risk_action"]
    assert (action["core_qty"], action["tactical_qty"]) == (0, 100)
    receipt = chain.simulate(action, quantity=100, actual_price_fen=1900)
    assert receipt["inventory"]["coreQty"] == 100
    assert receipt["inventory"]["tacticalQty"] == 0
    return history, receipt


@pytest.mark.parametrize("opt_in", [True, False])
def test_full_risk_exit_blocks_an_untriggered_a2_across_restart_only_if_opted_in(tmp_path, opt_in):
    chain = Chain(tmp_path)
    chain.plan = _versioned_plan(opt_in=opt_in)
    with chain.client:
        chain.now = _at(START, 8)
        chain.activate()
        calendar = _calendar(chain, (*SESSIONS, DAY_8, DAY_9))
        chain.position(core=100, tactical=0)
        history, receipt = _complete_risk_exit(chain, calendar)

    restarted = Chain(tmp_path)
    restarted.plan, restarted.version = chain.plan, chain.version
    restarted.now = _at(DAY_7, 16)
    history[DAY_7] = (2050, 2080, 2040, 2070, 1000)
    with restarted.client:
        with restarted.plans._unit_of_work() as work:
            row = work.daily.get(receipt["simulationId"])
        assert (row["payload"].get("locks_plan_buy") is True) is opt_in
        closed = _evaluate(restarted, calendar, through=DAY_7, overrides=history)
        assert any(s["rule_id"] == "A2" for s in closed["signals"]) is not opt_in
        assert (BLOCKER in closed["data_blockers"]) is opt_in
        restarted.now = _at(DAY_8, 10)
        open_ = _evaluate(restarted, calendar, through=DAY_7, overrides=history,
                          official=False, price=2070)
        assert (BLOCKER in open_["data_blockers"]) is opt_in
        if opt_in:
            prior = next(s for s in open_["signals"] if s["rule_id"] == "A1")
            denied = restarted.simulate(prior, quantity=100, status=409)
            assert denied["error"]["details"][0]["code"] == BLOCKER
        else:
            second = next(s for s in open_["signals"] if s["rule_id"] == "A2")
            assert second["executable_qty"] == 100


def test_same_rule_ids_in_a_new_enabled_version_can_confirm_fresh_a1(tmp_path):
    chain = Chain(tmp_path)
    chain.plan = _versioned_plan(opt_in=True)
    with chain.client:
        chain.now = _at(START, 8)
        chain.activate()
        original_id = chain.version["id"]
        calendar = _calendar(chain, (*SESSIONS, DAY_8, DAY_9))
        chain.position(core=100, tactical=0)
        history, _ = _complete_risk_exit(chain, calendar)
        chain.now = _at(DAY_7, 15)
        chain.activate(version=2, activation_revision=1)
        replacement_id = chain.version["id"]
        assert original_id != replacement_id
        history[DAY_7] = BULLISH
        chain.now = _at(DAY_7, 16)
        snapshot = _evaluate(chain, calendar, through=DAY_7, overrides=history)
        current = tuple(s for s in snapshot["signals"] if s["plan_version_id"] == replacement_id)
        signal, = current
        assert signal["rule_id"] == "A1" and signal["state"] == "CONFIRMED"
        assert signal["confirmed_trade_date"] == str(DAY_7)
        assert BLOCKER not in snapshot["data_blockers"]
