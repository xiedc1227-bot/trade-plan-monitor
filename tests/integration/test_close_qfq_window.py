"""Production daily preparation with a synthetic calendar, plan and in-memory stock SDK."""

import asyncio
from contextlib import nullcontext
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pandas as pd
import pytest
from tests.unit.test_official_close_extraction import SOURCE, candidate, simulate
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.market_data.tushare import TushareMarketDataProvider
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.production import ProductionMonitorPipeline
from trade_plan_monitor.state.daily_accounting import DailyAccounting

NOW = datetime(2026, 12, 17, 15, 20, tzinfo=SHANGHAI)
TARGET = NOW.date()


def _calendar(exchange):
    previous = TARGET - timedelta(days=751)
    for offset in range(-750, 33):
        day = TARGET + timedelta(days=offset)
        opened = day.weekday() < 5
        yield TradingDay(exchange=exchange, cal_date=day, is_open=opened,
                         previous_trade_date=previous)
        if opened:
            previous = day


class StockSDK:
    """Return only requested rows, so old conflicts disappear only for a narrower request."""

    def __init__(self, sessions):
        self.sessions = sessions
        self.requests = []
        self.conflict = None
        self.missing_bar = None
        self.missing_factor = None

    def _dates(self, operation, start, end):
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        self.requests.append((operation, first, last))
        return [d for d in self.sessions if first <= d <= last]

    def daily(self, *, ts_code, start_date, end_date, **_):
        return pd.DataFrame([
            dict(ts_code=ts_code, trade_date=d.strftime("%Y%m%d"), open=15, high=16,
                 low=14, close=16 if d == TARGET else 15, vol=1500 if d == TARGET else 1000,
                 amount=500)
            for d in self._dates("daily", start_date, end_date) if d != self.missing_bar
        ])

    def adj_factor(self, *, ts_code, start_date, end_date, **_):
        days = self._dates("adj_factor", start_date, end_date)
        rows = [dict(ts_code=ts_code, trade_date=d.strftime("%Y%m%d"), adj_factor="2.095")
                for d in days if d != self.missing_factor]
        if self.conflict in days:
            rows.append(dict(ts_code=ts_code, trade_date=self.conflict.strftime("%Y%m%d"),
                             adj_factor="2.0949"))
        return pd.DataFrame(rows)


class InlineController:
    async def execute(self, operation, call, **kwargs):
        return call()


@pytest.fixture(scope="module")
def close_plan():
    return simulate(candidate(), SOURCE).draft.to_executable()


@pytest.fixture
def case(close_plan, monkeypatch):
    calendar = tuple(_calendar(close_plan.market))
    sessions = tuple(d.cal_date for d in calendar if d.is_open and d.cal_date <= TARGET)
    sdk = StockSDK(sessions)
    active = SimpleNamespace(plan_version_id=str(uuid4()), revision=1, symbol=close_plan.symbol,
                             activated_at=datetime.combine(sessions[-2], time(19), SHANGHAI))
    data = SimpleNamespace(plan=close_plan, sessions=sessions, sdk=sdk, active=active,
                           facts=[], head=None)
    work = SimpleNamespace(
        references=SimpleNamespace(list_trading_days=lambda *_: calendar),
        plans=SimpleNamespace(get_active=lambda _: active),
        daily=SimpleNamespace(get=lambda _: data.head, list=lambda **_: data.facts),
    )
    monkeypatch.setattr(DailyAccounting, "legacy_reason", lambda self, symbol: None)
    owner = object.__new__(ProductionMonitorPipeline)
    owner._work = lambda: nullcontext(work)
    owner._clock = SimpleNamespace(now=lambda: NOW)
    owner._controller = InlineController()
    owner._daily_basis_cache = {}
    owner._runtime_generation = uuid4()
    owner._runtime_status_enabled = False
    owner._qfq_factor_continuity_plan_hashes = ()
    owner.provider = TushareMarketDataProvider(sdk, now=owner._clock.now,
                                              is_open_on=lambda day: day in sessions)
    data.owner = owner
    return data


def _prepare(case, target=TARGET):
    return asyncio.run(case.owner.prepare_daily_inputs(case.plan, NOW, target, ()))


def _assert_window(case, result, days):
    assert result.data_blockers == ()
    assert tuple(bar.trade_date for bar in result.series.bars) == days
    assert result.series.adjustment_as_of == TARGET
    assert case.sdk.requests == [("daily", days[0], TARGET), ("adj_factor", days[0], TARGET)]


@pytest.mark.parametrize("duplicate", [False, True])
def test_first_eligible_close_requires_only_five_preceding_bars_and_today(case, duplicate):
    assert len(case.sessions) > 500
    if duplicate:
        case.sdk.conflict = case.sessions[-200]
    result = _prepare(case)
    _assert_window(case, result, case.sessions[-6:])
    assert result.qfq_factor_evidence is None
    assert [bar.volume_shares for bar in result.series.bars] == [100000] * 5 + [150000]
    evidence = evaluate_unified_condition(
        case.plan.alert_rules[1].condition, result.series, trading_calendar=result.trading_calendar,
    )
    assert evidence.outcome == "SATISFIED"


