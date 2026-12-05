"""Opt-in AI treatments cannot replace source literals, conflicts or human approval."""

import json

import pytest
from tests.unit.test_current_review_contract import FIXTURES, SOURCE, extract_response
from tests.unit.test_source_coverage_baseline import _append_as_context, _baseline

from trade_plan_monitor.ai.daily_review import DailyMapping
from trade_plan_monitor.ai.review import server_source_clauses
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256

V2 = "source-coverage-rules-v2"


@pytest.fixture(scope="module")
def historical():
    return extract_response((FIXTURES / "deepseek-after.json").read_text(encoding="utf8"))


def test_v1_default_is_unchanged(historical):
    result = assess_source_coverage(historical.draft, historical.daily_mapping, SOURCE)
    assert result.evidence_hash == (
        "723dfce4dfa19f975cd7dc7b1fa48c377a9827f167bb02d4e8d78bf6b35ab3a2"
    )


def with_commentary(text):
    draft, source, mapping = _baseline()
    source, mapping = _append_as_context(
        source, mapping, text, semantic_role="COMMENTARY",
        misclassification=dict(disposition="CONTEXT", paths=[], reason="复盘描述"),
    )
    return assess_source_coverage(draft, mapping, source, rules_version=V2)


def test_v2_accepts_ai_context_for_commentary():
    row = with_commentary("昨天市场气氛较为谨慎。").obligations[-1]
    assert (row.state, row.kind, row.scope) == ("CONTEXT_VERIFIED", "CONTEXT", "PLAN")
    assert json.loads(row.semantics_json) == {
        "treatment": "AI_ACCEPTED_CONTEXT", "role": "COMMENTARY", "reason": "复盘描述",
    }


@pytest.mark.parametrize("text", ["仍不当天追买。", "跌破 24.20 清仓。"])
def test_trading_directive_cannot_become_context(text):
    result = with_commentary(text)
    assert result.obligations[-1].state == "UNRESOLVED"
    assert result.status == "BLOCKED"


@pytest.mark.parametrize("text", [
    "次日逢高卖掉全部持仓。", "反弹后分批卖。", "尾盘卖100股。", "收盘前平仓。",
    "Sell half the position on the next rally.", "Only buy when turnover exceeds 3 percent.",
])
def test_v2_keeps_misclassified_execution_instructions_blocked(text):
    result = with_commentary(text)
    assert result.obligations[-1].state == "UNRESOLVED"
    assert result.status == "BLOCKED"


@pytest.mark.parametrize("text", ["昨日卖方研究观点分歧。", "Sell-side commentary was cautious."])
def test_v2_allows_sell_side_background(text):
    result = with_commentary(text)
    assert result.status == "COMPLETE"
    assert json.loads(result.obligations[-1].semantics_json)["treatment"] == "AI_ACCEPTED_CONTEXT"


def policy_assessment(historical, prose, *, contradict=False):
    raw = historical.draft.model_dump(mode="json")
    prefix = "alert_rules[0].condition.reference."
    raw["alert_rules"][0]["condition"]["reference"].update(value="2550", source=prose)
    draft = type(historical.draft).model_validate(raw)
    values = {prefix + "source": prose, prefix + "value": "2550",
              "position.max_qty": draft.position.max_qty}
    source = prefix + "source = " + json.dumps("different" if contradict else prose,
                                                ensure_ascii=False)
    (clause,) = server_source_clauses(source)
    mapping = DailyMapping.model_validate(dict(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=[dict(clause.model_dump(), disposition="POLICY", paths=tuple(values),
                      reason="原文给出数量与价格")],
        bindings=[dict(path=path, value=value, origin="SOURCE", unit="JSON",
                       clause_ids=[clause.clause_id], supplement_id=None)
                  for path, value in values.items()], supplements=[],
    ))
    return assess_source_coverage(draft, mapping, source, rules_version=V2)


