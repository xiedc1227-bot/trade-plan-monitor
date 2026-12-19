"""Offline display acquisition cannot issue an evaluation or create trading facts."""

import asyncio
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import event
from tests.integration.current_pipeline_fixture import (
    TARGET,
    current_pipeline_fixture,
    current_three_rule_plan,
)
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.market_data.tushare import TushareErrorCode, TushareProviderError
from trade_plan_monitor.runtime.request_control import TushareOperation
from trade_plan_monitor.runtime.stock_display_close import latest_close_day
from trade_plan_monitor.state.models import ActivePlan, PlanActivationState
from trade_plan_monitor.web.monitor_composition import _ProductionRuntimeState


def _plan():
    raw = current_three_rule_plan().model_dump(mode="json")
    raw["ordinary_rules"] = []
    raw["alert_rules"][0].update(
        condition={
            "type": "DAILY_PRICE_COMPARE",
            "field": "close",
            "offset": 0,
            "comparator": "LT",
            "reference": {
                "mode": "FIXED",
                "value": "6200",
                "unit": "FEN",
                "as_of": "2026-09-11",
                "source": "fixture",
            },
        },
        confirmation={"kind": "OFFICIAL_DAILY_CLOSE"},
    )
    raw["monitoring"] = unified_payload()["monitoring"]
    return UnifiedTradePlan.model_validate(raw)


@pytest.fixture
def case(tmp_path, monkeypatch):
    engine, work, plan, _, _, controller, pipeline, published = current_pipeline_fixture(
        tmp_path,
        monkeypatch,
        current_volume=300,
        plan=_plan(),
        seed_tradability=False,
    )
    pipeline._runtime_status_enabled = True
    pipeline._runtime_status_sessions = work()._session_factory
    clock = pipeline._clock
    clock.current = TARGET.replace(hour=19, minute=30)
    calls = []

    def fetch(symbol, start, end):
        calls.append((symbol, start, end))
        return [
            DailyBar(
                symbol=symbol,
                trade_date=end,
                open_fen=900,
                close_fen=990,
                low_fen=890,
                high_fen=1000,
                volume_shares=31500,
                amount_yuan=Decimal("302100"),
                is_official=True,
                received_at=clock.now(),
            )
        ]

    monkeypatch.setattr(type(pipeline.provider), "historical_daily_bars", staticmethod(fetch))
    try:
        yield SimpleNamespace(
            pipeline=pipeline,
            clock=clock,
            engine=engine,
            work=work,
            plan=plan,
            calls=calls,
            controller=controller,
            published=published,
            cache=pipeline.stock_display_closes,
            fetch=fetch,
        )
    finally:
        asyncio.run(controller.aclose())
        engine.dispose()


async def _pulse(case):
    case.cache.schedule()
    task = case.cache._task
    case.cache.schedule()
    assert case.cache._task is task
    await task


def _state(case):
    return case.pipeline.runtime_status_snapshot()[2][0]


def test_background_close_is_visible_without_changing_current_authority_or_storage(case):
    before = _state(case)
    assert before.display_close is None
    mutations = []

    def sql(_conn, _cursor, statement, *_):
        if statement.strip().split()[0].upper() in {"INSERT", "DELETE", "UPDATE", "REPLACE"}:
            mutations.append(statement)

    event.listen(case.engine, "before_cursor_execute", sql)
    try:
        for _ in range(3):
            asyncio.run(_pulse(case))
        assert case.calls == [(case.plan.symbol, TARGET.date(), TARGET.date())]
        after = _state(case)
        assert after.display_close.close_fen == 990
        assert after.display_close.volume_shares == 31500
        assert before == after
        assert after.completion is None and after.daily_admission is None
        assert not case.published and not mutations
    finally:
        event.remove(case.engine, "before_cursor_execute", sql)


def _advance_activation_revision(case):
    """Simulate a new activation in this test's private SQLite fixture."""
    with case.work() as work:
        for table in (ActivePlan, PlanActivationState):
            work.daily.session.get(table, case.plan.symbol).revision += 1
        work.commit()


