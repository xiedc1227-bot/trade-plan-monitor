"""Admit only the separated exchange-opening evidence from recorded provider shapes."""

import asyncio
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest

from trade_plan_monitor.decision.unified_lifecycle import _signal_occurrence_id
from trade_plan_monitor.market_data.aggregation import (
    aggregate_five_minute_bar,
    aggregate_provisional_daily_bar,
)
from trade_plan_monitor.market_data.historical_provider import HistoricalOpeningSpecial
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.market_data.sessions import SHANGHAI, SourceTimeLabel, expected_minute_ends
from trade_plan_monitor.market_data.tushare import TushareMarketDataProvider, TushareProviderError
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline
from trade_plan_monitor.runtime.request_control import (
    RequestControlError,
    RequestControlErrorCode,
    TushareOperation,
)

DAY = date(2026, 10, 9)
SYMBOL = "000833.SZ"


def at(hour, minute, second=0):
    return datetime.combine(DAY, time(hour, minute, second), SHANGHAI)


def raw(minute=30, **changes):
    return {
        "ts_code": SYMBOL, "time": f"{DAY} 09:{minute}:00", "freq": "1MIN",
        "open": "19.20", "high": "19.20", "low": "19.20", "close": "19.20",
        "vol": 1000, "amount": "19200", **changes,
    }


def provider(rows, *, label=SourceTimeLabel.END, received=None, calendar=True):
    calls = []

    def fetch(**kwargs):
        calls.append(kwargs)
        return pd.DataFrame(rows)

    value = TushareMarketDataProvider(
        SimpleNamespace(rt_min_daily=fetch),
        now=lambda: received or at(9, 31, 12),
        is_open_on=lambda _day: calendar,
        source_time_label=label,
    )
    return value, calls


def test_explicit_opening_snapshot_is_not_the_first_minute_or_tradable_quote():
    value, calls = provider([
        raw(), raw(31, open="19.21", high="19.50", low="19.21", close="19.50"),
    ])
    proof = value.official_session_open(SYMBOL, DAY)
    assert proof is not None
    assert (proof.symbol, proof.trade_date, proof.price_fen) == (SYMBOL, DAY, 1920)
    assert (proof.observed_at, proof.available_at) == (at(9, 30), at(9, 31, 12))
    assert proof.source == "TUSHARE_OPENING_SNAPSHOT"
    assert len(calls) == 1
    minutes = value.current_day_minutes(SYMBOL)
    assert len(minutes) == 1 and minutes[0].close_fen == 1950


def test_multi_price_opening_row_reconciles_daily_totals_outside_business_minutes():
    opening = raw(open="19.17", high="19.18", low="19.12", close="19.14",
                  vol=900, amount="17248.5")
    ends = expected_minute_ends(DAY, is_open=True)
    rows = [opening, *(raw(time=t.strftime("%Y-%m-%d %H:%M:%S")) for t in ends)]
    daily = dict(ts_code=SYMBOL, trade_date=DAY.strftime("%Y%m%d"), open="19.17",
                 high="19.20", low="19.12", close="19.20", vol="2409", amount="4625.2485")
    source = TushareMarketDataProvider(
        SimpleNamespace(rt_min_daily=lambda **kw: pd.DataFrame(rows),
                        daily=lambda **kw: pd.DataFrame([daily])),
        now=lambda: at(15, 20),
        is_open_on=lambda day: day == DAY,
        source_time_label=SourceTimeLabel.END,
    )

    assert source.official_session_open(SYMBOL, DAY) is None
    minutes = tuple(source.current_day_minutes(SYMBOL))
    assert len(minutes) == 240 and tuple(m.bar_end for m in minutes) == ends
    buckets = []
    for i in range(0, len(minutes), 5):
        bucket = aggregate_five_minute_bar(
            minutes[i:i + 5], bucket_end=ends[i + 4], is_open=True,
        )
        assert bucket is not None
        buckets.append(bucket)
    provisional = aggregate_provisional_daily_bar(
        current_day_minutes=minutes, source_as_of=at(15, 0),
    )
    official, = source.daily_bars(SYMBOL, DAY, DAY)
    assert provisional is not None and not provisional.is_official and official.is_official
    assert provisional.open_fen == buckets[0].open_fen == 1920
    assert official.open_fen == 1917
    assert sum(b.volume_shares for b in buckets) == provisional.volume_shares == 240_000
    assert sum(b.amount_yuan for b in buckets) == provisional.amount_yuan == 4_608_000
    assert official.volume_shares - provisional.volume_shares == opening["vol"]
    assert official.amount_yuan - provisional.amount_yuan == Decimal(opening["amount"])


