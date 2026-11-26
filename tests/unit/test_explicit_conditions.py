from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, getcontext
from zoneinfo import ZoneInfo

import pytest

from trade_plan_monitor.decision.models import ConditionOutcome, MissingInputCode
from trade_plan_monitor.domain.plan_models import (
    CompletedCloseInRangeCondition,
    ExplicitAllCondition,
    ExplicitAnyCondition,
    VolumeToMeanGteCondition,
)
from trade_plan_monitor.market_data.aggregation import FiveMinuteBar
from trade_plan_monitor.market_data.models import TradingDay

SHANGHAI = ZoneInfo("Asia/Shanghai")


def _bar(end: datetime, volume: int, close: int = 990, symbol: str = "003043.SZ") -> FiveMinuteBar:
    return FiveMinuteBar(
        symbol=symbol,
        bar_end=end,
        open_fen=close,
        high_fen=close,
        low_fen=close,
        close_fen=close,
        volume_shares=volume,
        amount_yuan=Decimal("0"),
    )


def _continuous_bars(current_volume: int, current_close: int = 990) -> tuple[FiveMinuteBar, ...]:
    first = datetime(2026, 9, 14, 9, 40, tzinfo=SHANGHAI)
    volumes = [100, 100, 100, 100, 600, current_volume]
    return tuple(
        _bar(first + timedelta(minutes=5 * index), volume, current_close)
        for index, volume in enumerate(volumes)
    )


def _volume_condition() -> VolumeToMeanGteCondition:
    return VolumeToMeanGteCondition(
        window_bars=5,
        minimum_ratio="1.5",
        history_scope="CONTIGUOUS_TRADING_BARS",
    )


@pytest.mark.parametrize(
    ("volume", "expected"),
    [
        (200, ConditionOutcome.UNSATISFIED),
        (299, ConditionOutcome.UNSATISFIED),
        (300, ConditionOutcome.SATISFIED),
        (301, ConditionOutcome.SATISFIED),
    ],
)
def test_mean_volume_uses_preceding_nonuniform_window_and_exact_equality(
    volume: int,
    expected: ConditionOutcome,
) -> None:
    from trade_plan_monitor.decision.explicit_conditions import evaluate_explicit_condition

    bars = _continuous_bars(volume)
    original_precision = getcontext().prec
    getcontext().prec = 2
    try:
        evidence = evaluate_explicit_condition(
            _volume_condition(),
            bars=bars,
            target_bucket_end=bars[-1].bar_end,
            trading_calendar=(),
            plan_path="rules[0].condition.conditions[1]",
        )
    finally:
        getcontext().prec = original_precision

    assert evidence.outcome is expected
    facts = {fact.key: fact.value for fact in evidence.facts}
    assert facts["sum_volume_shares"] == 1000
    assert facts["mean_volume_shares"] == Decimal("200")
    assert facts["current_volume_shares"] == volume
    assert evidence.bar_ends == tuple(bar.bar_end for bar in bars)


@pytest.mark.parametrize(
    ("close", "expected"),
    [
        (979, False),
        (980, True),
        (981, True),
        (999, True),
        (1000, True),
        (1001, False),
    ],
)
def test_completed_close_range_honors_inclusive_fen_boundaries(
    close: int,
    expected: bool,
) -> None:
    from trade_plan_monitor.decision.explicit_conditions import evaluate_explicit_condition

    bars = _continuous_bars(300, close)
    condition = CompletedCloseInRangeCondition(
        low_fen=980,
        high_fen=1000,
        include_low=True,
        include_high=True,
    )

    evidence = evaluate_explicit_condition(
        condition,
        bars=bars,
        target_bucket_end=bars[-1].bar_end,
        trading_calendar=(),
        plan_path="rules[0].condition.conditions[0]",
    )

    assert (evidence.outcome is ConditionOutcome.SATISFIED) is expected


def test_volume_window_rejects_gap_wrong_order_future_and_mixed_symbol() -> None:
    from trade_plan_monitor.decision.explicit_conditions import evaluate_explicit_condition

    bars = _continuous_bars(300)
    invalid_series = (
        bars[:2] + bars[3:],
        tuple(reversed(bars)),
        bars + (_bar(bars[-1].bar_end + timedelta(minutes=5), 300),),
        bars[:-1] + (_bar(bars[-1].bar_end, 300, symbol="000001.SZ"),),
    )

    for invalid in invalid_series:
        evidence = evaluate_explicit_condition(
            _volume_condition(),
            bars=invalid,
            target_bucket_end=bars[-1].bar_end,
            trading_calendar=(),
            plan_path="rules[0].condition",
        )
        assert evidence.outcome is ConditionOutcome.MISSING_INPUT


