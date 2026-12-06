"""Replay the reviewed A1 breakout, entry and stop against frozen native data."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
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
from tests.unit.test_monitor_loop_schedule import version
from tests.unit.test_unified_replay_input import research_input

from trade_plan_monitor.backtest.dataset import DatasetScope
from trade_plan_monitor.backtest.loop_dataset import LoopDatasetManifest, LoopDatasetRequest
from trade_plan_monitor.backtest.market_store import BacktestMarketStore
from trade_plan_monitor.backtest.plan_schedule import (
    LoopEndBoundary,
    LoopSchedule,
    LoopScheduleEntry,
)
from trade_plan_monitor.backtest.research_input import (
    ResearchAdjustmentProof,
    ResearchFactor,
    ResearchSimulation,
)
from trade_plan_monitor.backtest.run_input import BacktestInitialLotInput
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.models import DailyBar, DailyLimit, MinuteBar, TradingDay


def _at(day, hour, minute=0, second=0):
    return datetime.combine(day, time(hour, minute, second), SH)


def _frozen_inputs(store, plan, *, execution_open=None, opening_volume=1000):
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
        if day == DAY_6 and execution_open is not None:
            open_, high = execution_open, max(high, execution_open)
        price_fields = dict(symbol=plan.symbol, open_fen=open_, high_fen=high,
                            low_fen=low, close_fen=close)
        store.record_daily_bars((DailyBar(**price_fields, trade_date=day, volume_shares=volume,
            amount_yuan=Decimal(close * volume) / 100, is_official=True,
            received_at=_at(day, 15, 20)),))
        if day < DAY_5:
            continue
        minute_fields = {**price_fields, "volume_shares": 1000, "amount_yuan": Decimal(close * 10)}
        opening_fields = minute_fields
        if day == DAY_6 and execution_open is not None:
            opening_fields = dict(
                symbol=plan.symbol, open_fen=open_, high_fen=open_, low_fen=open_,
                close_fen=open_, volume_shares=opening_volume,
                amount_yuan=Decimal(open_ * opening_volume) / 100,
            )
        opening = HistoricalOpeningSpecial(**opening_fields, source_time=_at(day, 9, 30))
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


def _run_research(tmp_path, plan, *, execution_open=None, opening_volume=1000, sell=True):
    store = BacktestMarketStore(tmp_path / "market.sqlite")
    digest = _frozen_inputs(
        store, plan, execution_open=execution_open, opening_volume=opening_volume,
    )
    operations = (
        ResearchSimulation(kind="SIMULATE", operation_id="buy", at=_at(DAY_6, 9, 35, 12),
                           order=0, rule_id="A1", occurrence=1, quantity=100),
    )
    if sell:
        operations += (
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
    return run(store, digest, plan, frozen, initial_lots=(lot,))


def test_research_replay_uses_frozen_breakout_volume_and_keeps_path_for_stop(tmp_path):
    report = _run_research(tmp_path, _plan())
    assert [(o.status, o.side, o.quantity) for o in report.operations] == [
        ("APPLIED", "BUY", 100), ("APPLIED", "SELL", 100),
    ]
    assert {s.confirmed_trade_date for event in report.current_events for s in event.signals
            if s.rule_id == "A1"} == {DAY_5}
    assert any(r.risk_line_fen == 1970 and r.confirmed_trade_date == DAY_6
               for event in report.current_events for r in event.risks)
    assert (report.final_inventory.core_qty, report.final_inventory.tactical_qty) == (100, 0)


@pytest.mark.parametrize(("price", "volume", "expected_blocker"), [
    (1920, 1000, None),
    (1921, 1000, "A1_OPEN_PRICE_ABOVE_LIMIT"),
    (1920, 0, "A1_OPEN_PRICE_UNVERIFIED"),
])
def test_research_execution_uses_the_frozen_opening_print_before_the_daily_bar_arrives(
    tmp_path, price, volume, expected_blocker,
):
    plan = _plan().model_dump(mode="json")
    plan["ordinary_rules"][0]["execution_open_max_fen"] = 1920
    report = _run_research(
        tmp_path, UnifiedTradePlan.model_validate(plan),
        execution_open=price, opening_volume=volume, sell=False,
    )
    outcome, = report.operations
    if expected_blocker is None:
        assert (outcome.status, outcome.side, outcome.quantity) == ("APPLIED", "BUY", 100)
        assert outcome.monitor_price_fen == 1900
        assert report.final_inventory.tactical_qty == 100
    else:
        assert outcome.status == "BLOCKED"
        assert any(
            expected_blocker in signal.blockers
            for event in report.current_events if event.at == outcome.at
            for signal in event.signals if signal.rule_id == "A1"
        )
        assert report.final_inventory.tactical_qty == 0


def test_loop_dataset_freezes_only_opted_in_consistent_opening_evidence(tmp_path):
    store = BacktestMarketStore(tmp_path / "market.sqlite")
    old_plan = _plan()
    payload = old_plan.model_dump(mode="json")
    payload["ordinary_rules"][0]["execution_open_max_fen"] = 1920
    plan = UnifiedTradePlan.model_validate(payload)
    _frozen_inputs(store, old_plan, execution_open=1921)

    def boundary(cutoff):
        return LoopEndBoundary.resolve(
            started_at=_at(DAY_5, 9), submitted_at=cutoff, end_date=DAY_7,
        )

    scope = DatasetScope(
        symbols=(plan.symbol,), start=DAY_5, end=DAY_7, warmup_start=SESSIONS[0],
        historical_profile=PROFILE,
    )

    earlier = boundary(_at(DAY_7, 15, 25))
    later = boundary(_at(DAY_7 + timedelta(days=1), 9))

    def freeze(snapshot, cutoff=earlier):
        schedule = LoopSchedule(entries=(LoopScheduleEntry(
            effective_trade_date=DAY_5, version=version(plan=snapshot),
        ),))
        result = store.freeze_loop_dataset(
            LoopDatasetRequest(scope=scope, boundary=cutoff, schedule=schedule),
        )
        assert result.ready, result.blockers
        return result.manifest

    original = freeze(plan)
    opening = next(day.session_open for day in original.days if day.trade_date == DAY_6)
    assert opening is not None and opening.price_fen == 1921
    assert opening.available_at == _at(DAY_6, 9, 30, 12)
    assert LoopDatasetManifest.model_validate_json(original.model_dump_json()) == original
    old = freeze(old_plan)
    assert "session_open" not in old.model_dump_json()

    with store.open_frozen_loop_dataset(original) as reader:
        day = next(day for day in reader if day.trade_date == DAY_6)
    correction = day.minutes[0].model_copy(update={"received_at": _at(DAY_7, 15, 26)})
    store.record_completed_loop_minutes((correction,), historical_profile=PROFILE)
    assert freeze(plan) == original
    assert any(day.session_open == opening for day in freeze(plan, later).days)

    source = day.daily_bars[0]
    store.record_daily_bars((source.model_copy(update={"open_fen": 1920}),))
    conflict = freeze(plan, later)
    assert all(day.session_open is None for day in conflict.days)
    assert LoopDatasetManifest.model_validate_json(original.model_dump_json()) == original
