"""Cover the dated A1 opening veto on local evaluation and the atomic public write."""

from datetime import datetime, time, timedelta

import pytest
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT,
    BULLISH,
    REFERENCE,
    START,
    _calendar,
    _evaluate,
    _plan,
)
from tests.integration.test_daily_plan_chain import SH, Chain

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

PULLBACK = {
    REFERENCE: (1900, 1920, 1900, 1910, 1000),
    START: BULLISH,
}


def _prepare(chain, *, max_open_fen):
    chain.plan = _plan()
    if max_open_fen is not None:
        raw = chain.plan.model_dump(mode="json")
        raw["ordinary_rules"][0]["execution_open_max_fen"] = max_open_fen
        chain.plan = UnifiedTradePlan.model_validate(raw)
    chain.now = datetime.combine(START, time(8), SH)
    chain.activate()
    calendar = _calendar(chain)
    chain.position(core=100)
    chain.now = datetime.combine(START, time(16), SH)
    snapshot = _evaluate(chain, calendar, through=START, overrides=PULLBACK)
    signal, = snapshot["signals"]
    assert signal["confirmed_trade_date"] == str(START)
    assert signal["execution_date"] == str(BREAKOUT)
    assert (signal["state"], signal["executable_qty"]) == ("CONFIRMED", 0)
    assert not any(reason.startswith("A1_OPEN_PRICE_") for reason in signal["blockers"])
    chain.now = datetime.combine(BREAKOUT, time(10), SH)
    return calendar, signal


def _opening(chain, price, *, day=BREAKOUT, symbol=None, receipt=None):
    return dict(symbol=symbol or chain.plan.symbol, trade_date=day, price_fen=price,
                observed_at=datetime.combine(day, time(9, 30), SH),
                available_at=receipt or datetime.combine(day, time(9, 31), SH),
                source="TUSHARE_OPENING_SNAPSHOT")


@pytest.mark.parametrize(("open_fen", "quote", "blocker"), [
    pytest.param(1919, 1990, None, id="below-limit-even-with-higher-current-quote"),
    pytest.param(1920, 1990, None, id="equal-is-allowed"),
    pytest.param(1921, 1900, "A1_OPEN_PRICE_ABOVE_LIMIT", id="strictly-above-denied"),
    pytest.param(None, 1900, "A1_OPEN_PRICE_UNVERIFIED", id="missing-official-opening-denied"),
])
def test_a1_official_execution_open_boundaries(tmp_path, open_fen, quote, blocker):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, confirmed = _prepare(chain, max_open_fen=1920)
        snapshot = _evaluate(chain, calendar, through=START, overrides=PULLBACK, official=False,
                             price=quote, session_open=None if open_fen is None else
                             _opening(chain, open_fen))
        signal, = snapshot["signals"]
        assert signal["signal_id"] == confirmed["signal_id"]
        assert signal["state"] == ("READY" if blocker is None else "CONFIRMED")
        assert signal["executable_qty"] == (100 if blocker is None else 0)
        public = chain.client.get(f"/api/v1/plan-runtime/{chain.plan.symbol}")
        assert public.status_code == 200
        assert "session_open" not in public.json()["snapshot"]
        if blocker:
            assert blocker in signal["blockers"]
            rejected = chain.simulate(signal, quantity=100, actual_price_fen=1900, status=409)
            code = rejected["error"]["details"][0]["code"]
            assert code == "DAILY_SIMULATION_SIGNAL_NOT_EXECUTABLE"
            with chain.plans._unit_of_work() as work:
                assert not work.daily.list(symbol=chain.plan.symbol, kind="SIMULATION")
        else:
            result = chain.simulate(signal, actual_price_fen=1900)
            assert result["inventory"]["tacticalQty"] == 100


@pytest.mark.parametrize("mismatch", ["wrong-day", "wrong-symbol", "future-receipt"])
def test_a1_requires_current_symbol_session_and_available_opening_proof(tmp_path, mismatch):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, _ = _prepare(chain, max_open_fen=1920)
        overrides = {
            "wrong-day": {"day": START},
            "wrong-symbol": {"symbol": "000833.SZ"},
            "future-receipt": {"receipt": chain.now + timedelta(minutes=1)},
        }
        snapshot = _evaluate(chain, calendar, through=START, overrides=PULLBACK, official=False,
                             price=1900, session_open=_opening(chain, 1919, **overrides[mismatch]))
        signal, = snapshot["signals"]
        assert signal["executable_qty"] == 0
        assert "A1_OPEN_PRICE_UNVERIFIED" in signal["blockers"]
        assert "session_open" not in snapshot


def test_a1_later_admitted_open_rechecks_same_evaluation_instant(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, _ = _prepare(chain, max_open_fen=1920)
        arguments = dict(through=START, overrides=PULLBACK, official=False, price=1900)
        missing = _evaluate(chain, calendar, **arguments)
        admitted = _evaluate(chain, calendar, **arguments, session_open=_opening(chain, 1920))
        assert "A1_OPEN_PRICE_UNVERIFIED" in missing["signals"][0]["blockers"]
        assert admitted["signals"][0]["state"] == "READY"
        assert admitted["signals"][0]["executable_qty"] == 100


def test_a1_before_opening_policy_still_executes_without_opening_proof(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar, _ = _prepare(chain, max_open_fen=None)
        snapshot = _evaluate(chain, calendar, through=START, overrides=PULLBACK, official=False,
                             price=1900)
        signal, = snapshot["signals"]
        assert (signal["state"], signal["executable_qty"]) == ("READY", 100)
        assert chain.simulate(signal)["inventory"]["tacticalQty"] == 100
