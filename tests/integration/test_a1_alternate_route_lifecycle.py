"""Native alternative A1 attempt identities shared with the actual write boundary."""

from datetime import datetime, time

import pytest
from tests.integration.test_a1_a2_confirmation_index import CALENDAR, _snapshot
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT_HISTORY,
    DAY_1,
    DAY_2,
    DAY_3,
    DAY_4,
    DAY_5,
    DAY_6,
    DAY_7,
    RETEST,
    START,
    STRONGER,
    _calendar,
    _evaluate,
    _plan,
)
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.integration.test_filled_route_stop import route_plan

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

BREAKOUT_CONFIRM = {
    **BREAKOUT_HISTORY, DAY_1: RETEST, DAY_2: STRONGER,
}
RECOVERY_CLOSE = {
    **BREAKOUT_CONFIRM, DAY_3: (2005, 2050, 1895, 2040, 600),
}


def _plan_for_attempts(*, lifecycle=True, quantity=100, indexed=False):
    raw = _plan().model_dump(mode="json")
    raw["ordinary_rules"][0]["quantity"] = quantity
    raw["ordinary_rules"].append(
        route_plan(with_second=True).ordinary_rules[1].model_dump(mode="json"),
    )
    raw["risk_branches"][0]["route_stop"]["either_after_rule_id"] = "A2"
    if indexed:
        raw.update(symbol="000833.SZ", market="SZSE")
        raw["ordinary_rules"][0]["confirmation_index_gate"] = {
            "mode": "EXCLUDE_WEAK_BROKEN", "index_code": "399001.SZ",
        }
    if lifecycle:
        raw["buy_lifecycle"] = {
            "entry_rule_id": "A1",
            "entry_paths": "RESTORE_OTHER_ON_EXPIRY",
            "after_risk_exit": "LOCK_PLAN_VERSION",
        }
    return UnifiedTradePlan.model_validate(raw)


def _activate(chain, *, lifecycle=True, quantity=100, indexed=False):
    chain.plan = _plan_for_attempts(lifecycle=lifecycle, quantity=quantity, indexed=indexed)
    chain.now = datetime.combine(START, time(8), SH)
    chain.activate()
    calendar = _calendar(chain, CALENDAR) if indexed else _calendar(chain)
    chain.position()
    chain.now = datetime.combine(DAY_2, time(16), SH)
    signal, = _evaluate(chain, calendar, through=DAY_2, overrides=BREAKOUT_CONFIRM,
                        confirmation_index=_snapshot(DAY_2) if indexed else None)["signals"]
    assert signal["rule_id"] == "A1"
    assert signal["state"] == "CONFIRMED" and signal["simulated_qty"] == 0
    assert signal["confirmed_trade_date"] == DAY_2.isoformat()
    assert signal["execution_date"] == DAY_3.isoformat()
    return calendar, signal


def _a1_records(chain):
    with chain.plans._unit_of_work() as work:
        return tuple(
            r["payload"] for r in work.daily.list(
                symbol=chain.plan.symbol, kind="SIGNAL", lineage=chain.plan.plan_id,
            ) if r["payload"]["rule_id"] == "A1"
        )


@pytest.mark.parametrize("indexed", [False, True])
def test_expired_entry_restores_only_the_other_branch_without_backdating(tmp_path, indexed):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, initial = _activate(chain, indexed=indexed)
        chain.now = datetime.combine(DAY_3, time(10), SH)
        ready, = _evaluate(chain, calendar, through=DAY_2, overrides=BREAKOUT_CONFIRM,
                           official=False, price=2000)["signals"]
        assert (ready["signal_id"], ready["state"]) == (initial["signal_id"], "READY")
        assert len(_a1_records(chain)) == 1

        # A late check without that session's actual close cannot backfill the alternate.
        chain.now = datetime.combine(DAY_3, time(15, 30), SH)
        _evaluate(chain, calendar, through=DAY_2, overrides=BREAKOUT_CONFIRM, official=False)
        assert len(_a1_records(chain)) == 1
        assert _a1_records(chain)[0]["state"] == "EXPIRED"

        # Both technical routes hit now. A1-B is no longer eligible and A1-A is restored.
        chain.now = datetime.combine(DAY_3, time(16), SH)
        result = _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE,
                           confirmation_index=_snapshot(DAY_3) if indexed else None)
        recovered, = result["signals"]
        assert "ENTRY_ROUTE_UNVERIFIED" not in result["data_blockers"]
        assert recovered["signal_id"] != initial["signal_id"]
        assert recovered["state"] == "CONFIRMED" and recovered["executable_qty"] == 0
        assert recovered["confirmed_trade_date"] == DAY_3.isoformat()
        assert recovered["execution_date"] == DAY_4.isoformat()
        assert [row["state"] for row in _a1_records(chain)] == ["EXPIRED", "CONFIRMED"]
        if indexed:
            assert recovered["confirmation_index_proof"]["decision_session"] == DAY_3.isoformat()

        chain.now = datetime.combine(DAY_4, time(10), SH)
        ready, = _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE,
                           official=False, price=2000)["signals"]
        assert ready["signal_id"] == recovered["signal_id"] and ready["executable_qty"] == 100
        assert chain.simulate(ready)["inventory"]["tacticalQty"] == 100

        # 19.00 would breach the retired breakout stop (19.70), but the filled route is A.
        chain.now = datetime.combine(DAY_4, time(16), SH)
        snapshot = _evaluate(chain, calendar, through=DAY_4, overrides={
            **RECOVERY_CLOSE, DAY_4: (1900, 1940, 1895, 1900, 1000),
        })
        risk, = snapshot["risks"]
        assert risk["status"] == "CLEAR"


