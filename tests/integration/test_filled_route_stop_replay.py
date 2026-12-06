"""Exercise both private replay databases with real BUY and risk SELL receipts."""

from contextlib import closing

import pytest
from tests.integration.test_cohort_risk_simulation import _command, _daily_inputs
from tests.integration.test_filled_route_stop import route_plan
from tests.unit.test_monitor_loop_input import account, frozen, lot
from tests.unit.test_monitor_loop_schedule import at, calendar, row, version
from tests.unit.test_unified_replay_input import create, research_input

from trade_plan_monitor.backtest.loop_input import KnownLoopCash
from trade_plan_monitor.backtest.loop_session import LoopSession
from trade_plan_monitor.backtest.plan_schedule import LoopSchedule
from trade_plan_monitor.backtest.research_input import ResearchSimulation
from trade_plan_monitor.backtest.research_session import ResearchSession
from trade_plan_monitor.backtest.run_input import BacktestInitialLotInput
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan


def _plan():
    raw = route_plan().model_dump(mode="json")
    raw["symbol"], raw["market"] = "601021.SH", "SSE"
    buy = raw["ordinary_rules"][0]
    buy["validity"] = {"mode": "PLAN_ACTIVE"}
    for child in buy["condition"]["conditions"]:
        child["reference"]["as_of"] = str(at(19).date())
    return UnifiedTradePlan.model_validate(raw)


def _frame(day, closes, *, intraday=False):
    frame = _daily_inputs(day, closes=closes, minute=intraday)
    return frame.model_copy(update={
        "official_trade_date": None if intraday else at(day).date(),
        "quote": frame.quote.model_copy(update={"price_fen": closes[-1][1]}),
        "minute_target": None, "minute_prefix": (), "five_minute_bars": (),
    })


@pytest.fixture(params=["loop", "research"])
def replay(tmp_path, request):
    plan = _plan()
    if request.param == "loop":
        run = frozen(
            initial_account=account(cash=KnownLoopCash(balance_fen=500000),
                                    lots=(lot(acquired_trade_date=at(19).date(),
                                              sellable_quantity=100),)),
            schedule=LoopSchedule(entries=(row(value=version(plan=plan)),)),
        )
        with LoopSession(tmp_path, run, calendar()) as loop:
            def execute(cause, side):
                result = loop.execute(_command(loop, cause, 100), request_key=side)
                return result.authority_receipt.simulation_id

            yield loop, loop.evaluate, execute
        return

    buysell = (
        ResearchSimulation(kind="SIMULATE", operation_id="buy", at=at(21, 9, 35, 12),
                           order=0, rule_id="A1", occurrence=1, quantity=100),
        ResearchSimulation(kind="SIMULATE", operation_id="sell", at=at(24, 9, 35, 12),
                           order=0, risk_kind="ORDINARY_TECHNICAL", quantity=100),
    )
    opening = BacktestInitialLotInput(lot_key="opening-core", bucket="CORE",
                                      acquired_trade_date=at(19).date(), quantity=100,
                                      cost_basis_fen=200000)
    reviewed = research_input(plan).model_copy(update={"operations": buysell})
    run = create(plan, reviewed, lots=(opening,))
    with closing(ResearchSession(tmp_path, run, calendar())) as session:
        def evaluate(frame):
            session.now = frame.evaluated_at
            return session.runtime.run_inputs(plan=plan, inputs=frame)

        def execute(cause, side):
            operation = buysell[0 if side == "BUY" else 1]
            assert session.now == operation.at
            receipt = session.apply_operation(operation, ended=False)
            assert receipt.status == "APPLIED", receipt.blockers
            assert receipt.cause_id == (cause.get("signal_id") or cause.get("cause_id"))
            return receipt.simulation_id

        yield session, evaluate, execute


def test_replay_buys_on_one_any_child_and_executes_its_stop_next_session(replay):
    session, evaluate, execute = replay
    first = ((20, 1990),)
    closes = (*first, (21, 1900))
    confirmed = evaluate(_frame(20, first)).snapshot
    assert confirmed["risks"][0]["status"] == "CLEAR"
    ready = evaluate(_frame(21, first, intraday=True)).snapshot["signals"][0]
    assert (ready["rule_id"], ready["side"], ready["executable_qty"]) == ("A1", "BUY", 100)
    buy_id = execute(ready, "BUY")
    at_close = evaluate(_frame(21, closes)).snapshot
    stop = at_close["risks"][0]
    assert (stop["status"], stop["entry_route_index"], stop["entry_signal_id"]) == (
        "CONFIRMED", 1, ready["signal_id"],
    )
    assert (stop["risk_line_fen"], stop["confirmed_trade_date"]) == (1970, str(at(21).date()))
    assert at_close["risk_action"]["tactical_qty"] == 0
    offered = evaluate(_frame(24, closes, intraday=True)).snapshot["risk_action"]
    assert offered["status"] == "RISK_EXIT" and offered["cause_id"] == stop["risk_id"]
    assert (offered["core_qty"], offered["tactical_qty"]) == (0, 100)
    sell_id = execute(offered, "SELL")
    with session.work() as work:
        buy, sell = (work.daily.get(identity)["payload"] for identity in (buy_id, sell_id))
        assert (buy["side"], buy["signal_id"], buy["quantity"]) == ("BUY", ready["signal_id"], 100)
        assert (sell["side"], sell["cause_id"], sell["quantity"]) == ("SELL", stop["risk_id"], 100)
        assert work.daily.get(stop["risk_id"])["payload"]["status"] == "FULFILLED"
    inventory = session.inventory()
    assert (inventory["core_qty"], inventory["tactical_qty"]) == (100, 0)
