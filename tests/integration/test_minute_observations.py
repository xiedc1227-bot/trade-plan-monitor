"""One-minute observations use the real scheduler, local SQLite and the offline SDK."""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from tests.integration import test_daily_plan_chain as fixture
from tests.integration.test_p0_trade_monitoring import deliver
from tests.integration.test_unified_runtime import (
    _real_pipeline_for_expired_risk_test,
    current_plan,
)

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.models import MinuteBar
from trade_plan_monitor.runtime.daily_service import daily_delivery_allowed
from trade_plan_monitor.runtime.scheduler import DeadlineKind, MarketDeadline
from trade_plan_monitor.state.models import AlertEvent

chain = fixture.chain


def observation(rule_id, field="CLOSE", operator="GTE", price_fen=6405):
    return {
        "kind": "RISK_ALERT", "rule_id": rule_id,
        "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 1},
        "condition": {"type": "MINUTE_PRICE_THRESHOLD", "timeframe_minutes": 1,
                      "field": field, "operator": operator, "price_fen": price_fen},
    }


def activate(chain, *rules):
    raw = current_plan(mixed=False).model_dump(mode="json")
    raw.update(ordinary_rules=[], alert_rules=list(rules))
    chain.plan = UnifiedTradePlan.model_validate(raw)
    chain.activate(version=2, activation_revision=1)
    chain.now = datetime(2026, 9, 22, 10, 1, 12, tzinfo=fixture.SH)


def events(chain):
    with chain.plans._unit_of_work() as work:
        ids = work.daily.session.scalars(select(AlertEvent.id).order_by(AlertEvent.sequence))
        return [work.alerts.get(UUID(key)) for key in ids]


async def tick(chain, pipeline, sdk, minute):
    chain.now = sdk.clock.current = chain.now.replace(minute=minute)
    return await pipeline.run_deadline(MarketDeadline(
        kind=DeadlineKind.REALTIME_MINUTE, trade_date=chain.now.date(),
        due_at=chain.now, bar_end=chain.now.replace(second=0),
    ))


def test_transient_minute_cross_and_bucket_end_are_distinct_observations(
    chain, tmp_path, monkeypatch,
):
    activate(chain, observation("transient"), observation("boundary", "LOW", "LTE", 6380))
    pipeline, controller, sdk = _real_pipeline_for_expired_risk_test(chain, tmp_path, monkeypatch)
    original = sdk._stock_minutes
    published = []
    pipeline.daily_evaluations._publish = published.append

    def prices(name, kwargs):
        frame = original(name, kwargs)
        frame["close"] = "64.00"
        frame.loc[frame.time.str.endswith("10:01:00"), "close"] = "64.05"
        frame.loc[frame.time.str.endswith("10:04:00"), "low"] = "63.80"
        return frame

    monkeypatch.setattr(sdk, "_stock_minutes", prices)

    async def scenario():
        try:
            assert pipeline.active_symbols() == (fixture.SYMBOL,)
            assert await tick(chain, pipeline, sdk, 1) == ()
            assert events(chain) == []
            assert await tick(chain, pipeline, sdk, 2) == ()
            event, = events(chain)
            assert (event.signal_type, event.alert_kind, event.rule_id, event.quantity) == (
                "REMINDER", "RISK_ALERT", "transient", None,
            )
            assert event.evidence == ({
                **observation("transient")["condition"], "observed_fen": 6405,
                "bar_end": chain.now.replace(second=0).isoformat(),
                "received_at": chain.now.isoformat(), "delay_seconds": 12,
            },)
            await deliver(chain, str(event.event_id))
            for minute in (2, 3, 4, 5):
                assert await tick(chain, pipeline, sdk, minute) == ()
            assert len(published) == 2
            assert [e.rule_id for e in events(chain)] == ["transient", "boundary"]
            with chain.plans._unit_of_work() as work:
                assert daily_delivery_allowed(work.daily.session, event, chain.now)
                assert not daily_delivery_allowed(
                    work.daily.session, event, event.evaluated_at + timedelta(minutes=5)
                )
                assert work.daily.get("evaluation-head-" + fixture.SYMBOL) is None
                assert work.daily.get("simulation-position-" + fixture.SYMBOL) is None
                assert not work.daily.list(symbol=fixture.SYMBOL, kind="SIGNAL")
            assert not any(name in {"daily", "adj_factor"} for name, _ in sdk.calls)
        finally:
            await controller.aclose()

    asyncio.run(scenario())


