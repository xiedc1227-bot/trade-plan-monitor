"""Only v14 canonicalizes a directly supported first risk-scope Boolean."""

import asyncio
import json

import pytest
from tests.integration.test_market_linkage_review import source_mapping
from tests.unit.test_ai_plan_extraction_v4 import _REQUEST_ID, _config, _StaticProvider
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.extraction import extract_plan
from trade_plan_monitor.ai.models import PlanExtractionStatus
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

PATH = "risk_branches[0].involves_core"
OTHER_PATH = "risk_branches[1].involves_core"


def _candidate(*, value=True, path=PATH):
    raw = unified_payload()
    first_risk = raw["risk_branches"][0]
    first_risk["involves_core"] = value
    if not value:
        first_risk["target_core_qty"] = raw["position"]["core_target_qty"]
    draft = UnifiedPlanDraft.from_executable(UnifiedTradePlan.model_validate(raw))
    source, mapping = source_mapping(draft)
    return draft, source, mapping.model_copy(update={
        "bindings": tuple(b.model_copy(update={"origin": "SOURCE"}) if b.path == path else b
                          for b in mapping.bindings),
    })


def _extract(draft, source, mapping, *, version="plan-extract-v14"):
    raw = mapping.model_dump(mode="json")
    payload = json.dumps({"draft": draft.executable_payload(), "clauses": raw["clauses"],
                          "bindings": raw["bindings"]}, ensure_ascii=False)
    config = _config().model_copy(update={
        "prompt_version": version, "max_input_chars": 200_000,
    })
    return asyncio.run(extract_plan(
        request_id=_REQUEST_ID, source_text=source, config=config,
        provider=_StaticProvider(payload),
    ))


def _replace_declaration(source, mapping, replacement):
    """Keep echoed canonical clauses exact while changing their Boolean declaration."""
    old = next(clause for clause in mapping.clauses if PATH in clause.paths)
    assert old.excerpt == PATH + " = true"
    source = source[:old.start] + replacement + source[old.end:]
    canonical = server_source_clauses(source)
    replacement_ids = {
        supplied.clause_id: clause.clause_id
        for supplied, clause in zip(mapping.clauses, canonical, strict=True)
    }
    return source, mapping.model_copy(update={
        "clauses": tuple(
            supplied.model_copy(update=clause.model_dump())
            for supplied, clause in zip(mapping.clauses, canonical, strict=True)
        ),
        "bindings": tuple(
            b.model_copy(update={"clause_ids": tuple(replacement_ids[i] for i in b.clause_ids)})
            for b in mapping.bindings
        ),
    })


def _assert_mapping_rejected(result):
    assert result.status is PlanExtractionStatus.INVALID_OUTPUT
    assert result.diagnostic.stage == "mapping"
    assert result.validation_issues[0].code == "AI_FIELD_EVIDENCE_INVALID"


@pytest.mark.parametrize("value", [True, False])
def test_v14_normalizes_exact_risk_scope_without_changing_draft_or_source_citation(value):
    draft, source, mapping = _candidate(value=value)
    result = _extract(draft, source, mapping)
    assert result.status is PlanExtractionStatus.SUCCEEDED, result.diagnostic
    assert result.draft == draft
    assert result.daily_mapping.clauses == mapping.clauses
    assert result.daily_mapping.bindings == tuple(
        b.model_copy(update={"origin": "SOURCE_SEMANTIC"}) if b.path == PATH else b
        for b in mapping.bindings
    )
    with pytest.raises(ValueError, match="range boundary requires an explicit scoped"):
        build_daily_review(draft, mapping, source)


@pytest.mark.parametrize("literal", ["false", "1", '"true"'])
def test_v14_does_not_normalize_a_mismatched_or_non_boolean_source_value(literal):
    draft, source, mapping = _candidate()
    source, mapping = _replace_declaration(source, mapping, PATH + " = " + literal)
    _assert_mapping_rejected(_extract(draft, source, mapping))


def test_v14_does_not_normalize_if_exact_declaration_is_not_the_cited_clause():
    draft, source, mapping = _candidate()
    other = next(clause for clause in mapping.clauses if OTHER_PATH in clause.paths)
    mapping = mapping.model_copy(update={
        "clauses": tuple(clause.model_copy(update={"paths": (*clause.paths, PATH)})
                         if clause.clause_id == other.clause_id else clause
                         for clause in mapping.clauses),
        "bindings": tuple(b.model_copy(update={"clause_ids": (other.clause_id,)})
                          if b.path == PATH else b for b in mapping.bindings),
    })
    _assert_mapping_rejected(_extract(draft, source, mapping))


def test_v14_does_not_normalize_conflicting_exact_declarations():
    draft, source, mapping = _candidate()
    source += "\n" + PATH + " = false"
    additional = server_source_clauses(source)[-1]
    supplied = next(clause for clause in mapping.clauses if PATH in clause.paths)
    additional = supplied.model_copy(update=additional.model_dump())
    mapping = mapping.model_copy(update={"clauses": (*mapping.clauses, additional)})
    _assert_mapping_rejected(_extract(draft, source, mapping))


def test_v14_keeps_existing_gate_for_other_risk_branches():
    draft, source, mapping = _candidate(path=OTHER_PATH)
    _assert_mapping_rejected(_extract(draft, source, mapping))


def test_v12_keeps_existing_strict_mapping():
    draft, source, mapping = _candidate()
    _assert_mapping_rejected(_extract(draft, source, mapping, version="plan-extract-v12"))