def test_volume_window_comes_from_the_plan_and_excludes_the_current_bar(case):
    raw = case.plan.model_dump(mode="json")
    raw["alert_rules"][1]["condition"]["conditions"][1]["window"] = 7
    case.plan = UnifiedTradePlan.model_validate(raw)
    case.active.activated_at = datetime.combine(TARGET, time(15), SHANGHAI)
    _assert_window(case, _prepare(case), case.sessions[-8:])


def test_recovery_preserves_warmup_before_the_first_eligible_risk_close(case):
    case.active.activated_at = datetime.combine(case.sessions[-4], time(9), SHANGHAI)
    case.sdk.conflict = case.sessions[-10]
    _assert_window(case, _prepare(case), case.sessions[-9:])


@pytest.mark.parametrize("field, offset, reason", [
    ("conflict", -3, "DAILY_QFQ_FACTOR_INVALID"),
    ("missing_bar", -6, "DAILY_HISTORY_BAR_MISSING"),
    ("missing_bar", -3, "DAILY_HISTORY_BAR_MISSING"),
    ("missing_bar", -1, "DAILY_TARGET_BAR_MISSING"),
    ("missing_factor", -2, "DAILY_QFQ_FACTOR_MISSING"),
    ("missing_factor", -1, "DAILY_QFQ_FACTOR_MISSING"),
])
def test_required_window_rejects_unresolved_or_missing_inputs(case, field, offset, reason, caplog):
    setattr(case.sdk, field, case.sessions[offset])
    result = _prepare(case)
    assert result.data_blockers == (reason,)
    assert result.series is None
    assert result.qfq_factor_evidence is None
    if field == "missing_bar":
        assert case.sdk.requests == [("daily", case.sessions[-6], TARGET)]
    if field == "conflict":
        assert "adj_factor (INVALID_RESPONSE)" in caplog.text


@pytest.mark.parametrize("endpoint, error, reason", [
    ("daily", "empty", "DAILY_TARGET_BAR_MISSING"),
    ("daily", "invalid", "DAILY_BAR_RESPONSE_INVALID"),
    ("daily", "timeout", "DAILY_QFQ_PROVIDER_UNAVAILABLE"),
    ("adj_factor", "empty", "DAILY_QFQ_FACTOR_MISSING"),
    ("adj_factor", "invalid", "DAILY_QFQ_FACTOR_INVALID"),
    ("adj_factor", "timeout", "DAILY_QFQ_FACTOR_UNAVAILABLE"),
])
def test_empty_valid_response_is_distinct_from_provider_or_schema_errors(
    case, endpoint, error, reason, caplog,
):
    original = getattr(case.sdk, endpoint)

    def sdk_response(**kwargs):
        if error == "timeout":
            raise TimeoutError("private provider detail")
        if error == "invalid":
            return pd.DataFrame({"unexpected": [1]})
        return original(**kwargs).iloc[:0]

    setattr(case.sdk, endpoint, sdk_response)
    result = _prepare(case)
    assert result.series is None
    assert result.data_blockers == (reason,)
    assert "private provider detail" not in caplog.text
    if endpoint == "daily":
        assert not any(kind == "adj_factor" for kind, _, _ in case.sdk.requests)


def test_missing_official_close_can_be_reacquired_without_using_yesterdays_bar(case):
    case.sdk.missing_bar = TARGET
    for at in (NOW, NOW.replace(hour=16, minute=0), NOW.replace(hour=17, minute=0)):
        case.owner._clock.now = lambda current=at: current
        case.owner.provider = TushareMarketDataProvider(
            case.sdk, now=case.owner._clock.now, is_open_on=lambda day: day in case.sessions,
        )
        if at.hour == 17:
            case.sdk.missing_bar = None
        result = _prepare(case)
        assert result.official_trade_date == TARGET
        if at.hour < 17:
            assert result.series is None
            assert result.data_blockers == ("DAILY_TARGET_BAR_MISSING",)
        else:
            assert result.data_blockers == ()
            assert result.series.bars[-1].trade_date == TARGET
            assert result.series.cutoff == at
    assert [kind for kind, _, _ in case.sdk.requests] == ["daily"] * 3 + ["adj_factor"]


