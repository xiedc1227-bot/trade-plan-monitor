"""Exercise the production generation with the same offline SDK as calendar acceptance."""

import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from test_live_pipeline_acceptance import NOW
from test_production_certification_gate import _composition

from trade_plan_monitor.market_data.tushare import (
    TushareErrorCode,
    TushareMarketDataProvider,
    TushareProviderError,
)
from trade_plan_monitor.market_data.verified_history import (
    ResearchMarketError,
    rebuild_verified_history,
)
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


SUSPEND_COLUMNS = ["ts_code", "trade_date", "suspend_timing", "suspend_type"]


def drop_history_bar(sdk, monkeypatch, *, after=None):
    """Remove the fifth-last official daily row; adj_factor mirrors the same rows."""
    daily = sdk._stock_daily
    missing = []

    def gap(kwargs):
        frame = daily(kwargs)
        missing.append(frame.iloc[-5]["trade_date"])
        if after is not None:
            after()
        return frame.drop(frame.index[-5]).reset_index(drop=True)

    monkeypatch.setattr(sdk, "_stock_daily", gap)
    return missing


def offline_suspend_d(sdk, monkeypatch, rows=None, error=None):
    def suspend_d(**kwargs):
        sdk.calls.append(("suspend_d", dict(kwargs)))
        if error is not None:
            raise error
        return pd.DataFrame(rows(kwargs) if rows else [], columns=SUSPEND_COLUMNS)

    monkeypatch.setattr(sdk, "suspend_d", suspend_d)


def iso(stamp):
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"


