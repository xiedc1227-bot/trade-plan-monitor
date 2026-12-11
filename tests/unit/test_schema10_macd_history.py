from copy import deepcopy
from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError
from tests.unit.test_daily_conditions import synthetic_series
from tests.unit.test_plan_buy_suspension_contract import suspension_payload
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.backtest.loop_dataset import loop_dataset_requirements
from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition
from trade_plan_monitor.domain.unified_plan_models import (
    BuySuspensionTradePlan,
    UnifiedCondition,
    UnifiedTradePlan,
)
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2


def previous_histogram():
    formula = dict(
        indicator="MACD_HIST", formula_version="daily-ta-v2", parameters=PARAMETERS["MACD_HIST"]
    )
    return dict(
        type="DAILY_INDICATOR_COMPARE",
        **formula,
        offset=0,
        comparator="LT",
        reference=dict(mode="DYNAMIC", **formula, offset=1),
    )


def test_shared_sequence_with_500_observations_at_previous_close():
    payload = suspension_payload()
    payload["monitoring"]["macd_min_observations"] = 500
    payload["ordinary_rules"][0]["condition"] = previous_histogram()
    plan = BuySuspensionTradePlan.model_validate(payload)
    assert loop_dataset_requirements(plan).daily_observations == 501
    condition = plan.ordinary_rules[0].condition
    short, _ = synthetic_series(500)
    assert evaluate_unified_condition(condition, short).outcome == "MISSING_INPUT"
    series, _ = synthetic_series(501)
    points = calculate_daily_ta_v2(series)
    result = evaluate_unified_condition(condition, series)
    assert tuple(map(Decimal, result.operands)) == (
        points[-1]["MACD_HIST"],
        points[-2]["MACD_HIST"],
    )
    assert result.bar_ids == (series.bars[-1].bar_id, series.bars[-2].bar_id)


def test_certified_series_rejects_502_bars():
    with pytest.raises(ValidationError) as error:
        synthetic_series(502)
    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [
        (("bars",), "too_long"),
    ]


@pytest.mark.parametrize(
    "change", ["legacy", "different_operand", "offset_two", "different_parameters", "outer_offset"]
)
def test_other_501_or_longer_requests_are_rejected(change):
    payload = unified_payload() if change == "legacy" else suspension_payload()
    model = UnifiedTradePlan if change == "legacy" else BuySuspensionTradePlan
    payload["monitoring"]["macd_min_observations"] = 500
    leaf = deepcopy(previous_histogram())
    if change == "different_operand":
        leaf["reference"]["indicator"] = "MACD_DIF"
    elif change == "offset_two":
        leaf["reference"]["offset"] = 2
    elif change == "different_parameters":
        leaf["reference"]["parameters"] = {"fast": 10, "slow": 26, "signal": 9}
    elif change == "outer_offset":
        leaf["offset"] = 1
    payload["ordinary_rules"][0]["condition"] = leaf
    with pytest.raises(ValidationError, match="history exceeds 500"):
        model.model_validate(payload)


def test_other_leaf_in_same_tree_keeps_original_history():
    series, _ = synthetic_series(501)
    pivot = series.bars[0].model_copy(update=dict(open=8000, high=8000, low=8000, close=8000))
    series = series.model_copy(update={"bars": (pivot, *series.bars[1:])})
    rsi = previous_histogram()
    for operand in (rsi, rsi["reference"]):
        operand.update(indicator="RSI14", parameters=PARAMETERS["RSI14"])
    rsi["offset"] = 480
    tree = TypeAdapter(UnifiedCondition).validate_python(
        dict(type="ANY", conditions=[previous_histogram(), rsi])
    )
    sibling = evaluate_unified_condition(tree, series).children[1]
    limited = series.model_copy(update={"bars": series.bars[-500:]})
    expected = calculate_daily_ta_v2(limited)[-481]["RSI14"]
    assert expected != calculate_daily_ta_v2(series)[-481]["RSI14"]
    assert Decimal(sibling.operands[0]) == expected
