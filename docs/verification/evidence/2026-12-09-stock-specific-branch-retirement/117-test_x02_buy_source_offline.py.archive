"""Retained X02 ordinary BUY source correspondence and independent local vectors."""

import json
from copy import deepcopy
from datetime import datetime, time, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_x02_sell_source_offline import _x02_sell_raw

from trade_plan_monitor.domain.plan_codec import PlanDocumentError, dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"


@pytest.fixture(scope="module")
def x02_source():
    source = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x02-source.txt").read_bytes()
    assert len(source) == 2285 and sha256(source).hexdigest() == _SOURCE_SHA256
    return source


def _x02_buy_raw():
    raw = _x02_sell_raw()
    raw["ordinary_rules"][0].update(
        side="BUY", rule_id="x02-buy", execution_window="NEXT_EXCHANGE_SESSION_ONLY",
        confirmation={"kind": "OFFICIAL_DAILY_CLOSE"},
        condition={"type": "ALL", "conditions": [
            {"type": "DAILY_PRICE_IN_RANGE", "field": "close", "offset": 0,
             "range": {"low_fen": 1000, "high_fen": 1100, "include_low": True,
                       "include_high": True}},
            {"type": "ANY", "conditions": [
                {"type": "DAILY_PRICE_COMPARE", "field": "close", "offset": 0,
                 "comparator": "GTE",
                 "reference": {"mode": "DYNAMIC", "indicator": "MA20",
                               "formula_version": "daily-ta-v2", "parameters": {"period": 20},
                               "offset": 0}},
                {"type": "DAILY_VOLUME_RATIO", "offset": 0, "baseline": "MEAN", "window": 20,
                 "comparator": "LTE", "ratio": "1"},
            ]},
        ]},
    )
    return raw


def _analyze(plan, source, source_sha256=_SOURCE_SHA256):
    from trade_plan_monitor.ai.source_x02_buy_offline import analyze_x02_buy_source_offline

    return analyze_x02_buy_source_offline(plan, source, source_sha256=source_sha256)


@pytest.mark.parametrize("swap_outer", [False, True])
@pytest.mark.parametrize("swap_inner", [False, True])
def test_x02_buy_binds_actual_leaf_paths_without_assuming_order(x02_source, swap_outer, swap_inner):
    raw = _x02_buy_raw()
    buy = raw["ordinary_rules"][0]
    outer = buy["condition"]["conditions"]
    if swap_inner:
        outer[1]["conditions"].reverse()
    if swap_outer:
        outer.reverse()
        raw["ordinary_rules"].insert(0, _x02_sell_raw()["ordinary_rules"][0])
    candidate = load_plan_json(json.dumps(raw))
    document = dump_plan_json(candidate)
    result = _analyze(candidate, x02_source)
    assert result == _analyze(load_plan_json(document), x02_source)
    assert dump_plan_json(candidate) == document
    assert result.source_sha256 == _SOURCE_SHA256
    assert result.candidate_content_hash == unified_plan_content_sha256(candidate)
    assert (result.schema_version, result.execution_version) == (5, "condition-plan-v1")
    assert result.source_span == (596, 1023)
    assert result.declaration_span == (596, 653)
    assert result.range_span == (654, 704)
    assert result.outer_connector_span == (705, 715)
    assert result.ma_span == (716, 739)
    assert result.inner_connector_span == (740, 742)
    assert result.volume_span == (743, 800)
    assert result.relationship_span == (801, 837)
    assert result.confirmation_span == (838, 870)
    assert result.execution_span == (871, 932)
    assert result.occurrence_span == (933, 1023)
    assert result.formula_context_span == (377, 408)
    assert result.offset_context_span == (473, 520)
    assert result.unverified_source_spans == ((0, 377), (408, 473), (520, 596), (1023, 2285))
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False
    assert result.open_checks == ("SUSPENDED_SESSION_WINDOW", "CERTIFIED_ZERO_VOLUME_BASELINE")

    assert result.rule_path == f"ordinary_rules[{int(swap_outer)}]"
    parent = f"{result.rule_path}.condition.conditions"
    assert result.range_path == f"{parent}[{int(swap_outer)}]"
    alternatives = f"{parent}[{int(not swap_outer)}].conditions"
    assert result.ma_path == f"{alternatives}[{int(swap_inner)}]"
    assert result.volume_path == f"{alternatives}[{int(not swap_inner)}]"


