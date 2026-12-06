import asyncio
from copy import deepcopy

import pytest
from pydantic import ValidationError
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider
from tests.unit.test_market_exception_contract import exception_payload
from tests.unit.test_market_linkage_contract import linked_payload
from tests.unit.test_p2_policy_contract import p2_payload
from tests.unit.test_p3_policy_contract import p3_payload
from tests.unit.test_source_tranches import tranche_plan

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


def route_payload():
    raw = tranche_plan().model_dump(mode="json")
    raw.update(levels=None, position={"max_qty": 300, "core_target_qty": 100,
                                      "tactical_target_qty": 200})
    first, second = raw["ordinary_rules"]
    other = deepcopy(first["condition"])
    other["reference"]["value"] = "5100"
    first.update(rule_id="A1", condition={"type": "ANY", "conditions": [first["condition"], other]})
    second.update(rule_id="A2", independent_signal={"mode": "AFTER_RULE_COMPLETED",
                                                    "prior_rule_id": "A1"})
    raw["risk_branches"] = [{
        "rule_id": "entry-stop", "kind": "ORDINARY_TECHNICAL", "priority": 3,
        "scope_evidence": "保留核心仓并卖出全部机动仓",
        "involves_core": False, "target_core_qty": 100, "target_tactical_qty": 0,
        "evidence_mode": "ONE_OFFICIAL_CLOSE", "condition": None,
        "suspension_confirmation_policy": None,
        "route_stop": {"entry_rule_id": "A1", "lines_fen": [1855, 1970],
                       "either_after_rule_id": "A2"},
    }]
    return raw


def test_route_stop_native_codec_and_review_keep_order_and_exact_source():
    plan = UnifiedTradePlan.model_validate(route_payload())
    stop = plan.risk_branches[0].route_stop
    assert stop.line_for(0, second_held=False) == 1855
    assert stop.line_for(1, second_held=False) == 1970
    assert stop.line_for(0, second_held=True) == 1970
    assert load_plan_json(dump_plan_json(plan)) == plan
    draft = UnifiedPlanDraft.from_executable(plan)
    assert load_daily_draft_json(daily_draft_json(draft)) == draft
    assert draft.to_executable() == plan
    source, mapping = source_mapping(draft)
    assert build_daily_review(draft, mapping, source).issues == ()
    prefix = "risk_branches[0].route_stop."
    assert {b.path: b.value for b in mapping.bindings if b.path.startswith(prefix)} == {
        prefix + "entry_rule_id": "A1", prefix + "lines_fen[0]": 1855,
        prefix + "lines_fen[1]": 1970, prefix + "either_after_rule_id": "A2",
    }
    missing = mapping.model_copy(update={"bindings": tuple(
        b for b in mapping.bindings if b.path != prefix + "lines_fen[0]")})
    assert any(i.path == prefix + "lines_fen[0]" and i.code == "DAILY_SOURCE_BINDING_REQUIRED"
               for i in build_daily_review(draft, missing, source).issues)


@pytest.mark.parametrize("make_raw", [linked_payload, exception_payload, p2_payload, p3_payload])
def test_linked_versions_roundtrip_route_stop_with_original_quantity_policy(make_raw):
    raw = make_raw()
    entry = next(rule for rule in raw["ordinary_rules"] if rule["side"] == "BUY")
    raw["position"]["core_target_qty"] = 100
    fixture = route_payload()
    raw["risk_branches"] = fixture["risk_branches"]
    for index, rule in enumerate((entry, deepcopy(entry))):
        fixed = fixture["ordinary_rules"][index]
        rule.update({k: fixed[k] for k in ("rule_id", "condition", "confirmation",
                                          "independent_signal", "validity", "execution_window")})
        if index == 0:
            raw["ordinary_rules"] = [rule]
        else:
            raw["ordinary_rules"].append(rule)
    plan = load_plan_json(canonical(raw))
    draft = load_daily_draft_json(canonical(raw))
    assert draft.to_executable() == plan and plan.schema_version in {6, 7, 8, 9}
    for rule in plan.ordinary_rules:
        assert rule.quantity_policy.model_dump(mode="json") == entry["quantity_policy"]
    assert plan.risk_branches[0].route_stop.lines_fen == (1855, 1970)


def test_optional_either_line_and_legacy_version_boundaries():
    raw = route_payload()
    raw["risk_branches"][0]["route_stop"].pop("either_after_rule_id")
    plan = UnifiedTradePlan.model_validate(raw)
    assert plan.risk_branches[0].route_stop.line_for(0, second_held=True) == 1855
    assert "either_after_rule_id" not in dump_plan_json(plan)
    from trade_plan_monitor.domain.unified_plan_models import BuySuspensionTradePlan

    raw.update(schema_version=10, execution_version="condition-plan-v6")
    with pytest.raises(ValidationError):
        BuySuspensionTradePlan.model_validate(raw)


