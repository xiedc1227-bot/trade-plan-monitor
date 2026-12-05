"""Use a saved PBS obligation's public identity all the way through review confirmation."""

import json

import pytest
from tests.integration.test_coverage_rules_config import V1, V2
from tests.integration.test_coverage_rules_config import configured_client as configured_client
from tests.integration.test_current_plan_api import coverage_review_payload, post
from tests.unit.test_plan_buy_suspension_coverage import complete_suspension_case

from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_json
from trade_plan_monitor.domain.daily_scope import scope_hash


def saved_guard(client, identity):
    path = f"/api/v1/plan-versions/{identity}/source-coverage"
    params = {"limit": 100}
    while True:
        response = client.get(path, params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        for row in page["items"]:
            if row["kind"] == "OBLIGATION":
                obligation = row["obligation"]
                meaning = json.loads(obligation["semanticsJson"] or "{}")
                if meaning.get("treatment") == "PERSISTENT_BUY_SUSPENSION":
                    return page["summary"], obligation
        assert page["nextCursor"], "Missing persistent BUY suspension in the saved coverage"
        params["cursor"] = page["nextCursor"]


@pytest.mark.parametrize(("enabled", "version", "legacy_anchor"), [
    (False, V1, False), (True, V2, False), (True, V2, True),
])
def test_public_guard_id_round_trip_and_wrong_source_rejection(
    configured_client, enabled, version, legacy_anchor,
):
    draft, source, raw, _ = complete_suspension_case()
    _, _, clarified, _ = complete_suspension_case(clarified=True)
    document = daily_draft_json(draft)
    preview_command = dict(candidateJson=document, sourceText=source,
                           mapping=raw.model_dump(mode="json"))
    draft_command = dict(planJson=document, sourceText=source, expectedRevision=0)
    with configured_client(enabled) as client:
        initial = post(client, "plan-review-previews", preview_command)
        saved = post(client, "plan-drafts", draft_command | {
            "dailyMapping": initial["review"]["mapping"],
        })
        summary, guard = saved_guard(client, saved["id"])
        assert summary["status"] == "BLOCKED" and guard["rulesVersion"] == version
        original = assess_source_coverage(draft, raw, source, rules_version=V1).obligations
        v1_id = next(row.obligation_id for row in original if row.excerpt == guard["excerpt"])
        unrelated = next(row.obligation_id for row in original if row.excerpt != guard["excerpt"])
        if enabled:
            assert v1_id != guard["obligationId"]
        _, foreign_source, foreign_mapping, foreign_guard = complete_suspension_case(
            directive="如果再次跌破24.20后继续空仓，等待新底部结构。",
        )
        foreign_rows = assess_source_coverage(draft, foreign_mapping, foreign_source,
                                              rules_version=version).obligations
        foreign_id = next(row.obligation_id for row in foreign_rows
                          if row.excerpt == foreign_guard.excerpt)

        def register(obligation_id, source_hash, *, candidate_hash=None, expected):
            supplements = [
                supplement.model_dump(mode="json") | {
                    "obligation_id": obligation_id, "source_hash": source_hash,
                    "candidate_content_hash": candidate_hash or raw.candidate_content_hash,
                } for supplement in clarified.supplements
            ]
            return post(client, "plan-review-supplements", dict(
                candidateJson=document, contentHash=raw.candidate_content_hash, sourceText=source,
                expectedRevision=0, supplements=supplements,
            ), expected=expected)

        register(guard["obligationId"], scope_hash(source + "Other source"), expected=422)
        register(guard["obligationId"], scope_hash(source), candidate_hash="0" * 64, expected=422)
        register(unrelated, scope_hash(source), expected=422)
        register(foreign_id, scope_hash(source), expected=422)
        submitted_id = v1_id if legacy_anchor else guard["obligationId"]
        register(submitted_id, scope_hash(source), expected=200)
        preview = post(client, "plan-review-previews", preview_command)
        assert preview["review"]["issues"] == []
        reviewed = post(client, "plan-drafts", draft_command | {
            "basePlanVersionId": saved["id"], "dailyMapping": preview["review"]["mapping"],
        })
        complete, bound = saved_guard(client, reviewed["id"])
        assert complete["status"] == "COMPLETE" and complete["canConfirmReview"]
        assert bound["obligationId"] == guard["obligationId"]
        assert bound["serverState"] == "MAPPED_WITH_REGISTERED_SUPPLEMENT"

    with configured_client(not enabled) as restarted:
        assert saved_guard(restarted, reviewed["id"]) == (complete, bound)
        confirmation = post(restarted, "plan-review-confirmations",
                            coverage_review_payload(restarted, reviewed))
        assert confirmation["reviewId"]
        current, _ = saved_guard(restarted, reviewed["id"])
        assert current["currentReviewBound"] and current["rulesVersion"] == version


def test_v1_rejects_supplements_bound_to_the_v2_guard_id():
    draft, source, mapping, _ = complete_suspension_case(clarified=True)
    v2 = assess_source_coverage(draft, mapping, source, rules_version=V2)
    guard = next(row for row in v2.obligations if row.semantics_json
                 and json.loads(row.semantics_json).get("treatment") == "PERSISTENT_BUY_SUSPENSION")
    v2_supplements = tuple(item.model_copy(update={"obligation_id": guard.obligation_id})
                           for item in mapping.supplements)
    v1 = assess_source_coverage(draft, mapping.model_copy(update={"supplements": v2_supplements}),
                                source, rules_version=V1)
    assert v1.status == "BLOCKED"
    assert any(issue.code == "SOURCE_BUY_SUSPENSION_CLARIFICATION_REQUIRED" for issue in v1.issues)
