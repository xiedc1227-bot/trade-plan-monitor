import asyncio
from copy import deepcopy

import pytest
from pydantic import ValidationError
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider
from tests.unit.test_route_stop_contract import route_payload

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json, load_daily_draft_json
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import (
    BuySuspensionPlanDraft,
    UnifiedPlanDraft,
)

ROOT = "ordinary_rules[0].condition.conditions"
PULLBACK = "DAILY_PULLBACK_ROUTE"
BREAKOUT = "DAILY_BREAKOUT_RETEST_ROUTE"


def daily_route_payload():
    raw = route_payload()
    rule = raw["ordinary_rules"][0]
    rule["condition"] = {"type": "ANY", "conditions": [
        dict(type=PULLBACK, start_date="2026-10-09", volume_reference_date="2026-10-08",
             entry_low_max_fen=1920, close_floor_fen=1900, max_volume_ratio="0.70",
             min_lower_wick_ratio="0.60"),
        dict(type=BREAKOUT, start_date="2026-10-09", breakout_close_fen=2005,
             breakout_volume_window=5, min_breakout_volume_ratio="1.5", retest_sessions=5,
             retest_low_max_fen=1995, retest_close_floor_fen=1970,
             max_retest_volume_ratio="0.60", confirmation_close_floor_fen=1995),
    ]}
    return raw


def test_a1_daily_routes_survive_native_review_and_both_codecs():
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    plan = draft.to_executable()
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert load_plan_json(dump_plan_json(plan)) == plan
    source, mapping = source_mapping(draft)
    assert build_daily_review(draft, mapping, source).issues == ()
    assert assess_source_coverage(draft, mapping, source,
                                  rules_version="source-coverage-rules-v2").issues == ()


@pytest.mark.parametrize("mutation", [
    lambda p: p["ordinary_rules"][0].update(side="SELL"),
    lambda p: p["ordinary_rules"][0]["condition"].update(type="ALL"),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"].reverse(),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"][0].update(
        start_date="2026-10-08"),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"][1].update(
        start_date="2026-10-10"),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"][0].update(
        max_volume_ratio="1.1"),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"][1].update(retest_sessions=True),
    lambda p: p["ordinary_rules"][0]["condition"]["conditions"][1].update(breakout_volume_window=0),
    lambda p: p["ordinary_rules"][1].update(
        condition=deepcopy(p["ordinary_rules"][0]["condition"])),
    lambda p: p["ordinary_rules"][0].update(confirmation=None),
])
def test_malformed_or_misplaced_a1_daily_routes_have_no_executable_plan(mutation):
    raw = daily_route_payload()
    mutation(raw)
    with pytest.raises(ValidationError):
        UnifiedTradePlan.model_validate(raw)
    with pytest.raises(ValidationError):
        UnifiedPlanDraft.model_validate(raw)


def test_a1_daily_routes_are_rejected_even_as_a_schema10_draft():
    raw = daily_route_payload()
    raw.update(schema_version=10, execution_version="condition-plan-v6", risk_branches=[])
    with pytest.raises(ValidationError, match="both ordered A1 routes"):
        BuySuspensionPlanDraft.model_validate(raw)


@pytest.mark.parametrize("origin", ["AI_PROPOSED", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"])
def test_a1_daily_route_leaf_requires_exact_source_even_when_text_contains_value(origin):
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    source, mapping = source_mapping(draft)
    path = ROOT + "[0].max_volume_ratio"
    bindings = tuple(b.model_copy(update={"origin": origin}) if b.path == path else b
                     for b in mapping.bindings)
    with pytest.raises(ValueError, match="daily route requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": bindings}), source)


def test_a1_daily_route_ratio_cannot_cite_same_value_from_the_other_route():
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    source, mapping = source_mapping(draft)
    wrong = next(b for b in mapping.bindings if b.path == ROOT + "[0].min_lower_wick_ratio")
    path = ROOT + "[1].max_retest_volume_ratio"
    binding = next(b for b in mapping.bindings if b.path == path)
    assert binding.value == wrong.value == "0.60"
    bindings = tuple(b.model_copy(update={"clause_ids": wrong.clause_ids}) if b.path == path else b
                     for b in mapping.bindings)
    with pytest.raises(ValueError, match="daily route requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": bindings}), source)


def test_a1_daily_route_schema_is_only_offered_in_v14_with_both_a_declarations():
    authorized = f'A. Executable plan\n{ROOT}[0].type = "{PULLBACK}"\n{ROOT}[1].type = "{BREAKOUT}"'
    background = authorized.replace("A. Executable plan", "B. Background")
    partial = authorized.rsplit("\n", maxsplit=1)[0]
    for version, source, expected in (
        ("plan-extract-v12", authorized, False), ("plan-extract-v13", authorized, False),
        ("plan-extract-v14", authorized, True), ("plan-extract-v14", background, False),
        ("plan-extract-v14", partial, False), ("plan-extract-v14", "review stock", False),
    ):
        prompt = build_plan_extraction_prompt(source, prompt_version=version)
        schema = prompt.split("JSON schema:")[1].split("Source review contract")[0]
        assert (PULLBACK in schema, BREAKOUT in schema) == (expected, expected)


def test_a1_daily_route_offline_extraction_requires_advertised_exact_source():
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    source, mapping = source_mapping(draft)
    mapped = mapping.model_dump(mode="json")
    payload = canonical(dict(draft=draft.model_dump(mode="json"), clauses=mapped["clauses"],
                             bindings=mapped["bindings"]))

    def extract(version, text):
        cfg = _config().model_copy(update={"prompt_version": version, "max_input_chars": 200_000})
        return asyncio.run(extract_plan(request_id=_REQUEST_ID, source_text=text, config=cfg,
                                        provider=_StaticProvider(payload)))

    result = extract("plan-extract-v14", source)
    assert result.status is PlanExtractionStatus.SUCCEEDED
    assert result.draft.to_executable() == draft.to_executable()
    assert not result.validation_issues
    for version, text in (("plan-extract-v14", "ordinary stock source"),
                          ("plan-extract-v12", source)):
        assert extract(version, text).status is PlanExtractionStatus.INVALID_OUTPUT