@pytest.mark.parametrize("rows", [
    [raw(31)],
    [raw(vol=0), raw(31)],
    [raw(high="19.22"), raw(31)],
])
def test_ordinary_or_uncertified_minutes_cannot_supply_the_official_open(rows):
    value, _ = provider(rows)
    assert value.official_session_open(SYMBOL, DAY) is None


@pytest.mark.parametrize(("label", "received", "calendar"), [
    (SourceTimeLabel.START, None, True),
    (SourceTimeLabel.UNVERIFIED, None, True),
    (SourceTimeLabel.END, at(9, 29), True),
    (SourceTimeLabel.END, None, None),
])
def test_open_only_has_authority_under_end_profile_and_known_open_session(
    label, received, calendar,
):
    value, calls = provider([raw()], label=label, received=received, calendar=calendar)
    assert value.official_session_open(SYMBOL, DAY) is None
    assert calls == []


@pytest.mark.parametrize("rows", [
    [raw(), raw()],
    [raw(ts_code="000832.SZ")],
    [raw(time="2026-10-08 09:30:00")],
    [raw(freq="5MIN")],
])
def test_invalid_open_snapshot_response_rejects(rows):
    value, _ = provider(rows)
    with pytest.raises(TushareProviderError, match="INVALID_RESPONSE"):
        value.official_session_open(SYMBOL, DAY)


def test_historical_open_requires_independent_agreement_and_uses_only_the_opening_timestamp():
    from trade_plan_monitor.market_data.opening import frozen_session_open

    price = dict(symbol=SYMBOL, open_fen=1920, high_fen=1920, low_fen=1920, close_fen=1920,
                 volume_shares=1000, amount_yuan=Decimal(19200))
    special = HistoricalOpeningSpecial(**price, source_time=at(9, 30))
    daily = DailyBar(**{**price, "high_fen": 1940, "close_fen": 1940},
                     trade_date=DAY, received_at=at(15, 20), is_official=True)
    proof = frozen_session_open(special, (daily,))
    assert proof is not None and proof.price_fen == 1920
    assert proof.available_at == special.source_time + timedelta(seconds=12)
    assert proof.source == "FROZEN_TUSHARE_OPENING_SNAPSHOT"
    assert frozen_session_open(None, (daily,)) is None
    assert frozen_session_open(special, ()) is None
    assert frozen_session_open(special, (daily.model_copy(update={"is_official": False}),)) is None
    corrected = daily.model_copy(update={"open_fen": 1921})
    assert frozen_session_open(special, (daily, corrected)) is None


def test_production_requests_only_the_due_A1_open_and_reuses_first_receipt():
    class Controller:
        denied = False

        def __init__(self):
            self.operation_calls = []

        async def execute(self, operation, fetch, *, work_key, priority):
            self.operation_calls.append(operation)
            assert DAY.isoformat() in work_key
            if self.denied:
                raise RequestControlError(
                    RequestControlErrorCode.BLOCKED_PERMISSION, operation, attempts=0,
                )
            return fetch()

    first_rule = SimpleNamespace(rule_id="A1", side="BUY", execution_open_max_fen=1920)
    plan = SimpleNamespace(plan_id="reviewed", symbol=SYMBOL, ordinary_rules=(first_rule,))
    signal = {"kind": "SIGNAL", "payload": {
        "execution_date": DAY.isoformat(), "plan_version_id": "active", "state": "CONFIRMED",
    }}
    work = SimpleNamespace(daily=SimpleNamespace(get=lambda _identity: signal))
    active = SimpleNamespace(plan_version_id="active")
    controller = Controller()
    receiver = SimpleNamespace(_controller=controller)
    adapter, provider_calls = provider([raw()])

    def request(now, head=None, suspended=()):
        return ProductionMonitorPipeline._execution_opening_request(
            work, plan, now, active, head, (DAY,), suspended,
        )

    async def prepare(now, head=None, suspended=()):
        return await ProductionMonitorPipeline._prepare_execution_opening(
            receiver, adapter, SYMBOL, now, request(now, head, suspended), "",
        )

    async def scenario():
        for now in (at(9, 29), at(11, 30), at(12, 30), at(15, 0)):
            assert await prepare(now) is None
        assert await prepare(at(9, 35), suspended=(DAY,)) is None
        first_rule.execution_open_max_fen = None
        assert await prepare(at(9, 35)) is None
        first_rule.execution_open_max_fen = 1920
        assert controller.operation_calls == provider_calls == []

        receipt = await prepare(at(9, 35))
        assert receipt is not None and receipt.price_fen == 1920
        assert len(provider_calls) == 1
        assert controller.operation_calls == [TushareOperation.CURRENT_DAY_MINUTES]

        controller.denied = True
        head = {"payload": {"plan_version_id": "active",
                            "session_open": receipt.model_dump(mode="json")}}
        assert await prepare(at(13, 5), head) == receipt
        assert len(controller.operation_calls) == 1
        assert await prepare(at(13, 5)) is None
        assert len(controller.operation_calls) == 2
        assert len(provider_calls) == 1

    asyncio.run(scenario())


