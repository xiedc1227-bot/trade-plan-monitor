import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from tests.unit.test_plan_buy_suspension_contract import suspension_payload

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailyMapping,
    DailySupplement,
    daily_source_clauses,
)
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_plan_models import DailyZone
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
    daily_draft_sha256,
    load_daily_draft_json,
)
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.plan_validation import PlanValidationResult
from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft
from trade_plan_monitor.state.repositories import PlanActivationBlockedError, PlanRepository


def guarded_payload():
    raw = suspension_payload()
    raw["ordinary_rules"][0]["pressure_no_chase"] = "TRADED_PRICE_TOUCH_UNTIL_CLOSE"
    return raw


def test_schema10_roundtrips_rule_owned_pressure_restriction():
    plan = BuySuspensionTradePlan.model_validate(guarded_payload())
    assert load_plan_json(dump_plan_json(plan)) == plan
    draft = UnifiedPlanDraft.from_executable(plan)
    assert draft == load_daily_draft_json(daily_draft_json(draft))
    assert draft.to_executable() == plan
    old = BuySuspensionTradePlan.model_validate(suspension_payload())
    assert "pressure_no_chase" not in old.model_dump(mode="json")["ordinary_rules"][0]


def test_pressure_restriction_requires_buy_and_pressure():
    raw = guarded_payload()
    raw["levels"]["pressure"] = None
    with pytest.raises(ValidationError, match="pressure range"):
        BuySuspensionTradePlan.model_validate(raw)
    raw = guarded_payload()
    raw["ordinary_rules"][0].update(side="SELL", zone=None)
    with pytest.raises(ValidationError, match="BUY rule"):
        BuySuspensionTradePlan.model_validate(raw)


def test_only_schema10_editor_candidate_exposes_the_optional_pressure_field():
    from trade_plan_monitor.web.routers.daily_plans import editor_schema

    view = asyncio.run(editor_schema())
    draft_schema = view.buy_suspension_candidate_schema
    rule_ref = draft_schema["properties"]["ordinary_rules"]["items"]["$ref"]
    rule_schema = draft_schema["$defs"][rule_ref.rsplit("/", 1)[1]]
    assert rule_schema["properties"]["pressure_no_chase"]["anyOf"] == [
        {"const": "TRADED_PRICE_TOUCH_UNTIL_CLOSE", "type": "string"},
        {"type": "null"},
    ]
    assert "pressure_no_chase" not in rule_schema.get("required", ())
    assert "pressure_no_chase" not in repr(view.candidate_schema)


def test_actual_activation_writer_requires_owned_trade_prices():
    plan = BuySuspensionTradePlan.model_validate(guarded_payload())
    repository = PlanRepository(None, clock=None, id_factory=None, events=None)
    with pytest.raises(PlanActivationBlockedError, match="PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED"):
        repository.activate(plan, expected_revision=0, validation=PlanValidationResult())


def test_readiness_exposes_the_trade_source_block_even_after_source_review():
    from trade_plan_monitor.web.plan_service import _validated_plan_state

    plan = BuySuspensionTradePlan.model_validate(guarded_payload())
    draft = UnifiedPlanDraft.from_executable(plan)
    details = SimpleNamespace(
        daily_issues=(), daily_mapping=object(), payload_json=daily_draft_json(draft),
        plan_id=draft.plan_id, version=draft.version, symbol=draft.symbol,
        plan_hash=daily_draft_sha256(draft), review_id="current-review",
    )
    _, validation, ready = _validated_plan_state(details, coverage_issue=None)
    assert not ready and not validation.can_activate
    assert [issue.code for issue in validation.issues] == [
        "PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED"
    ]


def at(time):
    return datetime.fromisoformat(f"2026-09-24T{time}+08:00")


