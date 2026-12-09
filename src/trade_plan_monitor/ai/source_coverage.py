"""Current complete-source proof, separate from historical integrity and change proof."""

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.source_coverage_core import analyze_source
from trade_plan_monitor.ai.source_coverage_models import (
    CoverageAssessment,
    CoverageIssue,
    RulesVersion,
)
from trade_plan_monitor.ai.source_obligations import MAX_SOURCE_CODEPOINTS
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash


def build_current_daily_review(draft, mapping, source, *, evidence_hash=None, stored_issues=None):
    """Verify a new review or reconstruct one from exact current evidence."""
    if stored_issues is not None and evidence_hash is None:
        raise ValueError("stored daily review issues require their evidence hash")
    snapshot = build_daily_review(draft, mapping, source)
    if evidence_hash is not None and snapshot.evidence_hash != evidence_hash:
        raise ValueError("current daily review evidence differs")
    if stored_issues is not None and snapshot.issues != stored_issues:
        raise ValueError("stored daily review issues differ")
    return snapshot


def assess_source_coverage(draft, mapping, source, *, normalization=None, origin="AI_HISTORICAL",
                           rules_version: RulesVersion = "source-coverage-rules-v1",
                           allow_buy_suspension_clarifications=True, review_evidence_hash=None):
    """Prove the entire source and complete candidate; partial changes use another owner."""
    if isinstance(source, str) and len(source) > MAX_SOURCE_CODEPOINTS:
        return _source_work_limit(draft, mapping, source, origin=origin,
                                  rules_version=rules_version)
    analysis = analyze_source(draft, mapping, source, normalization=normalization,
        accept_ai_treatments=rules_version == "source-coverage-rules-v2",
        allow_buy_suspension_clarifications=allow_buy_suspension_clarifications)
    mapping = analysis.mapping
    issues = list(analysis.issues)
    obligations = analysis.obligations
    proven_paths = analysis.proven_paths
    source_hash = analysis.source_hash
    normalization_hash = analysis.normalization_hash
    for binding in mapping.bindings:
        if binding.origin not in {"SOURCE", "SOURCE_INTERPRETATION", "SOURCE_SEMANTIC"}:
            continue
        owners = proven_paths.get(binding.path, frozenset())
        if not owners or not set(binding.clause_ids) <= owners:
            issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH", path=binding.path,
                message="Candidate policy lacks an independent complete source derivation."))

    # The old verifier still owns its field/provenance constraints. Its success
    # cannot waive the independent source obligations above.
    try:
        old = build_daily_review(draft, mapping, source)
    except ValueError as error:
        issues.append(CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
            message=str(error)[:512] or "Existing source evidence is invalid."))
    else:
        if review_evidence_hash is not None and old.evidence_hash != review_evidence_hash:
            issues.append(CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
                message="Stored review evidence differs from current source verification."))
        issues.extend(CoverageIssue(code=i.code, path=i.path[:512] or "draft",
            message=i.reason[:512]) for i in old.issues)
    return CoverageAssessment.build(source_hash=source_hash, rules_version=analysis.rules_version,
        content_hash=daily_draft_content_sha256(draft),
        mapping_hash=daily_hash("source-coverage-mapping-v1", mapping.model_dump(mode="json")),
        normalization_hash=normalization_hash,
        origin=origin, obligations=tuple(obligations), issues=tuple(issues))


def _source_work_limit(draft, mapping, source, *, origin, rules_version):
    """Retain native-valid incomplete drafts without claiming source analysis.

    This is an explicit work-cap preflight, not an exception fallback. The full
    old verifier still rejects invalid text, spans, candidate hashes and mapping
    ownership. No oversized source is parsed by the current recognizer, no
    partial obligation list is retained, and no normalization is marked verified.
    """
    native = build_daily_review(draft, mapping, source)
    issues = (CoverageIssue(code="SOURCE_COVERAGE_LIMIT_EXCEEDED", path="source",
        message="The complete preserved source exceeds the current source-analysis work limit; "
                "no source obligations or automatic fidelity have been verified."),
        *(CoverageIssue(code=row.code, path=row.path[:512] or "draft", message=row.reason[:512])
          for row in native.issues))
    if rules_version == "source-coverage-rules-v1":
        issues += tuple(CoverageIssue.proposal_requires_v2(binding.path)
                        for binding in native.mapping.bindings if binding.origin == "AI_PROPOSED")
    return CoverageAssessment.build(source_hash=scope_hash(source), rules_version=rules_version,
        content_hash=daily_draft_content_sha256(draft),
        mapping_hash=daily_hash("source-coverage-mapping-v1",
                                native.mapping.model_dump(mode="json")),
        normalization_hash=None, origin=origin, obligations=(), issues=issues)