@pytest.mark.parametrize(("price", "quantity", "accepted"), [
    ("25.50", "300股", True), ("25.5", "3手", True),
    ("125.50", "300股", False), ("25.51", "300股", False),
    ("25.50", "1300股", False), ("25.50", "30手", False),
])
def test_price_and_quantity_must_be_literal_in_cited_clause(historical, price, quantity, accepted):
    result = policy_assessment(historical, f"复盘参考 {price}元 {quantity}")
    (row,) = result.obligations
    assert row.state == ("MAPPED" if accepted else "UNRESOLVED")
    if accepted:
        assert json.loads(row.semantics_json)["treatment"] == "AI_ACCEPTED_BINDING"


def test_v2_never_clears_conflict(historical):
    result = policy_assessment(historical, "复盘参考 25.50元 300股", contradict=True)
    assert result.obligations[0].state == "CONFLICT"
    assert any(issue.code == "SOURCE_RELATION_MISMATCH" for issue in result.issues)


def test_v2_all_resolved_is_complete_without_authority():
    result = with_commentary("昨天市场气氛较为谨慎。")
    assert result.status == "COMPLETE"
    assert result.authority_granted is False
    assert result.rules_version == V2
    assert {row.rules_version for row in result.obligations} == {V2}


_VAGUE_VOLUME = "回踩时明显缩量"
_VOLUME_REASON = "用此前 5 日均量的 0.8 倍作为上限"
_VOLUME_PREFIX = "ordinary_rules[0].condition."


@pytest.fixture(scope="module")
def proposal_case(historical):
    from tests.integration.test_market_linkage_review import source_mapping
    from tests.unit.test_unified_plan_domain import unified_payload

    from trade_plan_monitor.ai.daily_review import DailyClause
    from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

    # All other fields have exact, registered source declarations, including a FEN price.
    raw = unified_payload()
    raw["risk_branches"] = []
    raw["alert_rules"] = historical.draft.model_dump(mode="json")["alert_rules"]
    raw["alert_rules"][0]["condition"]["reference"]["source"] = "fixture"
    raw["ordinary_rules"][0]["condition"] = {
        "type": "DAILY_VOLUME_RATIO", "offset": 0, "baseline": "MEAN",
        "window": 5, "comparator": "LTE", "ratio": "0.8",
    }
    draft = UnifiedPlanDraft.model_validate(raw)
    explicit_source, explicit = source_mapping(draft)
    assert assess_source_coverage(draft, explicit, explicit_source).status == "COMPLETE"

    proposed = tuple(b.path for b in explicit.bindings if b.path.startswith(_VOLUME_PREFIX))
    rows = [(c.excerpt, c.paths, c.reason) for c in explicit.clauses if c.paths[0] not in proposed]
    rows.append((_VAGUE_VOLUME, proposed, _VOLUME_REASON))
    source = "\n".join(excerpt for excerpt, _, _ in rows)
    clauses = tuple(
        DailyClause.model_validate(dict(clause.model_dump(), disposition="POLICY",
                                        paths=paths, reason=reason))
        for clause, (_, paths, reason) in zip(server_source_clauses(source), rows, strict=True)
    )
    owners = {path: c.clause_id for c in clauses for path in c.paths}
    bindings = [
        b.model_dump() | {"origin": "AI_PROPOSED" if b.path in proposed else b.origin,
                          "clause_ids": [owners[b.path]]}
        for b in explicit.bindings
    ]
    mapping = DailyMapping.model_validate(explicit.model_dump() | {
        "clauses": clauses, "bindings": bindings,
    })
    return draft, source, mapping


def _changed_origin(mapping, path, origin):
    assert sum(b.path == path for b in mapping.bindings) == 1
    bindings = [b.model_dump() | {"origin": origin} if b.path == path else b.model_dump()
                for b in mapping.bindings]
    return DailyMapping.model_validate(mapping.model_dump() | {"bindings": bindings})


