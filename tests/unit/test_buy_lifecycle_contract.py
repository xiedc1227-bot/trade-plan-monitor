"""Exact source authority and offline import for the opt-in daily BUY lifecycle."""

import asyncio

import pytest
from pydantic import ValidationError
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider
from tests.unit.test_confirmation_index_gate_contract import gate_payload

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.prompts import build_plan_extraction_prompt
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json, load_daily_draft_json
from trade_plan_monitor.domain.plan_codec import dump_plan_json, load_plan_json
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

FIELD = "buy_lifecycle"
POLICY = {
    "entry_rule_id": "A1",
    "entry_paths": "RESTORE_OTHER_ON_EXPIRY",
    "after_risk_exit": "LOCK_PLAN_VERSION",
}


def lifecycle_payload():
    raw = gate_payload()
    raw.update(plan_id="offline-yuegui-october-08", name="粤桂股份")
    raw[FIELD] = dict(POLICY)
    first, second = raw["ordinary_rules"]
    first["execution_open_max_fen"] = 1920
    ma20 = {
        "mode": "DYNAMIC", "indicator": "MA20", "formula_version": "daily-ta-v2",
        "parameters": {"period": 20}, "offset": 0,
    }
    second["condition"] = {"type": "ALL", "conditions": [
        {
            "type": "DAILY_PRICE_COMPARE", "field": "close", "offset": 0, "comparator": "GT",
            "reference": {
                "mode": "FIXED", "unit": "FEN", "value": "2030", "as_of": None,
                "source": "Reviewed October 8 price threshold",
            },
        },
        {
            "type": "DAILY_CLOSE_SEQUENCE", "sessions": 3, "offset": 0,
            "mode": "COMPARE_REFERENCE", "comparator": "GTE", "reference": ma20,
        },
        {
            "type": "DAILY_INDICATOR_COMPARE", "indicator": "MA20", "offset": 0,
            "parameters": {"period": 20}, "formula_version": "daily-ta-v2", "comparator": "GT",
            "reference": {**ma20, "offset": 5},
        },
    ]}
    return raw


def test_full_october_08_plan_round_trips_and_clears_source_review():
    draft = UnifiedPlanDraft.model_validate(lifecycle_payload())
    plan = draft.to_executable()
    assert plan.buy_lifecycle.model_dump(mode="json") == POLICY
    assert plan.position.max_qty == 300
    assert plan.position.core_target_qty == 100 and plan.position.tactical_target_qty == 200
    assert plan.ordinary_rules[1].independent_signal.prior_rule_id == "A1"
    assert plan.risk_branches[0].route_stop.lines_fen == (1855, 1970)
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert load_plan_json(dump_plan_json(plan)) == plan
    source, mapping = source_mapping(draft)
    assert not build_daily_review(draft, mapping, source).issues
    assert not assess_source_coverage(
        draft, mapping, source, rules_version="source-coverage-rules-v2",
    ).issues


@pytest.mark.parametrize("mutation", [
    lambda p: p[FIELD].update(entry_rule_id="A2"),
    lambda p: p[FIELD].update(entry_paths="KEEP_PAUSED_AFTER_EXPIRY"),
    lambda p: p[FIELD].update(after_risk_exit="REOPEN_SAME_VERSION"),
    lambda p: p[FIELD].pop("after_risk_exit"),
    lambda p: p.update(risk_branches=[]),
    lambda p: p["risk_branches"][0]["route_stop"].update(entry_rule_id="A2"),
    lambda p: p["ordinary_rules"][0].update(
        condition=p["ordinary_rules"][1]["condition"], execution_open_max_fen=None,
    ),
])
def test_lifecycle_requires_exact_modes_first_native_routes_and_filled_route_stop(mutation):
    raw = lifecycle_payload()
    mutation(raw)
    for model in (UnifiedTradePlan, UnifiedPlanDraft):
        with pytest.raises(ValidationError):
            model.model_validate(raw)


