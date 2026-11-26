"""Verify exactly the retained X02 SELL without granting review or execution authority."""

import json
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from tests.unit.test_explicit_conditions import SHANGHAI, _bar, _schema5_minute_volume_plan

from trade_plan_monitor.domain.plan_codec import PlanDocumentError, dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"


@pytest.fixture(scope="module")
def x02_source():
    source = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x02-source.txt").read_bytes()
    assert sha256(source).hexdigest() == _SOURCE_SHA256
    assert len(source) == len(source.decode("utf-8")) == 2285
    assert b"\r" not in source
    return source


def _x02_sell_raw(ratio="1.5"):
    raw = json.loads(dump_plan_json(_schema5_minute_volume_plan(ratio)))
    raw.update(symbol="600000.SH", market="SSE")
    raw["ordinary_rules"][0].update(
        rule_id="x02-sell", independent_signal={"mode": "ONCE_PER_RULE"},
        validity={"mode": "PLAN_ACTIVE"},
    )
    return raw


def _analyze(candidate, source, source_sha256=_SOURCE_SHA256):
    from trade_plan_monitor.ai.source_x02_sell_offline import analyze_x02_sell_source_offline

    return analyze_x02_sell_source_offline(candidate, source, source_sha256=source_sha256)


@pytest.mark.parametrize("swap_leaves", [False, True])
def test_x02_sell_binds_exact_spans_to_the_real_native_paths(x02_source, swap_leaves):
    raw = _x02_sell_raw("1.50" if swap_leaves else "1.5")
    sell = raw["ordinary_rules"][0]
    if swap_leaves:
        sell["condition"]["conditions"].reverse()
        raw["ordinary_rules"].insert(0, {**deepcopy(sell), "rule_id": "other", "side": "BUY"})
    candidate = load_plan_json(json.dumps(raw))
    before = dump_plan_json(candidate)
    original = _analyze(candidate, x02_source)
    assert original == _analyze(load_plan_json(before), x02_source)
    assert dump_plan_json(candidate) == before
    assert original.source_sha256 == _SOURCE_SHA256
    assert original.candidate_content_hash == unified_plan_content_sha256(candidate)
    assert (original.schema_version, original.execution_version) == (5, "condition-plan-v1")
    assert original.status == "PARTIAL_OFFLINE" and original.authority_granted is False
    assert original.source_span == (1024, 1431)
    assert original.declaration_span == (1024, 1129)
    assert original.price_span == (1130, 1193)
    assert original.conjunction_span == (1194, 1197)
    assert original.volume_span == (1198, 1278)
    assert original.same_bar_span == (1279, 1326)
    assert original.window_span == (1327, 1431)
    assert original.unverified_source_spans == ((0, 1024), (1431, 2285))
    assert original.rule_path == f"ordinary_rules[{int(swap_leaves)}]"
    assert original.price_path == f"{original.rule_path}.condition.conditions[{int(swap_leaves)}]"
    assert original.volume_path == (
        f"{original.rule_path}.condition.conditions[{int(not swap_leaves)}]"
    )
    source = x02_source.decode()
    assert source[slice(*original.conjunction_span)] == "AND"
    assert source[slice(*original.price_span)].endswith("close <9.50")
    assert source[slice(*original.volume_span)].startswith("volume >=1.5")
    assert source[slice(*original.same_bar_span)].endswith("same completedbar.")