def _capped_opening_fixture(monkeypatch, *, capped=True, half_position=True):
    from trade_plan_monitor.runtime import production

    monkeypatch.setattr(production, "capped_pullback", lambda _plan: capped)
    a1 = SimpleNamespace(rule_id="A1", side="BUY", execution_open_max_fen=1920)
    a2 = SimpleNamespace(rule_id="A2", side="BUY", execution_open_max_fen=1920)
    rules = (a2,) if half_position else (a1, a2)
    plan = SimpleNamespace(plan_id="reviewed", symbol=SYMBOL, ordinary_rules=rules)
    rows = {}
    work = SimpleNamespace(daily=SimpleNamespace(get=rows.get))

    def store(rule, identity_version, *, version, state="CONFIRMED", kind="SIGNAL"):
        rows[_signal_occurrence_id(plan, rule, identity_version)] = {
            "kind": kind,
            "payload": {
                "execution_date": DAY.isoformat(), "plan_version_id": version,
                "state": state,
            },
        }

    def request(active="v14", head=None):
        return ProductionMonitorPipeline._execution_opening_request(
            work, plan, at(9, 35), SimpleNamespace(plan_version_id=active), head,
            (DAY,), (),
        )

    return SimpleNamespace(a1=a1, a2=a2, rows=rows, store=store, request=request)


def test_capped_half_position_A2_requests_open_under_current_version(monkeypatch):
    case = _capped_opening_fixture(monkeypatch)
    case.store(case.a2, "v14", version="v14")

    assert case.request() == (DAY, None)
    receipt = {"symbol": SYMBOL}
    head = {"payload": {"plan_version_id": "v14", "session_open": receipt}}
    assert case.request(head=head) == (DAY, receipt)
    stale = {"payload": {"plan_version_id": "v13", "session_open": receipt}}
    assert case.request(head=stale) == (DAY, None)


def test_capped_second_rule_A2_open_is_found_beyond_the_first_rule(monkeypatch):
    case = _capped_opening_fixture(monkeypatch, half_position=False)
    case.store(case.a1, "v14", version="v14", state="SIMULATED")
    case.store(case.a2, "v14", version="v14", state="READY")

    assert case.request() == (DAY, None)


def test_capped_A2_open_rejects_signals_outside_the_current_version(monkeypatch):
    case = _capped_opening_fixture(monkeypatch)
    # The earlier version's occurrence does not authorize the active version.
    case.store(case.a2, "v13", version="v13")
    assert case.request() is None
    # A row under the current identity but frozen for another version is ignored.
    case.store(case.a2, "v14", version="v13")
    assert case.request() is None
    # The unversioned identity is not consulted for the capped profile.
    case.rows.clear()
    case.store(case.a2, None, version="v14")
    assert case.request() is None
    case.rows.clear()
    for state in ("INVALIDATED", "SIMULATED", "EXPIRED"):
        case.store(case.a2, "v14", version="v14", state=state)
        assert case.request() is None
    case.store(case.a2, "v14", version="v14", kind="BUY_SUSPENSION")
    assert case.request() is None


def test_non_capped_profile_keeps_unversioned_first_rule_lookup(monkeypatch):
    case = _capped_opening_fixture(monkeypatch, capped=False, half_position=False)
    case.store(case.a2, "v14", version="v14")
    case.store(case.a1, "v14", version="v14")
    assert case.request() is None
    case.store(case.a1, None, version="v14")
    assert case.request() == (DAY, None)