def test_startup_and_heartbeat_load_only_new_activation(case, monkeypatch, tmp_path):
    state = _ProductionRuntimeState(
        config_path=tmp_path / "unused.yaml",
        database_path=tmp_path / "daily.sqlite",
        engine=case.engine,
        session_factory=case.pipeline._runtime_status_sessions,
        clock=case.clock,
        request_controller=case.controller,
        monitor_contract_version=2,
    )
    state._pipeline = case.pipeline
    monkeypatch.setattr(case.pipeline, "_stock_semantics", object())
    monkeypatch.setattr(case.pipeline, "recover_startup", AsyncMock())
    monkeypatch.setattr(state, "_heartbeat_sync", lambda: None)

    async def run():
        await state.recover_startup(TARGET.date())
        await case.cache._task
        assert _state(case).display_close.close_fen == 990
        await state.heartbeat()
        await case.cache._task
        assert len(case.calls) == 1
        _advance_activation_revision(case)
        assert _state(case).display_close is None
        await state.heartbeat()
        await case.cache._task
        assert len(case.calls) == 2
        assert _state(case).display_close.close_fen == 990
        await case.cache.drain()
        assert _state(case).display_close is None

    asyncio.run(run())


def test_persisted_official_close_is_reused_without_remote_request(case):
    rows = case.fetch(case.plan.symbol, TARGET.date(), TARGET.date())
    case.calls.clear()
    with case.work() as work:
        work.history.upsert_daily_bars(rows)
        work.commit()
    asyncio.run(_pulse(case))
    assert _state(case).display_close == rows[0]
    assert not case.calls


def test_calendar_and_preopen_close_survive_intraday_but_not_next_close(case):
    tomorrow = TARGET.date() + timedelta(days=1)
    with case.work() as work:
        assert latest_close_day(work.references, "SSE", TARGET) is None
        assert latest_close_day(work.references, "SZSE", TARGET) == TARGET.date() - timedelta(
            days=3
        )
        assert latest_close_day(work.references, "SZSE", case.clock.now()) == TARGET.date()
        work.references.upsert_trading_days(
            [
                TradingDay(
                    exchange="SZSE",
                    cal_date=tomorrow,
                    is_open=True,
                    previous_trade_date=TARGET.date(),
                )
            ]
        )
        work.commit()
    case.clock.current = TARGET.replace(hour=8) + timedelta(days=1)
    asyncio.run(_pulse(case))
    assert case.calls == [(case.plan.symbol, TARGET.date(), TARGET.date())]
    case.clock.current = case.clock.now().replace(hour=10)
    assert _state(case).display_close.trade_date == TARGET.date()
    case.clock.current = case.clock.now().replace(hour=15, minute=20)
    asyncio.run(_pulse(case))
    assert _state(case).display_close is None and len(case.calls) == 1


@pytest.mark.parametrize(
    "failure", ["denied", "transient", "empty", "provisional", "wrong", "future"]
)
def test_failed_or_invalid_display_is_bounded_and_cannot_block_daily(case, monkeypatch, failure):
    def fetch(symbol, start, end):
        (bar,) = case.fetch(symbol, start, end)
        if failure in {"denied", "transient"}:
            code = (
                TushareErrorCode.BLOCKED_PERMISSION
                if failure == "denied"
                else TushareErrorCode.TRANSIENT
            )
            raise TushareProviderError(code, "daily")
        if failure == "empty":
            return []
        return [
            bar.model_copy(
                update={
                    "provisional": {"is_official": False},
                    "wrong": {"trade_date": end - timedelta(days=1)},
                    "future": {"received_at": case.clock.now() + timedelta(seconds=1)},
                }[failure]
            )
        ]

    monkeypatch.setattr(type(case.pipeline.provider), "historical_daily_bars", staticmethod(fetch))
    for _ in range(5):
        asyncio.run(_pulse(case))
        asyncio.run(_pulse(case))
        assert _state(case).display_close is None
        case.clock.current += timedelta(minutes=5)
    assert len(case.calls) == (1 if failure == "denied" else 3)
    assert not case.controller.is_permission_blocked(TushareOperation.DAILY_BARS)
    assert not case.controller._backoff_failures
    assert not case.published and _state(case).completion is None