def test_x02_sell_same_bar_evaluation_and_cross_bar_negative(x02_source):
    from trade_plan_monitor.decision.unified_conditions import evaluate_unified_condition

    candidate = load_plan_json(json.dumps(_x02_sell_raw("1.50")))
    evidence = _analyze(candidate, x02_source)
    rule = candidate.ordinary_rules[0]
    target = datetime(2026, 11, 5, 9, 50, tzinfo=SHANGHAI)
    history = tuple(_bar(target - timedelta(minutes=i), 100, symbol=candidate.symbol)
                    for i in (15, 10, 5))
    matching = (*history, _bar(target, 150, close=949, symbol=candidate.symbol))
    first = (*history, _bar(target, 100, close=949, symbol=candidate.symbol))
    later_target = target + timedelta(minutes=5)
    second = (*first, _bar(later_target, 150, close=950, symbol=candidate.symbol))

    assert evidence.price_path.rsplit(".", 1)[1] == "conditions[0]"
    assert evaluate_unified_condition(rule.condition, None, bars=matching,
                                      target=target).outcome == "SATISFIED"
    left = evaluate_unified_condition(rule.condition, None, bars=first, target=target)
    right = evaluate_unified_condition(rule.condition, None, bars=second, target=later_target)
    assert left.outcome == right.outcome == "UNSATISFIED"
    assert tuple(c.outcome for c in left.children) == ("SATISFIED", "UNSATISFIED")
    assert tuple(c.outcome for c in right.children) == ("UNSATISFIED", "SATISFIED")
    assert matching[-1].bar_end.isoformat() == (
        evaluate_unified_condition(rule.condition, None, bars=matching,
                                   target=target).children[1].bar_ids[-1]
    )


@pytest.mark.parametrize("mutation", [
    "buy_instead", "quantity", "pressure_zone", "rearm", "daily_and_next_session",
    "any", "nested_same_type", "previous_bar", "price", "volume", "history_length",
    "missing_leaf", "extra_leaf", "duplicate_sell",
])
def test_x02_sell_rejects_native_but_different_semantics(x02_source, mutation):
    raw = _x02_sell_raw()
    rule = raw["ordinary_rules"][0]
    root = rule["condition"]
    price, volume = root["conditions"]
    if mutation == "buy_instead":
        rule["side"] = "BUY"
    elif mutation == "quantity":
        rule["quantity"] = 200
    elif mutation == "pressure_zone":
        rule["zone"] = "PRESSURE"
    elif mutation == "rearm":
        rule["independent_signal"] = {"mode": "REVIEWED_INDEPENDENT_EVENT",
                                      "evidence_requirement": "Reviewed event confirms signal"}
    elif mutation == "daily_and_next_session":
        rule.update(confirmation={"kind": "OFFICIAL_DAILY_CLOSE"},
                    execution_window="NEXT_EXCHANGE_SESSION_ONLY")
    elif mutation == "any":
        root["type"] = "ANY"
    elif mutation == "nested_same_type":
        root["conditions"][0] = {"type": "ALL", "conditions": [price]}
    elif mutation == "previous_bar":
        root["conditions"][0] = {
            "type": "DAILY_PRICE_COMPARE", "field": "close", "offset": 1, "comparator": "LT",
            "reference": {"mode": "FIXED", "value": "950", "unit": "FEN",
                          "as_of": None, "source": "Different period"},
        }
    elif mutation == "price":
        price["price_fen"] = 951
    elif mutation == "volume":
        volume["minimum_ratio"] = "1.49"
    elif mutation == "history_length":
        volume["window_bars"] = 4
    elif mutation == "missing_leaf":
        root["conditions"].pop()
    elif mutation == "extra_leaf":
        root["conditions"].append(deepcopy(price))
    else:
        raw["ordinary_rules"].append({
            **deepcopy(rule), "rule_id": "second-sell",
            "independent_signal": {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "x02-sell"},
        })
    candidate = load_plan_json(json.dumps(raw))
    with pytest.raises(ValueError, match="X02 SELL"):
        _analyze(candidate, x02_source)


@pytest.mark.parametrize("extra", [{"offset": 1}, {"timeframe_minutes": 1}])
def test_x02_sell_preserves_codec_rejection_of_unsupported_bar_parameters(extra):
    raw = _x02_sell_raw()
    raw["ordinary_rules"][0]["condition"]["conditions"][0].update(extra)
    with pytest.raises(PlanDocumentError) as error:
        load_plan_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"


