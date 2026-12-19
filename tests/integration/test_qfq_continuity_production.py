"""Exercise the opted-in production QFQ acquisition through the daily runtime."""
import asyncio
from datetime import datetime, time
from types import MethodType, SimpleNamespace
from uuid import uuid4

import pandas as pd
import pytest
from tests.integration.test_daily_a1_routes_runtime import (
    BASE,
    BULLISH,
    REFERENCE,
    SESSIONS,
    START,
    _calendar,
    _plan,
)
from tests.integration.test_daily_plan_chain import SH, Chain

from trade_plan_monitor.config import TushareConfiguration
from trade_plan_monitor.domain.daily_plan_models import DailyRangeActivation
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.market_data.tushare import TushareMarketDataProvider
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline


def test_configuration_selects_only_explicit_plan_hashes():
    config = TushareConfiguration.model_validate({
        "qfq_factor_continuity_plan_hashes": ["a" * 64],
    })
    assert config.qfq_factor_continuity_plan_hashes == ("a" * 64,)
    assert "qfq_factor_continuity_plan_hashes" not in TushareConfiguration().model_dump()


@pytest.mark.parametrize(("mode", "basis", "nominal_blocked"), [
    ("strict", None, False),
    ("continuous", None, False),
    ("split", SESSIONS[2], False),
    ("split", SESSIONS[1], False),
    ("split", SESSIONS[0], True),
    ("split", None, False),
    ("fen-mismatch", None, False),
])
def test_opted_in_production_daily_qfq_and_nominal_price_gate(
    tmp_path, mode, basis, nominal_blocked
):
    chain = Chain(tmp_path)
    chain.plan = _plan()
    if basis is not None:
        chain.plan = chain.plan.model_copy(update={
            "activation": DailyRangeActivation(mode="DATE_RANGE", start_date=basis, end_date=START),
        })
    symbol = chain.plan.symbol
    factor_queries = []

    class SDK:
        def daily(self, *, start_date, end_date, **_):
            rows = []
            for day in SESSIONS:
                if start_date <= day.strftime("%Y%m%d") <= end_date:
                    prices = {START: BULLISH, REFERENCE: (1900, 1920, 1900, 1910, 1000)}
                    op, high, low, close, volume = prices.get(day, BASE)
                    rows.append({
                        "ts_code": symbol, "trade_date": day.strftime("%Y%m%d"),
                        "open": op / 100, "high": high / 100,
                        "low": low / 100, "close": close / 100,
                        "vol": volume / 100, "amount": 1,
                    })
            return pd.DataFrame(rows)

        def adj_factor(self, *, start_date, end_date, **_):
            factor_queries.append((start_date, end_date))
            rows = [{
                "ts_code": symbol, "trade_date": day.strftime("%Y%m%d"),
                "adj_factor": "0.9" if mode == "split" and day == SESSIONS[0] else "1",
            } for day in SESSIONS if start_date <= day.strftime("%Y%m%d") <= end_date]
            rows.append({"ts_code": symbol, "trade_date": "20260930",
                         "adj_factor": "1.01" if mode == "fen-mismatch" else "1.0001"})
            return pd.DataFrame(rows)

    class Controller:
        async def execute(self, operation, call, **_):
            return call()

    state = SimpleNamespace(
        _work=chain.plans._unit_of_work,
        _clock=SimpleNamespace(now=lambda: chain.now),
        _controller=Controller(),
        _daily_basis_cache={},
        _runtime_generation=uuid4(),
        _runtime_status_enabled=False,
        _qfq_factor_continuity_plan_hashes=(
            () if mode == "strict" else (plan_sha256(chain.plan),)
        ),
        provider=TushareMarketDataProvider(SDK(), now=lambda: chain.now,
                                           is_open_on=lambda _: True),
    )
    state._daily_source_begin = MethodType(ProductionMonitorPipeline._daily_source_begin, state)
    state._daily_source_finish = MethodType(ProductionMonitorPipeline._daily_source_finish, state)
    state._prepare_revocation_closes = MethodType(
        ProductionMonitorPipeline._prepare_revocation_closes, state,
    )
    with chain.client:
        chain.now = datetime.combine(START, time(8), SH)
        chain.activate()
        _calendar(chain)
        chain.position(core=100, tactical=0)
        chain.now = datetime.combine(START, time(16), SH)
        inputs = asyncio.run(ProductionMonitorPipeline.prepare_daily_inputs(
            state, chain.plan, chain.now, START, (),
        ))
        snapshot = chain.runtime.run_inputs(plan=chain.plan, inputs=inputs).snapshot
        warmup = "DAILY_WARMUP_SESSION_COVERAGE_INSUFFICIENT"
        if mode == "strict":
            assert inputs.series is None
            assert snapshot["data_blockers"] == [warmup, "DAILY_QFQ_FACTOR_INVALID"]
            assert "qfq_factor_evidence" not in snapshot
            return

        evidence = snapshot["qfq_factor_evidence"]
        if mode == "fen-mismatch":
            assert inputs.series is None
            assert evidence["blocker"] == "DAILY_QFQ_FACTOR_FEN_MISMATCH"
            assert evidence["first_difference"]["date"] == "2026-09-30"
            assert snapshot["data_blockers"] == [warmup, evidence["blocker"]]
            assert snapshot["signals"] == []
            return
        assert inputs.series is not None
        assert evidence == inputs.qfq_factor_evidence and evidence["blocker"] is None
        assert factor_queries == [("20260928", "20261009")]
        assert evidence["corporate_action_dates"] == ([str(SESSIONS[1])] if mode == "split" else [])
        if nominal_blocked:
            assert snapshot["data_blockers"] == [warmup, "DAILY_NOMINAL_PRICE_REVIEW_REQUIRED"]
            assert snapshot["nominal_price_review_rules"] == [chain.plan.ordinary_rules[0].rule_id]
            assert snapshot["signals"] == []
        else:
            assert snapshot["data_blockers"] == [warmup]
            assert inputs.series.bars[-2].trade_date == REFERENCE
            assert snapshot["signals"][0]["confirmed_trade_date"] == str(START)
        price_basis = snapshot["nominal_price_basis_evidence"]
        assert price_basis["basis_date"] == str(basis or START)
        assert price_basis["basis_origin"] == (
            "SOURCE_EFFECTIVE_DATE" if basis else "REVIEW_CONFIRMED_AT"
        )
        assert price_basis["corporate_action_dates"] == (
            [str(SESSIONS[1])] if nominal_blocked else []
        )
        assert price_basis["source_hash"] == chain.version["sourceHash"]
        assert price_basis["review_confirmed_at"] == datetime.combine(
            START, time(8), SH,
        ).isoformat()
        with chain.plans._unit_of_work() as work:
            active, review_binding = chain.runtime._binding(work, chain.plan)
            head = work.daily.get("evaluation-head-" + symbol)
            assert active.plan_version_id == snapshot["plan_version_id"]
            assert review_binding["review_id"] == price_basis["review_id"]
            assert head["payload"]["nominal_price_basis_evidence"] == price_basis
        chain.now = chain.now.replace(minute=1)
        same_anchor = asyncio.run(ProductionMonitorPipeline.prepare_daily_inputs(
            state, chain.plan, chain.now, None, (),
        ))
        assert same_anchor.series == inputs.series
        assert same_anchor.qfq_factor_evidence == evidence
        assert factor_queries == [("20260928", "20261009")]
        state._runtime_generation = uuid4()
        restarted = asyncio.run(ProductionMonitorPipeline.prepare_daily_inputs(
            state, chain.plan, chain.now, None, (),
        ))
        assert restarted.series is not None
        assert factor_queries == [("20260928", "20261009")] * 2