def test_volume_window_accepts_lunch_and_confirmed_previous_trading_day_adjacency() -> None:
    from trade_plan_monitor.decision.explicit_conditions import evaluate_explicit_condition

    lunch_ends = [(11, 15), (11, 20), (11, 25), (11, 30), (13, 5), (13, 10)]
    lunch = tuple(
        _bar(
            datetime(2026, 9, 14, hour, minute, tzinfo=SHANGHAI),
            150 if index == len(lunch_ends) - 1 else 100,
        )
        for index, (hour, minute) in enumerate(lunch_ends)
    )
    cross_day_ends = (
            datetime(2026, 9, 11, 14, 45, tzinfo=SHANGHAI),
            datetime(2026, 9, 11, 14, 50, tzinfo=SHANGHAI),
            datetime(2026, 9, 11, 14, 55, tzinfo=SHANGHAI),
            datetime(2026, 9, 11, 15, 0, tzinfo=SHANGHAI),
            datetime(2026, 9, 14, 9, 35, tzinfo=SHANGHAI),
            datetime(2026, 9, 14, 9, 40, tzinfo=SHANGHAI),
        )
    cross_day = tuple(
        _bar(end, 150 if index == len(cross_day_ends) - 1 else 100)
        for index, end in enumerate(cross_day_ends)
    )
    calendar = (
        TradingDay(
            exchange="SZSE",
            cal_date=date(2026, 9, 14),
            is_open=True,
            previous_trade_date=date(2026, 9, 11),
        ),
    )

    for bars, rows in ((lunch, ()), (cross_day, calendar)):
        evidence = evaluate_explicit_condition(
            _volume_condition(),
            bars=bars,
            target_bucket_end=bars[-1].bar_end,
            trading_calendar=rows,
            plan_path="rules[0].condition",
        )
        assert evidence.outcome is ConditionOutcome.SATISFIED

    missing_calendar = evaluate_explicit_condition(
        _volume_condition(),
        bars=cross_day,
        target_bucket_end=cross_day[-1].bar_end,
        trading_calendar=(),
        plan_path="rules[0].condition",
    )
    assert missing_calendar.outcome is ConditionOutcome.MISSING_INPUT
    assert missing_calendar.missing_inputs == (MissingInputCode.TRADING_CALENDAR,)


def test_zero_mean_is_data_and_logical_three_value_semantics_are_scoped() -> None:
    from trade_plan_monitor.decision.explicit_conditions import evaluate_explicit_condition

    first = datetime(2026, 9, 14, 9, 40, tzinfo=SHANGHAI)
    zero_bars = tuple(_bar(first + timedelta(minutes=5 * index), 0) for index in range(6))
    price = CompletedCloseInRangeCondition(
        low_fen=980,
        high_fen=1000,
        include_low=True,
        include_high=True,
    )
    missing_volume_bars = zero_bars[:-2] + zero_bars[-1:]
    any_condition = ExplicitAnyCondition(conditions=(price, _volume_condition()))
    all_condition = ExplicitAllCondition(conditions=(price, _volume_condition()))

    zero = evaluate_explicit_condition(
        _volume_condition(),
        bars=zero_bars,
        target_bucket_end=zero_bars[-1].bar_end,
        trading_calendar=(),
        plan_path="rules[0].condition",
    )
    any_result = evaluate_explicit_condition(
        any_condition,
        bars=missing_volume_bars,
        target_bucket_end=zero_bars[-1].bar_end,
        trading_calendar=(),
        plan_path="rules[0].condition",
    )
    all_result = evaluate_explicit_condition(
        all_condition,
        bars=missing_volume_bars,
        target_bucket_end=zero_bars[-1].bar_end,
        trading_calendar=(),
        plan_path="rules[0].condition",
    )

    assert zero.outcome is ConditionOutcome.SATISFIED
    assert any_result.outcome is ConditionOutcome.SATISFIED
    assert all_result.outcome is ConditionOutcome.MISSING_INPUT