@pytest.mark.parametrize(
    "change", ["activation", "generation", "configuration", "revocation", "client"]
)
def test_stale_responses_never_publish(case, monkeypatch, change):
    if change == "client":
        monkeypatch.setattr(case.pipeline.provider, "_client", SimpleNamespace(_client=[]))
        hash(case.cache._owner())

    async def stale(_controller, _operation, call, **_kwargs):
        rows = call()
        if change == "activation":
            _advance_activation_revision(case)
        elif change == "generation":
            case.pipeline._runtime_generation = uuid4()
        elif change == "configuration":
            case.pipeline._recovery_configuration_revision = "other"
        elif change == "client":
            case.pipeline.provider._client._client = []
        else:
            case.pipeline._recovery_authority_revoked.set()
        return rows

    monkeypatch.setattr(type(case.controller), "execute", stale)
    asyncio.run(_pulse(case))
    assert len(case.calls) == 1
    assert not case.cache._bars and not case.published


def test_closed_market_day_can_fetch_previous_official_at_noon(case):
    case.clock.current = TARGET.replace(hour=12) + timedelta(days=1)
    with case.work() as work:
        work.references.upsert_trading_days(
            [
                TradingDay(
                    exchange="SZSE",
                    cal_date=case.clock.now().date(),
                    is_open=False,
                    previous_trade_date=TARGET.date(),
                )
            ]
        )
        work.commit()
    asyncio.run(_pulse(case))
    assert case.calls == [(case.plan.symbol, TARGET.date(), TARGET.date())]
    assert _state(case).display_close.trade_date == TARGET.date()


def test_display_avoids_deadlines_and_respects_shared_rate_cooldown(case, monkeypatch):
    def limited(*args):
        case.calls.append(args)
        raise TushareProviderError(TushareErrorCode.RATE_LIMITED, "daily")

    monkeypatch.setattr(
        type(case.pipeline.provider), "historical_daily_bars", staticmethod(limited)
    )
    case.clock.current = TARGET.replace(hour=15, minute=56)
    asyncio.run(_pulse(case))
    assert not case.calls
    case.clock.current = TARGET.replace(hour=16, minute=3)
    asyncio.run(_pulse(case))
    assert case.controller.cooldown_until > case.clock.now()
    asyncio.run(_pulse(case))
    assert len(case.calls) == 1 and not case.cache._bars
    assert not case.controller.is_permission_blocked(TushareOperation.DAILY_BARS)


def test_old_permission_denial_cannot_disable_new_activation(case, monkeypatch):
    def denied(*args):
        raise TushareProviderError(TushareErrorCode.BLOCKED_PERMISSION, "daily")

    async def stale(_controller, _operation, call, **_kwargs):
        rows = call()
        _advance_activation_revision(case)
        return rows

    with monkeypatch.context() as patch:
        patch.setattr(type(case.pipeline.provider), "historical_daily_bars", staticmethod(denied))
        patch.setattr(type(case.controller), "execute", stale)
        asyncio.run(_pulse(case))
    assert not case.cache._denied
    asyncio.run(_pulse(case))
    assert _state(case).display_close.close_fen == 990


def test_explicit_permission_block_and_minute_plans_skip_display(case, monkeypatch):
    case.controller._blocked_operations.add(TushareOperation.DAILY_BARS)
    asyncio.run(_pulse(case))
    assert not case.calls
    case.controller.reset_permission_block(TushareOperation.DAILY_BARS)
    monkeypatch.setattr(case.pipeline, "active_plans", lambda: (current_three_rule_plan(),))
    asyncio.run(_pulse(case))
    assert not case.calls and not case.cache._bars


def test_stopping_cancels_pending_work_without_publishing(case, monkeypatch):
    started = asyncio.Event()

    async def hold(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    async def run():
        case.cache.schedule()
        await asyncio.wait_for(started.wait(), timeout=2)
        await case.cache.drain()
        assert case.cache._task.cancelled()
        case.cache.schedule()
        assert case.cache._task.cancelled()

    monkeypatch.setattr(type(case.controller), "execute", hold)
    asyncio.run(run())
    assert not case.calls and not case.cache._bars
