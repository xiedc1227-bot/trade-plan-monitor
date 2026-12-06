import asyncio

import pytest
from pydantic import ValidationError
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_a1_daily_route_contract import daily_route_payload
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
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

FIELD = "execution_open_max_fen"
PATH = f"ordinary_rules[0].{FIELD}"
DECLARATION = f"{PATH} = 1920"


def _payload(*, ceiling=1920, index=0, make=daily_route_payload):
    payload = make()
    payload["ordinary_rules"][index][FIELD] = ceiling
    return payload


def test_a1_opening_price_ceiling_round_trips_with_exact_source():
    draft = UnifiedPlanDraft.model_validate(_payload())
    plan = draft.to_executable()
    assert plan.ordinary_rules[0].execution_open_max_fen == 1920
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert load_plan_json(dump_plan_json(plan)) == plan
    source, mapping = source_mapping(draft)
    assert build_daily_review(draft, mapping, source).issues == ()
    assert not assess_source_coverage(
        draft, mapping, source, rules_version="source-coverage-rules-v2",
    ).issues


@pytest.mark.parametrize("payload", [
    _payload(ceiling=True), _payload(ceiling="1920"), _payload(ceiling=0),
    _payload(index=1), _payload(make=route_payload),
])
def test_opening_price_ceiling_is_a_positive_strict_integer_owned_by_native_a1(payload):
    for model in (UnifiedTradePlan, UnifiedPlanDraft):
        with pytest.raises(ValidationError):
            model.model_validate(payload)


def test_old_rule_json_still_omits_an_unconfigured_ceiling():
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    assert FIELD not in draft.executable_payload()["ordinary_rules"][0]
    assert FIELD not in dump_plan_json(draft.to_executable())


@pytest.mark.parametrize("origin", ["AI_PROPOSED", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"])
def test_a1_opening_price_ceiling_requires_its_exact_source_binding(origin):
    draft = UnifiedPlanDraft.model_validate(_payload())
    source, mapping = source_mapping(draft)
    altered = tuple(binding.model_copy(update={"origin": origin}) if binding.path == PATH
                    else binding for binding in mapping.bindings)
    with pytest.raises(ValueError, match="opening ceiling requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": altered}), source)


def test_same_value_from_the_confirmation_conditions_cannot_authorize_opening_ceiling():
    draft = UnifiedPlanDraft.model_validate(_payload())
    source, mapping = source_mapping(draft)
    nearby = next(binding for binding in mapping.bindings
                  if binding.path == "ordinary_rules[0].condition.conditions[0].entry_low_max_fen")
    assert nearby.value == 1920
    altered = tuple(binding.model_copy(update={"clause_ids": nearby.clause_ids})
                    if binding.path == PATH else binding for binding in mapping.bindings)
    with pytest.raises(ValueError, match="opening ceiling requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": altered}), source)


def test_only_v14_with_one_explicit_positive_a1_open_ceiling_offers_schema_field():
    source, _ = source_mapping(UnifiedPlanDraft.model_validate(_payload()))
    for version, text, expected in (
        ("plan-extract-v12", source, False),
        ("plan-extract-v13", source, False),
        ("plan-extract-v14", source, True),
        ("plan-extract-v14", source.replace(DECLARATION, ""), False),
        ("plan-extract-v14", source.replace(DECLARATION, "") + "\nB. Background\n"
         + DECLARATION, False),
        ("plan-extract-v14", source + "\n" + DECLARATION, False),
        ("plan-extract-v14", DECLARATION, False),
    ):
        prompt = build_plan_extraction_prompt(text, prompt_version=version)
        schema = prompt.split("JSON schema:")[1].split("Source review contract")[0]
        assert (FIELD in schema) is expected


def test_offline_extraction_rejects_unadvertised_missing_or_mutated_open_ceiling():
    draft = UnifiedPlanDraft.model_validate(_payload())
    source, mapping = source_mapping(draft)
    mapped = mapping.model_dump(mode="json")
    config = _config().model_copy(update={"prompt_version": "plan-extract-v14",
                                          "max_input_chars": 200_000})

    def extract(source_text, data):
        payload = canonical(dict(draft=data, clauses=mapped["clauses"],
                                 bindings=mapped["bindings"]))
        return asyncio.run(extract_plan(request_id=_REQUEST_ID, source_text=source_text,
                                        config=config, provider=_StaticProvider(payload)))

    validated = extract(source, draft.executable_payload())
    assert validated.status is PlanExtractionStatus.SUCCEEDED
    assert validated.draft.to_executable() == draft.to_executable()
    assert not validated.validation_issues

    for text, candidate in (
        (source.replace(DECLARATION, ""), draft.executable_payload()),
        (source, daily_route_payload()),
        (source, _payload(ceiling=1921)),
    ):
        rejected = extract(text, candidate)
        assert rejected.status is PlanExtractionStatus.INVALID_OUTPUT
        assert rejected.diagnostic.stage == "json"