@pytest.mark.parametrize("change", [
    lambda r: r["risk_branches"][0].update(involves_core=True),
    lambda r: r["risk_branches"][0].update(target_core_qty=0),
    lambda r: r["risk_branches"][0].update(target_tactical_qty=100),
    lambda r: r["risk_branches"][0].update(suspension_confirmation_policy="RESUME_FIRST_CLOSE"),
    lambda r: r["risk_branches"][0].update(risk_line_fen=1900, risk_comparison="LT"),
    lambda r: r["risk_branches"][0].update(holding_scope={"mode": "FROM_TRADE_DATE",
                                                          "trade_date": "2026-10-09"}),
    lambda r: r["risk_branches"][0]["route_stop"].update(entry_rule_id="unknown"),
    lambda r: r["risk_branches"][0]["route_stop"].update(either_after_rule_id="A1"),
    lambda r: r["risk_branches"][0]["route_stop"].update(lines_fen=[1855]),
    lambda r: r["risk_branches"][0]["route_stop"].update(lines_fen=[True, 1970]),
    lambda r: r["ordinary_rules"][0]["condition"].update(type="ALL"),
    lambda r: r["ordinary_rules"][0]["condition"]["conditions"].pop(),
])
def test_route_stop_rejects_unowned_and_incompatible_risk_actions(change):
    raw = route_payload()
    change(raw)
    with pytest.raises(ValidationError):
        UnifiedTradePlan.model_validate(raw)


def test_only_v14_with_an_explicit_route_policy_offers_the_new_wire_shape():
    native = 'risk_branches[0].route_stop.entry_rule_id = "A1"'
    for version in ("plan-extract-v12", "plan-extract-v13", "plan-extract-v14"):
        prompt = build_plan_extraction_prompt(native, prompt_version=version)
        schema = prompt.split("UNTRUSTED_PLAN_DATA_START")[0]
        assert ("ONE_OFFICIAL_CLOSE" in schema) is (version == "plan-extract-v14")
    legacy = build_plan_extraction_prompt("Mention route_stop only in commentary.",
                                          prompt_version="plan-extract-v14")
    assert "ONE_OFFICIAL_CLOSE" not in legacy


def test_real_extraction_boundary_supports_explicit_v14_route_and_refuses_unadvertised_payload():
    draft = UnifiedPlanDraft.model_validate(route_payload())
    source, mapping = source_mapping(draft)
    payload = canonical({"draft": draft.model_dump(mode="json"),
                         "clauses": mapping.model_dump(mode="json")["clauses"],
                         "bindings": mapping.model_dump(mode="json")["bindings"]})

    def extract(version, text):
        provider = _StaticProvider(payload)
        cfg = _config().model_copy(update={"prompt_version": version, "max_input_chars": 200_000})
        result = asyncio.run(extract_plan(request_id=_REQUEST_ID, source_text=text,
                                         config=cfg, provider=provider))
        assert provider.request is not None
        return result

    result = extract("plan-extract-v14", source)
    assert result.status is PlanExtractionStatus.SUCCEEDED
    assert result.draft.to_executable() == draft.to_executable()
    assert not result.validation_issues
    assert not assess_source_coverage(draft, mapping, source,
                                      rules_version="source-coverage-rules-v2").issues
    for version, text in (("plan-extract-v14", "stock-only source"), ("plan-extract-v12", source)):
        assert extract(version, text).status is PlanExtractionStatus.INVALID_OUTPUT


@pytest.mark.parametrize("origin", [
    "SOURCE", "SOURCE_SEMANTIC", "SOURCE_INTERPRETATION", "AI_PROPOSED",
])
def test_other_route_evidence_and_model_proposals_cannot_authorize_the_first_stop_price(origin):
    draft = UnifiedPlanDraft.model_validate(route_payload())
    source, mapping = source_mapping(draft)
    path = "risk_branches[0].route_stop.lines_fen[0]"
    first, other = [next(b for b in mapping.bindings if b.path == p)
                    for p in (path, path.replace("fen[0]", "fen[1]"))]
    forged = first.model_copy(update={"origin": origin, "clause_ids": other.clause_ids})
    mapping = mapping.model_copy(update={
        "bindings": tuple(forged if b.path == path else b for b in mapping.bindings),
        "clauses": tuple(c.model_copy(update={"paths": (*c.paths, path)})
                         if c.clause_id in other.clause_ids else c for c in mapping.clauses),
    })
    with pytest.raises(ValueError):
        build_daily_review(draft, mapping, source)


@pytest.mark.parametrize("origin", ["AI_PROPOSED", "SOURCE_INTERPRETATION"])
def test_route_price_needs_independent_source_even_with_the_right_literal(origin):
    draft = UnifiedPlanDraft.model_validate(route_payload())
    source, mapping = source_mapping(draft)
    path = "risk_branches[0].route_stop.lines_fen[0]"
    bindings = tuple(b.model_copy(update={"origin": origin}) if b.path == path else b
                     for b in mapping.bindings)
    with pytest.raises(ValueError, match="route stop requires its exact source"):
        build_daily_review(draft, mapping.model_copy(update={"bindings": bindings}), source)
