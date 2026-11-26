"""The pinned X02 date window cannot supply a current activation receipt."""

from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from tests.unit.test_x02_admission_gap import _CAP_CLAUSE, _position_mapping, pinned

from trade_plan_monitor.ai.daily_review import DailyFieldBinding
from trade_plan_monitor.ai.source_coverage import assess_source_coverage
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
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

__all__ = ["pinned"]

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
