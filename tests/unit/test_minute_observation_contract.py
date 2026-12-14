"""One-minute source review has no authority over ordinary trades or risk exits."""

import pytest
from tests.integration.test_current_plan_api import simple_plan
from tests.integration.test_market_linkage_review import source_mapping

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.plan_extraction import CurrentPlanExtractionOutput
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft


def observation():
    raw = simple_plan().model_dump(mode="json")
    raw["alert_rules"] = [{
        "kind": "RISK_ALERT", "rule_id": "watch",
        "condition": {"type": "MINUTE_PRICE_THRESHOLD", "field": "LOW", "operator": "LTE",
                      "timeframe_minutes": 1, "price_fen": 3980},
        "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 1},
    }]
    return raw


def test_one_minute_threshold_is_not_a_trade_or_a_five_minute_rule():
    raw = observation()
    rule = raw["alert_rules"][0]
    for invalid in (5, True, "1", None):
        rule["confirmation"]["timeframe_minutes"] = invalid
        with pytest.raises(ValueError):
            UnifiedTradePlan.model_validate(raw)
    rule["confirmation"]["timeframe_minutes"] = 1
    raw["ordinary_rules"][0]["condition"] = rule["condition"]
    with pytest.raises(ValueError):
        UnifiedTradePlan.model_validate(raw)


def test_minute_prompt_requires_explicit_original_and_preserves_earlier_versions():
    text = "1分钟最低价不高于39.80元时提醒我。"
    for version in ("plan-extract-v12", "plan-extract-v13", "plan-extract-v14"):
        prompt = build_plan_extraction_prompt(text, prompt_version=version)
        assert ("MINUTE_PRICE_THRESHOLD" in prompt) == (version == "plan-extract-v14")
    for text in ("5分钟收盘", "11分钟最高价", "正式收盘"):
        prompt = build_plan_extraction_prompt(text, prompt_version="plan-extract-v14")
        assert "MINUTE_PRICE_THRESHOLD" not in prompt


def test_explicit_native_observation_survives_fixed_response_and_review():
    draft = UnifiedPlanDraft.from_executable(UnifiedTradePlan.model_validate(observation()))
    source, mapping = source_mapping(draft)
    output = CurrentPlanExtractionOutput(
        draft=draft, clauses=mapping.clauses, bindings=mapping.bindings,
    )
    recovered = CurrentPlanExtractionOutput.model_validate_json(output.model_dump_json())
    assert not recovered.review(source).issues


@pytest.mark.parametrize(("clause", "accepted"), [
    ("1分钟最低价不高于39.80元时提醒我。", True),
    ("一分钟最低价≤39.80元时提醒我。", True),
    ("5分钟最低价不高于39.80元时提醒我。", False),
    ("1分钟收盘价不高于39.80元时提醒我。", False),
    ("1分钟最低价不低于39.80元时提醒我。", False),
    ("1分钟最低价不高于39.80元时买入500股。", False),
    ("1分钟最低价低于39.80元时提醒我。", False),
])
def test_review_checks_semantics_beyond_the_price_literal(clause, accepted):
    draft = UnifiedPlanDraft.from_executable(UnifiedTradePlan.model_validate(observation()))
    original, mapping = source_mapping(draft)
    keep = [line for line in original.splitlines() if not line.startswith("alert_rules[0].")]
    source = "\n".join([*keep, clause])
    terms = [b for b in mapping.bindings if b.path.startswith("alert_rules[0].")]
    originals = {c.excerpt: c for c in mapping.clauses}
    updated = []
    ids = {}
    for current in server_source_clauses(source):
        old = originals.get(current.excerpt)
        ids[old.clause_id if old else "minute"] = current.clause_id
        updated.append((old or mapping.clauses[0]).model_copy(update={
            **current.model_dump(exclude={"disposition", "paths"}),
            "paths": old.paths if old else tuple(b.path for b in terms),
        }))
    normalized = mapping.model_copy(update={
        "clauses": tuple(updated),
        "bindings": tuple(b.model_copy(update=(
            {"origin": "SOURCE_SEMANTIC", "clause_ids": (ids["minute"],)}
            if b in terms else {"clause_ids": tuple(ids[k] for k in b.clause_ids)}
        )) for b in mapping.bindings),
    })
    if "5分钟" in clause:
        with pytest.raises(ValueError):
            build_daily_review(draft, normalized, source)
        return
    issues = build_daily_review(draft, normalized, source).issues
    assert (not issues) is accepted, issues
    if accepted:
        coverage = assess_source_coverage(
            draft, normalized, source, rules_version="source-coverage-rules-v2",
        )
        assert coverage.status == "COMPLETE", coverage.issues
        assert not coverage.authority_granted
        assert assess_source_coverage(draft, normalized, source).status == "BLOCKED"
    else:
        assert "MINUTE_OBSERVATION_SOURCE_REQUIRED" in {issue.code for issue in issues}
        assert assess_source_coverage(
            draft, normalized, source, rules_version="source-coverage-rules-v2",
        ).status == "BLOCKED"
