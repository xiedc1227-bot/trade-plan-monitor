"""Isolated review admission and activation boundaries for the pinned X02 candidate."""

from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from tests.integration.test_current_plan_api import post
from tests.integration.test_market_linkage_review import source_mapping
from tests.integration.test_source_coverage_review_api import workspace
from tests.unit.test_x02_admission_gap import (
    _CAP_CLAUSE,
    _position_mapping,
    pinned,
)

from trade_plan_monitor.ai.daily_review import (
    DailyFieldBinding,
    DailySupplement,
    build_daily_review,
    semantic_values,
)
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.ai.source_coverage_models import CoverageAssessment, CoverageIssue
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    daily_draft_json,
)
from trade_plan_monitor.domain.plan_validation import PlanValidationResult
from trade_plan_monitor.runtime.daily_service import _eligible
from trade_plan_monitor.state.daily_review_store import save_daily_draft
from trade_plan_monitor.state.repositories import PlanActivationBlockedError
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
from trade_plan_monitor.state.source_coverage_models import CoverageReviewRow
from trade_plan_monitor.state.source_coverage_store import SourceCoverageStore
from trade_plan_monitor.web.idempotency import operation_hash
from trade_plan_monitor.web.plan_service import PersistentPlanWebLifecycle
from trade_plan_monitor.web.routers.plans import (
    PlanActivationCommand,
    PlanReviewConfirmationCommand,
)
from trade_plan_monitor.web.schemas import MutationContext

__all__ = ["pinned", "workspace"]