@pytest.mark.parametrize("missing", [True, False])
def test_continuity_keeps_factor_failure_evidence_and_uses_the_same_blocker(case, missing):
    case.owner._qfq_factor_continuity_plan_hashes = (plan_sha256(case.plan),)
    if missing:
        case.sdk.missing_factor = TARGET
    else:
        original = case.sdk.adj_factor

        def invalid(**kwargs):
            frame = original(**kwargs)
            frame.loc[frame.trade_date == TARGET.strftime("%Y%m%d"), "adj_factor"] = "0"
            return frame

        case.sdk.adj_factor = invalid
    result = _prepare(case)
    reason = "DAILY_QFQ_FACTOR_MISSING" if missing else "DAILY_QFQ_FACTOR_INVALID"
    assert result.series is None
    assert result.data_blockers == (reason,)
    assert result.qfq_factor_evidence["blocker"] == reason
    field = "missing_dates" if missing else "invalid_candidates"
    assert str(TARGET) in result.qfq_factor_evidence[field]


def test_verified_suspension_extends_volume_history_by_one_eligible_session(case):
    day = case.sessions[-3]
    case.sdk.missing_bar = day
    case.facts.append({"payload": {
        "plan_version_id": case.active.plan_version_id, "kind": "FULL_SESSION_SUSPENSION",
        "trade_date": str(day), "available_at": NOW.isoformat(), "verified_at": NOW.isoformat(),
        "verified": True,
    }})
    result = _prepare(case)
    _assert_window(case, result, tuple(d for d in case.sessions[-7:] if d != day))
    assert result.series.suspended_dates == (day,)


@pytest.mark.parametrize("offset", [-3, -1])
def test_missing_session_in_calendar_cannot_shift_the_volume_baseline(case, offset):
    missing = case.sessions[offset]
    calendar = tuple(d for d in _calendar(case.plan.market) if d.cal_date != missing)
    with case.owner._work() as work:
        work.references.list_trading_days = lambda *_: calendar
    result = _prepare(case)
    assert result.data_blockers == ("DAILY_CALENDAR_GAP",)
    assert result.series is None
    assert case.sdk.requests == []


def _remember(case, result):
    case.head = {"payload": {
        "daily_evidence": result.series.model_dump(mode="json"),
        "plan_version_id": case.active.plan_version_id, "plan_hash": plan_sha256(case.plan),
        "activation_revision": case.active.revision, "official_trade_date": str(TARGET),
        "runtime_generation": str(case.owner._runtime_generation),
    }}
    case.sdk.requests.clear()


@pytest.mark.parametrize("change", [None, "plan_version_id", "plan_hash", "activation_revision"])
def test_only_matching_version_may_reuse_the_short_daily_window(case, change):
    first = _prepare(case)
    _remember(case, first)
    if change is not None:
        case.head["payload"][change] = {
            "plan_version_id": str(uuid4()), "plan_hash": "0" * 64, "activation_revision": 2,
        }[change]
    result = _prepare(case, None)
    if change is None:
        assert result.series == first.series
        assert not any(kind == "daily" for kind, _, _ in case.sdk.requests)
    else:
        _assert_window(case, result, case.sessions[-6:])


def test_same_version_reloads_if_stored_bars_do_not_cover_volume_warmup(case):
    _remember(case, _prepare(case))
    daily = case.head["payload"]["daily_evidence"]
    daily["bars"] = daily["bars"][-5:]
    daily["session_dates"] = daily["session_dates"][-5:]
    _assert_window(case, _prepare(case, None), case.sessions[-6:])


@pytest.mark.parametrize("mode", ["ordinary", "replacement", "indicator", "opt_in"])
def test_existing_full_window_contracts_are_preserved(case, mode):
    if mode == "replacement":
        _remember(case, _prepare(case))
        case.active.plan_version_id = str(uuid4())
        case.active.revision += 1
    if mode in {"ordinary", "replacement"}:
        raw = unified_payload()
        raw.update(symbol=case.plan.symbol, market=case.plan.market)
        case.plan = UnifiedTradePlan.model_validate(raw)
    elif mode == "indicator":
        raw = case.plan.model_dump(mode="json")
        raw["alert_rules"][0]["condition"]["reference"] = {
            "mode": "DYNAMIC", "indicator": "MA20", "offset": 0,
            "formula_version": "daily-ta-v2", "parameters": {"period": 20},
        }
        case.plan = UnifiedTradePlan.model_validate(raw)
    else:
        case.sdk.conflict = case.sessions[-200]
        case.owner._qfq_factor_continuity_plan_hashes = (plan_sha256(case.plan),)
    result = _prepare(case, None if mode == "replacement" else TARGET)
    assert not result.data_blockers
    assert len(result.series.bars) == 500
    assert case.sdk.requests[0] == ("daily", case.sessions[-500], TARGET)
    if mode == "opt_in":
        assert case.sdk.requests[1] == ("adj_factor", case.sessions[-501], TARGET)
        proof = result.qfq_factor_evidence
        assert proof["bar_count"] == 500 and proof["blocker"] is None
        assert proof["conflicts"][0]["selected"] == "2.095"
    else:
        assert case.sdk.requests[1] == ("adj_factor", case.sessions[-500], TARGET)
        assert result.qfq_factor_evidence is None
