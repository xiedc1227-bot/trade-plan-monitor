"""Retained X02 risk bindings and scoped native dual-close reference probes."""

import json
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, time
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from tests.unit.test_x02_buy_source_offline import _x02_buy_raw

from trade_plan_monitor.domain.plan_codec import PlanDocumentError, dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256

_SOURCE_SHA256 = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_DAYS = tuple(date(2026, 11, day) for day in (2, 3, 4, 5))
_SHANGHAI = ZoneInfo("Asia/Shanghai")


@pytest.fixture(scope="module")
def source():
    raw = (Path(__file__).parents[1] / "fixtures/plan_assurance/pma-x02-source.txt").read_bytes()
    assert len(raw) == 2285 and sha256(raw).hexdigest() == _SOURCE_SHA256
    return raw


def _x02_risk_raw():
    raw = _x02_buy_raw()
    raw["position"] = {"max_qty": 3000}
    raw["levels"] = {
        "low_buy": {"low_fen": 1000, "high_fen": 1100, "include_low": True, "include_high": True},
        "pressure": {"low_fen": 1200, "high_fen": 1300, "include_low": True, "include_high": True},
        "risk_line_fen": 900, "risk_comparison": "LT",
    }
    raw["risk_branches"] = [{
        "kind": "ORDINARY_TECHNICAL", "rule_id": "x02-risk", "involves_core": True,
        "target_core_qty": 0, "target_tactical_qty": 0, "priority": 3,
        "scope_evidence": "Exit all CORE and TACTICAL after the two official closes.",
        "evidence_mode": "TWO_OFFICIAL_CLOSES",
        "suspension_confirmation_policy": "RESUME_FIRST_CLOSE",
        "condition": None,
    }]
    raw["alert_rules"] = []
    return raw


def _analyze(plan, source, source_sha256=_SOURCE_SHA256):
    from trade_plan_monitor.ai.source_x02_risk_offline import analyze_x02_risk_source_offline

    return analyze_x02_risk_source_offline(plan, source, source_sha256=source_sha256)


@pytest.mark.parametrize(("branch_override", "level_comparison"), [
    (False, "LT"), (True, "LT"), (True, None),
])
def test_x02_risk_binds_exact_spans_and_the_effective_risk_line(
    source, branch_override, level_comparison,
):
    raw = _x02_risk_raw()
    raw["levels"]["risk_comparison"] = level_comparison
    if branch_override:
        raw["risk_branches"][0].update(risk_line_fen=900, risk_comparison="LT")
    plan = load_plan_json(json.dumps(raw))
    before = dump_plan_json(plan)
    result = _analyze(plan, source)
    assert result == _analyze(load_plan_json(before), source)
    assert dump_plan_json(plan) == before
    assert result.source_sha256 == _SOURCE_SHA256
    assert result.candidate_content_hash == unified_plan_content_sha256(plan)
    assert (result.schema_version, result.execution_version) == (5, "condition-plan-v1")
    assert result.status == "PARTIAL_OFFLINE" and result.authority_granted is False

    assert result.source_span == (1432, 1977)
    assert result.levels_span == (1432, 1533)
    assert result.close_pair_span == (1534, 1677)
    assert result.exit_span == (1678, 1778)
    assert result.suspension_span == (1779, 1917)
    assert result.exclusions_span == (1918, 1977)
    assert result.unverified_source_spans == ((0, 1432), (1977, 2285))
    assert result.low_buy_path == "levels.low_buy" and result.pressure_path == "levels.pressure"
    assert result.declared_risk_line_path == "levels.risk_line_fen"
    assert result.branch_path == "risk_branches[0]"
    owner = result.branch_path if branch_override else "levels"
    assert result.effective_risk_line_path == f"{owner}.risk_line_fen"
    assert result.effective_risk_comparison_path == f"{owner}.risk_comparison"
    assert result.execution_timing == "EARLIEST_FOLLOWING_EXCHANGE_SESSION"
    assert result.open_checks == ("LATER_RISK_ELIGIBILITY",)


