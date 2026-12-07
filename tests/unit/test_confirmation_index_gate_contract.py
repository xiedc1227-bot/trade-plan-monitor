"""The fixed-quantity confirmation gate is exact source authority, not linked sizing."""

import asyncio

import pytest
from pydantic import ValidationError
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_a1_daily_route_contract import daily_route_payload
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider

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

FIELD = "confirmation_index_gate"
LAG_PATH = f"ordinary_rules[1].{FIELD}.max_lag_bps"
GATE = {"mode": "EXCLUDE_WEAK_BROKEN", "index_code": "399001.SZ"}


def gate_payload():
    raw = daily_route_payload()
    raw.update(symbol="000833.SZ", market="SZSE")
    raw["ordinary_rules"][0][FIELD] = dict(GATE)
    raw["ordinary_rules"][1][FIELD] = dict(GATE, max_lag_bps=300)
    return raw


def test_both_index_gates_round_trip_with_source_and_fixed_quantity():
    draft = UnifiedPlanDraft.model_validate(gate_payload())
    plan = draft.to_executable()
    first, second = plan.ordinary_rules
    assert first.confirmation_index_gate.model_dump(mode="json") == GATE
    assert second.confirmation_index_gate.model_dump(mode="json") == dict(GATE, max_lag_bps=300)
    assert (plan.schema_version, first.quantity, second.quantity) == (5, 100, 100)
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert load_plan_json(dump_plan_json(plan)) == plan
    source, mapping = source_mapping(draft)
    assert not build_daily_review(draft, mapping, source).issues
    assert not assess_source_coverage(
        draft, mapping, source, rules_version="source-coverage-rules-v2",
    ).issues


@pytest.mark.parametrize("mutation", [
    lambda p: p["ordinary_rules"][1][FIELD].update(mode="IGNORE_REGIME"),
    lambda p: p["ordinary_rules"][1][FIELD].update(index_code="000001.SH"),
    lambda p: p["ordinary_rules"][1][FIELD].update(max_lag_bps=True),
    lambda p: p["ordinary_rules"][1][FIELD].update(max_lag_bps="300"),
    lambda p: p["ordinary_rules"][1][FIELD].update(max_lag_bps=-1),
    lambda p: p["ordinary_rules"][1].update(side="SELL"),
    lambda p: p["ordinary_rules"][1].update(confirmation=None),
    lambda p: p["ordinary_rules"][1].update(execution_window="CURRENT_SESSION"),
])
def test_index_gate_invalid_identity_units_or_buy_timing_rejected(mutation):
    raw = gate_payload()
    mutation(raw)
    for model in (UnifiedTradePlan, UnifiedPlanDraft):
        with pytest.raises(ValidationError):
            model.model_validate(raw)


def test_existing_fixed_quantity_plans_have_no_serialized_index_gate():
    draft = UnifiedPlanDraft.model_validate(daily_route_payload())
    assert FIELD not in daily_draft_json(draft)
    assert FIELD not in dump_plan_json(draft.to_executable())


@pytest.mark.parametrize("origin", ["AI_PROPOSED", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"])
def test_relative_threshold_cannot_be_ai_proposed_or_interpreted(origin):
    draft = UnifiedPlanDraft.model_validate(gate_payload())
    source, mapping = source_mapping(draft)
    altered = tuple(
        binding.model_copy(update={"origin": origin}) if binding.path == LAG_PATH else binding
        for binding in mapping.bindings
    )
    with pytest.raises(ValueError, match="index gate requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": altered}), source)


def test_same_index_in_other_rule_cannot_authorize_a2():
    draft = UnifiedPlanDraft.model_validate(gate_payload())
    source, mapping = source_mapping(draft)
    first = next(binding for binding in mapping.bindings
                 if binding.path == f"ordinary_rules[0].{FIELD}.index_code")
    target = f"ordinary_rules[1].{FIELD}.index_code"
    altered = tuple(
        binding.model_copy(update={"clause_ids": first.clause_ids})
        if binding.path == target else binding for binding in mapping.bindings
    )
    with pytest.raises(ValueError, match="index gate requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": altered}), source)


def test_only_valid_exact_a_declarations_enable_index_gate_in_v14_prompt():
    source, _ = source_mapping(UnifiedPlanDraft.model_validate(gate_payload()))
    explicit = [line for line in source.splitlines() if FIELD in line]
    executable = "A. Executable plan\n" + "\n".join(explicit)
    malformed = "A. Executable plan\n" + f'{LAG_PATH} = 300'
    for version, text, expected in (
        ("plan-extract-v12", executable, False),
        ("plan-extract-v13", executable, False),
        ("plan-extract-v14", executable, True),
        ("plan-extract-v14", "B. Background\n" + "\n".join(explicit), False),
        ("plan-extract-v14", "Check index 399001.SZ for both rules.", False),
        ("plan-extract-v14", executable + "\n" + explicit[0], False),
        ("plan-extract-v14", malformed, False),
        ("plan-extract-v14", 'ordinary_rules[1].confirmation_index_gate = '
         '{"mode": "EXCLUDE_WEAK_BROKEN", "index_code": "399001.SZ", "max_lag_bps": 300}', True),
    ):
        prompt = build_plan_extraction_prompt(text, prompt_version=version)
        schema = prompt.split("JSON schema:", 1)[1].split("Source review contract", 1)[0]
        assert (FIELD in schema) is expected


def test_offline_extraction_cannot_omit_change_or_inject_the_gate():
    draft = UnifiedPlanDraft.model_validate(gate_payload())
    source, mapping = source_mapping(draft)
    mapped = mapping.model_dump(mode="json")
    config = _config().model_copy(update={"prompt_version": "plan-extract-v14",
                                          "max_input_chars": 200_000})

    def extract(source_text, raw):
        payload = canonical(dict(draft=raw, clauses=mapped["clauses"], bindings=mapped["bindings"]))
        return asyncio.run(extract_plan(request_id=_REQUEST_ID, source_text=source_text,
                                        config=config, provider=_StaticProvider(payload)))

    validated = extract(source, draft.executable_payload())
    assert validated.status is PlanExtractionStatus.SUCCEEDED
    assert validated.draft.to_executable() == draft.to_executable()
    assert not validated.validation_issues

    no_source = "\n".join(line for line in source.splitlines() if FIELD not in line)
    missing = gate_payload()
    missing["ordinary_rules"][1].pop(FIELD)
    altered = gate_payload()
    altered["ordinary_rules"][1][FIELD]["max_lag_bps"] = 301
    for text, candidate in (
        (no_source, draft.executable_payload()), (source, missing), (source, altered),
        (source + f"\n{LAG_PATH} = 300", draft.executable_payload()),
    ):
        rejected = extract(text, candidate)
        assert rejected.status is PlanExtractionStatus.INVALID_OUTPUT
        assert rejected.diagnostic.stage == "json"
