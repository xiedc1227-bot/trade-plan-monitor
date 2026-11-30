"""Synthetic reviewed daily rules; no historical source threshold is invented."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from trade_plan_monitor.decision.daily_conditions import evaluate_daily_condition
from trade_plan_monitor.domain.daily_plan_models import DailyAll, DailyAny, DailyPriceCompare
from trade_plan_monitor.market_data.daily_data import CertifiedDailyBar, DailySeries
from trade_plan_monitor.market_data.daily_indicators import calculate_daily_ta_v2
from trade_plan_monitor.market_data.indicators import calculate_ta_v1
from trade_plan_monitor.market_data.models import DailyBar

SH = ZoneInfo("Asia/Shanghai")


def synthetic_series(count=70):
    bars = []
    raw = []
    for i in range(count):
        day = date(2026, 6, 1) + timedelta(days=i)
        stamp = datetime(day.year, day.month, day.day, 16, tzinfo=SH)
        close = 3900 + i
        original = DailyBar(
            symbol="601021.SH",
            trade_date=day,
            open_fen=close - 10,
            high_fen=close + 20,
            low_fen=close - 20,
            close_fen=close,
            volume_shares=1000 + i,
            amount_yuan=Decimal(1000),
            is_official=True,
            received_at=stamp,
        )
        raw.append(original)
        bars.append(
            CertifiedDailyBar(
                bar_id=f"synthetic-{i}",
                symbol=original.symbol,
                trade_date=day,
                open=Decimal(close - 10),
                high=Decimal(close + 20),
                low=Decimal(close - 20),
                close=Decimal(close),
                volume_shares=1000 + i,
                official=True,
                provider="synthetic",
                available_at=stamp,
                received_at=stamp,
                basis_id="synthetic-qfq",
                adjustment_as_of=raw[-1].trade_date,
            )
        )
    # A coherent end-date basis, explicitly certified in this offline fixture.
    bars = [b.model_copy(update={"adjustment_as_of": raw[-1].trade_date}) for b in bars]
    return DailySeries(
        symbol="601021.SH",
        bars=tuple(bars),
        basis_id="synthetic-qfq",
        adjustment_as_of=raw[-1].trade_date,
        provider="synthetic",
        quote_comparable=True,
        session_dates=tuple(b.trade_date for b in bars),
        suspended_dates=(),
        cutoff=bars[-1].available_at,
    ), tuple(raw)


def test_v2_histogram_doubles_v1_without_changing_dif_dea():
    series, raw = synthetic_series()
    old = calculate_ta_v1(raw)
    new = calculate_daily_ta_v2(series)
    for v1, v2 in zip(old.points, new, strict=True):
        assert float(v2["MACD_DIF"]) == pytest.approx(v1.macd_yuan)
        assert float(v2["MACD_DEA"]) == pytest.approx(v1.macd_signal_yuan)
        assert float(v2["MACD_HIST"]) == pytest.approx(2 * v1.macd_histogram_yuan)
    assert new[58]["MA60"] is None
    assert new[59]["MA60"] is not None


def test_daily_all_any_missing_retains_each_evidence():
    series, _ = synthetic_series()

    def leaf(value, offset=0):
        return DailyPriceCompare(
            type="DAILY_PRICE_COMPARE",
            field="close",
            offset=offset,
            comparator="GT",
            reference={
                "mode": "FIXED",
                "value": str(value),
                "unit": "FEN",
                "as_of": series.bars[-1].trade_date,
                "source": "Synthetic human supplement",
            },
        )

    missing, yes, no = leaf(0, 499), leaf(0), leaf(9999)
    assert (
        evaluate_daily_condition(DailyAll(type="ALL", conditions=(missing, no)), series).outcome
        == "UNSATISFIED"
    )
    result = evaluate_daily_condition(DailyAny(type="ANY", conditions=(missing, yes)), series)
    assert result.outcome == "SATISFIED"
    assert len(result.children) == 2
    old_bytes = result.model_dump_json().encode()
    assert len(old_bytes) == 1289
    assert sha256(old_bytes).hexdigest() == (
        "edeaa2637a5766ea3433c0e810d92cd77ec935530fd456454e8601147497a54e"
    )
    assert (
        evaluate_daily_condition(DailyAll(type="ALL", conditions=(missing, yes)), series).outcome
        == "MISSING_INPUT"
    )


def test_raw_or_incoherent_daily_basis_cannot_be_admitted():
    series, _ = synthetic_series()
    with pytest.raises(ValueError):
        DailySeries.model_validate({**series.model_dump(), "quote_comparable": False})
    with pytest.raises(ValueError):
        DailySeries.model_validate(
            {**series.model_dump(), "session_dates": series.session_dates[:-1]}
        )


def _x09_series(closes, last_volume, *, last_high=None):
    fixture, _ = synthetic_series(len(closes))
    raw = fixture.model_dump()
    raw["symbol"] = "600000.SH"
    for bar, close in zip(raw["bars"], closes, strict=True):
        bar.update(symbol=raw["symbol"], open=close, close=close, high=close + 1,
                   low=close - 1, volume_shares=100)
    raw["bars"][-1]["volume_shares"] = last_volume
    if last_high is not None:
        raw["bars"][-1]["high"] = last_high
    return DailySeries.model_validate(raw)


@pytest.fixture
def x09_condition():
    from tests.unit.test_unified_plan_domain import _schema11_x09

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    return load_schema11_plan_json(json.dumps(_schema11_x09())).ordinary_rules[0].condition


def test_x09_qfq_daily_admission_adjusts_historical_close_to_current_basis():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_data import DailyAdmissionError, admit_qfq_daily

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    basis, = (row for row in truth["obligations"] if row["id"] == "P-BASIS")
    assert source.decode("utf-8")[92:95] == "前复权"
    instrument, = (row for row in truth["obligations"] if row["id"] == "P-INSTRUMENT")
    assert instrument["span"] == [13, 30]
    assert source.decode("utf-8")[13:30] == "证券600000.SH，市场SSE"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    assert plan.monitoring.price_basis == basis["candidate_fields"]["/monitoring/price_basis"] == "QFQ"
    assert plan.symbol == instrument["candidate_fields"]["/symbol"] == "600000.SH"
    assert plan.market == instrument["candidate_fields"]["/market"] == "SSE"

    prior, day = date(2026, 11, 6), date(2026, 11, 9)
    bars = tuple(
        DailyBar(
            symbol=plan.symbol, trade_date=session, open_fen=close, high_fen=close + 2,
            low_fen=close - 2, close_fen=close, volume_shares=100, amount_yuan=Decimal(0),
            is_official=True, received_at=datetime.combine(session, time(15), SH),
        )
        for session, close in ((prior, 1200), (day, 1125))
    )
    admission = dict(
        raw_bars=bars, adjustment_as_of=day, quote_basis_factor=Decimal(2),
        provider="x09-local-synthetic", session_dates=(prior, day), suspended_dates=(),
        cutoff=bars[-1].received_at,
    )
    factors = {prior: Decimal(1), day: Decimal(2)}
    series = admit_qfq_daily(factors=factors, **admission)
    historical, current = series.bars
    assert historical.price_basis == current.price_basis == plan.monitoring.price_basis
    assert historical.close == Decimal(600)
    assert current.close == Decimal(1125)
    assert historical.symbol == current.symbol == series.symbol == plan.symbol
    rule, = plan.ordinary_rules
    evidence = evaluate_schema11_daily_condition(rule.condition, series)
    assert evidence.children[0].outcome == "SATISFIED"

    other_symbol = DailyBar.model_validate(bars[1].model_dump() | {"symbol": "600001.SH"})
    mixed = admission | {"raw_bars": (bars[0], other_symbol)}
    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(factors=factors, **mixed)
    assert error.value.code == "DAILY_SESSION_OR_BASIS_UNVERIFIED"
    assert "daily series mixes identities or adjustment bases" in str(error.value.__cause__)

    del factors[prior]
    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(factors=factors, **admission)
    assert error.value.code == "PRICE_BASIS_UNVERIFIED"


def test_x09_current_daily_evaluation_accepts_a_homogeneous_foreign_symbol_series():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_data import admit_qfq_daily

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    instrument, = (row for row in truth["obligations"] if row["id"] == "P-INSTRUMENT")
    assert instrument["span"] == [13, 30]
    assert source.decode("utf-8")[13:30] == "证券600000.SH，市场SSE"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    assert plan.symbol == instrument["candidate_fields"]["/symbol"] == "600000.SH"
    assert plan.market == instrument["candidate_fields"]["/market"] == "SSE"
    rule, = plan.ordinary_rules

    day = date(2026, 11, 9)
    dates = tuple(day - timedelta(days=offset) for offset in range(28, -1, -1))
    sessions = tuple(session for session in dates if session.weekday() < 5)
    assert len(sessions) == 21 and sessions[-1] == day
    bars = tuple(
        DailyBar(
            symbol=plan.symbol, trade_date=session, open_fen=1125, high_fen=1126,
            low_fen=1124, close_fen=1125, volume_shares=100, amount_yuan=Decimal(0),
            is_official=True, received_at=datetime.combine(session, time(15), SH),
        )
        for session in sessions
    )
    admission = dict(
        factors={session: Decimal(1) for session in sessions}, adjustment_as_of=day,
        quote_basis_factor=Decimal(1), provider="x09-local-synthetic",
        session_dates=sessions, suspended_dates=(), cutoff=bars[-1].received_at,
    )
    foreign_symbol = "600001.SH"
    foreign_bars = tuple(
        DailyBar.model_validate(bar.model_dump() | {"symbol": foreign_symbol}) for bar in bars
    )

    # The offline evaluator receives the condition and series without the owning plan.
    for raw_bars, symbol in ((bars, plan.symbol), (foreign_bars, foreign_symbol)):
        series = admit_qfq_daily(raw_bars=raw_bars, **admission)
        assert series.symbol == symbol and all(bar.symbol == symbol for bar in series.bars)
        evidence = evaluate_schema11_daily_condition(rule.condition, series)
        floor = evidence.children[0]
        assert floor.bar_ids == (series.bars[-1].bar_id,)
        assert tuple(map(Decimal, floor.operands)) == (Decimal(1125), Decimal(1000))
        assert evidence.outcome == "SATISFIED"


def test_x09_qfq_daily_series_rejects_mixed_providers():
    from pydantic import ValidationError
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    basis, = (row for row in truth["obligations"] if row["id"] == "P-BASIS")
    assert source.decode("utf-8")[98:106] == "同一已核实提供方"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    expected = basis["candidate_fields"]["/monitoring/source_requirement"]
    assert plan.monitoring.source_requirement == expected == "ONE_VERIFIED_PROVIDER"

    series = _x09_series([1125, 1125], 100)
    assert series.symbol == plan.symbol
    assert len(series.bars) == 2
    assert all(
        bar.official and bar.price_basis == "QFQ" and bar.provider == series.provider
        for bar in series.bars
    )
    payload = series.model_dump()
    assert DailySeries.model_validate(payload) == series

    payload["bars"][0]["provider"] = "x09-local-other"
    with pytest.raises(ValidationError, match="daily series mixes identities or adjustment bases"):
        DailySeries.model_validate(payload)


def test_x09_official_daily_bar_requires_receipt_at_or_after_close(x09_condition):
    from pydantic import ValidationError
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.market_data.daily_data import DailyAdmissionError, admit_qfq_daily

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    floor, = (row for row in truth["obligations"] if row["id"] == "A-FLOOR")
    assert floor["span"] == [439, 453]
    assert source.decode("utf-8")[439:443] == "官方日K"
    assert source.decode("utf-8")[90:92] == "官方"
    assert source.decode("utf-8")[106:114] == "并与当前报价可比"

    day = date(2026, 11, 9)
    close_time = datetime.combine(day, time(15), SH)
    bar = DailyBar(
        symbol="600000.SH", trade_date=day, open_fen=1125, high_fen=1126,
        low_fen=1124, close_fen=1125, volume_shares=100, amount_yuan=Decimal(0),
        is_official=True, received_at=close_time,
    )
    admission = dict(
        factors={day: Decimal(1)}, adjustment_as_of=day, quote_basis_factor=Decimal(1),
        provider="x09-local-synthetic", session_dates=(day,), suspended_dates=(), cutoff=close_time,
    )
    series = admit_qfq_daily(raw_bars=(bar,), **admission)
    certified, = series.bars
    assert certified.official and certified.price_basis == "QFQ"
    assert certified.received_at == certified.available_at == close_time
    assert series.quote_comparable is True
    evidence = evaluate_schema11_daily_condition(x09_condition, series)
    assert evidence.children[0].outcome == "SATISFIED"

    provisional = DailyBar.model_validate(bar.model_dump() | {"is_official": False})
    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(raw_bars=(provisional,), **admission)
    assert error.value.code == "PRICE_BASIS_UNVERIFIED"

    early = DailyBar.model_validate({
        **bar.model_dump(), "received_at": close_time - timedelta(seconds=1),
    })
    with pytest.raises(ValidationError, match="daily data predates its official close"):
        admit_qfq_daily(raw_bars=(early,), **admission)

    mismatched_quote = admission | {"quote_basis_factor": Decimal(2)}
    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(raw_bars=(bar,), **mismatched_quote)
    assert error.value.code == "PRICE_BASIS_UNVERIFIED"


def test_x09_daily_close_evidence_waits_until_the_evaluation_cutoff_reaches_receipt():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_data import DailyAdmissionError, admit_qfq_daily

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    confirmation, = (row for row in truth["obligations"] if row["id"] == "A-NEXT")
    assert source.decode("utf-8")[389:394] == "日线确认后"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    rule, = plan.ordinary_rules
    expected = confirmation["candidate_fields"]["/ordinary_rules/0/confirmation/kind"]
    assert rule.confirmation.kind == expected == "OFFICIAL_DAILY_CLOSE"

    day = date(2026, 11, 9)
    close_time = datetime.combine(day, time(15), SH)
    received_at = close_time + timedelta(seconds=1)
    bar = DailyBar(
        symbol=plan.symbol, trade_date=day, open_fen=1125, high_fen=1126,
        low_fen=1124, close_fen=1125, volume_shares=100, amount_yuan=Decimal(0),
        is_official=True, received_at=received_at,
    )
    admission = dict(
        raw_bars=(bar,), factors={day: Decimal(1)}, adjustment_as_of=day,
        quote_basis_factor=Decimal(1), provider="x09-local-synthetic",
        session_dates=(day,), suspended_dates=(),
    )
    with pytest.raises(DailyAdmissionError) as error:
        admit_qfq_daily(cutoff=close_time, **admission)
    assert error.value.code == "DAILY_SESSION_OR_BASIS_UNVERIFIED"
    assert "daily data is unavailable at evaluation cutoff" in str(error.value.__cause__)

    series = admit_qfq_daily(cutoff=received_at, **admission)
    certified, = series.bars
    assert certified.official and certified.price_basis == "QFQ"
    assert certified.received_at == certified.available_at == series.cutoff == received_at
    evidence = evaluate_schema11_daily_condition(rule.condition, series)
    assert evidence.children[0].outcome == "SATISFIED"


@pytest.mark.parametrize("closes,volume,high,rsi,expected", [
    ([1100, 1175] + [1125] * 19, 100, None, "60", "SATISFIED"),
    ([1100, 1175] + [1125] * 19, 101, None, "60", "UNSATISFIED"),
    ([1100, 1175] + [1150] * 19, 101, None, "75", "SATISFIED"),
    ([1050, 1125] + [1100] * 19, 101, 1200, "75", "SATISFIED"),
    ([1000] * 21, 100, 1200, None, "SATISFIED"),
    ([1125] * 21, 100, None, None, "SATISFIED"),
    ([1125] * 21, 101, None, None, "MISSING_INPUT"),
    ([1125] * 14, 100, None, None, "MISSING_INPUT"),
    ([1000, 1075] + [1050] * 19, 101, None, "75", "UNSATISFIED"),
    ([1100, 1175] + [1150] * 19, 101, 1201, "75", "UNSATISFIED"),
    ([999] * 21, 100, None, None, "UNSATISFIED"),
])
def test_schema11_x09_daily_graph_evaluates_certified_price_volume_and_rsi(
    x09_condition, closes, volume, high, rsi, expected,
):
    from trade_plan_monitor.decision import daily_conditions

    series = _x09_series(closes, volume, last_high=high)
    measured = calculate_daily_ta_v2(series)[-1]["RSI14"]
    assert measured == (None if rsi is None else Decimal(rsi))
    result = daily_conditions.evaluate_schema11_daily_condition(x09_condition, series)
    assert result.outcome == expected
    assert result.condition.model_dump(mode="json") == x09_condition.model_dump(mode="json")
    wire = result.model_dump_json()
    assert daily_conditions.Schema11DailyConditionEvidence.model_validate_json(wire) == result
    quantity, exception = result.children[2].children
    indicator = exception.children[1]
    assert indicator.condition.reference.as_of is None
    assert indicator.condition.reference.source == "RSI14>60"
    if len(closes) > 20:
        assert tuple(map(Decimal, quantity.operands)) == (
            Decimal(volume), Decimal(100), Decimal(volume) / 100, Decimal(1),
        )
        assert len(quantity.bar_ids) == 21
    else:
        assert quantity.reason == "DAILY_HISTORY_MISSING"
    if rsi is None:
        assert indicator.reason == "INDICATOR_HISTORY_OR_PARAMETERS_UNVERIFIED"
    else:
        assert tuple(map(Decimal, indicator.operands)) == (Decimal(rsi), Decimal(60))
        assert indicator.outcome == ("SATISFIED" if Decimal(rsi) > 60 else "UNSATISFIED")


def test_x09_ma20_first_value_requires_twenty_certified_daily_observations():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    formula, = (row for row in truth["obligations"] if row["id"] == "P-FORMULA")
    assert source.decode("utf-8")[127:135] == "MA20周期20"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    formula_version = formula["candidate_fields"]["/monitoring/indicator_formula_version"]
    assert plan.monitoring.indicator_formula_version == formula_version == "daily-ta-v2"
    assert PARAMETERS["MA20"] == {"period": 20}

    full = _x09_series([1105] + [1125] * 19, 100)
    payload = full.model_dump()
    payload["bars"] = payload["bars"][1:]
    payload["session_dates"] = payload["session_dates"][1:]
    short = DailySeries.model_validate(payload)
    assert (len(short.bars), len(full.bars)) == (19, 20)
    assert short.bars == full.bars[1:] and short.symbol == full.symbol == plan.symbol
    assert short.suspended_dates == full.suspended_dates == ()

    assert calculate_daily_ta_v2(short)[-1]["MA20"] is None
    calculated = calculate_daily_ta_v2(full)
    assert all(row["MA20"] is None for row in calculated[:-1])
    assert calculated[-1]["MA20"] == Decimal("11.24")


def test_x09_ma60_excludes_observations_outside_the_sixty_session_window():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    formula, = (row for row in truth["obligations"] if row["id"] == "P-FORMULA")
    assert source.decode("utf-8")[136:144] == "MA60周期60"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    formula_version = formula["candidate_fields"]["/monitoring/indicator_formula_version"]
    assert plan.monitoring.indicator_formula_version == formula_version == "daily-ta-v2"
    assert PARAMETERS["MA60"] == {"period": 60}

    longer = _x09_series([2900, 1700] + [1100] * 59, 100)
    payload = longer.model_dump()
    payload["bars"] = payload["bars"][1:]
    payload["session_dates"] = payload["session_dates"][1:]
    window = DailySeries.model_validate(payload)
    assert (len(window.bars), len(longer.bars)) == (60, 61)
    assert window.bars == longer.bars[1:] and window.symbol == longer.symbol == plan.symbol
    assert window.suspended_dates == longer.suspended_dates == ()
    assert longer.bars[0].close == Decimal(2900)

    for series in (window, longer):
        assert calculate_daily_ta_v2(series)[-1]["MA60"] == Decimal("11.10")


def test_x09_rsi14_first_value_requires_fifteen_certified_daily_observations(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    formula, = (row for row in truth["obligations"] if row["id"] == "P-FORMULA")
    assert source.decode("utf-8")[145:154] == "RSI14周期14"
    formula_version = formula["candidate_fields"]["/monitoring/indicator_formula_version"]
    assert formula_version == "daily-ta-v2"
    assert PARAMETERS["RSI14"] == {"period": 14}

    full = _x09_series([1025, 1175] + [1125] * 13, 101, last_high=1200)
    payload = full.model_dump()
    payload["bars"] = payload["bars"][1:]
    payload["session_dates"] = payload["session_dates"][1:]
    short = DailySeries.model_validate(payload)
    assert (len(short.bars), len(full.bars)) == (14, 15)
    assert short.bars == full.bars[1:]
    assert short.suspended_dates == full.suspended_dates == ()

    for series, rsi, buy_outcome in (
        (short, None, "MISSING_INPUT"),
        (full, Decimal(75), "SATISFIED"),
    ):
        assert calculate_daily_ta_v2(series)[-1]["RSI14"] == rsi
        result = evaluate_schema11_daily_condition(x09_condition, series)
        volume, exception = result.children[2].children
        indicator = exception.children[1]
        assert indicator.condition.formula_version == formula_version
        assert indicator.condition.parameters == PARAMETERS["RSI14"]
        assert (volume.outcome, volume.reason) == ("MISSING_INPUT", "DAILY_HISTORY_MISSING")
        assert indicator.outcome == exception.outcome == result.outcome == buy_outcome


def test_x09_macd_comparison_requires_five_hundred_certified_daily_observations():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.domain.daily_plan_models import DailyIndicatorCompare, FixedDailyReference
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    formula, = (row for row in truth["obligations"] if row["id"] == "P-FORMULA")
    assert source.decode("utf-8")[155:166] == "MACD至少500观察"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    minimum = plan.monitoring.macd_min_observations
    assert minimum == formula["candidate_fields"]["/monitoring/macd_min_observations"] == 500

    full = _x09_series([1125] * 500, 100)
    payload = full.model_dump()
    payload["bars"] = payload["bars"][1:]
    payload["session_dates"] = payload["session_dates"][1:]
    short = DailySeries.model_validate(payload)
    assert (len(short.bars), len(full.bars)) == (499, 500)
    assert short.bars == full.bars[1:] and short.symbol == full.symbol == plan.symbol

    comparison = DailyIndicatorCompare(
        type="DAILY_INDICATOR_COMPARE", indicator="MACD_DIF",
        formula_version=plan.monitoring.indicator_formula_version,
        parameters=PARAMETERS["MACD_DIF"], offset=0, comparator="GTE",
        reference=FixedDailyReference(
            mode="FIXED", value=Decimal(0), unit="INDICATOR",
            as_of=full.bars[-1].trade_date, source="Synthetic zero reference",
        ),
    )
    assert calculate_daily_ta_v2(short)[-1]["MACD_DIF"] == Decimal(0)
    missing = evaluate_daily_condition(comparison, short, macd_min_observations=minimum)
    assert missing.outcome == "MISSING_INPUT"
    assert missing.reason == "INDICATOR_HISTORY_OR_PARAMETERS_UNVERIFIED"

    eligible = evaluate_daily_condition(comparison, full, macd_min_observations=minimum)
    assert eligible.outcome == "SATISFIED"
    assert tuple(map(Decimal, eligible.operands)) == (Decimal(0), Decimal(0))


def test_x09_rsi_exception_can_satisfy_buy_when_volume_history_is_missing(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    waiver, = (row for row in truth["obligations"] if row["id"] == "A-WAIVER")
    assert waiver["span"] == [536, 544]

    raw = _x09_series([1025, 1175] + [1125] * 18, 101, last_high=1200).model_dump()
    # Share one valid OHLC range for both first closes.
    raw["bars"][0]["high"] = 1101
    for first_close, rsi, exception_outcome, buy_outcome in (
        (1025, 75, "SATISFIED", "SATISFIED"),
        (1100, 60, "UNSATISFIED", "MISSING_INPUT"),
    ):
        raw["bars"][0]["close"] = first_close
        series = DailySeries.model_validate(raw)
        assert len(series.bars) == 20
        assert tuple(bar.trade_date for bar in series.bars) == series.session_dates
        assert series.suspended_dates == ()
        day = series.bars[-1]
        assert (day.close, day.high) == (1125, 1200)

        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        exception_close, indicator = exception.children
        assert floor.outcome == cap.outcome == exception_close.outcome == "SATISFIED"
        assert (volume.outcome, volume.reason) == ("MISSING_INPUT", "DAILY_HISTORY_MISSING")
        assert tuple(map(Decimal, indicator.operands)) == (Decimal(rsi), Decimal(60))
        assert exception.outcome == exception_outcome
        assert result.outcome == buy_outcome


def test_schema11_missing_series_is_explicit_and_legacy_evaluator_cannot_opt_in(
    x09_condition, recwarn,
):
    from trade_plan_monitor.decision import daily_conditions
    from trade_plan_monitor.domain.daily_plan_models import DailyIndicatorCompare

    result = daily_conditions.evaluate_schema11_daily_condition(x09_condition, None)
    assert result.outcome == "MISSING_INPUT"
    assert result.children[0].reason == "PRICE_BASIS_UNVERIFIED"
    with pytest.raises(ValueError):
        daily_conditions.DailyConditionEvidence.model_validate_json(result.model_dump_json())

    def permissive_evidence(**_):
        pytest.fail("legacy evaluator must reject a Schema11 node before building evidence")

    leaf = x09_condition.conditions[2].conditions[1].conditions[1]
    nested = DailyAll.model_construct(type="ALL", conditions=(leaf,))
    legacy_leaf = DailyIndicatorCompare.model_construct(
        **{**leaf.model_dump(mode="python"), "reference": leaf.reference},
    )
    for condition in (x09_condition, leaf, nested, legacy_leaf):
        with pytest.raises(TypeError, match="Schema11"):
            evaluate_daily_condition(condition, None, evidence_model=permissive_evidence)
    assert not recwarn


def test_x09_outer_close_floor_includes_one_thousand_fen(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-FLOOR")
    assert obligation["span"] == [439, 453]
    assert source.decode("utf-8")[439:453] == "官方日K收盘>=10.00元"
    close_path = "/ordinary_rules/0/condition/conditions/0/reference/value"
    threshold = Decimal(obligation["candidate_fields"][close_path])
    assert threshold == Decimal(1000)

    raw = _x09_series([1100, 1050] + [1000] * 19, 100, last_high=1200).model_dump()
    for close, outcome in ((1000, "SATISFIED"), (999, "UNSATISFIED")):
        raw["bars"][-1]["close"] = Decimal(close)
        series = DailySeries.model_validate(raw)
        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        assert cap.outcome == volume.outcome == volume_group.outcome == "SATISFIED"
        assert exception.outcome == "UNSATISFIED"
        assert floor.condition.comparator == "GTE"
        assert tuple(map(Decimal, floor.operands)) == (Decimal(close), threshold)
        assert floor.outcome == result.outcome == outcome


def test_x09_outer_intraday_high_cap_applies_to_rsi_exception(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-HIGH")
    assert obligation["span"] == [454, 466]
    assert source.decode("utf-8")[454:466] == "日内最高<=12.00元"
    high_path = "/ordinary_rules/0/condition/conditions/1/reference/value"
    threshold = Decimal(obligation["candidate_fields"][high_path])
    assert threshold == Decimal(1200)

    raw = _x09_series([1025, 1175] + [1125] * 19, 101, last_high=1200).model_dump()
    for high, outcome in ((1200, "SATISFIED"), (1201, "UNSATISFIED")):
        raw["bars"][-1]["high"] = Decimal(high)
        series = DailySeries.model_validate(raw)
        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        assert floor.outcome == exception.outcome == volume_group.outcome == "SATISFIED"
        assert volume.outcome == "UNSATISFIED"
        assert cap.condition.comparator == "LTE"
        assert tuple(map(Decimal, cap.operands)) == (Decimal(high), threshold)
        assert cap.outcome == result.outcome == outcome


def test_x09_volume_exception_requires_its_inclusive_close_floor(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-EXCEPTION-CLOSE")
    assert obligation["span"] == [517, 527]
    assert source.decode("utf-8")[517:527] == "收盘>=11.00元"
    close_path = "/ordinary_rules/0/condition/conditions/2/conditions/1/conditions/0/reference/value"
    threshold = Decimal(obligation["candidate_fields"][close_path])
    assert threshold == Decimal(1100)

    raw = _x09_series([1050, 1125] + [1100] * 19, 101, last_high=1200).model_dump()
    for close, outcome in ((1100, "SATISFIED"), (1099, "UNSATISFIED")):
        raw["bars"][-1]["close"] = Decimal(close)
        series = DailySeries.model_validate(raw)
        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        exception_close, rsi = exception.children
        assert floor.outcome == cap.outcome == rsi.outcome == "SATISFIED"
        assert volume.outcome == "UNSATISFIED"
        assert tuple(map(Decimal, volume.operands[:2])) == (Decimal(101), Decimal(100))
        assert exception_close.condition.comparator == "GTE"
        assert tuple(map(Decimal, exception_close.operands)) == (Decimal(close), threshold)
        assert exception_close.outcome == exception.outcome == result.outcome == outcome


def test_x09_prior_volume_exclusion_of_d_changes_the_normal_path(x09_condition):
    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    raw = _x09_series([1125] * 21, 100).model_dump()
    raw["bars"][0]["volume_shares"] = 81
    series = DailySeries.model_validate(raw)
    result = evaluate_schema11_daily_condition(x09_condition, series)
    volume, exception = result.children[2].children
    assert volume.outcome == "UNSATISFIED"
    assert Decimal(volume.operands[1]) == Decimal("99.05")
    assert volume.bar_ids[1:] == tuple(bar.bar_id for bar in series.bars[:-1])
    assert exception.outcome == result.outcome == "MISSING_INPUT"
    # A wrong 20-session mean including D drops the first bar and wrongly passes.
    wrong_mean = sum(bar.volume_shares for bar in series.bars[-20:]) / 20
    assert wrong_mean == 100 == series.bars[-1].volume_shares


def test_x09_prior_twenty_volume_window_excludes_the_twenty_first_session(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-VOLUME")
    assert obligation["span"] == [496, 509]
    assert source.decode("utf-8")[496:509] == "D成交量<=此前20日均量"
    window_path = "/ordinary_rules/0/condition/conditions/2/conditions/0/window"
    window = obligation["candidate_fields"][window_path]

    raw = _x09_series([1150] + [1125] * 21, 101, last_high=1200).model_dump()
    for outside_volume in (100, 121):
        raw["bars"][0]["volume_shares"] = outside_volume
        series = DailySeries.model_validate(raw)
        assert len(series.bars) == len(series.session_dates) == 22
        assert series.suspended_dates == ()
        _, *prior, day = series.bars

        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        assert floor.outcome == cap.outcome == "SATISFIED"
        assert exception.outcome == volume.outcome == result.outcome == "UNSATISFIED"
        assert volume.condition.window == window == len(prior) == 20
        assert tuple(map(Decimal, volume.operands[:2])) == (Decimal(101), Decimal(100))
        assert volume.bar_ids == (day.bar_id, *(bar.bar_id for bar in prior))


def test_x09_current_volume_evaluation_reports_a_zero_baseline_as_missing(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    volume_obligation, = (row for row in truth["obligations"] if row["id"] == "A-VOLUME")
    assert volume_obligation["span"] == [496, 509]

    raw = _x09_series([1100, 1175] + [1125] * 19, 0, last_high=1200).model_dump()
    for bar in raw["bars"]:
        bar["volume_shares"] = 0
    for oldest_volume, outcome, reason, operands in (
        (0, "MISSING_INPUT", "ZERO_VOLUME_BASELINE", ()),
        (20, "SATISFIED", None, (0, 1, 0, 1)),
    ):
        raw["bars"][0]["volume_shares"] = oldest_volume
        series = DailySeries.model_validate(raw)
        assert len(series.bars) == 21
        assert tuple(bar.trade_date for bar in series.bars) == series.session_dates
        assert series.suspended_dates == ()
        assert series.bars[-1].volume_shares == 0

        result = evaluate_schema11_daily_condition(x09_condition, series)
        floor, cap, volume_group = result.children
        volume, exception = volume_group.children
        assert floor.outcome == cap.outcome == "SATISFIED"
        assert tuple(map(Decimal, exception.children[1].operands)) == (Decimal(60), Decimal(60))
        assert exception.outcome == "UNSATISFIED"
        assert volume.condition.window == 20
        assert volume.outcome == result.outcome == outcome
        assert volume.reason == reason
        assert tuple(map(Decimal, volume.operands)) == operands


def _x09_session_volume_payload(sessions):
    day = sessions[-1]
    raw = _x09_series([1000] * len(sessions), 101, last_high=1200).model_dump()
    raw.update(
        session_dates=sessions, adjustment_as_of=day,
        cutoff=datetime.combine(day, time(16), SH),
    )
    for bar, session in zip(raw["bars"], sessions, strict=True):
        stamp = datetime.combine(session, time(16), SH)
        bar.update(trade_date=session, adjustment_as_of=day, available_at=stamp, received_at=stamp)
    return raw


def test_x09_daily_references_follow_sessions_across_a_weekend(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    session_obligation, = (row for row in truth["obligations"] if row["id"] == "P-SESSION")
    assert session_obligation["span"] == [167, 179]
    assert session_obligation["quote"] == "D是本日，D-1是前日。"

    day = date(2026, 11, 9)
    previous_session = date(2026, 11, 6)
    dates = tuple(day - timedelta(days=offset) for offset in range(28, -1, -1))
    sessions = tuple(session for session in dates if session.weekday() < 5)
    assert len(sessions) == 21 and sessions[-2:] == (previous_session, day)

    raw = _x09_session_volume_payload(sessions)
    raw["bars"][-2]["volume_shares"] = 120
    series = DailySeries.model_validate(raw)
    result = evaluate_schema11_daily_condition(x09_condition, series)

    assert result.children[0].session_dates == (day,)
    volume = result.children[2].children[0]
    assert volume.session_dates == (day, *sessions[:-1])
    assert tuple(map(Decimal, volume.operands[:2])) == (Decimal(101), Decimal(101))
    assert volume.outcome == "SATISFIED"

    missing_friday = {**raw, "bars": (*raw["bars"][:-2], raw["bars"][-1])}
    with pytest.raises(ValueError, match="scheduled daily observations are missing or uncertified"):
        DailySeries.model_validate(missing_friday)


def test_x09_current_daily_evaluation_uses_the_previous_bar_when_d_is_missing():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.market_data.daily_data import admit_qfq_daily

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    session_obligation, = (row for row in truth["obligations"] if row["id"] == "P-SESSION")
    assert session_obligation["span"] == [167, 179]
    assert source.decode("utf-8")[167:171] == "D是本日"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    rule, = plan.ordinary_rules

    day, previous_session = date(2026, 11, 9), date(2026, 11, 6)
    dates = tuple(day - timedelta(days=offset) for offset in range(28, -1, -1))
    sessions = tuple(session for session in dates if session.weekday() < 5)
    assert len(sessions) == 21 and sessions[-2:] == (previous_session, day)
    closes = [1025, 1175] + [1125] * 18 + [999]
    bars = tuple(
        DailyBar(
            symbol=plan.symbol, trade_date=session, open_fen=close, high_fen=close + 1,
            low_fen=close - 1, close_fen=close, volume_shares=100, amount_yuan=Decimal(0),
            is_official=True, received_at=datetime.combine(session, time(15), SH),
        )
        for session, close in zip(sessions, closes, strict=True)
    )
    cutoff = bars[-1].received_at
    admission = dict(
        factors={session: Decimal(1) for session in sessions}, adjustment_as_of=day,
        quote_basis_factor=Decimal(1), provider="x09-local-synthetic",
        session_dates=sessions, suspended_dates=(), cutoff=cutoff,
    )
    # Characterize the trailing gap while keeping D in the supplied calendar.
    for raw_bars, used_session, used_close, outcome in (
        (bars, day, 999, "UNSATISFIED"),
        (bars[:-1], previous_session, 1125, "SATISFIED"),
    ):
        series = admit_qfq_daily(raw_bars=raw_bars, **admission)
        assert series.session_dates == sessions and series.cutoff == cutoff
        result = evaluate_schema11_daily_condition(rule.condition, series)
        floor = result.children[0]
        assert floor.session_dates == (used_session,)
        assert floor.bar_ids == (series.bars[-1].bar_id,)
        assert tuple(map(Decimal, floor.operands)) == (Decimal(used_close), Decimal(1000))
        assert floor.outcome == result.outcome == outcome


def test_x09_current_volume_window_skips_a_suspended_previous_session(x09_condition):
    from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    volume_obligation, = (row for row in truth["obligations"] if row["id"] == "A-VOLUME")
    assert volume_obligation["span"] == [496, 509]
    assert volume_obligation["quote"] == "D成交量<=此前20日均量"

    day = date(2026, 11, 9)
    suspended = date(2026, 11, 6)
    outside_window = date(2026, 10, 9)
    dates = (
        outside_window + timedelta(days=offset)
        for offset in range((day - outside_window).days + 1)
    )
    sessions = tuple(session for session in dates if session.weekday() < 5)
    assert len(sessions) == 22 and sessions[-2:] == (suspended, day)

    raw = _x09_session_volume_payload(sessions)
    raw["suspended_dates"] = (suspended,)
    raw["bars"][0]["volume_shares"] = 120
    raw["bars"] = (*raw["bars"][:-2], raw["bars"][-1])

    # Characterize the current bar-count window while the suspension policy is unresolved.
    fixed_window = DailySeries.model_validate({
        **raw, "session_dates": sessions[1:], "bars": raw["bars"][1:],
    })
    assert len(fixed_window.bars) - 1 == 19
    result = evaluate_schema11_daily_condition(x09_condition, fixed_window)
    volume = result.children[2].children[0]
    assert volume.condition.window == 20
    assert volume.outcome == "MISSING_INPUT"
    assert volume.reason == "DAILY_HISTORY_MISSING"

    with_earlier_bar = DailySeries.model_validate(raw)
    result = evaluate_schema11_daily_condition(x09_condition, with_earlier_bar)
    volume = result.children[2].children[0]
    assert volume.session_dates == (day, *sessions[:-2])
    assert volume.session_dates[1] == outside_window
    assert volume.session_dates[-1] == date(2026, 11, 5)
    assert tuple(map(Decimal, volume.operands[:2])) == (Decimal(101), Decimal(101))
    assert volume.outcome == "SATISFIED"


@pytest.mark.parametrize(("close", "outcome"), [
    (2658, "SATISFIED"),
    (2659, "UNSATISFIED"),
    (2660, "UNSATISFIED"),
    (None, "MISSING_INPUT"),
])
def test_x01_retained_advisory_uses_only_the_strict_official_close(close, outcome):
    from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
    from trade_plan_monitor.domain.daily_plan_validation import (
        daily_draft_content_sha256,
        load_daily_draft_json,
    )

    evidence = (Path(__file__).resolve().parents[2] / "docs/verification/evidence"
                / "2026-10-23-shennong-current-plan")
    source_bytes = (evidence / "A.txt").read_bytes()
    assert sha256(source_bytes).hexdigest() == (
        "f1934fd9fa28b40758172ec199fab8ebae608bbe9deb175fd35546763b8eef1a"
    )
    source = source_bytes.decode("utf-8")
    assert source[303:308] == "无普通规则"
    assert source[310:315] == "无风险分支"
    assert source[349:359] == "rule_id=A1"
    assert source[436:459] == "condition.comparator=LT"
    assert source[460:498] == "confirmation.kind=OFFICIAL_DAILY_CLOSE"
    assert source[536:585] == 'mode=FIXED value="2659" unit=FEN as_of=2026-10-15'

    # The archived mapping belongs to a different source. Reuse only the pinned draft.
    readback = json.loads((evidence / "draft-save/saved-draft-readback.json").read_bytes())
    draft = load_daily_draft_json(readback["plan_json"])
    assert daily_draft_content_sha256(draft) == (
        "f7e3b8c06121667b06af89c1cb3375c2e914c60c0e7275d3e7681ebdf4c96eb6"
    )
    assert (draft.symbol, draft.market, draft.activation.mode) == ("605296.SH", "SSE", "MANUAL")
    assert draft.position.max_qty == 300 and draft.levels is None
    assert draft.position.core_target_qty is draft.position.tactical_target_qty is None
    assert draft.ordinary_rules == draft.risk_branches == ()
    alert, = draft.alert_rules
    assert (alert.rule_id, alert.kind, alert.confirmation.kind) == (
        "A1", "RISK_ALERT", "OFFICIAL_DAILY_CLOSE",
    )
    condition = alert.condition
    assert (condition.type, condition.field, condition.offset, condition.comparator) == (
        "DAILY_PRICE_COMPARE", "close", 0, "LT",
    )
    reference = condition.reference
    assert (reference.mode, reference.value, reference.unit, reference.as_of) == (
        "FIXED", Decimal(2659), "FEN", date(2026, 10, 15),
    )

    series = None
    if close is not None:
        sample, _ = synthetic_series(1)
        day = date(2026, 10, 23)
        stamp = datetime(2026, 10, 23, 16, tzinfo=SH)
        bar = sample.bars[0].model_dump() | {
            "symbol": draft.symbol, "trade_date": day, "adjustment_as_of": day,
            "open": close, "high": close + 1, "low": close - 1, "close": close,
            "available_at": stamp, "received_at": stamp,
        }
        series = DailySeries.model_validate(sample.model_dump() | {
            "symbol": draft.symbol, "bars": (bar,), "session_dates": (day,),
            "adjustment_as_of": day, "cutoff": stamp,
        })
    result = evaluate_unified_condition(condition, series)
    assert result.outcome == outcome
    if series is None:
        assert result.reason == "PRICE_BASIS_UNVERIFIED" and result.bar_ids == ()
    else:
        assert result.bar_ids == (series.bars[0].bar_id,)
        assert result.operands == (str(close), "2659")


@pytest.mark.parametrize(("close", "alert_outcome", "buy_outcome"), [
    (899, "SATISFIED", "UNSATISFIED"),
    (900, "UNSATISFIED", "UNSATISFIED"),
    (None, "MISSING_INPUT", "MISSING_INPUT"),
])
def test_x09_daily_alert_condition_is_separate_from_buy(close, alert_outcome, buy_outcome):
    from tests.unit.test_unified_plan_domain import _schema11_x09, _x09_truth

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    truth, _ = _x09_truth()
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    alert, = plan.alert_rules
    buy, = plan.ordinary_rules
    alert_oracle, = (row for row in truth["obligations"] if row["id"] == "A-ALERT")
    assert alert_oracle["obligation"] == "ADVISORY_ONLY_NO_SELL_OR_DEACTIVATION"
    assert alert.kind == "RISK_ALERT" and buy.side == "BUY" and not plan.risk_branches
    series = None if close is None else _x09_series([close] * 21, 100)
    assert evaluate_schema11_daily_condition(alert.condition, series).outcome == alert_outcome
    assert evaluate_schema11_daily_condition(buy.condition, series).outcome == buy_outcome


def test_x09_alert_uses_official_close_when_intraday_low_crosses_threshold():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_conditions import evaluate_schema11_daily_condition
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "A-ALERT")
    assert obligation["span"] == [588, 629]
    assert source.decode("utf-8")[588:629].startswith("若官方收盘<9.00元，")
    fields = obligation["candidate_fields"]
    threshold = Decimal(fields["/alert_rules/0/condition/reference/value"])

    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    alert, = plan.alert_rules
    assert alert.confirmation.kind == fields["/alert_rules/0/confirmation/kind"] == "OFFICIAL_DAILY_CLOSE"
    condition = alert.condition
    assert condition.field == fields["/alert_rules/0/condition/field"] == "close"
    assert condition.comparator == fields["/alert_rules/0/condition/comparator"] == "LT"
    assert condition.reference.value == threshold == Decimal(900)

    raw = _x09_series([900], 100).model_dump()
    bar = raw["bars"][0]
    for low, close, outcome in (
        (900, 900, "UNSATISFIED"),
        (899, 900, "UNSATISFIED"),
        (899, 899, "SATISFIED"),
    ):
        bar.update(low=Decimal(low), close=Decimal(close))
        series = DailySeries.model_validate(raw)
        result = evaluate_schema11_daily_condition(condition, series)
        assert result.bar_ids == (series.bars[0].bar_id,)
        assert tuple(map(Decimal, result.operands)) == (Decimal(close), threshold)
        assert result.outcome == outcome


def test_x09_alert_price_literal_matches_exact_fen_denomination():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.ai.source_literal_sentences import x09_daily_alert
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json

    truth, source_bytes = _x09_truth()
    _assert_x09_truth_source(truth, source_bytes)
    source = source_bytes.decode("utf-8")
    denomination, = (row for row in truth["obligations"] if row["id"] == "P-DENOMINATION")
    assert denomination["span"] == [71, 84]
    assert source[71:84] == "价格为人民币元，精确到分。"

    alert_oracle, = (row for row in truth["obligations"] if row["id"] == "A-ALERT")
    alert_span = tuple(alert_oracle["span"])
    match, parsed = x09_daily_alert(source, alert_span)
    assert match["price"] == "9.00"
    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    alert, = plan.alert_rules
    reference = alert.condition.reference
    assert (parsed["reference"]["unit"], parsed["reference"]["value"]) == (
        reference.unit, reference.value,
    ) == ("FEN", 900)

    sentence = source[slice(*alert_span)]
    one_fen_higher = sentence.replace("9.00元", "9.01元", 1)
    _, parsed = x09_daily_alert(one_fen_higher, (0, len(one_fen_higher)))
    assert (parsed["reference"]["unit"], parsed["reference"]["value"]) == ("FEN", 901)

    sub_fen = sentence.replace("9.00元", "9.005元", 1)
    with pytest.raises(ValueError, match="retained X09 daily alert sentence is invalid"):
        x09_daily_alert(sub_fen, (0, len(sub_fen)))


def test_x09_fractional_fen_alert_roundtrips_and_fails_retained_source_check():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.ai.source_coverage import analyze_schema11_source_offline
    from trade_plan_monitor.domain.daily_plan_validation import (
        dump_schema11_draft_json,
        load_schema11_draft_json,
    )
    from trade_plan_monitor.domain.plan_codec import (
        dump_schema11_plan_json,
        load_schema11_plan_json,
    )

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    options = {
        "source_sha256": truth["source"]["sha256"],
        "relationship_span": (433, 588),
        "rsi_span": (528, 536),
        "alert_span": (588, 629),
    }
    raw = _schema11_x09()
    original = load_schema11_draft_json(json.dumps(raw))
    reference = original.alert_rules[0].condition.reference
    assert (reference.unit, reference.value) == ("FEN", Decimal(900))
    result = analyze_schema11_source_offline(original, source, **options)
    assert result.alert.span == options["alert_span"]
    assert result.status == "PARTIAL_OFFLINE"
    assert result.authority_granted is False

    raw["alert_rules"][0]["condition"]["reference"]["value"] = "900.1"
    payload = json.dumps(raw)
    plan_json = dump_schema11_plan_json(load_schema11_plan_json(payload))
    draft_json = dump_schema11_draft_json(load_schema11_draft_json(payload))
    plan = load_schema11_plan_json(plan_json)
    draft = load_schema11_draft_json(draft_json)
    for document, reread in ((plan_json, plan), (draft_json, draft)):
        reference = reread.alert_rules[0].condition.reference
        encoded_reference = json.loads(document)["alert_rules"][0]["condition"]["reference"]
        assert encoded_reference["value"] == "900.1"
        assert (reference.unit, reference.value) == ("FEN", Decimal("900.1"))

    with pytest.raises(ValueError, match="^candidate does not match the retained X09 daily alert$"):
        analyze_schema11_source_offline(draft, source, **options)


def _x09_buy_grid_evidence():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.domain.market_quantity_rules import official_buy_grid
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.domain.plan_hash import schema11_plan_content_sha256

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    grid_obligation, = (row for row in truth["obligations"] if row["id"] == "P-GRID")
    assert grid_obligation["span"] == [180, 219]

    plan = load_schema11_plan_json(json.dumps(_schema11_x09()))
    assert schema11_plan_content_sha256(plan) == (
        "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"
    )
    buy, = plan.ordinary_rules
    assert (plan.symbol, buy.side, buy.quantity) == ("600000.SH", "BUY", 100)

    grid = official_buy_grid(plan.symbol, date(2026, 11, 3))
    assert grid is not None and (grid.minimum, grid.increment) == (100, 100)
    assert grid.version == "cn-equity-buy-grid-2026-07-06"
    assert grid.content_hash == "1d876e3d60ce25581263c35e9a5037933eff827943b553942aa14dfa3327daf4"
    return source.decode("utf-8"), plan, grid


def test_x09_fixed_buy_quantity_matches_the_buy_grid_intersection():
    from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor

    source, plan, grid = _x09_buy_grid_evidence()
    planned_qty = plan.ordinary_rules[0].quantity
    assert source[180:212] == (
        "交易按已核实官方最小买入量和递增单位，并与正100股模拟网格相交"
    )
    assert legal_quantity_floor(
        planned_qty, minimum=grid.minimum, increment=grid.increment,
    ) == planned_qty

    for minimum, increment in ((200, 100), (50, 100)):
        assert legal_quantity_floor(planned_qty, minimum=minimum, increment=increment) is None


def test_x09_fixed_buy_quantity_pauses_when_a_grid_rule_is_unknown():
    from trade_plan_monitor.decision.quantity_policy import calculate_quantity

    source, plan, grid = _x09_buy_grid_evidence()
    planned_qty = plan.ordinary_rules[0].quantity
    assert source[213:218] == "未知就暂停"
    for minimum, increment, expected in (
        (grid.minimum, grid.increment, (100, 100, ())),
        (None, grid.increment, (None, 0, ("MARKET_RULES_UNKNOWN",))),
        (grid.minimum, None, (None, 0, ("MARKET_RULES_UNKNOWN",))),
    ):
        # Hold the sizing factor at one and the other gates open to isolate the rule inputs.
        result = calculate_quantity(
            base_quantity=planned_qty, regime="NORMAL_TRANSITION", minimum=minimum,
            increment=increment, capacity=planned_qty, condition="SATISFIED",
            risk="UNSATISFIED", route_blocker=None,
        )
        assert result.base_quantity == planned_qty == 100
        assert (result.minimum, result.increment) == (minimum, increment)
        assert (result.candidate_quantity, result.authorized_quantity, result.blockers) == expected


def test_x09_fixed_buy_quantity_requires_full_position_capacity():
    from trade_plan_monitor.decision.quantity_policy import calculate_quantity

    source, plan, grid = _x09_buy_grid_evidence()
    assert source[318:330] == "最大计划持仓1000股。"
    max_qty = plan.position.max_qty
    assert max_qty == 1000
    planned_qty = plan.ordinary_rules[0].quantity

    for total_qty, expected_capacity, expected_authorized, expected_blockers in (
        (900, 100, 100, ()),
        (901, 99, 0, ("MAX_QUANTITY_CAPACITY",)),
        (None, None, 0, ("POSITION_UNKNOWN",)),
    ):
        capacity = None if total_qty is None else max_qty - total_qty
        result = calculate_quantity(
            base_quantity=planned_qty, regime="NORMAL_TRANSITION", minimum=grid.minimum,
            increment=grid.increment, capacity=capacity, condition="SATISFIED",
            risk="UNSATISFIED", route_blocker=None,
        )
        assert result.base_quantity == result.candidate_quantity == planned_qty == 100
        assert result.capacity == expected_capacity
        assert result.authorized_quantity == expected_authorized
        assert result.blockers == expected_blockers


def test_x09_next_session_selection_and_separate_offline_expiry_oracle():
    from tests.unit.test_unified_plan_domain import (
        _assert_x09_truth_source,
        _schema11_x09,
        _x09_truth,
    )

    from trade_plan_monitor.decision.daily_lifecycle import next_session
    from trade_plan_monitor.domain.plan_codec import load_schema11_plan_json
    from trade_plan_monitor.domain.plan_models import activation_is_eligible_on

    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    expiry_obligation, = (row for row in truth["obligations"] if row["id"] == "A-EXPIRY")
    assert expiry_obligation["span"] == [408, 431]

    candidate = _schema11_x09()
    plan = load_schema11_plan_json(json.dumps(candidate))
    rule, = plan.ordinary_rules
    assert rule.side == "BUY"
    expiry = rule.validity.end_date
    assert expiry == plan.activation.end_date
    assert expiry.isoformat() == expiry_obligation["candidate_fields"]["/ordinary_rules/0/validity/end_date"]
    assert truth["expiry_oracle"] == {
        "next_exchange_session_only": True, "end_inclusive": True,
        "after_end_executable_qty": 0, "missing_next_session_executable_qty": 0,
    }
    # Synthetic sessions isolate rule date eligibility from actual signal expiry.
    before = date(2026, 12, 30)
    after = date(2027, 1, 4)
    assert expiry == date(2026, 12, 31)
    local_calendar = (before, expiry, after)
    last_day_execution = next_session(before, local_calendar)
    assert last_day_execution == expiry
    assert activation_is_eligible_on(rule.validity, last_day_execution)

    after_end_execution = next_session(expiry, local_calendar)
    assert after_end_execution == after
    assert not activation_is_eligible_on(rule.validity, after_end_execution)
    assert next_session(after, local_calendar) is None

    candidate["activation"]["end_date"] = after.isoformat()
    extended_plan = load_schema11_plan_json(json.dumps(candidate))
    extended_rule, = extended_plan.ordinary_rules
    assert extended_rule == rule
    assert activation_is_eligible_on(extended_plan.activation, after_end_execution)
    assert not activation_is_eligible_on(extended_rule.validity, after_end_execution)