def test_legacy_round_trip_omits_lifecycle():
    draft = UnifiedPlanDraft.model_validate(gate_payload())
    assert FIELD not in daily_draft_json(draft)
    assert FIELD not in dump_plan_json(draft.to_executable())


@pytest.mark.parametrize("origin", ["AI_PROPOSED", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"])
def test_lifecycle_modes_require_exact_a_source_binding(origin):
    draft = UnifiedPlanDraft.model_validate(lifecycle_payload())
    source, mapping = source_mapping(draft)
    bindings = tuple(
        binding.model_copy(update={"origin": origin})
        if binding.path == f"{FIELD}.after_risk_exit" else binding
        for binding in mapping.bindings
    )
    with pytest.raises(ValueError, match="BUY lifecycle requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": bindings}), source)


def test_only_complete_lifecycle_declarations_in_a_enable_v14_prompt():
    raw = lifecycle_payload()
    draft = UnifiedPlanDraft.model_validate(raw)
    source, _ = source_mapping(draft)
    route_lines = [line for line in source.splitlines() if FIELD not in line]
    policy_lines = [line for line in source.splitlines() if FIELD in line]
    route = "A. Executable plan\n" + "\n".join(route_lines)
    explicit = route + "\n" + "\n".join(policy_lines)
    for version, text, enabled in (
        ("plan-extract-v12", explicit, False),
        ("plan-extract-v13", explicit, False),
        ("plan-extract-v14", explicit, True),
        ("plan-extract-v14", route, False),
        ("plan-extract-v14", route + "\nB. Background\n" + "\n".join(policy_lines), False),
        ("plan-extract-v14", route + "\n" + "\n".join(policy_lines[:-1]), False),
        ("plan-extract-v14", explicit + "\n" + policy_lines[0], False),
    ):
        prompt = build_plan_extraction_prompt(text, prompt_version=version)
        schema = prompt.split("JSON schema:", 1)[1].split("Source review contract", 1)[0]
        assert (FIELD in schema) is enabled
        assert ("DailyBuyLifecycle" in schema) is enabled


def test_offline_full_v14_import_rejects_omitted_mutated_and_unrequested_lifecycle():
    raw = lifecycle_payload()
    reference = raw["ordinary_rules"][1]["condition"]["conditions"][0]["reference"]
    reference["source"] = "Synthetic threshold"
    draft = UnifiedPlanDraft.model_validate(raw)
    source, mapping = source_mapping(draft)
    mapped = mapping.model_dump(mode="json")

    def extract(text, candidate, version="plan-extract-v14"):
        config = _config().model_copy(update={
            "prompt_version": version, "max_input_chars": 200_000,
        })
        payload = canonical(dict(draft=candidate, clauses=mapped["clauses"],
                                 bindings=mapped["bindings"]))
        return asyncio.run(extract_plan(request_id=_REQUEST_ID, source_text=text,
                                       config=config, provider=_StaticProvider(payload)))

    valid = extract(source, draft.executable_payload())
    assert valid.status is PlanExtractionStatus.SUCCEEDED
    assert valid.draft.to_executable() == draft.to_executable()
    assert not valid.validation_issues

    old_source = "\n".join(line for line in source.splitlines() if FIELD not in line)
    original = draft.executable_payload()
    omitted = {path: value for path, value in original.items() if path != FIELD}
    wrong_id = source.replace('buy_lifecycle.entry_rule_id = "A1"',
                              'buy_lifecycle.entry_rule_id = "A2"')
    for text, candidate in (
        (source, omitted),
        (wrong_id, original),
        (old_source, original),
    ):
        rejected = extract(text, candidate)
        assert rejected.status is PlanExtractionStatus.INVALID_OUTPUT
        assert rejected.diagnostic.stage == "json"

    for version, stage in (("plan-extract-v12", "json"), ("plan-extract-v13", "schema")):
        rejected = extract(source, original, version)
        assert rejected.status is PlanExtractionStatus.INVALID_OUTPUT
        assert rejected.diagnostic.stage == stage