@pytest.mark.parametrize("mutation", [
    "price", "operator", "override_price", "override_operator", "conflicting_levels",
    "low_endpoint", "pressure_inclusion", "core_scope", "scoped_lots", "core_target",
    "tactical_target", "restart_after_suspension", "extra_ordinary", "extra_severe", "extra_alert",
])
def test_x02_risk_rejects_native_but_different_semantics(source, mutation):
    raw = _x02_risk_raw()
    levels = raw["levels"]
    branch = raw["risk_branches"][0]
    if mutation == "price":
        levels["risk_line_fen"] = 899
    elif mutation == "operator":
        levels["risk_comparison"] = "LTE"
    elif mutation == "override_price":
        branch.update(risk_line_fen=899, risk_comparison="LT")
    elif mutation == "override_operator":
        branch.update(risk_line_fen=900, risk_comparison="LTE")
    elif mutation == "conflicting_levels":
        branch.update(risk_line_fen=900, risk_comparison="LT")
        levels["risk_line_fen"] = 899
    elif mutation == "low_endpoint":
        levels["low_buy"]["low_fen"] = 1001
    elif mutation == "pressure_inclusion":
        levels["pressure"]["include_high"] = False
    elif mutation == "core_scope":
        branch["involves_core"] = False
    elif mutation == "scoped_lots":
        branch["holding_scope"] = {"mode": "BEFORE_TRADE_DATE", "trade_date": "2026-11-05"}
    elif mutation == "core_target":
        branch["target_core_qty"] = 100
    elif mutation == "tactical_target":
        branch["target_tactical_qty"] = 100
    elif mutation == "restart_after_suspension":
        branch["suspension_confirmation_policy"] = "RESTART_ADJACENT_PAIR"
    elif mutation == "extra_ordinary":
        raw["risk_branches"].append({**deepcopy(branch), "rule_id": "extra-risk"})
    elif mutation == "extra_severe":
        raw["risk_branches"].append(_x02_buy_raw()["risk_branches"][1])
    else:
        raw["alert_rules"].append({
            "kind": "RISK_ALERT", "rule_id": "extra-alert",
            "condition": {"type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 900},
            "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 5},
        })
    plan = load_plan_json(json.dumps(raw))
    with pytest.raises(ValueError, match="X02 RISK"):
        _analyze(plan, source)


def test_x02_risk_codec_rejects_a_shortcut_condition_on_the_ordinary_branch():
    raw = _x02_risk_raw()
    raw["risk_branches"][0]["condition"] = {
        "type": "MINUTE_CLOSE_BELOW", "timeframe_minutes": 5, "price_fen": 900,
    }
    with pytest.raises(PlanDocumentError) as error:
        load_plan_json(json.dumps(raw))
    assert error.value.code == "INVALID_PLAN"


def test_x02_risk_rejects_another_source_even_when_its_hash_is_recomputed(source):
    plan = load_plan_json(json.dumps(_x02_risk_raw()))
    forged = source.replace(b"3000 shares", b"4000 shares")
    assert forged != source and forged[1432:1977] == source[1432:1977]
    for data, digest in ((forged, sha256(forged).hexdigest()), (forged, _SOURCE_SHA256)):
        with pytest.raises(ValueError, match="retained X02 UTF-8 source"):
            _analyze(plan, data, digest)


@pytest.mark.parametrize(("symbol", "market"), [("600001.SH", "SSE"), ("000001.SZ", "SZSE")])
def test_x02_risk_rejects_wrong_asset(source, symbol, market):
    raw = _x02_risk_raw()
    raw.update(symbol=symbol, market=market)
    with pytest.raises(ValueError, match="X02 source security and market"):
        _analyze(load_plan_json(json.dumps(raw)), source)


@pytest.mark.parametrize("wrong_version", [
    {"schema_version": 6}, {"execution_version": "condition-plan-v2"}, {"execution_mode": "WRONG"},
])
def test_x02_risk_requires_exact_native_schema5_type_and_version(source, wrong_version):
    from trade_plan_monitor.domain.daily_plan_validation import load_daily_draft_json
    from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

    plan = load_plan_json(json.dumps(_x02_risk_raw()))
    draft = load_daily_draft_json(dump_plan_json(plan))
    with pytest.raises(TypeError, match="Schema5"):
        _analyze(draft, source)
    wrong = UnifiedTradePlan.model_construct(**(dict(plan) | wrong_version))
    with pytest.raises(ValueError, match="Schema5"):
        _analyze(wrong, source)


def _advance(plan, previous, session_index, price, *, suspended=(), basis="test-basis"):
    from trade_plan_monitor.decision.daily_risk import advance_daily_risks

    return advance_daily_risks(
        plan, previous=previous, close_date=_DAYS[session_index], close_fen=price,
        basis_id=basis, session_dates=_DAYS, suspended_dates=suspended, facts=(),
    )


@pytest.mark.parametrize("branch_override", [False, True])
def test_x02_risk_requires_two_strict_closes_and_records_the_later_execution_boundary(
    source, branch_override,
):
    from trade_plan_monitor.decision.daily_risk import risk_execution

    raw = _x02_risk_raw()
    if branch_override:
        raw["levels"]["risk_comparison"] = None
        raw["risk_branches"][0].update(risk_line_fen=900, risk_comparison="LT")
    plan = load_plan_json(json.dumps(raw))
    proof = _analyze(plan, source)
    (equal,) = _advance(plan, (), 0, 900)
    first = _advance(plan, (), 0, 899)
    (repeat_same_session,) = _advance(plan, first, 0, 898)
    (second_equal,) = _advance(plan, first, 1, 900)
    paired = _advance(plan, first, 1, 898)

    assert equal["status"] == "CLEAR"
    assert first[0]["status"] == "PENDING" and first[0]["earliest_execution_date"] is None
    assert repeat_same_session["status"] == "PENDING"
    assert repeat_same_session["earliest_execution_date"] is None
    assert second_equal["status"] == "OBSERVATION"
    (confirmed,) = paired
    assert confirmed["status"] == "CONFIRMED"
    assert confirmed["earliest_execution_date"] == _DAYS[2].isoformat()
    assert (confirmed["target_core_qty"], confirmed["target_tactical_qty"]) == (0, 0)
    offers = tuple(risk_execution(
        paired, plan=plan,
        inventory={"known": True, "core_qty": 100, "tactical_qty": 100,
                   "sellable_core": 100, "sellable_tactical": 100},
        evaluated_at=datetime.combine(day, time(10), _SHANGHAI), tradable=True,
    ) for day in _DAYS[1:])
    assert tuple(offer["status"] for offer in offers) == ("WAITING", "RISK_EXIT", "RISK_EXIT")
    assert (offers[1]["core_qty"], offers[1]["tactical_qty"]) == (100, 100)
    assert proof.open_checks == ("LATER_RISK_ELIGIBILITY",) and not proof.authority_granted


def test_x02_risk_resumes_first_certified_close_and_does_not_infer_a_suspension(source):
    plan = load_plan_json(json.dumps(_x02_risk_raw()))
    assert _analyze(plan, source).authority_granted is False
    first = _advance(plan, (), 0, 899)
    (unknown,) = _advance(plan, first, 2, 898)
    (different_basis,) = _advance(plan, first, 1, 898, basis="different")
    (resumed,) = _advance(plan, first, 2, 898, suspended=(_DAYS[1],))
    (missed_resumption,) = _advance(plan, first, 3, 898, suspended=(_DAYS[1],))

    assert missed_resumption["status"] == "PENDING"
    assert missed_resumption["blockers"] == ["NEXT_OFFICIAL_CLOSE_UNVERIFIED"]
    assert unknown["status"] == "PENDING"
    assert unknown["blockers"] == ["NEXT_OFFICIAL_CLOSE_UNVERIFIED"]
    assert different_basis["status"] == "PENDING"
    assert different_basis["blockers"] == ["PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED"]
    assert resumed["status"] == "CONFIRMED"
    assert resumed["confirmed_trade_date"] == _DAYS[2].isoformat()
    assert resumed["earliest_execution_date"] == _DAYS[3].isoformat()


def test_x02_risk_hash_covers_other_fields_but_evidence_cannot_enter_review(source):
    from trade_plan_monitor.ai.daily_review import DailyReviewSnapshot
    from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment

    raw = _x02_risk_raw()
    first = _analyze(load_plan_json(json.dumps(raw)), source)
    raw["position"]["max_qty"] += 100
    plan = load_plan_json(json.dumps(raw))
    second = _analyze(plan, source)
    assert second.candidate_content_hash == unified_plan_content_sha256(plan)
    assert second.candidate_content_hash != first.candidate_content_hash
    assert second.unverified_source_spans == first.unverified_source_spans
    for model in (CoverageAssessment, DailyReviewSnapshot):
        for value in (second, asdict(second)):
            with pytest.raises(ValidationError):
                model.model_validate(value)
