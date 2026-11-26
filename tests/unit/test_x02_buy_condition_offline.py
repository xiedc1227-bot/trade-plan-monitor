"""Isolated X02 BUY composition over one certified daily snapshot and one D."""

import json
from dataclasses import asdict
from datetime import datetime, time
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.unit.test_x02_buy_source_offline import _x02_buy_raw
from tests.unit.test_x02_buy_volume_offline import _SESSIONS, _SHANGHAI, _series

from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.market_data.daily_data import DailySeries

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_TRUE = "SATISFIED"
_FALSE = "UNSATISFIED"
_MISSING = "MISSING_INPUT"


@pytest.fixture(scope="module")
def source():
    raw = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x02-source.txt").read_bytes()
    assert sha256(raw).hexdigest() == _SOURCE_SHA256
    return raw


@pytest.fixture(scope="module")
def plan():
    return load_plan_json(json.dumps(_x02_buy_raw()))


def _evaluate(plan, source, data, digest=_SOURCE_SHA256):
    from trade_plan_monitor.ai.source_x02_buy_condition_offline import (
        evaluate_x02_buy_condition_offline,
    )

    return evaluate_x02_buy_condition_offline(plan, source, data, source_sha256=digest)


def _daily_prices(sessions, volumes, *, prior_close, current_close, **kwargs):
    data = _series(sessions, volumes, **kwargs).model_dump()
    for bar in data["bars"]:
        price = current_close if bar["trade_date"] == sessions[-1] else prior_close
        bar.update(open=price, high=price, low=price, close=price)
    return DailySeries.model_validate(data)


@pytest.mark.parametrize(("past", "close", "volume", "ma", "volume_outcome"), [
    (900, 999, 101, _TRUE, _FALSE),
    (1150, 1101, 100, _FALSE, _TRUE),
])
def test_x02_buy_range_is_mandatory_even_with_a_true_alternative(
    plan, source, past, close, volume, ma, volume_outcome,
):
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 100)
    volumes[sessions[-1]] = volume
    data = _daily_prices(sessions, volumes, prior_close=past, current_close=close)
    result = _evaluate(plan, source, data)

    assert result.price.outcome == _FALSE
    assert result.ma.outcome == ma and result.volume.outcome == volume_outcome
    assert result.alternatives_outcome == _TRUE and result.outcome == _FALSE
    assert result == _evaluate(plan, source, data)
    assert result.target_session == result.volume.target_session == sessions[-1]
    assert result.cutoff == result.volume.cutoff == data.cutoff
    assert result.source_sha256 == _SOURCE_SHA256
    assert result.candidate_content_hash == unified_plan_content_sha256(plan)
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    assert result.price.session_dates == result.ma.session_dates == (sessions[-1],)
    assert set(result.price.bar_ids) == set(result.ma.bar_ids) == {data.bars[-1].bar_id}
    assert result.volume.target_observation.bar_id == data.bars[-1].bar_id


@pytest.mark.parametrize(("past", "close", "price", "ma", "either", "expected"), [
    (1000, 1000, _TRUE, _TRUE, _TRUE, _TRUE),
    (1100, 1000, _TRUE, _FALSE, _MISSING, _MISSING),
    (1100, 999, _FALSE, _FALSE, _MISSING, _FALSE),
])
def test_x02_buy_preserves_missing_volume_and_the_decisive_inputs(
    plan, source, past, close, price, ma, either, expected,
):
    sessions = _SESSIONS[:21]
    suspended = sessions[7]
    data = _daily_prices(
        sessions, {day: 100 for day in sessions if day != suspended},
        prior_close=past, current_close=close, suspended=(suspended,),
    )
    result = _evaluate(plan, source, data)

    assert result.price.outcome == price and result.ma.outcome == ma
    assert result.volume.outcome == _MISSING
    assert result.volume.missing_observation_sessions == (suspended,)
    assert result.alternatives_outcome == either and result.outcome == expected


def test_x02_buy_keeps_a_true_volume_alternative_when_native_ma_is_missing(
    plan, source, monkeypatch,
):
    from trade_plan_monitor.decision import daily_conditions

    sessions = _SESSIONS[:21]
    data = _daily_prices(
        sessions, dict.fromkeys(sessions, 100), prior_close=1050, current_close=1000,
    )
    # A synthetic unavailable indicator tests the missing-MA branch on the same complete series.
    monkeypatch.setattr(daily_conditions, "calculate_daily_ta_v2",
                        lambda series: tuple({"MA20": None} for _ in series.bars))
    result = _evaluate(plan, source, data)
    assert result.price.outcome == result.volume.outcome == _TRUE
    assert result.ma.outcome == _MISSING
    assert result.ma.reason == "INDICATOR_HISTORY_OR_PARAMETERS_UNVERIFIED"
    assert result.alternatives_outcome == result.outcome == _TRUE


