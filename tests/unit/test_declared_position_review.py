"""The fixed A inventory line retains its own meaning on every review."""

import pytest
from tests.unit.test_daily_review import reviewed_mapping
from tests.unit.test_p3_policy_contract import p3_payload
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.ai.daily_review import DailyMapping, build_daily_review
from trade_plan_monitor.ai.source_close_plan import close_plan_proof
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.market_linkage_validation import P3PlanDraft
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

HOLDING = "当前持仓：600股（核心仓400股、机动仓200股）"
HEADER = f"""标的：测试股份 601021.SH 沪市主板
计划生效日：2026-11-13
持仓上限：1200股；{HOLDING}"""
SOURCE = HEADER + "\n规则1（减仓）：收盘价＞17.23元；正式收盘确认；下一交易日卖出200股机动仓。"
CORE = "position.core_target_qty"
TACTICAL = "position.tactical_target_qty"
EVIDENCE = "position.allocation_evidence"
PROVENANCE = "position.allocation_provenance"
CAP = "position.max_qty"


def candidate(*, combined=None, **changes):
    raw = unified_payload() if combined is None else p3_payload(combined=combined)
    raw["risk_branches"] = []
    position = raw["position"]
    position.update(core_target_qty=400, tactical_target_qty=200,
                    allocation_provenance="EXISTING_CONFIRMED", allocation_evidence=HOLDING)
    if combined is None:
        position["max_qty"] = 1200
    elif combined:
        position["limit"]["max_qty"] = 1200
    position.update(changes)
    model = UnifiedPlanDraft if combined is None else P3PlanDraft
    return model.model_validate(raw)


def mapping(draft, source, *, background=False, supplement=None, use_attachment=False):
    # Unrelated conditions are deliberately human supplements. They do not
    # provide independent evidence for any inventory field.
    data = reviewed_mapping(draft, source).model_dump(mode="json")
    clauses = data["clauses"]
    limits = [c for c in clauses if c["excerpt"].startswith("持仓上限：")]
    owners = [c for c in clauses if c["excerpt"].startswith("当前持仓：")]
    paths = {CAP, "position.limit.max_qty", CORE, TACTICAL, EVIDENCE, PROVENANCE}
    for c in clauses:
        c["paths"] = [p for p in c["paths"] if p not in paths]
    if background:
        for c in owners:
            c.update(disposition="CONTEXT", semantic_role="ACCOUNT", paths=[])
    removed = set()
    for b in data["bindings"]:
        path = b["path"]
        if path not in paths or path == supplement:
            continue
        if path.endswith("max_qty"):
            owner = limits[0]
        elif background:
            continue
        else:
            owner = owners[-1 if use_attachment else 0]
        owner["paths"].append(path)
        removed.add(b["supplement_id"])
        b.update(origin="SOURCE_SEMANTIC", clause_ids=[owner["clause_id"]], supplement_id=None)
    data["supplements"] = [s for s in data["supplements"] if s["supplement_id"] not in removed]
    return DailyMapping.model_validate(data)


def problems(draft, source=SOURCE, **options):
    result = build_daily_review(draft, mapping(draft, source, **options), source)
    return {i.path for i in result.issues if i.code == "POSITION_SOURCE_MISMATCH"}


@pytest.mark.parametrize("title", ["", "A：精简提取正文\n", "## **A：精简提取正文**\n"])
def test_generic_plan_proves_just_the_explicit_inventory_fields(title):
    source = title + SOURCE
    assert close_plan_proof(source) is None
    draft = candidate()
    assert not problems(draft, source)
    assessment = assess_source_coverage(draft, mapping(draft, source), source,
                                        rules_version="source-coverage-rules-v2")
    assert not assessment.coverage_complete  # No implicit coverage of the unrelated rule.
    assert not any(i.path.startswith("position.") for i in assessment.issues)
    proved = {p for row in assessment.obligations if row.state == "MAPPED" for p in row.paths}
    assert {CAP, CORE, TACTICAL, EVIDENCE, PROVENANCE} <= proved


@pytest.mark.parametrize("fields,expected", [
    (dict(core_target_qty=200, tactical_target_qty=400), {CORE, TACTICAL}),
    (dict(core_target_qty=600), {CORE}),
    (dict(tactical_target_qty=None), {TACTICAL}),
    (dict(allocation_provenance="PROPOSED"), {PROVENANCE}),
    (dict(allocation_evidence="核心仓400股"), {EVIDENCE}),
    (dict(max_qty=None), {CAP}),
])
def test_structurally_valid_edits_cannot_reassign_quantity_roles(fields, expected):
    assert problems(candidate(**fields)) == expected


def test_zero_is_a_stated_bucket_and_cannot_be_dropped():
    holding = "当前持仓：400股（核心仓400股、机动仓0股）"
    source = SOURCE.replace(HOLDING, holding)
    assert not problems(candidate(tactical_target_qty=0, allocation_evidence=holding), source)
    assert problems(candidate(tactical_target_qty=None, allocation_evidence=holding),
                    source) == {TACTICAL}


def test_context_supplements_and_attachment_cannot_replace_explicit_inventory_evidence():
    draft = candidate()
    assert problems(draft, supplement=CORE) == {CORE}
    required = {CORE, TACTICAL, EVIDENCE, PROVENANCE}
    assert problems(draft, background=True) == required
    attachment = SOURCE + "\nB：人工研究附件\n" + HOLDING
    assert problems(draft, attachment, use_attachment=True) == required
    assert not problems(draft, attachment)


def test_legacy_and_attachment_only_text_do_not_set_a_quantity():
    draft = candidate(core_target_qty=600)
    assert not problems(draft, "历史持仓记录\n" + SOURCE)
    assert not problems(draft, "B：人工研究附件\n" + SOURCE)


def test_legacy_monetary_schema_uses_its_own_share_cap_path():
    assert not problems(candidate(combined=True))
    assert problems(candidate(combined=False)) == {"position.limit.max_qty"}
