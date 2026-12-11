import asyncio
import sqlite3
from contextlib import closing
from datetime import datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from tests.integration import test_daily_plan_chain as fixture
from tests.integration import test_unified_runtime as runtime_fixture
from tests.unit.test_monitor_loop_schedule import version
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_schema10_macd_history import previous_histogram

from trade_plan_monitor.backtest.loop_replay import _Frames
from trade_plan_monitor.backtest.research_runner import _Replay
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan
from trade_plan_monitor.market_data.daily_data import admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar, TradingDay

current_chain = runtime_fixture.current_chain


def case(*, symbol=None):
    raw = suspension_payload()
    raw["buy_suspension"] = None
    raw["ordinary_rules"][0]["condition"] = previous_histogram()
    raw["monitoring"]["macd_min_observations"] = 500
    if symbol is not None:
        raw["symbol"] = symbol
    plan = BuySuspensionTradePlan.model_validate(raw)
    day = fixture.FRIDAY - timedelta(days=710)
    previous = day - timedelta(days=1)
    calendar, bars = [], []
    while day <= fixture.FRIDAY:
        opened = day.weekday() < 5
        calendar.append(
            TradingDay(
                exchange=plan.market, cal_date=day, is_open=opened, previous_trade_date=previous
            )
        )
        if opened:
            previous = day
            bars.append(
                DailyBar(
                    symbol=plan.symbol,
                    trade_date=day,
                    open_fen=3000,
                    high_fen=3010,
                    low_fen=2990,
                    close_fen=3000 + day.day % 10,
                    volume_shares=1000,
                    amount_yuan=Decimal(30000),
                    is_official=True,
                    received_at=datetime.combine(day, time(15, 20), fixture.SH),
                )
            )
        day += timedelta(days=1)
    assert len(bars) > 501
    return plan, tuple(calendar), bars


@pytest.mark.parametrize("previous_head", [False, True])
def test_production_adapter_requests_exact_501_session_interval(
    current_chain, tmp_path, monkeypatch, previous_head,
):
    plan, calendar, bars = case(symbol=fixture.SYMBOL)
    chain = current_chain
    with chain.plans._unit_of_work() as work:
        work.references.upsert_trading_days(calendar)
        work.commit()
    if previous_head:
        last_500 = tuple(bars[-500:])
        factors = {bar.trade_date: Decimal(1) for bar in last_500}
        old_series = admit_qfq_daily(
            raw_bars=last_500,
            factors=factors,
            adjustment_as_of=fixture.FRIDAY,
            quote_basis_factor=Decimal(1),
            provider="Tushare",
            session_dates=tuple(factors),
            suspended_dates=(),
            cutoff=chain.now,
        )
        chain.evaluate(series=old_series)
    pipeline, controller, _ = runtime_fixture._real_pipeline_for_expired_risk_test(
        chain, tmp_path, monkeypatch
    )
    intervals = []

    class Provider:
        def historical_daily_bars(self, symbol, start, end):
            intervals.append((start, end))
            return [b for b in bars if start <= b.trade_date <= end]

        def daily_adjustment_factors(self, symbol, start, end):
            intervals.append((start, end))
            factors = {b.trade_date: Decimal(1) for b in bars if start <= b.trade_date <= end}
            factors[end] = Decimal(1)
            return factors, chain.now

    provider_type = type(pipeline.provider)
    monkeypatch.setattr(provider_type, "historical_daily_bars", Provider.historical_daily_bars)
    monkeypatch.setattr(
        provider_type, "daily_adjustment_factors", Provider.daily_adjustment_factors
    )
    async def prepare():
        try:
            return await pipeline.prepare_daily_inputs(
                plan, chain.now, None if previous_head else fixture.FRIDAY, (),
            )
        finally:
            await controller.aclose()

    result = asyncio.run(prepare())
    assert intervals == [
        (bars[-501].trade_date, fixture.FRIDAY),
        (bars[-501].trade_date, chain.now.date()),
    ]
    assert [b.trade_date for b in result.series.bars] == [b.trade_date for b in bars[-501:]]


def test_loop_and_research_replay_keep_same_sessions_across_closed_days():
    plan, calendar, bars = case()
    now = bars[-1].received_at
    factors = [
        SimpleNamespace(
            symbol=plan.symbol,
            trade_date=b.trade_date,
            factor=Decimal(1),
            available_at=b.received_at,
        )
        for b in bars
    ]
    run = SimpleNamespace(boundary=SimpleNamespace(started_at=now, evidence_cutoff=now))
    token = SimpleNamespace(raise_if_cancelled=lambda *_: None)
    with closing(sqlite3.connect(":memory:")) as spool:
        spool.execute("CREATE TABLE arrival(at TEXT, kind TEXT, payload TEXT, identity TEXT)")
        spool.executemany(
            "INSERT INTO arrival VALUES(?,?,?,?)",
            [
                (b.received_at.isoformat(), "DAILY", b.model_dump_json(), str(b.trade_date))
                for b in bars
            ],
        )
        frames = _Frames(
            spool, plan, run, calendar, token, lambda *_: None, adjustment_factors=factors
        )
        (frame,) = list(frames)
    frozen = SimpleNamespace(started_at=now, operations=(), inventory_known=True)
    session = SimpleNamespace(
        plan=plan,
        now=now,
        run_input=SimpleNamespace(
            research_input=frozen, end=now.date(), initial_cash_fen=0, initial_lots=()
        ),
    )
    research = _Replay(None, session, calendar, None)
    for b in bars:
        research._market("DAILY", b.model_dump_json())
    research.proof = SimpleNamespace(
        adjustment_as_of=now.date(),
        factors=factors,
        quote_basis_factor=Decimal(1),
        provider="TUSHARE",
    )
    replay = research.inputs(now.date(), None)
    assert len(replay.series.bars) == len(frame.runtime.series.bars) == 501
    assert tuple(b.trade_date for b in frame.runtime.series.bars) == tuple(
        b.trade_date for b in bars[-501:]
    )
    assert [(b.trade_date, b.close) for b in replay.series.bars] == [
        (b.trade_date, b.close) for b in frame.runtime.series.bars
    ]


def test_macd_history_does_not_enable_public_frozen_admission():
    plan, _, _ = case()
    with pytest.raises(ValidationError, match="BUY_SUSPENSION_FROZEN_UNSUPPORTED"):
        version(plan=plan)