_NOW = datetime(2026, 11, 3, 10, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def lifecycle(tmp_path):
    service = PersistentPlanWebLifecycle(
        database_path=tmp_path / "x02-activation.sqlite", clock=lambda: _NOW,
    )
    service._start_sync()
    try:
        yield service
    finally:
        service._stop_sync()


def test_x02_manual_source_phrase_is_not_a_date_range_binding(pinned):
    raw, plan, draft = pinned
    source = raw.decode("utf-8")
    assert plan.activation.model_dump(mode="json") == {
        "mode": "DATE_RANGE", "start_date": "2026-11-02", "end_date": "2026-12-31",
    }
    dates = (date(2026, 11, 1), date(2026, 11, 2), date(2026, 12, 31), date(2027, 1, 1))
    assert [_eligible(plan, day) for day in dates] == [False, True, True, False]
    with pytest.raises(ValidationError):
        draft.model_copy(update={"activation": {
            **draft.activation.model_dump(), "mode": "MANUAL",
        }})

    mapping = _position_mapping(draft, source, claimed_span=_CAP_CLAUSE)
    cap = mapping.bindings[0]
    path = "activation.mode"
    trial = mapping.model_copy(update={
        "clauses": tuple(
            row.model_copy(update={"paths": (*row.paths, path)}) if row.clause_id in cap.clause_ids
            else row for row in mapping.clauses
        ),
        "bindings": (*mapping.bindings, DailyFieldBinding(
            path=path, value="DATE_RANGE", origin="SOURCE", unit="JSON",
            clause_ids=cap.clause_ids, supplement_id=None,
        )),
    })
    assessment = assess_source_coverage(draft, trial, source)
    assert any(row.code == "SOURCE_RELATION_MISMATCH" and row.path == path
               for row in assessment.issues)
    manual, = (row for row in assessment.obligations if (row.start, row.end) == (120, 144))
    assert manual.excerpt == "with manual activation. "
    assert manual.kind == "RELATION" and manual.state == "MAPPED" and not manual.paths


def test_x02_date_eligible_draft_leaves_no_review_receipt_or_activation(pinned, lifecycle):
    raw, plan, draft = pinned
    source = raw.decode("utf-8")
    mapping = _position_mapping(draft, source, claimed_span=_CAP_CLAUSE)
    with lifecycle._unit_of_work() as work:
        identity = save_daily_draft(work, draft, mapping=mapping, source_text=source,
                                    clock=lambda: _NOW)
        work.commit()

    view = lifecycle._get_plan_version_sync(version_id=identity)
    assert view is not None and not view.can_activate
    assert view.source_coverage.status == "BLOCKED"
    assert view.source_coverage.reason == "SOURCE_COVERAGE_REQUIRED"
    assert not view.source_coverage.can_confirm_review
    assert _eligible(plan, _NOW.date())

    with lifecycle._unit_of_work() as work:
        details = work.plans.get_version_details(identity)
        stored = SourceCoverageStore(work.daily.session).latest(identity)
        assert details.source_text.encode() == raw
        assert details.content_hash == daily_draft_content_sha256(draft)
        assert stored.assessment.source_hash == details.source_hash
        assert stored.assessment.content_hash == details.content_hash
        assert stored.assessment.status == "BLOCKED" and not stored.assessment.coverage_complete
        binding = dict(plan_version_id=UUID(identity), content_hash=details.content_hash,
                       source_hash=details.source_hash,
                       review_evidence_hash=details.review_evidence_hash)

    review = PlanReviewConfirmationCommand(
        **binding, expected_revision=0, coverage_evidence_hash=stored.assessment.evidence_hash,
        coverage_rules_version=stored.assessment.rules_version,
    )
    stale = review.model_copy(update={"source_hash": "0" * 64})
    for command, reason in (
        (review, "SOURCE_COVERAGE_REQUIRED"), (stale, "SOURCE_COVERAGE_STALE"),
    ):
        with pytest.raises(SourceCoverageAuthorityError, match=f"^{reason}$"):
            lifecycle._confirm_plan_review_sync(
                command=command, request_hash=operation_hash("CONFIRM_PLAN_REVIEW", command),
                context=MutationContext(idempotency_key=reason, request_id="1" * 32),
            )

    activation = PlanActivationCommand(**binding, expected_revision=0, review_revision=0)
    with pytest.raises(PlanActivationBlockedError, match="requires exact current review binding"):
        lifecycle._activate_plan_sync(
            command=activation, request_hash=operation_hash("ACTIVATE_PLAN", activation),
            context=MutationContext(idempotency_key="x02-activate", request_id="2" * 32),
        )
    with lifecycle._unit_of_work() as work:
        with pytest.raises(SourceCoverageAuthorityError, match="^SOURCE_COVERAGE_REQUIRED$"):
            work.plans.activate(
                plan, expected_revision=0, validation=PlanValidationResult(issues=()),
            )

    with lifecycle._unit_of_work() as work:
        details = work.plans.get_version_details(identity)
        assert (details.status, details.review_id, details.review_revision,
                details.review_confirmed_at) == ("DRAFT", None, 0, None)
        assert not work.daily.get("review-" + identity)["payload"]["confirmed"]
        assert work.daily.session.scalar(select(func.count()).select_from(CoverageReviewRow)) == 0
        assert work.plans.get_active(plan.symbol) is None
        assert work.plans.get_activation_state(plan.symbol) is None


def test_saved_review_preserves_unresolved_source_issues(pinned, lifecycle):
    raw, plan, draft = pinned
    source = raw.decode("utf-8")
    mapping = _position_mapping(draft, source, claimed_span=_CAP_CLAUSE)
    legacy = build_daily_review(draft, mapping, source)
    assert any(issue.code == "DAILY_SOURCE_CLAUSE_REQUIRED" for issue in legacy.issues)
    with lifecycle._unit_of_work() as work:
        identity = save_daily_draft(work, draft, mapping=mapping, source_text=source,
                                    clock=lambda: _NOW)
        work.commit()

    view = lifecycle._get_plan_version_sync(version_id=identity)
    assert {(i.code, i.path) for i in view.daily_issues} == {
        (i.code, i.path) for i in legacy.issues
    }
    assert view.source_coverage.status == "BLOCKED"
    assert not view.source_coverage.can_confirm_review and not view.can_activate
    with lifecycle._unit_of_work() as work:
        details = work.plans.get_version_details(identity)
        coverage = SourceCoverageStore(work.daily.session).latest(identity).assessment
        assert details.source_hash == legacy.source_hash
        assert details.content_hash == legacy.content_hash
        assert details.review_evidence_hash == legacy.evidence_hash
        assert any(i.code == "DAILY_SOURCE_CLAUSE_REQUIRED" for i in coverage.issues)
        assert (details.status, details.review_id, details.review_revision) == ("DRAFT", None, 0)
        assert work.daily.session.scalar(select(func.count()).select_from(CoverageReviewRow)) == 0
        assert work.plans.get_activation_state(plan.symbol) is None


def test_approved_supplements_complete_isolated_draft_review(pinned, workspace, monkeypatch):
    _, _, reference = pinned
    payload = reference.model_dump(mode="json")
    payload.update(symbol="601318.SH", plan_id="fixture-supplement-review", name="Trade plan")
    payload["risk_branches"][0]["scope_evidence"] = (
        "Synthetic reviewed holding structure invalidation"
    )
    draft = type(reference).model_validate(payload)
    plan = draft.to_executable()
    assert plan is not None
    client, service = workspace
    document = daily_draft_json(draft)
    content_hash = daily_draft_content_sha256(draft)
    paths = {
        "ordinary_rules[0].rule_id", "ordinary_rules[1].rule_id", "risk_branches[0].rule_id",
        "ordinary_rules[0].status", "ordinary_rules[1].status", "ordinary_rules[1].invalidation",
    }
    values = {path: value for path, value in semantic_values(draft).items() if path in paths}
    assert values.keys() == paths
    source, mapping = source_mapping(draft, omitted_paths=paths)
    raw = source.encode("utf-8")
    preview_input = {
        "candidateJson": document, "sourceText": source, "mapping": mapping.model_dump(mode="json"),
    }
    before = post(client, "plan-review-previews", preview_input)
    assert before["supplementRevision"] == 0
    assert {(i["code"], i["path"]) for i in before["review"]["issues"]} == {
        ("DAILY_SOURCE_BINDING_REQUIRED", path) for path in values
    }
    save_input = {"planJson": document, "sourceText": source, "expectedRevision": 0}
    initial = post(client, "plan-drafts", {
        **save_input, "dailyMapping": before["review"]["mapping"],
    })
    assert initial["sourceCoverage"]["status"] == "BLOCKED"
    assert not initial["sourceCoverage"]["canConfirmReview"]

    supplements = [
        DailySupplement(
            supplement_id=f"fixture-confirmed-{index}",
            candidate_content_hash=content_hash,
            path=path,
            value=value,
            reason=("User confirmed that risk invalidation or reviewed cancellation "
                    "cancels pending SELL signals and preserves completed fills."
                    if path == "ordinary_rules[1].invalidation"
                    else "User confirmed this field for the exact saved plan."),
        ).model_dump(mode="json")
        for index, (path, value) in enumerate(values.items(), 1)
    ]
    registration = post(client, "plan-review-supplements", {
        "candidateJson": document, "sourceText": source, "contentHash": content_hash,
        "expectedRevision": 0, "supplements": supplements,
    })
    assert registration["revision"] == 1
    after = post(client, "plan-review-previews", preview_input)
    assert after["supplementRevision"] == 1
    assert after["review"]["source_hash"] == before["review"]["source_hash"]
    assert after["review"]["content_hash"] == content_hash
    assert after["review"]["issues"] == []
    assert after["review"]["mapping"]["supplements"] == supplements
    actual = [
        b for b in after["review"]["mapping"]["bindings"] if b["origin"] == "HUMAN_SUPPLEMENT"
    ]
    assert {b["path"]: b["value"] for b in actual} == values
    assert all(b["unit"] == "JSON" and not b["clause_ids"] for b in actual)

    updated = post(client, "plan-drafts", {
        **save_input,
        "basePlanVersionId": initial["id"],
        "dailyMapping": after["review"]["mapping"],
    })
    response = client.get(f"/api/v1/plan-versions/{updated['id']}")
    assert response.status_code == 200, response.text
    saved = response.json()
    assert (saved["contentHash"], saved["sourceHash"]) == (content_hash, initial["sourceHash"])
    assert saved["dailyIssues"] == []
    assert saved["status"] == "DRAFT"
    assert saved["reviewId"] is None and not saved["canActivate"]
    coverage = saved["sourceCoverage"]
    assert coverage["status"] == "COMPLETE" and coverage["canConfirmReview"]
    assert not coverage["currentReviewBound"] and coverage["coverageReviewReceiptHash"] is None

    with service._unit_of_work() as work:
        record = work.daily.get(registration["id"])
        assert record["payload"]["source"] == "EXPLICIT_HUMAN_OPERATION"
        assert record["payload"]["supplements"] == supplements
        for version, issue_count in ((initial, 6), (saved, 0)):
            details = work.plans.get_version_details(version["id"])
            proof = SourceCoverageStore(work.daily.session).latest(version["id"]).assessment
            assert details.source_text.encode() == raw
            assert len(details.daily_issues) == len(proof.issues) == issue_count
            assert (details.status, details.review_id, details.review_revision,
                    details.review_confirmed_at) == ("DRAFT", None, 0, None)
        assert work.daily.session.scalar(select(func.count()).select_from(CoverageReviewRow)) == 0
        assert work.plans.get_activation_state(plan.symbol) is None

    import trade_plan_monitor.state.source_coverage_authority as authority

    original = authority.assess_source_coverage

    def reassess(*args, **kwargs):
        active = original(*args, **kwargs)
        fields = active.model_dump(mode="python", exclude={"status", "evidence_hash"})
        fields["obligations"] = active.obligations
        fields["issues"] = (CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
                                          message="Current source evidence could not be verified."),)
        return CoverageAssessment.build(**fields)

    monkeypatch.setattr(authority, "assess_source_coverage", reassess)
    drift = client.get(f"/api/v1/plan-versions/{updated['id']}")
    assert drift.status_code == 200, drift.text
    stale = drift.json()
    assert stale["dailyIssues"] == [] and not stale["canActivate"]
    assert stale["sourceCoverage"]["reason"] == "SOURCE_COVERAGE_STALE"