@pytest.mark.parametrize("lifecycle,quantity", [(True, 200), (False, 100)])
def test_only_a_whole_fill_retires_other_route_and_legacy_never_restores(
    tmp_path, lifecycle, quantity,
):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, _ = _activate(chain, lifecycle=lifecycle, quantity=quantity)
        chain.now = datetime.combine(DAY_3, time(10), SH)
        signal, = _evaluate(chain, calendar, through=DAY_2, overrides=BREAKOUT_CONFIRM,
                            official=False, price=2000)["signals"]
        if lifecycle:
            chain.simulate(signal, quantity=100, status=422)
            receipt = chain.simulate(signal, quantity=quantity)
            assert receipt["inventory"]["tacticalQty"] == quantity
        chain.now = datetime.combine(DAY_3, time(16), SH)
        snapshot = _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE)
        assert len(_a1_records(chain)) == 1
        # The entire A1 quantity unlocks A2, never the alternate A1 path.
        assert [row["rule_id"] for row in snapshot["signals"]] == (
            ["A1", "A2"] if lifecycle else ["A1"]
        )
        assert snapshot["signals"][0]["state"] == ("SIMULATED" if lifecycle else "EXPIRED")


def test_no_third_a1_attempt_after_both_routes_expire(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, _ = _activate(chain)
        chain.now = datetime.combine(DAY_3, time(16), SH)
        _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE)
        chain.now = datetime.combine(DAY_4, time(16), SH)
        _evaluate(chain, calendar, through=DAY_4, overrides={
            **RECOVERY_CLOSE, DAY_4: (2005, 2070, 1895, 2060, 600),
        })
        chain.now = datetime.combine(DAY_5, time(16), SH)
        _evaluate(chain, calendar, through=DAY_5, overrides={
            **RECOVERY_CLOSE, DAY_4: (2005, 2070, 1895, 2060, 600),
            DAY_5: (2005, 2090, 1895, 2080, 600),
        })
        assert [row["state"] for row in _a1_records(chain)] == ["EXPIRED", "EXPIRED"]


def test_full_a1_unlocks_same_version_a2_and_route_stop_sells_both_lots(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, first = _activate(chain)
        chain.now = datetime.combine(DAY_3, time(16), SH)
        _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE)
        chain.now = datetime.combine(DAY_4, time(10), SH)
        restored, = _evaluate(chain, calendar, through=DAY_3, overrides=RECOVERY_CLOSE,
                               official=False, price=1900)["signals"]
        assert restored["signal_id"] != first["signal_id"]
        assert chain.simulate(restored)["inventory"]["tacticalQty"] == 100

        chain.now = datetime.combine(DAY_5, time(16), SH)
        second_close = {**RECOVERY_CLOSE, DAY_5: (2030, 2065, 2030, 2060, 1000)}
        _evaluate(chain, calendar, through=DAY_5, overrides=second_close)
        chain.now = datetime.combine(DAY_6, time(10), SH)
        result = _evaluate(chain, calendar, through=DAY_5, overrides=second_close,
                           official=False, price=2050)
        second = next(signal for signal in result["signals"] if signal["rule_id"] == "A2")
        assert second["plan_version_id"] == restored["plan_version_id"]
        assert chain.simulate(second)["inventory"]["tacticalQty"] == 200

        chain.now = datetime.combine(DAY_6, time(16), SH)
        stop_close = {**second_close, DAY_6: (1900, 1940, 1895, 1900, 1000)}
        risk, = _evaluate(chain, calendar, through=DAY_6, overrides=stop_close)["risks"]
        assert (risk["status"], risk["entry_route_index"], risk["risk_line_fen"]) == (
            "CONFIRMED", 0, 1970,
        )
        assert risk["entry_signal_id"] == restored["signal_id"]
        assert risk["second_entry_signal_id"] == second["signal_id"]
        chain.now = datetime.combine(DAY_7, time(10), SH)
        risk_action = _evaluate(chain, calendar, through=DAY_6, overrides=stop_close,
                                official=False, price=1900)["risk_action"]
        inventory = chain.simulate(risk_action, quantity=200)["inventory"]
        assert (inventory["coreQty"], inventory["tacticalQty"]) == (100, 0)