@pytest.mark.parametrize("mutation", [
    "sell_instead", "quantity", "quote_zone", "rearm", "minute_and_current_session",
    "flat_all", "flat_any", "outer_any", "inner_all", "extra_buy",
    "high_endpoint", "low_inclusive", "high_inclusive", "range_offset",
    "left_offset", "ma_offset", "ma_period", "ma_comparator", "volume_offset",
    "volume_window", "volume_ratio", "volume_comparator",
])
def test_x02_buy_rejects_native_but_different_semantics(x02_source, mutation):
    raw = _x02_buy_raw()
    rule = raw["ordinary_rules"][0]
    root = rule["condition"]
    price, alternatives = root["conditions"]
    ma, volume = alternatives["conditions"]
    if mutation == "sell_instead":
        rule["side"] = "SELL"
    elif mutation == "quantity":
        rule["quantity"] = 200
    elif mutation == "quote_zone":
        rule["zone"] = "LOW_BUY"
    elif mutation == "rearm":
        rule["independent_signal"] = {"mode": "REVIEWED_INDEPENDENT_EVENT",
                                      "evidence_requirement": "Reviewed event confirms signal"}
    elif mutation == "minute_and_current_session":
        rule.update(confirmation={"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
                    execution_window="CURRENT_SESSION")
    elif mutation in {"flat_all", "flat_any"}:
        root.update(type=mutation[5:].upper(), conditions=[price, ma, volume])
    elif mutation == "outer_any":
        root["type"] = "ANY"
    elif mutation == "inner_all":
        alternatives["type"] = "ALL"
    elif mutation == "extra_buy":
        raw["ordinary_rules"].append({
            **deepcopy(rule), "rule_id": "second-buy",
            "independent_signal": {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "x02-buy"},
        })
    elif mutation == "high_endpoint":
        price["range"]["high_fen"] = 1101
    elif mutation in {"low_inclusive", "high_inclusive"}:
        endpoint = mutation.split("_")[0]
        price["range"][f"include_{endpoint}"] = False
    elif mutation == "range_offset":
        price["offset"] = 1
    elif mutation == "left_offset":
        ma["offset"] = 1
    elif mutation == "ma_offset":
        ma["reference"]["offset"] = 1
    elif mutation == "ma_period":
        ma["reference"]["parameters"]["period"] = 21
    elif mutation == "ma_comparator":
        ma["comparator"] = "GT"
    elif mutation == "volume_offset":
        volume["offset"] = 1
    elif mutation == "volume_window":
        volume["window"] = 21
    elif mutation == "volume_ratio":
        volume["ratio"] = "1.1"
    else:
        volume["comparator"] = "LT"
    candidate = load_plan_json(json.dumps(raw))
    with pytest.raises(ValueError, match="X02 BUY"):
        _analyze(candidate, x02_source)


def test_x02_buy_cannot_extend_the_native_prior_window_to_include_d():
    raw = _x02_buy_raw()
    root = raw["ordinary_rules"][0]["condition"]
    root["conditions"][1]["conditions"][1]["include_current"] = True
    with pytest.raises(PlanDocumentError) as error:
        load_plan_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"


def _series(close, prior_close, oldest_close, volume, oldest_volume):
    from tests.unit.test_daily_conditions import _x09_series

    from trade_plan_monitor.market_data.daily_data import DailySeries

    packed = _x09_series([oldest_close, *([prior_close] * 19), close], volume).model_dump()
    packed["bars"][0]["volume_shares"] = oldest_volume
    return DailySeries.model_validate(packed)


@pytest.mark.parametrize(("inputs", "expected", "alternatives"), [
    ((1000, 1000, 1000, 101, 100), "SATISFIED", ("SATISFIED", "UNSATISFIED")),
    ((1100, 1120, 1120, 100, 100), "SATISFIED", ("UNSATISFIED", "SATISFIED")),
    ((999, 900, 900, 100, 100), "UNSATISFIED", ("SATISFIED", "SATISFIED")),
    ((1101, 1150, 1150, 90, 100), "UNSATISFIED", ("UNSATISFIED", "SATISFIED")),
    ((1000, 1050, 1050, 100, 80), "UNSATISFIED", ("UNSATISFIED", "UNSATISFIED")),
])
def test_x02_buy_certified_local_series_distinguishes_the_two_routes_and_range(
    x02_source, inputs, expected, alternatives,
):
    from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition

    candidate = load_plan_json(json.dumps(_x02_buy_raw()))
    proof = _analyze(candidate, x02_source)
    data = _series(*inputs)
    actual = evaluate_unified_condition(candidate.ordinary_rules[0].condition, data)
    assert actual.outcome == expected and proof.authority_granted is False
    assert tuple(leaf.outcome for leaf in actual.children[1].children) == alternatives
    if inputs[-1] == 80:
        volume = actual.children[1].children[1]
        assert volume.operands[1] == "99"
        assert data.bars[-1].volume_shares == sum(b.volume_shares for b in data.bars[-20:]) / 20
        assert volume.bar_ids[1:] == tuple(bar.bar_id for bar in data.bars[:-1])


def test_x02_buy_synthetic_confirmation_preserves_next_session_only(x02_source):
    from zoneinfo import ZoneInfo

    from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal

    candidate = load_plan_json(json.dumps(_x02_buy_raw()))
    assert _analyze(candidate, x02_source).authority_granted is False
    series = _series(1000, 1000, 1000, 101, 100)
    day = series.bars[-1].trade_date
    next_session = day + timedelta(days=3)
    later_session = next_session + timedelta(days=1)
    buy, = candidate.ordinary_rules
    provisional = confirm_signal(
        candidate, buy, series=series, facts=(), previous=(),
        session_dates=(day, next_session, later_session),
        plan_version_id="synthetic-plan", review_id="synthetic-review",
    )
    assert provisional["execution_date"] == next_session.isoformat()
    assert provisional["planned_qty"] == 100
    assert tuple(check_execution(
        candidate, provisional, inventory={"known": True, "total_qty": 0},
        quote_fen=949, evaluated_at=datetime.combine(at, time(10), ZoneInfo("Asia/Shanghai")),
        tradable=True, risk_blocked=False, risk_known=True,
    )["executable_qty"] for at in (day, next_session, later_session)) == (0, 100, 0)


def test_x02_buy_rejects_different_source_when_both_hashes_are_available(x02_source):
    candidate = load_plan_json(json.dumps(_x02_buy_raw()))
    other = x02_source.replace(b"3000 shares", b"4000 shares")
    assert other != x02_source and other[596:1023] == x02_source[596:1023]
    other_hash = sha256(other).hexdigest()
    for source, digest in ((other, other_hash), (other, _SOURCE_SHA256), (x02_source, other_hash)):
        with pytest.raises(ValueError, match="retained X02 UTF-8"):
            _analyze(candidate, source, digest)


@pytest.mark.parametrize(("symbol", "market"), [("600001.SH", "SSE"), ("000001.SZ", "SZSE")])
def test_x02_buy_rejects_wrong_asset(x02_source, symbol, market):
    raw = _x02_buy_raw()
    raw.update(symbol=symbol, market=market)
    with pytest.raises(ValueError, match="X02 source security and market"):
        _analyze(load_plan_json(json.dumps(raw)), x02_source)


@pytest.mark.parametrize("wrong_version", [
    {"schema_version": 6}, {"execution_version": "condition-plan-v2"}, {"execution_mode": "WRONG"},
])
def test_x02_buy_requires_exact_schema5_native_type_and_version(x02_source, wrong_version):
    from trade_plan_monitor.domain.daily_plan_validation import load_daily_draft_json
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    candidate = load_plan_json(json.dumps(_x02_buy_raw()))
    draft = load_daily_draft_json(dump_plan_json(candidate))
    with pytest.raises(TypeError, match="Schema5"):
        _analyze(draft, x02_source)
    wrong = UnifiedTradePlan.model_construct(**(dict(candidate) | wrong_version))
    with pytest.raises(ValueError, match="Schema5"):
        _analyze(wrong, x02_source)


def test_x02_buy_hash_binds_outside_fields_and_stays_out_of_review_and_storage(x02_source):
    from dataclasses import asdict

    from pydantic import ValidationError

    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment
    from trade_plan_monitor.state.source_coverage_values import (
        CoverageReviewReceipt,
        StoredCoverage,
    )

    raw = _x02_buy_raw()
    original = _analyze(load_plan_json(json.dumps(raw)), x02_source)
    raw["position"]["max_qty"] += 100
    candidate = load_plan_json(json.dumps(raw))
    result = _analyze(candidate, x02_source)
    assert result.candidate_content_hash == unified_plan_content_sha256(candidate)
    assert result.candidate_content_hash != original.candidate_content_hash
    assert result.unverified_source_spans == original.unverified_source_spans

    payload = asdict(result)
    for model in (DailyReviewSnapshot, CoverageAssessment, CoverageReviewReceipt):
        for value in (result, payload):
            with pytest.raises(ValidationError):
                model.model_validate(value)
    with pytest.raises(ValidationError) as error:
        StoredCoverage.model_validate({
            "plan_version_id": "x02", "revision": 1, "before_hash": None,
            "command_id": "request", "request_hash": "0" * 64,
            "assessment": payload, "created_at": "2026-11-26T10:00:00+08:00",
            "evidence_hash": "0" * 64,
        })
    assert {row["loc"][0] for row in error.value.errors()} == {"assessment"}
