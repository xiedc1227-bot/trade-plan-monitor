from pathlib import Path

from trade_plan_monitor.ai.daily_review import DailySupplement
from trade_plan_monitor.ai.source_literal_sentences import literal_sentences
from trade_plan_monitor.ai.source_reclaim_reviewed_criteria import (
    reclaim_fact_source_anchors,
    verified_reclaim_fact_criteria,
)
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.unified_plan_validation import BuySuspensionPlanDraft

SOURCE = (
    Path(__file__).parents[1] / "fixtures/shengxin_sources/01-20260924-104506.txt"
).read_bytes().decode("utf-8")


def test_approved_reviewed_criteria_cover_dated_confirmation_and_dependency():
    criteria = {
        "明显下影": "reviewed wick criterion",
        "止跌阳线": "reviewed candle criterion",
        "量能不能异常放大": "reviewed volume criterion",
    }
    facts = {path: criteria[label] for path, (_, label) in
             reclaim_fact_source_anchors(SOURCE).items()}
    rows = {row.start: row for row in literal_sentences(SOURCE, reclaim_fact_criteria=facts)}
    assert rows[1116].group_id == rows[1165].group_id == rows[1129].group_id == rows[1152].group_id
    assert set(facts.values()) <= set(dict(rows[1116].expected).values())
    assert all(fact in dict(rows[1165].expected).values() for fact in facts.values())
    legacy = {row.start for row in literal_sentences(SOURCE)}
    assert 1116 not in legacy and 1165 not in legacy


def test_reviewed_criterion_approval_binds_exact_source_span_candidate_and_value():
    from tests.unit.test_plan_buy_suspension_contract import suspension_payload

    raw = suspension_payload()
    raw["ordinary_rules"] = raw["ordinary_rules"][:1]
    anchors = reclaim_fact_source_anchors(SOURCE)
    assert len(anchors) == 3 and {row.start for row, _ in anchors.values()} == {1129, 1152}
    path, (anchor, label) = next(
        (key, item) for key, item in anchors.items() if item[1] == "量能不能异常放大"
    )
    criterion = label + "。以人工核验的前七个完整交易日平均成交量为基准，倍数上限为1.47。"
    rule = raw["ordinary_rules"][0]
    leaf = {
        "type": "REVIEWED_FACT", "fact_kind": "VOLUME_OR_CANDLE",
        "evidence_requirement": criterion, "validity_scope": "TRADE_DATE",
    }
    rule["condition"] = {"type": "ALL", "conditions": [rule["condition"], leaf]}
    draft = BuySuspensionPlanDraft.model_validate(raw)
    approval = DailySupplement(
        supplement_id="reviewed-volume-criterion",
        path=path, value=criterion, reason="Exact fixture approval",
        candidate_content_hash=daily_draft_content_sha256(draft),
        source_hash=anchor.source_hash, obligation_id=anchor.obligation_id,
    )
    assert verified_reclaim_fact_criteria(draft, SOURCE, (approval,)) == {path: approval}
    assert not verified_reclaim_fact_criteria(draft, SOURCE.replace("\r\n", "\n"), (approval,))
    leaf["validity_scope"] = "SIGNAL"
    different_scope = BuySuspensionPlanDraft.model_validate(raw)
    assert not verified_reclaim_fact_criteria(different_scope, SOURCE, (approval.model_copy(
        update={"candidate_content_hash": daily_draft_content_sha256(different_scope)}
    ),))
    for update in (
        {"obligation_id": next(
            row.obligation_id for row, _ in anchors.values() if row.start == 1129
        )},
        {"value": approval.value.replace("1.47", "1.50")},
        {"candidate_content_hash": "f" * 64},
    ):
        assert not verified_reclaim_fact_criteria(
            draft, SOURCE, (approval.model_copy(update=update),)
        )