def test_ai_proposed_volume_ratio_passes_extraction_review(proposal_case):
    from trade_plan_monitor.ai.daily_review import build_daily_review

    draft, source, mapping = proposal_case
    review = build_daily_review(draft, mapping, source)
    assert review.issues == ()
    assert {b.path.removeprefix(_VOLUME_PREFIX): b.value
            for b in review.mapping.bindings if b.origin == "AI_PROPOSED"} == {
        "type": "DAILY_VOLUME_RATIO", "offset": 0, "baseline": "MEAN",
        "window": 5, "comparator": "LTE", "ratio": "0.8",
    }


@pytest.mark.parametrize("path", [
    "levels.risk_line_fen", "ordinary_rules[0].quantity",
    "alert_rules[0].condition.reference.value",
])
def test_ai_proposed_rejected_for_price_or_quantity(proposal_case, path):
    from trade_plan_monitor.ai.daily_review import build_daily_review

    draft, source, mapping = proposal_case
    forged = _changed_origin(mapping, path, "AI_PROPOSED")
    with pytest.raises(ValueError, match="AI proposal outside its permitted scope"):
        build_daily_review(draft, forged, source)


@pytest.mark.parametrize("path", ["symbol", "alert_rules[0].condition.type"])
def test_ai_proposed_rejected_outside_quantifiable_types(proposal_case, path):
    from trade_plan_monitor.ai.daily_review import build_daily_review

    draft, source, mapping = proposal_case
    forged = _changed_origin(mapping, path, "AI_PROPOSED")
    with pytest.raises(ValueError, match="AI proposal outside its permitted scope"):
        build_daily_review(draft, forged, source)


def test_ai_proposed_blocks_under_v1(proposal_case):
    draft, source, mapping = proposal_case
    result = assess_source_coverage(draft, mapping, source)
    assert result.status == "BLOCKED"
    assert {i.path for i in result.issues if i.code == "AI_PROPOSED_REQUIRES_V2"} == {
        b.path for b in mapping.bindings if b.origin == "AI_PROPOSED"
    }


def test_ai_proposed_quantification_clause_mapped_under_v2(proposal_case):
    draft, source, mapping = proposal_case
    result = assess_source_coverage(draft, mapping, source, rules_version=V2)
    (row,) = (o for o in result.obligations if o.excerpt == _VAGUE_VOLUME)
    assert (row.kind, row.state) == ("PREDICATE", "MAPPED")
    assert json.loads(row.semantics_json) == {
        "treatment": "AI_PROPOSED_QUANTIFICATION", "reason": _VOLUME_REASON,
    }
    assert result.issues == ()
    assert result.status == "COMPLETE"
    assert not result.authority_granted


@pytest.mark.parametrize("version", ["source-coverage-rules-v1", V2])
def test_source_interpretation_gate_unchanged(proposal_case, version):
    from trade_plan_monitor.ai.daily_review import build_daily_review

    draft, source, mapping = proposal_case
    forged = _changed_origin(mapping, _VOLUME_PREFIX + "window", "SOURCE_INTERPRETATION")
    with pytest.raises(ValueError, match="source interpretation differs from its evidence"):
        build_daily_review(draft, forged, source)
    result = assess_source_coverage(draft, forged, source, rules_version=version)
    assert result.status == "BLOCKED"
    assert any(i.code == "SOURCE_RELATION_MISMATCH" and i.path == _VOLUME_PREFIX + "window"
               for i in result.issues)


def test_oversized_v1_source_preserves_limit_and_each_proposal_diagnostic(proposal_case):
    from trade_plan_monitor.domain.daily_scope import scope_hash

    draft, source, mapping = proposal_case
    # Whitespace counts toward the exact-source budget and leaves every original citation intact.
    oversized = source.ljust(200_017)
    result = assess_source_coverage(draft, mapping, oversized)
    assert result.status == "BLOCKED" and not result.authority_granted
    assert not result.automatic_fidelity_verified and result.obligations == ()
    assert result.source_hash == scope_hash(oversized)
    assert result.issues[0].code == "SOURCE_COVERAGE_LIMIT_EXCEEDED"
    assert {row.path for row in result.issues if row.code == "AI_PROPOSED_REQUIRES_V2"} == {
        binding.path for binding in mapping.bindings if binding.origin == "AI_PROPOSED"
    }
