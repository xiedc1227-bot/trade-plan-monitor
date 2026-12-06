"""Replay the reviewed A1 breakout, entry and stop against frozen native data."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from tests.integration.test_backtest_runner import (
    PROFILE,
    HistoricalMinuteBatch,
    HistoricalOpeningSpecial,
    expected_minute_ends,
)
from tests.integration.test_daily_a1_routes_runtime import (
    BASE,
    BREAKOUT_HISTORY,
    DAY_5,
    DAY_6,
    DAY_7,
    REFERENCE,
    SESSIONS,
    SH,
    _plan,
)
from tests.integration.test_unified_replay import run
from tests.unit.test_unified_replay_input import research_input

from trade_plan_monitor.backtest.dataset import DatasetScope
from trade_plan_monitor.backtest.market_store import BacktestMarketStore
from trade_plan_monitor.backtest.research_input import (
    ResearchAdjustmentProof,
    ResearchFactor,
    ResearchSimulation,
)
from trade_plan_monitor.backtest.run_input import BacktestInitialLotInput
from trade_plan_monitor.market_data.models import DailyBar, DailyLimit, MinuteBar, TradingDay


def _at(day, hour, minute=0, second=0):
    return datetime.combine(day, time(hour, minute, second), SH)


def _frozen_inputs(store, plan):
    previous = SESSIONS[0] - timedelta(days=3)
    calendar = []
    for offset in range((DAY_7 - SESSIONS[0]).days + 1):
        day = SESSIONS[0] + timedelta(days=offset)
        is_open = day in SESSIONS
        calendar.append(TradingDay(exchange=plan.market, cal_date=day,
                                   is_open=is_open, previous_trade_date=previous))
        if is_open:
            previous = day
    store.record_trading_days(calendar)
    for day in SESSIONS:
        values = ((1900, 1920, 1880, 1900, 1000) if day in {DAY_6, DAY_7}
                  else BREAKOUT_HISTORY.get(day, BASE))
        open_, high, low, close, volume = values
        price_fields = dict(symbol=plan.symbol, open_fen=open_, high_fen=high,
                            low_fen=low, close_fen=close)
        store.record_daily_bars((DailyBar(**price_fields, trade_date=day, volume_shares=volume,
            amount_yuan=Decimal(close * volume) / 100, is_official=True,
            received_at=_at(day, 15, 20)),))
        if day < DAY_5:
            continue
        minute_fields = {**price_fields, "volume_shares": 1000, "amount_yuan": Decimal(close * 10)}
        opening = HistoricalOpeningSpecial(**minute_fields, source_time=_at(day, 9, 30))
        bars = tuple(
            MinuteBar(**minute_fields, bar_end=end, received_at=end + timedelta(seconds=12))
            for end in expected_minute_ends(day, is_open=True)
        )
        store.record_minute_batch(HistoricalMinuteBatch(
            symbol=plan.symbol, trade_date=day, contract_version=PROFILE, opening_special=opening,
            bars=bars,
        ))
        store.record_daily_limits((DailyLimit(symbol=plan.symbol, trade_date=day,
            up_limit_fen=2200, down_limit_fen=1800, received_at=_at(day, 9, 30)),))
    manifest = store.freeze_dataset(DatasetScope(
        symbols=(plan.symbol,), start=DAY_5, end=DAY_7, warmup_start=SESSIONS[0],
        historical_profile=PROFILE,
    ))
    assert manifest.ready, manifest
    return manifest.dataset_hash


def test_research_replay_uses_frozen_breakout_volume_and_keeps_path_for_stop(tmp_path):
    plan = _plan()
    store = BacktestMarketStore(tmp_path / "market.sqlite")
    digest = _frozen_inputs(store, plan)
    operations = (
        ResearchSimulation(kind="SIMULATE", operation_id="buy", at=_at(DAY_6, 9, 35, 12),
                           order=0, rule_id="A1", occurrence=1, quantity=100),
        ResearchSimulation(kind="SIMULATE", operation_id="sell", at=_at(DAY_7, 9, 35, 12),
                           order=0, risk_kind="ORDINARY_TECHNICAL", quantity=100),
    )
    proofs = tuple(ResearchAdjustmentProof(
        proof_id=f"proof-{day}", dataset_hash=digest, symbol=plan.symbol, provider="TUSHARE",
        available_at=stamp, received_at=stamp, adjustment_as_of=day, quote_basis_factor=Decimal(1),
        factors=tuple(ResearchFactor(trade_date=i, factor=Decimal(1))
                      for i in SESSIONS if i <= day),
        evidence="Synthetic reviewed fixed factors",
    ) for day, stamp in (
        (DAY_5, _at(DAY_5, 15, 20)), (DAY_6, _at(DAY_6, 15, 20)),
        (DAY_7, _at(DAY_7, 15, 20)),
    ))
    template = research_input(plan)
    frozen = template.model_copy(update={
        "started_at": _at(DAY_5, 9), "operations": operations, "adjustment_proofs": proofs,
        "review": template.review.model_copy(update={"reviewed_at": _at(REFERENCE, 19)}),
    })
    lot = BacktestInitialLotInput(lot_key="opening-core", bucket="CORE",
        acquired_trade_date=REFERENCE, quantity=100, cost_basis_fen=196000)
    report = run(store, digest, plan, frozen, initial_lots=(lot,))

    assert [(o.status, o.side, o.quantity) for o in report.operations] == [
        ("APPLIED", "BUY", 100), ("APPLIED", "SELL", 100),
    ]
    assert {s.confirmed_trade_date for event in report.current_events for s in event.signals
            if s.rule_id == "A1"} == {DAY_5}
    assert any(r.risk_line_fen == 1970 and r.confirmed_trade_date == DAY_6
               for event in report.current_events for r in event.risks)
    assert (report.final_inventory.core_qty, report.final_inventory.tactical_qty) == (100, 0)
