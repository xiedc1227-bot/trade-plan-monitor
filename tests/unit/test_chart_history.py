"""R07/R10 chart reads against migrated, local SQLite only."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import insert
from tests.unit.research.test_series_store import SYMBOL, sample
from tests.unit.research.test_series_store import sessions as sessions

from trade_plan_monitor.cache import CacheManager, Namespace
from trade_plan_monitor.config import CacheConfiguration
from trade_plan_monitor.market_data import series_indicators
from trade_plan_monitor.market_data.aggregation import FiveMinuteBar
from trade_plan_monitor.market_data.chart_history import ChartHistory, ChartHistoryError
from trade_plan_monitor.market_data.indicators import calculate_ta_v1
from trade_plan_monitor.market_data.models import MinuteBar, TradingDay
from trade_plan_monitor.market_data.series_store import SeriesStore
from trade_plan_monitor.market_data.sessions import SHANGHAI, expected_minute_ends
from trade_plan_monitor.market_data.verified_history import rebuild_verified_history
from trade_plan_monitor.state.models import FiveMinuteBar as FiveMinuteRow
from trade_plan_monitor.state.models import MinuteBar as MinuteRow
from trade_plan_monitor.state.repositories import MarketHistoryRepository, MarketReferenceRepository
from trade_plan_monitor.state.research_repository import ResearchRepository

START = datetime(2024, 1, 1, 9, 30, tzinfo=SHANGHAI)
END = START.replace(month=4, hour=17)


def _history():
    data = sample()
    raw, calendar = [], []
    previous = date(2023, 12, 29)
    day = START.date()
    while day <= END.date():
        calendar.append(
            {
                "exchange": "SZSE",
                "cal_date": str(day),
                "is_open": day.weekday() < 5,
                "previous_trade_date": str(previous),
            }
        )
        if day.weekday() < 5:
            raw.append(
                {
                    **data["raw"][0],
                    "trade_date": str(day),
                    "received_at": END.isoformat(),
                    "close_fen": 1000 + len(raw),
                }
            )
            previous = day
        day += timedelta(days=1)
    suspended = raw.pop(10)["trade_date"]
    factors = {row["trade_date"]: "1" for row in raw}
    factors[raw[0]["trade_date"]] = "0.555555"
    return rebuild_verified_history(
        {
            **data,
            "calendar": calendar,
            "calendarThrough": str(END.date()),
            "cutoff": END.isoformat(),
            "raw": raw,
            "factors": factors,
            "adjustmentAsOf": str(END.date()),
            "suspendedDates": [suspended],
        }
    )


def _cache():
    return CacheManager(CacheConfiguration(enabled=True))


def test_daily_overlap_fixed_origin_preserves_prices_histograms_and_gaps(sessions):
    async def run():
        cache = _cache()
        store, history = SeriesStore(sessions, cache), ChartHistory(sessions, cache)
        body = _history()
        digest = store.publish(SYMBOL, 0, body)
        all_bars = await history.read(SYMBOL, "DAILY", START, END)
        assert all_bars["basisId"] == body["series"]["basis_id"]
        assert all_bars["seriesHash"] == digest
        assert all_bars["formulaVersion"] == "daily-ta-v2"
        assert all_bars["asOf"] == body["cutoff"]
        assert {"time": "2024-01-15T15:00:00+08:00", "code": "SUSPENDED"} in all_bars["gaps"]
        rows = all_bars["items"]
        assert rows[0]["time"] == "2024-01-01T15:00:00+08:00"
        assert Decimal(rows[0]["closeYuan"]) == Decimal("5.55555")
        assert rows[0]["volumeShares"] == 1000
        assert rows[18]["indicators"]["MA20"] is None
        assert rows[19]["indicators"]["MA20"] is not None
        indicators = rows[59]["indicators"]
        assert indicators["MA60"] is not None
        assert float(indicators["MACD_HIST"]) == pytest.approx(
            2 * (float(indicators["MACD_DIF"]) - float(indicators["MACD_DEA"]))
        )
        first, last = (datetime.fromisoformat(rows[i]["time"]) for i in (57, 60))
        zoom = await history.read(SYMBOL, "DAILY", first.astimezone(UTC), last)
        assert zoom["items"] == rows[57:61]
        assert not zoom["gaps"]
        assert cache.stats(Namespace.INDICATORS).loads == 1
        old = await history.read(SYMBOL, "DAILY", START, END + timedelta(days=1))
        assert {"time": None, "code": "STALE"} in old["gaps"]
        await cache.aclose()

    asyncio.run(run())


def test_unavailable_dirty_and_rebuilt_series_keep_pinned_history(sessions):
    async def run():
        cache = _cache()
        store, history = SeriesStore(sessions, cache), ChartHistory(sessions, cache)

        async def read(**kwargs):
            return await history.read(SYMBOL, "DAILY", START, END, **kwargs)

        assert (await read())["gaps"] == [{"time": None, "code": "NO_VERIFIED_DAILY"}]
        digest = store.publish(SYMBOL, 0, _history())
        original = await read()
        with sessions.begin() as session:
            ResearchRepository(session).correct_inputs(SYMBOL, factors={START.date(): Decimal("2")})
        pending = await read()
        assert pending["items"] == [] and pending["gaps"][0]["code"] == "SERIES_REFRESH_PENDING"
        assert (await read(series_hash=digest))["items"] == original["items"]
        new = store.publish(SYMBOL, 2, rebuild_verified_history(store.pending(SYMBOL)))
        current = await read()
        assert current["seriesHash"] == new != digest
        assert current["basisId"] == original["basisId"]
        assert (
            current["items"][19]["indicators"]["MA20"]
            != original["items"][19]["indicators"]["MA20"]
        )
        with pytest.raises(ChartHistoryError, match="CHART_SERIES_NOT_FOUND"):
            await history.read("600000.SH", "DAILY", START, END, series_hash=digest)
        with pytest.raises(ChartHistoryError, match="CHART_SNAPSHOT_INTERVAL"):
            await history.read(SYMBOL, "ONE_MINUTE", START, END, series_hash=digest)
        await cache.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("enabled", [True, False])
def test_correction_during_study_calculation_never_publishes_stale_chart(
    sessions, monkeypatch, enabled
):
    original = series_indicators.calculate_daily_ta_v2

    def correct_before_return(series):
        result = original(series)
        with sessions.begin() as session:
            ResearchRepository(session).correct_inputs(
                SYMBOL, factors={series.bars[10].trade_date: Decimal("1.04")}
            )
        return result

    async def run():
        cache = CacheManager(CacheConfiguration(enabled=enabled))
        store = SeriesStore(sessions, cache)
        chart = ChartHistory(sessions, cache)
        digest = store.publish(SYMBOL, 0, _history())
        monkeypatch.setattr(series_indicators, "calculate_daily_ta_v2", correct_before_return)
        result = await chart.read(SYMBOL, "DAILY", START, END)
        assert result["items"] == []
        assert result["gaps"] == [{"code": "SERIES_REFRESH_PENDING", "time": None}]
        assert cache.stats(Namespace.INDICATORS).entries == 0
        monkeypatch.setattr(series_indicators, "calculate_daily_ta_v2", original)
        pinned = await chart.read(
            SYMBOL, "DAILY", START, END + timedelta(days=1), series_hash=digest
        )
        assert pinned["items"] and "STALE" not in {gap["code"] for gap in pinned["gaps"]}
        await cache.aclose()

    asyncio.run(run())


def _five_rows(count):
    rows = []
    day = START.date()
    while len(rows) < count:
        for stamp in expected_minute_ends(day, is_open=True)[4::5]:
            rows.append(
                {
                    "symbol": SYMBOL,
                    "bar_end": stamp.isoformat(),
                    "formula_version": "ta-v1",
                    "open_fen": 1000,
                    "high_fen": 1100,
                    "low_fen": 950,
                    "close_fen": 1000 + len(rows) % 100,
                    "volume_shares": 200,
                    "amount_yuan": "2000",
                }
            )
        day += timedelta(days=1)
    return rows[:count]


def test_five_minute_uses_full_prefix_ta_v1_and_exact_yuan_units(sessions):
    rows = _five_rows(215)
    with sessions.begin() as session:
        session.execute(insert(FiveMinuteRow), rows)

    async def run():
        cache = _cache()
        chart = ChartHistory(sessions, cache)
        start = datetime.fromisoformat(rows[198]["bar_end"])
        end = datetime.fromisoformat(rows[202]["bar_end"])
        result = await chart.read(SYMBOL, "FIVE_MINUTES", start, end)
        assert result["formulaVersion"] == "ta-v1" and result["basisId"] == "RAW"
        assert not result["gaps"]
        assert result["items"][0]["indicators"]["MA200"] is None
        bar = result["items"][1]
        assert Decimal(bar["closeYuan"]) == Decimal("10.99")
        indicators = bar["indicators"]
        assert indicators["MA200"] is not None
        assert float(indicators["MACD_HIST"]) == pytest.approx(
            float(indicators["MACD_DIF"]) - float(indicators["MACD_DEA"])
        )
        with sessions() as session:
            source = MarketHistoryRepository(session).list_five_minute(
                SYMBOL, start=START, end=end, formula_version="ta-v1"
            )
        calculated = calculate_ta_v1(
            tuple(FiveMinuteBar.model_validate(r.model_dump()) for r in source)
        )
        assert Decimal(indicators["MA20"]) == Decimal(str(calculated.points[199].ma20_yuan))
        full = await chart.read(SYMBOL, "FIVE_MINUTES", START, END)
        assert full["items"][198:203] == result["items"]
        assert cache.stats(Namespace.SERIES).bypass == 2
        await cache.aclose()

    asyncio.run(run())


def test_five_minute_limit_counts_only_target_formula_and_includes_warmup(sessions):
    rows = _five_rows(10001)
    alternate = {**rows[9999], "formula_version": "other", "close_fen": 950}
    with sessions.begin() as session:
        session.execute(insert(FiveMinuteRow), [alternate, *rows])

    async def run():
        cache = _cache()
        chart = ChartHistory(sessions, cache)
        end = datetime.fromisoformat(rows[9999]["bar_end"])
        result = await chart.read(SYMBOL, "FIVE_MINUTES", end, end)
        assert len(result["items"]) == 1
        assert Decimal(result["items"][0]["closeYuan"]) == Decimal("10.99")
        with pytest.raises(ChartHistoryError, match="CHART_WINDOW_TOO_LARGE"):
            await chart.read(
                SYMBOL, "FIVE_MINUTES", end, datetime.fromisoformat(rows[-1]["bar_end"])
            )
        await cache.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("order", [(0, 0), (1, 0)])
def test_reject_duplicate_or_decreasing_five_minute_ends(sessions, monkeypatch, order):
    with sessions.begin() as session:
        session.execute(insert(FiveMinuteRow), _five_rows(2))
        rows = MarketHistoryRepository(session).list_five_minute(SYMBOL, start=START, end=END)
    monkeypatch.setattr(
        MarketHistoryRepository, "list_five_minute", lambda *a, **kw: tuple(rows[i] for i in order)
    )
    with pytest.raises(ChartHistoryError, match="CHART_INVALID_INPUT"):
        asyncio.run(ChartHistory(sessions, _cache()).read(SYMBOL, "FIVE_MINUTES", START, END))


def test_one_minute_shows_gaps_and_corrections_without_studies_or_l1(sessions):
    def minute(offset, close, delay=1):
        stamp = START + timedelta(minutes=offset)
        return MinuteBar(
            symbol=SYMBOL,
            bar_end=stamp,
            open_fen=1000,
            high_fen=1100,
            low_fen=950,
            close_fen=close,
            volume_shares=123,
            amount_yuan=Decimal("1250"),
            received_at=stamp + timedelta(seconds=delay),
        )

    with sessions.begin() as session:
        MarketHistoryRepository(session).upsert_minutes([minute(2, 1010), minute(5, 1020)])

    async def run():
        cache = _cache()
        chart = ChartHistory(sessions, cache)
        before = await chart.read(SYMBOL, "ONE_MINUTE", START, END)
        assert [b["indicators"] for b in before["items"]] == [{}, {}]
        assert [g["time"] for g in before["gaps"] if g["code"] == "MISSING_BAR"] == [
            "2024-01-01T09:31:00+08:00",
            "2024-01-01T09:33:00+08:00",
        ]
        assert {"code": "INDICATORS_UNAVAILABLE", "time": None} in before["gaps"]
        with sessions.begin() as session:
            MarketHistoryRepository(session).upsert_minutes([minute(2, 1070, 2)])
        after = await chart.read(SYMBOL, "ONE_MINUTE", START, END)
        assert Decimal(after["items"][0]["closeYuan"]) == Decimal("10.70")
        assert after["seriesHash"] != before["seriesHash"]
        assert cache.stats(Namespace.SERIES).bypass == 2
        await cache.aclose()

    asyncio.run(run())


def test_one_minute_limit_only_counts_in_range_bars_and_skips_lunch(sessions):
    stamps = []
    day = START.date()
    while len(stamps) < 10001:
        stamps.extend(expected_minute_ends(day, is_open=True))
        day += timedelta(days=1)
    with sessions.begin() as session:
        session.execute(
            insert(MinuteRow),
            [
                dict(
                    symbol=SYMBOL,
                    bar_end=at.isoformat(),
                    received_at=at.isoformat(),
                    open_fen=1000,
                    high_fen=1100,
                    low_fen=900,
                    close_fen=1000,
                    volume_shares=123,
                    amount_yuan="1230",
                )
                for at in stamps[:10001]
            ],
        )

    async def run():
        cache = _cache()
        chart = ChartHistory(sessions, cache)
        recent = await chart.read(SYMBOL, "ONE_MINUTE", stamps[9999], stamps[10000])
        assert len(recent["items"]) == 2
        lunch = await chart.read(SYMBOL, "ONE_MINUTE", stamps[119], stamps[120])
        assert len(lunch["items"]) == 2
        assert [g["code"] for g in lunch["gaps"]] == ["INDICATORS_UNAVAILABLE"]
        with pytest.raises(ChartHistoryError, match="CHART_WINDOW_TOO_LARGE"):
            await chart.read(SYMBOL, "ONE_MINUTE", START, stamps[10000])
        await cache.aclose()

    asyncio.run(run())


# F12: November 2-4, 2026 are Monday-Wednesday sessions in the verified calendar.
F12_DAYS = tuple(date(2026, 11, day) for day in (2, 3, 4))


def _f12_at(day, hour, minute=0, second=0):
    return datetime(2026, 11, day, hour, minute, second, tzinfo=SHANGHAI)


def _f12_calendar(sessions, closed=()):
    with sessions.begin() as session:
        MarketReferenceRepository(session).upsert_trading_days(
            [
                TradingDay(
                    exchange="SZSE",
                    cal_date=day,
                    is_open=day not in closed,
                    previous_trade_date=day - timedelta(days=3 if index == 0 else 1),
                )
                for index, day in enumerate(F12_DAYS)
            ]
        )


def _f12_five(sessions, *stamps):
    with sessions.begin() as session:
        session.execute(
            insert(FiveMinuteRow),
            [
                {
                    "symbol": SYMBOL,
                    "bar_end": at.isoformat(),
                    "formula_version": "ta-v1",
                    "open_fen": 1000,
                    "high_fen": 1000,
                    "low_fen": 1000,
                    "close_fen": 1000,
                    "volume_shares": 200,
                    "amount_yuan": "2000",
                }
                for at in stamps
            ],
        )


def _f12_one(sessions, stamps):
    with sessions.begin() as session:
        session.execute(
            insert(MinuteRow),
            [
                dict(
                    symbol=SYMBOL,
                    bar_end=at.isoformat(),
                    received_at=at.isoformat(),
                    open_fen=1000,
                    high_fen=1000,
                    low_fen=1000,
                    close_fen=1000,
                    volume_shares=1,
                    amount_yuan="10",
                )
                for at in stamps
            ],
        )


def _missing(result):
    return [g["time"] for g in result["gaps"] if g["code"] == "MISSING_BAR"]


def _read(sessions, now, interval, start, end):
    async def run():
        cache = _cache()
        try:
            return await ChartHistory(sessions, cache, clock=lambda: now).read(
                SYMBOL, interval, start, end
            )
        finally:
            await cache.aclose()

    return asyncio.run(run())


def test_f12_five_minute_marks_missing_trading_day_and_tail_from_calendar(sessions):
    _f12_calendar(sessions)
    _f12_five(sessions, _f12_at(2, 15), _f12_at(4, 9, 35))
    later = _f12_at(5, 9)
    result = _read(sessions, later, "FIVE_MINUTES", _f12_at(2, 15), _f12_at(4, 15))
    assert [item["time"] for item in result["items"]] == [
        "2026-11-02T15:00:00+08:00",
        "2026-11-04T09:35:00+08:00",
    ]
    assert _missing(result) == ["2026-11-03T09:35:00+08:00", "2026-11-04T09:40:00+08:00"]
    assert set(result) == {
        "symbol", "interval", "asOf", "basisId", "formulaVersion", "seriesHash", "items", "gaps"
    }
    # A window starting on day 4 still reports the incomplete tail of that session.
    tail = _read(sessions, later, "FIVE_MINUTES", _f12_at(4, 9, 30), _f12_at(4, 15))
    assert _missing(tail) == ["2026-11-04T09:40:00+08:00"]
    # The whole of day 2 before its only bar is missing as one run.
    full = _read(sessions, later, "FIVE_MINUTES", _f12_at(2, 9, 30), _f12_at(4, 15))
    assert _missing(full) == [
        "2026-11-02T09:35:00+08:00",
        "2026-11-03T09:35:00+08:00",
        "2026-11-04T09:40:00+08:00",
    ]


def test_f12_future_and_unfinished_buckets_are_never_missing(sessions):
    _f12_calendar(sessions)
    _f12_five(sessions, _f12_at(2, 15), _f12_at(4, 9, 35))
    start, end = _f12_at(2, 15), _f12_at(4, 15)
    # 09:40 has not ended plus grace yet; the rest of day 4 is still in the future.
    early = _read(sessions, _f12_at(4, 9, 40, 5), "FIVE_MINUTES", start, end)
    assert _missing(early) == ["2026-11-03T09:35:00+08:00"]
    done = _read(sessions, _f12_at(4, 9, 40, 12), "FIVE_MINUTES", start, end)
    assert _missing(done) == ["2026-11-03T09:35:00+08:00", "2026-11-04T09:40:00+08:00"]
    # A request entirely after now cannot invent gaps from calendar rows.
    ahead = _read(sessions, _f12_at(2, 16), "FIVE_MINUTES", _f12_at(3, 9), _f12_at(3, 15))
    assert ahead["items"] == []
    assert [g["code"] for g in ahead["gaps"]] == ["NO_DATA_IN_RANGE"]


def test_f12_closed_calendar_day_is_not_missing(sessions):
    _f12_calendar(sessions, closed={F12_DAYS[1]})
    _f12_five(sessions, _f12_at(2, 15), _f12_at(4, 9, 35))
    result = _read(sessions, _f12_at(5, 9), "FIVE_MINUTES", _f12_at(2, 15), _f12_at(4, 9, 35))
    assert _missing(result) == []


def test_f12_without_calendar_keeps_legacy_observed_day_gaps(sessions):
    _f12_five(sessions, _f12_at(2, 15), _f12_at(4, 9, 35))
    later = _f12_at(5, 9)
    result = _read(sessions, later, "FIVE_MINUTES", _f12_at(2, 15), _f12_at(4, 15))
    assert _missing(result) == []
    full = _read(sessions, later, "FIVE_MINUTES", _f12_at(2, 9, 30), _f12_at(4, 15))
    assert _missing(full) == ["2026-11-02T09:35:00+08:00"]


def test_f12_one_minute_whole_day_tail_and_lunch_from_calendar(sessions):
    day2 = expected_minute_ends(F12_DAYS[0], is_open=True)
    day4 = expected_minute_ends(F12_DAYS[2], is_open=True)
    # Day 4 is complete through 13:01, so the lunch break sits between real bars.
    _f12_one(sessions, [day2[-1], *[at for at in day4 if at <= _f12_at(4, 13, 1)]])
    _f12_calendar(sessions)
    later = _f12_at(5, 9)
    result = _read(sessions, later, "ONE_MINUTE", _f12_at(2, 15), _f12_at(4, 15))
    assert _missing(result) == ["2026-11-03T09:31:00+08:00", "2026-11-04T13:02:00+08:00"]
    assert {"code": "INDICATORS_UNAVAILABLE", "time": None} in result["gaps"]
    lunch = _read(sessions, later, "ONE_MINUTE", _f12_at(4, 11), _f12_at(4, 13, 1))
    assert _missing(lunch) == []
    # During lunch, the afternoon session has not produced a completed minute yet.
    noon = _read(sessions, _f12_at(4, 12), "ONE_MINUTE", _f12_at(4, 11), _f12_at(4, 15))
    assert _missing(noon) == []
    afternoon = _read(sessions, _f12_at(4, 13, 3), "ONE_MINUTE", _f12_at(4, 11), _f12_at(4, 15))
    assert _missing(afternoon) == ["2026-11-04T13:02:00+08:00"]