def test_no_plan_gap_is_explained_by_official_full_session_suspension(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            state = composition._runtime._liveness_owner
            state._pipeline = None
            assert not await state.load_active_symbols()
            missing = drop_history_bar(sdk, monkeypatch)
            offline_suspend_d(sdk, monkeypatch, lambda kwargs: [{
                "ts_code": kwargs["ts_code"], "trade_date": missing[0],
                "suspend_timing": None, "suspend_type": "S",
            }])
            controller = state._request_controller
            priorities = []
            execute = controller.execute

            async def record(_self, operation, call, **kw):
                priorities.append((operation, kw["priority"]))
                return await execute(operation, call, **kw)

            monkeypatch.setattr(type(controller), "execute", record)
            sdk.calls.clear()
            payload = await composition.research_market_access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == [
                "trade_cal", "daily", "suspend_d", "adj_factor",
            ]
            query = sdk.calls[2][1]
            assert query["ts_code"] == "001234.SZ"
            assert query["start_date"] == query["end_date"] == missing[0]
            assert query["suspend_type"] == "S"
            # The proof request shares the daily-bar grant, queue and rate limit.
            assert priorities == [
                (TushareOperation.TRADING_CALENDAR, RequestPriority.BACKGROUND),
                (TushareOperation.DAILY_BARS, RequestPriority.BACKGROUND),
                (TushareOperation.DAILY_BARS, RequestPriority.BACKGROUND),
                (TushareOperation.DAILY_BARS, RequestPriority.BACKGROUND),
            ]
            day = iso(missing[0])
            assert payload["suspendedDates"] == [day]
            assert payload["providerSuspendedDates"] == [day]
            assert payload["series"]["suspended_dates"] == [day]
            assert day not in {bar["trade_date"] for bar in payload["raw"]}
            assert payload["adjustmentAsOf"] == "2026-09-07"
            assert not controller.is_permission_blocked(TushareOperation.DAILY_BARS)
        finally:
            await composition.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize("proof", ("empty", "intraday", "mixed"))
def test_no_plan_gap_without_full_session_proof_stays_unverified(
    tmp_path, monkeypatch, proof,
):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            composition._runtime._liveness_owner._pipeline = None
            missing = drop_history_bar(sdk, monkeypatch)

            def rows(kwargs):
                full = {"ts_code": kwargs["ts_code"], "trade_date": missing[0],
                        "suspend_timing": None, "suspend_type": "S"}
                partial = {**full, "suspend_timing": "09:30-10:30"}
                return {"empty": [], "intraday": [partial], "mixed": [full, partial]}[proof]

            offline_suspend_d(sdk, monkeypatch, rows)
            sdk.calls.clear()
            with pytest.raises(
                ResearchMarketError, match="DAILY_SESSION_OR_SUSPENSION_UNVERIFIED",
            ):
                await composition.research_market_access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily", "suspend_d"]
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_suspension_permission_denial_fails_closed_without_blocking_daily_bars(
    tmp_path, monkeypatch,
):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            state = composition._runtime._liveness_owner
            state._pipeline = None
            drop_history_bar(sdk, monkeypatch)
            offline_suspend_d(
                sdk, monkeypatch,
                error=TushareProviderError(TushareErrorCode.BLOCKED_PERMISSION, "suspend_d"),
            )
            sdk.calls.clear()
            with pytest.raises(ResearchMarketError, match="SUSPENSION_PROOF_BLOCKED_PERMISSION"):
                await composition.research_market_access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily", "suspend_d"]
            controller = state._request_controller
            assert not controller.is_permission_blocked(TushareOperation.DAILY_BARS)
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_blocked_daily_bars_grant_prevents_suspension_request(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            state = composition._runtime._liveness_owner
            state._pipeline = None
            controller = state._request_controller
            drop_history_bar(
                sdk, monkeypatch,
                after=lambda: controller._blocked_operations.add(TushareOperation.DAILY_BARS),
            )
            offline_suspend_d(sdk, monkeypatch, lambda _: pytest.fail("suspend_d must not run"))
            sdk.calls.clear()
            with pytest.raises(ResearchMarketError) as caught:
                await composition.research_market_access.fetch("001234.SZ")
            assert "BLOCKED_PERMISSION" in caught.value.code
            assert caught.value.code != "SUSPENSION_PROOF_BLOCKED_PERMISSION"
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily"]
        finally:
            await composition.stop()

    asyncio.run(scenario())


def duplicate_factors(sdk, monkeypatch, extra, *, drop_target=False):
    """Repeat the target date's adj_factor row with the given textual forms."""

    def factors(**kwargs):
        sdk.calls.append(("adj_factor", dict(kwargs)))
        rows = sdk._stock_daily(kwargs)
        frame = pd.DataFrame({
            "ts_code": rows["ts_code"], "trade_date": rows["trade_date"], "adj_factor": "1.2",
        })
        repeats = pd.DataFrame([
            {**frame.iloc[-1].to_dict(), "adj_factor": text} for text in extra
        ])
        if drop_target:
            frame, repeats = frame.iloc[:-1], repeats.assign(
                trade_date=frame.iloc[-2]["trade_date"],
            )
        return pd.concat([frame, repeats], ignore_index=True)

    monkeypatch.setattr(sdk, "adj_factor", factors)


def test_research_collapses_same_value_duplicate_factors_with_evidence(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            duplicate_factors(sdk, monkeypatch, ["1.20", "1.2", "01.2"])
            sdk.calls.clear()
            payload = await composition.research_market_access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
            # Sorted with repeats kept; representative is Decimal("01.2") without rounding.
            assert payload["factorDuplicateEvidence"] == {
                "2026-09-07": ["01.2", "1.2", "1.2", "1.20"],
            }
            assert payload["factors"]["2026-09-07"] == "1.2"
            assert payload["quoteBasisFactor"] == "1.2"
            assert len(payload["series"]["bars"]) == 500
            assert payload["series"]["bars"][-1]["close"] == "6405"
            # Replay from the frozen evidence reproduces the same verified history.
            assert rebuild_verified_history(payload) == payload
        finally:
            await composition.stop()

    asyncio.run(scenario())


def test_research_without_duplicates_omits_duplicate_evidence(tmp_path, monkeypatch):
    async def scenario():
        composition, _, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            payload = await composition.research_market_access.fetch("001234.SZ")
            assert "factorDuplicateEvidence" not in payload
        finally:
            await composition.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("extra", "drop_target"),
    [(["1.3"], False), (["1.20", "1.21"], False), (["0"], False), (["NaN"], False),
     (["1.20"], True)],
    ids=["conflict", "later-conflict", "zero", "nan", "missing-anchor"],
)
def test_research_rejects_conflicting_invalid_or_unanchored_factors(
    tmp_path, monkeypatch, extra, drop_target,
):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            duplicate_factors(sdk, monkeypatch, extra, drop_target=drop_target)
            sdk.calls.clear()
            with pytest.raises((ResearchMarketError, TushareProviderError)) as caught:
                await composition.research_market_access.fetch("001234.SZ")
            if drop_target:
                assert caught.value.code == "PRICE_BASIS_UNVERIFIED"
                assert [name for name, _ in sdk.calls] == ["trade_cal", "daily", "adj_factor"]
            else:
                # Invalid responses keep the controller's existing retry handling.
                names = [name for name, _ in sdk.calls]
                assert names[:3] == ["trade_cal", "daily", "adj_factor"]
                assert set(names[2:]) == {"adj_factor"}
        finally:
            await composition.stop()

    asyncio.run(scenario())


_SH = ZoneInfo("Asia/Shanghai")
_RECEIVED = datetime(2026, 9, 7, 16, tzinfo=_SH)
_DAY = date(2026, 9, 7)


class _FactorClient:
    def __init__(self, rows):
        self.rows = rows
        self.calls = 0

    def adj_factor(self, **kwargs):
        self.calls += 1
        return pd.DataFrame(self.rows, columns=["ts_code", "trade_date", "adj_factor"])


def _provider(rows):
    observed = []
    client = _FactorClient(rows)
    provider = TushareMarketDataProvider(
        client, now=lambda: _RECEIVED, is_open_on=lambda _: True,
        adjustment_observer=lambda *args: observed.append(args),
    )
    return provider, client, observed


_SAME = [("600000.SH", "20260907", value) for value in ("1.2", "1.20", "1.2")]
_REVERSED = [("600000.SH", "20260907", value) for value in ("1.20", "1.2", "01.2")]


def test_research_method_collapses_and_keeps_observer_receipt_and_single_request():
    provider, client, observed = _provider(_REVERSED)
    factors, received, duplicates = provider.research_adjustment_factors(
        "600000.SH", _DAY, _DAY,
    )
    assert factors == {_DAY: Decimal("1.2")} and received == _RECEIVED
    assert str(factors[_DAY]) == "1.2"
    assert duplicates == {_DAY: ["01.2", "1.2", "1.20"]}
    assert client.calls == 1
    assert observed == [("600000.SH", _DAY, _DAY, {_DAY: Decimal("1.2")}, _RECEIVED)]


def test_research_collapse_is_independent_of_row_order():
    results = [
        _provider(rows)[0].research_adjustment_factors("600000.SH", _DAY, _DAY)[::2]
        for rows in (_REVERSED, _REVERSED[::-1])
    ]
    assert results[0] == results[1]
    assert str(results[0][0][_DAY]) == str(results[1][0][_DAY]) == "1.2"



@pytest.mark.parametrize(
    "rows",
    [
        _SAME,
        _SAME[:2],
        [*_SAME[:1], ("600000.SH", "20260907", "1.3")],
    ],
    ids=["triple", "pair", "conflict"],
)
def test_strict_daily_adjustment_factors_still_rejects_any_duplicate(rows):
    provider, client, observed = _provider(rows)
    with pytest.raises(TushareProviderError) as caught:
        provider.daily_adjustment_factors("600000.SH", _DAY, _DAY)
    assert caught.value.code is TushareErrorCode.INVALID_RESPONSE
    assert client.calls == 1 and not observed


@pytest.mark.parametrize(
    "rows",
    [
        [*_SAME[:1], ("600000.SH", "20260907", "1.3")],
        [*_SAME, ("600000.SH", "20260907", "1.21")],
        [*_SAME[:1], ("600000.SH", "20260907", "0")],
        [*_SAME[:1], ("600000.SH", "20260907", "NaN")],
        [*_SAME[:1], ("600000.SH", "20260907", "-1.2")],
        [*_SAME[:1], ("600000.SH", "20260907", "abc")],
        [*_SAME[:1], ("600001.SH", "20260907", "1.2")],
        [*_SAME[:1], ("600000.SH", "20260908", "1.2")],
        [*_SAME[:1], ("600000.SH", "2026-09-07", "1.2")],
    ],
    ids=["conflict", "late-conflict", "zero", "nan", "negative", "text", "stock", "date",
         "bad-date"],
)
def test_research_method_rejects_conflicts_and_invalid_rows(rows):
    provider, client, observed = _provider(rows)
    with pytest.raises(TushareProviderError) as caught:
        provider.research_adjustment_factors("600000.SH", _DAY, _DAY)
    assert caught.value.code is TushareErrorCode.INVALID_RESPONSE
    assert client.calls == 1 and not observed


def test_missing_target_close_never_requests_suspension_proof(tmp_path, monkeypatch):
    async def scenario():
        composition, sdk, _ = research_composition(tmp_path, monkeypatch)
        try:
            await composition._runtime.start()
            composition._runtime._liveness_owner._pipeline = None
            daily = sdk._stock_daily
            monkeypatch.setattr(
                sdk, "_stock_daily",
                lambda kwargs: daily(kwargs).pipe(lambda f: f.drop(f.index[[-5, -1]])),
            )
            offline_suspend_d(sdk, monkeypatch, lambda _: pytest.fail("suspend_d must not run"))
            sdk.calls.clear()
            with pytest.raises(ResearchMarketError, match="OFFICIAL_CLOSE_UNAVAILABLE"):
                await composition.research_market_access.fetch("001234.SZ")
            assert [name for name, _ in sdk.calls] == ["trade_cal", "daily"]
        finally:
            await composition.stop()

    asyncio.run(scenario())