def _schema5_minute_volume_plan(ratio):
    import json

    from tests.unit.test_unified_plan_domain import unified_payload

    from trade_plan_monitor.domain.plan_codec import load_plan_json

    raw = unified_payload()
    raw["ordinary_rules"][0].update(
        side="SELL", zone=None, execution_window="CURRENT_SESSION",
        confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        condition={"type": "ALL", "conditions": [
            {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 950},
            {"type": "MINUTE_VOLUME_TO_MEAN_GTE", "timeframe_minutes": 5, "window_bars": 3,
             "minimum_ratio": ratio, "history_scope": "CONTIGUOUS_TRADING_BARS"},
        ]},
    )
    return load_plan_json(json.dumps(raw))


@pytest.mark.parametrize(("ratio", "threshold"), [("1.5", 150), ("1.50", 150),
                                                ("10", 1000), ("10.0", 1000)])
@pytest.mark.parametrize(("close", "volume_delta", "expected"), [
    (949, 0, "SATISFIED"), (949, -1, "UNSATISFIED"), (950, 0, "UNSATISFIED"),
])
def test_schema5_minute_volume_preserves_decimal_value_and_plan_identity(
    ratio, threshold, close, volume_delta, expected,
):
    from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
    from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
    from trade_plan_monitor.domain.plan_hash import plan_sha256, unified_plan_content_sha256

    plan = _schema5_minute_volume_plan(ratio)
    before = dump_plan_json(plan), plan_sha256(plan), unified_plan_content_sha256(plan)
    assert f'"minimum_ratio":"{ratio}"' in before[0]
    assert dump_plan_json(load_plan_json(before[0])) == before[0]
    condition = plan.ordinary_rules[0].condition
    target = datetime(2026, 9, 14, 10, 0, tzinfo=SHANGHAI)
    bars = tuple(_bar(target - timedelta(minutes=5 * offset), 100, symbol=plan.symbol)
                 for offset in (3, 2, 1))
    bars += (_bar(target, threshold + volume_delta, close=close, symbol=plan.symbol),)
    result = evaluate_unified_condition(condition, None, bars=bars, target=target)
    assert result.outcome == expected
    assert result.children[0].bar_ids[-1] == result.children[1].bar_ids[-1]
    observed_ratio = result.children[1].condition.model_dump(mode="json")["minimum_ratio"]
    assert observed_ratio == ratio
    assert before == (dump_plan_json(plan), plan_sha256(plan), unified_plan_content_sha256(plan))


def test_schema5_minute_volume_adapts_without_using_decimal_context_precision():
    from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition

    ratio = "1.5000000000000000000001000"
    plan = _schema5_minute_volume_plan(ratio)
    condition = plan.ordinary_rules[0].condition
    target = datetime(2026, 9, 14, 10, 0, tzinfo=SHANGHAI)
    bars = tuple(_bar(target - timedelta(minutes=5 * offset), 100, symbol=plan.symbol)
                 for offset in (3, 2, 1))
    bars += (_bar(target, 150, close=949, symbol=plan.symbol),)
    original_precision = getcontext().prec
    try:
        getcontext().prec = 2
        result = evaluate_unified_condition(condition, None, bars=bars, target=target)
        assert getcontext().prec == 2
    finally:
        getcontext().prec = original_precision

    assert result.outcome == "UNSATISFIED"
    assert result.children[1].condition.model_dump(mode="json")["minimum_ratio"] == ratio


@pytest.mark.parametrize("ratio", ["0", "-1", "10.01", "NaN", "Infinity"])
def test_schema5_minute_volume_still_rejects_invalid_numeric_values(ratio):
    from trade_plan_monitor.domain.plan_codec import PlanDocumentError

    with pytest.raises(PlanDocumentError) as error:
        _schema5_minute_volume_plan(ratio)
    assert error.value.code == "INVALID_PLAN"


@pytest.mark.parametrize("ratio", ["1.50", "10.0", "1E-7"])
def test_explicit_minute_volume_still_requires_canonical_decimal_text(ratio):
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="positive canonical non-exponent decimal text"):
        VolumeToMeanGteCondition(
            minimum_ratio=ratio, window_bars=3, history_scope="CONTIGUOUS_TRADING_BARS",
        )
