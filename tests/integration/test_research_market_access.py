"""Exercise the production generation with the same offline SDK as calendar acceptance."""

import asyncio
from datetime import timedelta

import pandas as pd
import pytest
from test_live_pipeline_acceptance import NOW
from test_production_certification_gate import _composition

from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.runtime.request_control import RequestPriority, TushareOperation


def research_composition(
    tmp_path, monkeypatch, *, enabled=True, stock_certification=True,
    invalidate_during_request=None,
):
    composition, sdk, certification = _composition(
        tmp_path, monkeypatch, active_plan=False, stock_certification=stock_certification,
        invalidate_during_request=invalidate_during_request,
    )
    if enabled:
        with (tmp_path / "config/app.yaml").open("a", encoding="utf-8") as config:
            config.write("research:\n  enabled: true\n")

    def factors(**kwargs):
        sdk.calls.append(("adj_factor", dict(kwargs)))
        rows = sdk._stock_daily(kwargs)
        return pd.DataFrame({
            "ts_code": rows["ts_code"], "trade_date": rows["trade_date"], "adj_factor": "1.2",
        })

    monkeypatch.setattr(sdk, "adj_factor", factors)
    return composition, sdk, certification


@pytest.mark.parametrize("no_pipeline", (False, True))
def test_offline_production_can_prepare_without_subscription(tmp_path, monkeypatch, no_pipeline):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            startup = await composition._runtime.start()
            assert not startup.active_symbols
            state = composition._runtime._liveness_owner
            if no_pipeline:
                state._pipeline = None
            assert composition.research_sessions is state._session_factory
            assert composition.research_configuration.enabled
            access = composition.research_market_access
            assert access.now() == NOW
            priorities = []
            controller = state._request_controller
            execute = controller.execute

            async def record(_self, operation, call, **kw):
                priorities.append((operation, kw["priority"]))
                return await execute(operation, call, **kw)

            monkeypatch.setattr(type(controller), "execute", record)
            sdk.calls.clear()
            payload = await access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
            assert sdk.calls[0][1]["exchange"] == "SZSE"
            assert priorities == [
                (TushareOperation.TRADING_CALENDAR, RequestPriority.BACKGROUND),
                (TushareOperation.DAILY_BARS, RequestPriority.BACKGROUND),
                (TushareOperation.DAILY_BARS, RequestPriority.BACKGROUND),
            ]
            assert payload["identity"] is None
            assert payload["adjustmentAsOf"] == "2026-09-07"
            assert len(payload["series"]["bars"]) == 500
            assert payload["series"]["bars"][-1]["close"] == "6405"
            assert not await state.load_active_symbols()
            access.ensure_current()
        finally:
            await composition.stop()
        with pytest.raises(ResearchMarketError):
            access.ensure_current()
        with pytest.raises(ResearchMarketError):
            access.ensure_local_current()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("enabled", "certified", "blocked", "code"),
    [
        (False, True, False, "RESEARCH_DISABLED"),
        (True, False, False, "STOCK_SEMANTICS_UNAVAILABLE"),
        (True, True, True, "BLOCKED_PERMISSION"),
    ],
)
def test_disabled_unverified_and_blocked_do_not_call_sdk(
    tmp_path, monkeypatch, enabled, certified, blocked, code,
):
    async def scenario():
        composition, sdk, _ = research_composition(
            tmp_path, monkeypatch, enabled=enabled, stock_certification=certified,
        )
        try:
            await composition._runtime.start()
            state = composition._runtime._liveness_owner
            if blocked:
                state._request_controller._blocked_operations.add(TushareOperation.DAILY_BARS)
            sdk.calls.clear()
            access = composition.research_market_access
            if enabled:
                access.ensure_local_current()
            else:
                with pytest.raises(ResearchMarketError, match="RESEARCH_DISABLED"):
                    access.ensure_local_current()
            with pytest.raises(ResearchMarketError, match=code):
                await access.fetch("600000.SH")
            assert not sdk.calls
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_offline_local_guard_requires_no_token_and_no_disk_or_provider_io(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        (tmp_path / "config/app.yaml").write_text("research:\n  enabled: true\n", encoding="utf-8")
        try:
            await composition._runtime.start()
            access = composition.research_market_access
            assert not sdk.calls
            with monkeypatch.context() as patch:
                patch.setattr(
                    "trade_plan_monitor.web.monitor_composition.load_application_config",
                    lambda _: pytest.fail("a local commit must not read the config file"),
                )
                access.ensure_local_current()
                with pytest.raises(ResearchMarketError, match="TUSHARE_NOT_CONFIGURED"):
                    access.ensure_current()
            assert not sdk.calls
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_generation_change_revokes_a_previously_obtained_access(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            access = composition.research_market_access
            sdk.calls.clear()
            with monkeypatch.context() as patch:
                patch.setattr(composition, "_runtime", composition._runtime_factory())
                with pytest.raises(ResearchMarketError):
                    await access.fetch("600000.SH")
                with pytest.raises(ResearchMarketError):
                    access.ensure_local_current()
                assert not sdk.calls
                await composition._runtime.stop()
        finally:
            await composition.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize("change", ("remove_semantic", "change_config", "disable_research"))
def test_change_during_provider_request_revokes_publication(tmp_path, monkeypatch, change):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            access = composition.research_market_access
            state = composition._runtime._liveness_owner
            calendar = sdk._calendar

            def change_after_io(kwargs):
                rows = calendar(kwargs)
                if change == "remove_semantic":
                    (tmp_path / "data/live-certification/stock-semantic.json").write_text("{}")
                elif change == "disable_research":
                    config = tmp_path / "config/app.yaml"
                    config.write_text(config.read_text().replace("enabled: true", "enabled: false"))
                else:
                    (tmp_path / "config/app.yaml").write_text("{}")
                return rows

            monkeypatch.setattr(sdk, "_calendar", change_after_io)
            sdk.calls.clear()
            with pytest.raises(ResearchMarketError):
                await access.fetch("600000.SH")
            assert [name for name, _ in sdk.calls] == ["trade_cal"]
            if change == "disable_research":
                assert not state._process_baseline.revoked.is_set()
                assert state.configuration_is_current()
            else:
                assert state._process_baseline.revoked.is_set()
                with pytest.raises(ResearchMarketError):
                    access.ensure_current()
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_missing_official_close_stops_before_factor_fetch(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            daily = sdk._stock_daily
            monkeypatch.setattr(sdk, "_stock_daily", lambda kwargs: daily(kwargs).iloc[:-1])
            sdk.calls.clear()
            with pytest.raises(ResearchMarketError, match="OFFICIAL_CLOSE_UNAVAILABLE"):
                await composition.research_market_access.fetch("600000.SH")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily"]
            assert sdk.calls[0][1]["exchange"] == "SSE"
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_plan_calendar_without_pipeline_keeps_original_permission_boundary(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch, enabled=False)
        try:
            await composition._runtime.start()
            state = composition._runtime._liveness_owner
            state._pipeline = None
            state._request_controller._blocked_operations.add(TushareOperation.DAILY_BARS)
            sdk.calls.clear()
            end = NOW.date()
            batch = await composition.load_plan_calendar("SZSE", end - timedelta(days=9), end)
            assert len(batch.rows) == 10
            assert batch.current()
            assert [name for name, _ in sdk.calls] == ["trade_cal"]
        finally:
            await composition.stop()

    asyncio.run(scenario())