@pytest.mark.parametrize(("d_volume", "expected"), [(0, _TRUE), (1, _FALSE)])
def test_x02_buy_combines_the_certified_zero_baseline_without_division(
    plan, source, d_volume, expected,
):
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 0)
    volumes[sessions[-1]] = d_volume
    data = _daily_prices(sessions, volumes, prior_close=1100, current_close=1000)
    result = _evaluate(plan, source, data)

    assert result.price.outcome == _TRUE and result.ma.outcome == _FALSE
    assert result.volume.prior_sum_shares == 0
    assert result.volume.target_observation.volume_shares == d_volume
    assert result.volume.outcome == result.alternatives_outcome == result.outcome == expected


def test_x02_buy_after_close_missing_d_never_reuses_any_earlier_price_or_ma(plan, source):
    sessions = _SESSIONS[:22]
    today = sessions[-1]
    volumes = dict.fromkeys(sessions[:-1], 100)
    before_cutoff = datetime.combine(today, time(14, 59, 59), _SHANGHAI)
    after_cutoff = datetime.combine(today, time(15), _SHANGHAI)
    before = _daily_prices(sessions, volumes, prior_close=1000, current_close=1000,
                           cutoff=before_cutoff)
    after = DailySeries.model_validate(before.model_dump() | {"cutoff": after_cutoff})
    prior = _evaluate(plan, source, before)
    missing = _evaluate(plan, source, after)

    assert prior.target_session == sessions[-2] and prior.outcome == _TRUE
    assert missing.target_session == missing.volume.target_session == today
    assert missing.cutoff == after_cutoff and missing.volume.target_observation is None
    assert missing.volume.missing_observation_sessions == (today,)
    assert missing.volume.outcome == missing.alternatives_outcome == missing.outcome == _MISSING
    for leaf in (missing.price, missing.ma):
        assert leaf.outcome == _MISSING and leaf.reason == "CURRENT_DAILY_BAR_UNVERIFIED"
        assert leaf.bar_ids == leaf.session_dates == leaf.operands == ()


def test_x02_buy_reordered_graph_keeps_each_actual_leaf_path(source):
    raw = _x02_buy_raw()
    root = raw["ordinary_rules"][0]["condition"]["conditions"]
    root[1]["conditions"].reverse()
    root.reverse()
    plan = load_plan_json(json.dumps(raw))
    canonical = dump_plan_json(plan)
    sessions = _SESSIONS[:21]
    data = _daily_prices(
        sessions, dict.fromkeys(sessions, 100), prior_close=1050, current_close=1000,
    )
    result = _evaluate(plan, source, data)

    base = "ordinary_rules[0].condition.conditions"
    assert result.rule_path == "ordinary_rules[0]"
    assert result.price.path == f"{base}[1]"
    assert result.ma.path == f"{base}[0].conditions[1]"
    assert result.volume.volume_path == f"{base}[0].conditions[0]"
    assert result.price.source_span == (654, 704) and result.ma.source_span == (716, 739)
    assert result.volume.volume_span == (743, 800)
    assert result.price.outcome == result.volume.outcome == result.outcome == _TRUE
    assert result.ma.outcome == _FALSE
    assert dump_plan_json(plan) == canonical


def test_x02_buy_combination_rejects_foreign_source_candidate_and_series(plan, source):
    sessions = _SESSIONS[:21]
    volumes = dict.fromkeys(sessions, 100)
    data = _daily_prices(sessions, volumes, prior_close=1050, current_close=1000)
    foreign = source.replace(b"3000 shares", b"4000 shares")
    assert foreign != source
    with pytest.raises(ValueError, match="retained X02 UTF-8 source"):
        _evaluate(plan, foreign, data, sha256(foreign).hexdigest())

    bad = _x02_buy_raw()
    alternatives = bad["ordinary_rules"][0]["condition"]["conditions"][1]
    alternatives["type"] = "ALL"
    with pytest.raises(ValueError, match="X02 BUY"):
        _evaluate(load_plan_json(json.dumps(bad)), source, data)
    with pytest.raises(ValueError, match="X02 plan security"):
        _evaluate(plan, source, _series(sessions, volumes, symbol="600001.SH"))
    with pytest.raises(TypeError, match="certified DailySeries"):
        _evaluate(plan, source, data.model_dump())


def test_x02_buy_combination_remains_distinct_from_formal_coverage(plan, source):
    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment

    sessions = _SESSIONS[:21]
    data = _daily_prices(
        sessions, dict.fromkeys(sessions, 100), prior_close=1050, current_close=1000,
    )
    result = _evaluate(plan, source, data)
    for model in (CoverageAssessment, DailyReviewSnapshot):
        for value in (result, asdict(result)):
            with pytest.raises(ValidationError):
                model.model_validate(value)