def test_x02_sell_rejects_another_source_even_with_a_recomputed_hash(x02_source):
    candidate = load_plan_json(json.dumps(_x02_sell_raw()))
    other = x02_source.replace(b"3000 shares", b"4000 shares")
    assert other != x02_source and other[1024:1431] == x02_source[1024:1431]
    with pytest.raises(ValueError, match="retained X02"):
        _analyze(candidate, other, sha256(other).hexdigest())
    with pytest.raises(ValueError, match="retained X02"):
        _analyze(candidate, x02_source, sha256(other).hexdigest())


@pytest.mark.parametrize(("symbol", "market"), [("600001.SH", "SSE"), ("000001.SZ", "SZSE")])
def test_x02_sell_rejects_wrong_plan_identity(x02_source, symbol, market):
    raw = _x02_sell_raw()
    raw.update(symbol=symbol, market=market)
    with pytest.raises(ValueError, match="X02 source security and market"):
        _analyze(load_plan_json(json.dumps(raw)), x02_source)


@pytest.mark.parametrize("wrong_version", [
    {"schema_version": 6}, {"execution_version": "condition-plan-v2"},
    {"execution_mode": "WRONG"},
])
def test_x02_sell_requires_exact_schema5_native_type_and_version(x02_source, wrong_version):
    from trade_plan_monitor.domain.daily_plan_validation import load_daily_draft_json
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    candidate = load_plan_json(json.dumps(_x02_sell_raw()))
    draft = load_daily_draft_json(dump_plan_json(candidate))
    with pytest.raises(TypeError, match="Schema5"):
        _analyze(draft, x02_source)
    wrong = UnifiedTradePlan.model_construct(**(dict(candidate) | wrong_version))
    with pytest.raises(ValueError, match="Schema5"):
        _analyze(wrong, x02_source)


def test_x02_sell_hash_binds_unverified_candidate_fields_without_giving_them_authority(x02_source):
    raw = _x02_sell_raw()
    first = _analyze(load_plan_json(json.dumps(raw)), x02_source)
    raw["position"]["max_qty"] += 100
    changed = load_plan_json(json.dumps(raw))
    second = _analyze(changed, x02_source)
    assert second.candidate_content_hash == unified_plan_content_sha256(changed)
    assert second.candidate_content_hash != first.candidate_content_hash
    assert second.unverified_source_spans == first.unverified_source_spans
    assert second.authority_granted is False


def test_x02_sell_offline_evidence_cannot_enter_review_or_storage(x02_source):
    from dataclasses import asdict

    from pydantic import ValidationError

    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment
    from trade_plan_monitor.state.source_coverage_values import (
        CoverageReviewReceipt,
        StoredCoverage,
    )

    candidate = load_plan_json(json.dumps(_x02_sell_raw()))
    result = _analyze(candidate, x02_source)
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


def test_x02_sell_synthetic_confirmation_executes_only_in_current_session(x02_source):
    from trade_plan_monitor.decision.unified_lifecycle import check_execution, confirm_signal

    candidate = load_plan_json(json.dumps(_x02_sell_raw("1.50")))
    source_evidence = _analyze(candidate, x02_source)
    target = datetime(2026, 11, 5, 9, 50, tzinfo=SHANGHAI)
    following = target + timedelta(days=1)
    bars = tuple(_bar(target - timedelta(minutes=i), 100, symbol=candidate.symbol)
                 for i in (15, 10, 5))
    bars += (_bar(target, 150, close=949, symbol=candidate.symbol),)
    (sell,) = candidate.ordinary_rules
    provisional = confirm_signal(
        candidate, sell, series=None, facts=(), previous=(),
        session_dates=(target.date(), following.date()),
        plan_version_id="synthetic-plan", review_id="synthetic-review", bars=bars, target=target,
    )
    assert provisional["execution_date"] == target.date().isoformat()
    assert provisional["planned_qty"] == 100 and source_evidence.authority_granted is False
    assert tuple(check_execution(
        candidate, provisional,
        inventory={"known": True, "total_qty": 100, "tactical_qty": 100, "sellable_tactical": 100},
        quote_fen=949, evaluated_at=at, tradable=True, risk_blocked=False, risk_known=True,
    )["executable_qty"] for at in (target, following)) == (100, 0)