def test_touch_is_latched_until_close_and_missing_prefix_is_unknown():
    from trade_plan_monitor.decision.pressure_no_chase import ObservedTradePrice, evaluate_no_chase

    zone = DailyZone(low_fen=2730, high_fen=2770, include_low=True, include_high=True)
    trades = (
        ObservedTradePrice(observed_at=at("09:31:00"), price_fen=2729),
        ObservedTradePrice(observed_at=at("11:29:15"), price_fen=2770),
        ObservedTradePrice(observed_at=at("13:10:00"), price_fen=2771),
    )

    def observe(time, *, complete=None):
        return evaluate_no_chase(
            zone,
            evaluated_at=at(time),
            trading_open=at("09:30:00"),
            trading_close=at("15:00:00"),
            observed_trades=trades,
            covered_through=complete,
        )

    assert observe("11:29:14") == "UNKNOWN"
    assert observe("11:29:14", complete=at("11:29:14")) == "CLEAR"
    assert observe("11:29:14", complete=at("11:29:15")) == "UNKNOWN"
    assert observe("11:29:15") == "ACTIVE"
    assert observe("12:00:00") == "ACTIVE"
    assert observe("14:59:59") == "ACTIVE"
    assert observe("15:00:00") == "CLEAR"
    assert (
        evaluate_no_chase(
            zone,
            evaluated_at=datetime.fromisoformat("2026-09-25T09:30:00+08:00"),
            trading_open=at("09:30:00"),
            trading_close=at("15:00:00"),
            observed_trades=trades,
        )
        == "CLEAR"
    )


def test_only_exact_source_bound_approval_closes_both_parts():
    from trade_plan_monitor.state.source_coverage_authority import (
        validate_source_bound_clarifications,
    )

    raw = guarded_payload()
    raw["levels"]["pressure"] = {
        "low_fen": 2730,
        "high_fen": 2770,
        "include_low": True,
        "include_high": True,
    }
    draft = UnifiedPlanDraft.from_executable(BuySuspensionTradePlan.model_validate(raw))
    source = "3. 如果直接反弹至**27.30—27.70**，**不追**；这是23日跌破后的反压区域。\r\n"
    path = "ordinary_rules[0].pressure_no_chase"
    digest = daily_draft_content_sha256(draft)
    empty = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=digest,
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )
    pending = assess_source_coverage(draft, empty, source, origin="HUMAN")
    parts = [row for row in pending.obligations if row.kind == "RELATION" and row.scope == "BUY"]
    assert len(parts) == 2
    assert all(row.state == "UNRESOLVED" for row in parts)
    approved = DailySupplement(
        supplement_id="pressure-confirmation",
        candidate_content_hash=digest,
        path=path,
        value="TRADED_PRICE_TOUCH_UNTIL_CLOSE",
        reason="User-approved intraday rule.",
        source_hash=pending.source_hash,
        obligation_id=parts[0].obligation_id,
    )
    binding = DailyFieldBinding(
        path=path,
        value=approved.value,
        origin="HUMAN_SUPPLEMENT",
        unit="JSON",
        clause_ids=(),
        supplement_id=approved.supplement_id,
    )
    mapping = empty.model_copy(update={"bindings": (binding,), "supplements": (approved,)})
    validate_source_bound_clarifications(draft, (approved,), source)
    assessed = assess_source_coverage(draft, mapping, source, origin="HUMAN")
    mapped = [row for row in assessed.obligations if path in row.paths]
    assert len(mapped) == 2
    assert all(row.state == "MAPPED_WITH_REGISTERED_SUPPLEMENT" for row in mapped)
    assert not any(issue.path == path for issue in assessed.issues)
    for bad in (
        approved.model_copy(update={"source_hash": "0" * 64}),
        approved.model_copy(update={"obligation_id": parts[1].obligation_id}),
    ):
        with pytest.raises(ValueError, match="pressure no-chase"):
            validate_source_bound_clarifications(draft, (bad,), source)
        invalid = mapping.model_copy(update={"supplements": (bad,)})
        proof = assess_source_coverage(draft, invalid, source, origin="HUMAN")
        assert not any(path in row.paths for row in proof.obligations)


def test_pressure_field_needs_its_own_source_approval():
    draft = UnifiedPlanDraft.from_executable(
        BuySuspensionTradePlan.model_validate(guarded_payload())
    )
    source = "继续观察。"
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )

    assessment = assess_source_coverage(draft, mapping, source, origin="HUMAN")

    assert any(
        issue.code == "SOURCE_COVERAGE_REQUIRED"
        and issue.path == "ordinary_rules[0].pressure_no_chase"
        for issue in assessment.issues
    )
