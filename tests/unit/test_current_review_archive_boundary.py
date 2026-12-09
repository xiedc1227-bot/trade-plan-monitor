"""Current review verifies evidence without a source identity exception."""

from pathlib import Path

from trade_plan_monitor.ai.daily_review import (
    DailyMapping,
    build_daily_review,
    daily_source_clauses,
)
from trade_plan_monitor.ai.source_coverage import build_current_daily_review
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    load_daily_draft_json,
)


def test_archived_source_identity_cannot_waive_unresolved_review_clauses():
    fixtures = Path(__file__).parents[1] / "fixtures" / "plan_assurance"
    source = (fixtures / "pma-x02-source.txt").read_bytes().decode()
    draft = load_daily_draft_json((fixtures / "pma-x02-candidate.json").read_text("utf-8"))
    mapping = DailyMapping(
        mapping_version="daily-mapping-v1",
        candidate_content_hash=daily_draft_content_sha256(draft),
        clauses=daily_source_clauses(source),
        bindings=(),
        supplements=(),
    )

    historical = build_daily_review(draft, mapping, source)
    assert any(item.code == "DAILY_SOURCE_CLAUSE_REQUIRED" for item in historical.issues)
    assert build_current_daily_review(draft, mapping, source) == historical