def test_sustained_threshold_rearms_daily_and_rechecks_price_revision(
    chain, tmp_path, monkeypatch,
):
    activate(chain, observation("ceiling", "HIGH", "GTE", 6410))
    pipeline, controller, sdk = _real_pipeline_for_expired_risk_test(chain, tmp_path, monkeypatch)

    async def scenario():
        try:
            await tick(chain, pipeline, sdk, 2)
            await tick(chain, pipeline, sdk, 3)
            first, = events(chain)
            assert first.evidence[0]["observed_fen"] == 6410
            target = first.evaluated_at.replace(second=0)
            with chain.plans._unit_of_work() as work:
                assert daily_delivery_allowed(work.daily.session, first, chain.now)
                bar, = work.history.list_minutes(fixture.SYMBOL, start=target, end=target)
                work.history.upsert_minutes((
                    bar.model_copy(update={"high_fen": 6408, "received_at": chain.now}),
                ))
                work.commit()
            with chain.plans._unit_of_work() as work:
                assert not daily_delivery_allowed(work.daily.session, first, chain.now)
        finally:
            await controller.aclose()

    asyncio.run(scenario())
    pipeline, controller, sdk = _real_pipeline_for_expired_risk_test(chain, tmp_path, monkeypatch)

    async def restart():
        try:
            await tick(chain, pipeline, sdk, 4)
            assert len(events(chain)) == 1
            chain.now += timedelta(days=1)
            await tick(chain, pipeline, sdk, 2)
            first, second = events(chain)
            assert [first.trading_date, second.trading_date] == [fixture.TUESDAY, fixture.WEDNESDAY]
            assert first.cause_id != second.cause_id
            with chain.plans._unit_of_work() as work:
                assert daily_delivery_allowed(work.daily.session, second, chain.now)
            chain.activate(version=3, activation_revision=2)
            with chain.plans._unit_of_work() as work:
                assert not daily_delivery_allowed(work.daily.session, second, chain.now)
            await tick(chain, pipeline, sdk, 3)
            assert [e.plan_version for e in events(chain)] == [2, 2, 3]
        finally:
            await controller.aclose()

    asyncio.run(restart())


def test_missing_current_minute_cannot_reuse_a_persisted_hit(chain, tmp_path, monkeypatch):
    activate(chain, observation("floor", "LOW", "LTE", 6390))
    pipeline, controller, sdk = _real_pipeline_for_expired_risk_test(chain, tmp_path, monkeypatch)
    original = sdk._stock_minutes

    def missing(name, kwargs):
        frame = original(name, kwargs)
        return frame.iloc[:0] if name == "rt_min" else frame

    monkeypatch.setattr(sdk, "_stock_minutes", missing)
    target = chain.now.replace(minute=2, second=0)
    bar = MinuteBar(
        symbol=fixture.SYMBOL, bar_end=target, received_at=target + timedelta(seconds=2),
        open_fen=6400, high_fen=6410, low_fen=6390, close_fen=6405,
        volume_shares=100, amount_yuan=Decimal("6400"),
    )
    with chain.plans._unit_of_work() as work:
        work.history.upsert_minutes((bar,))
        work.commit()

    async def scenario():
        try:
            assert await tick(chain, pipeline, sdk, 2) == ()
            assert any(name == "rt_min" for name, _ in sdk.calls)
            assert events(chain) == []
        finally:
            await controller.aclose()

    asyncio.run(scenario())


def test_five_minute_evaluation_has_its_own_authority(chain, tmp_path, monkeypatch):
    activate(chain, observation("one-minute"), {
        "kind": "RISK_ALERT", "rule_id": "five-minute",
        "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        "condition": {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 6500},
    })
    pipeline, controller, sdk = _real_pipeline_for_expired_risk_test(chain, tmp_path, monkeypatch)

    async def scenario():
        try:
            for minute in range(1, 6):
                await tick(chain, pipeline, sdk, minute)
            one, five = events(chain)
            assert (one.rule_id, five.rule_id) == ("one-minute", "five-minute")
            with chain.plans._unit_of_work() as work:
                head = work.daily.get("evaluation-head-" + fixture.SYMBOL)["payload"]
                assert [alert["rule_id"] for alert in head["alerts"]] == ["five-minute"]
                assert daily_delivery_allowed(work.daily.session, one, chain.now)
                assert daily_delivery_allowed(work.daily.session, five, chain.now)
        finally:
            await controller.aclose()

    asyncio.run(scenario())
