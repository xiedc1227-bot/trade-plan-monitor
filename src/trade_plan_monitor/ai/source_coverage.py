"""Current complete-source proof, separate from historical integrity and change proof."""

from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from typing import Literal

from trade_plan_monitor.ai.daily_review import build_daily_review
from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_context import positive_context
from trade_plan_monitor.ai.source_coverage_core import analyze_source
from trade_plan_monitor.ai.source_coverage_models import (
    CoverageAssessment,
    CoverageIssue,
    RulesVersion,
)
from trade_plan_monitor.ai.source_literal_sentences import (
    _x09_historical_buy_exclusion,
    x09_buy_policy,
    x09_daily_alert,
    x09_daily_relationship,
    x09_plan_preamble,
    x09_source_identity,
    x09_trading_rules,
)
from trade_plan_monitor.ai.source_obligations import MAX_SOURCE_CODEPOINTS
from trade_plan_monitor.ai.source_x02_risk_offline import x02_risk_scope_binding_matches
from trade_plan_monitor.domain import market_quantity_rules
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_validation import (
    daily_draft_content_sha256,
    dump_schema11_draft_json,
    load_schema11_draft_json,
)
from trade_plan_monitor.domain.daily_scope import scope_hash
from trade_plan_monitor.domain.market_linkage_models import legal_quantity_floor
from trade_plan_monitor.domain.plan_hash import schema11_plan_content_sha256
from trade_plan_monitor.domain.unified_plan_validation import Schema11PlanDraft

_X02_SOURCE = "de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28"
_X02_CONTENT = "b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d"
# These identities include the exact spans, scope, and meaning but exclude state and paths.
_X02_PATHLESS_CLAUSES = {
    "clause-a9e8e5dbc3a078d6": ((
        "ddcfe181e7ee61db63447368c40f649583d34cd748e34226ffcd40b04ce33edb", "MAPPED", (),
    ),),
    "clause-609f253647fe30e8": (
        ("1eca99d6b5e743ab7723c300d11984b2b7bce0cf663f59fc4261ea0d5f7b3af6",
         "CONTEXT_VERIFIED", ()),
        ("5792b850d1cf00bde0c3e8c7ff2da33c3e7116e1507aa37939a0846b0a82f8f6", "MAPPED", ()),
    ),
    "clause-604d653205f6bd7e": ((
        "26ecca53b9067aa70b6b7e123e3b92275d9b6687df85ddcebaad7d41b0a3194b", "MAPPED", (),
    ),),
}


def _x02_pathless_acceptances(snapshot, obligations, stored_issues):
    accepted = {}
    for clause in snapshot.mapping.clauses:
        expected = _X02_PATHLESS_CLAUSES.get(clause.clause_id)
        if expected is None:
            continue
        if (clause.disposition != "UNRESOLVED" or clause.paths or clause.exclusions
                or clause.remainders or clause.semantic_role is not None):
            raise ValueError("X02 pathless clauses require their original unresolved mapping")
        path = f"source.{clause.clause_id}"
        if stored_issues is None:
            proven = tuple((row.obligation_id, row.state, row.paths) for row in obligations
                           if row.clause_id == clause.clause_id) == expected
        else:
            proven = not any(issue.code == "DAILY_SOURCE_CLAUSE_REQUIRED" and issue.path == path
                             for issue in stored_issues)
        if proven:
            accepted[path] = tuple(identity for identity, _, _ in expected)
    return accepted


def _accept_x02_pathless_clauses(snapshot, obligations=(), *, stored_issues=None):
    if (snapshot.source_hash, snapshot.content_hash) != (_X02_SOURCE, _X02_CONTENT):
        return snapshot
    accepted = _x02_pathless_acceptances(snapshot, obligations, stored_issues)
    if not accepted:
        return snapshot
    return snapshot.model_copy(update={
        "issues": tuple(
            issue for issue in snapshot.issues
            if issue.code != "DAILY_SOURCE_CLAUSE_REQUIRED" or issue.path not in accepted
        ),
        "evidence_hash": daily_hash("daily-plan-review-evidence-x02-pathless-v1", {
            "legacy_evidence_hash": snapshot.evidence_hash,
            "obligations": accepted,
        }),
    })


def build_current_daily_review(draft, mapping, source, *, evidence_hash=None, stored_issues=None):
    """Use server-proved X02 relations for a new review or reconstruct a stored review."""
    if stored_issues is not None and evidence_hash is None:
        raise ValueError("stored daily review issues require their evidence hash")
    snapshot = build_daily_review(draft, mapping, source)
    if (evidence_hash != snapshot.evidence_hash
            and (snapshot.source_hash, snapshot.content_hash) == (_X02_SOURCE, _X02_CONTENT)):
        if stored_issues is None:
            analysis = analyze_source(draft, mapping, source)
            snapshot = _accept_x02_pathless_clauses(snapshot, analysis.obligations)
        else:
            # Verify the immutable snapshot independently of today's market and formula proof.
            snapshot = _accept_x02_pathless_clauses(snapshot, stored_issues=stored_issues)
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
        if (not owners or not set(binding.clause_ids) <= owners
                or not x02_risk_scope_binding_matches(source_hash, binding, owners, mapping.clauses)):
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
            old = _accept_x02_pathless_clauses(old, obligations)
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


_X09_SOURCE_SHA256 = "cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5"
_X09_RELATIONSHIP = (433, 588)
_X09_RSI = (528, 536)
_X09_ALERT = (588, 629)
_X09_ALERT_PURPOSE_SPAN = (602, 608)
_X09_BUY_POLICY_SPANS = ((318, 330), (339, 432))
_X09_SIMULATION_DECLARATION_SPAN = (4, 12)
_X09_INSTRUMENT_SPAN = (13, 30)
_X09_HUMAN_ENABLEMENT_SPAN = (56, 63)
_X09_NO_ORDER_SPAN = (64, 70)
_X09_PRICE_DENOMINATION_SPAN = (71, 84)
_X09_PREAMBLE_SPANS = ((31, 55), (85, 167))
_X09_SESSION_OFFSETS_SPAN = (167, 179)
_X09_BUY_GRID_SPAN = (180, 219)
_X09_PINNED_CANDIDATE_HASH = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"
_X09_TRADING_RULE_SPANS = ((219, 226), (232, 240), (241, 252))
_X09_ACCOUNT_INITIALIZATION_EXCLUSION_SPAN = (253, 277)
_X09_SIGNAL_POLICY_SPANS = ((277, 290), (291, 301), (302, 317))
_X09_HISTORICAL_BUY_SPAN = (638, 689)
_X09_REPORTED_ZERO_HOLDINGS_SPAN = (690, 736)
_X09_CLOSE_FLOOR_RESTATEMENT_SPANS = ((439, 453), (737, 771))
_X09_HISTORICAL_BUY_EXCLUSION_SPANS = (_X09_HISTORICAL_BUY_SPAN, (771, 794))


@dataclass(frozen=True, slots=True)
class X09OfflinePartitionDiagnostic:
    """An isolated X09 partition diagnosis carries no executable bindings."""

    source_sha256: str
    span: tuple[int, int]
    partition: Literal["A", "B"]
    state: Literal["CONFLICT"] | None
    issue: CoverageIssue | None
    paths: tuple[()] = field(default=(), init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def diagnose_x09_partition_offline(
    retained_source: bytes, source_bytes: bytes,
) -> X09OfflinePartitionDiagnostic:
    """Classify the original source and the two exact X09 partition mutations."""
    if type(retained_source) is not bytes or type(source_bytes) is not bytes:
        raise TypeError("X09 partition diagnosis needs UTF-8 bytes")
    if sha256(retained_source).hexdigest() != _X09_SOURCE_SHA256:
        raise ValueError("partition diagnosis needs the retained X09 source bytes")

    retained = retained_source.decode("utf-8")
    appended_condition = "仅当换手率超过3%才允许买入。"
    appended = retained_source + appended_condition.encode("utf-8")
    if source_bytes in (appended, appended + b"\n"):
        start = len(retained)
        end = start + len(appended_condition)
        issue = CoverageIssue(
            code="PARTITION_CONFLICT", start=start, end=end,
            message="A mandatory X09 buy condition was added to B.",
        )
        return X09OfflinePartitionDiagnostic(
            sha256(source_bytes).hexdigest(), (start, end), "B", "CONFLICT", issue,
        )

    line_start = _X09_RELATIONSHIP[0]
    line_end = retained.index("\n", line_start, _X09_RELATIONSHIP[1]) + 1
    condition = retained[line_start:line_end]
    _, (background_start, _) = source_partitions(retained)
    insert_at = retained.index("A规定收盘>=10.00元；", background_start)
    relocated = (
        retained[:line_start] + retained[line_end:insert_at] + condition + retained[insert_at:]
    )
    if source_bytes not in (retained_source, relocated.encode("utf-8")):
        raise ValueError(
            "partition diagnosis needs the original X09 source, exact X09 floor relocation, or exact B addition"
        )

    source = source_bytes.decode("utf-8")
    floor = "官方日K收盘>=10.00元"
    start = source.index(condition) + condition.index(floor)
    end = start + len(floor)
    source_hash = sha256(source_bytes).hexdigest()
    if partition_at(source_partitions(source), start) == "B":
        issue = CoverageIssue(
            code="PARTITION_CONFLICT", start=start, end=end,
            message="The mandatory X09 official close floor was moved into B.",
        )
        return X09OfflinePartitionDiagnostic(source_hash, (start, end), "B", "CONFLICT", issue)
    return X09OfflinePartitionDiagnostic(source_hash, (start, end), "A", None, None)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceAnalysis:
    """A matched source fragment. This type carries no review or execution authority."""

    source_sha256: str
    candidate_content_hash: str
    schema_version: Literal[11]
    execution_version: Literal["condition-plan-v7"]
    relationship_span: tuple[int, int]
    rsi_span: tuple[int, int]
    rsi_excerpt: str
    condition_path: str
    unverified_source_spans: tuple[tuple[int, int], ...]
    rsi_as_of: None = field(default=None, init=False)
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineAlertAnalysis:
    """A matched reminder rule. The purpose is a source quote, with no native action field."""

    span: tuple[int, int]
    trigger_span: tuple[int, int]
    reminder_span: tuple[int, int]
    purpose_span: tuple[int, int]
    purpose_excerpt: str
    non_liquidation_span: tuple[int, int]
    alert_path: str


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithAlert(Schema11OfflineSourceAnalysis):
    alert: Schema11OfflineAlertAnalysis


@dataclass(frozen=True, slots=True)
class X09OfflineAlertPurposeAnalysis:
    """Source context for the exact X09 reminder and its quoted purpose."""

    source_sha256: str
    candidate_content_hash: str
    alert: Schema11OfflineAlertAnalysis
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineBuyPolicyAnalysis:
    """Matched native declarations, without a lifecycle or account outcome."""

    position_span: tuple[int, int]
    rule_span: tuple[int, int]
    position_path: str
    rule_path: str
    whole_quantity_path: str
    expiry_date: date


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithBuyPolicy(Schema11OfflineSourceAnalysis):
    buy_policy: Schema11OfflineBuyPolicyAnalysis
    alert: Schema11OfflineAlertAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineBuyGridAnalysis:
    source_sha256: str
    candidate_content_hash: str
    grid_span: tuple[int, int]
    rule_date: date
    planned_quantity: int
    market_rules: market_quantity_rules.MarketQuantityRules | None
    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"]
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflinePreambleAnalysis:
    """Matched plan dates and daily settings. Runtime admission requires its own evidence."""

    activation_span: tuple[int, int]
    monitoring_span: tuple[int, int]
    activation_path: str
    monitoring_path: str
    date_range: tuple[date, date]
    indicator_periods: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithPreamble(Schema11OfflineSourceAnalysis):
    preamble: Schema11OfflinePreambleAnalysis
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineTradingRulesAnalysis:
    """Matched trade-policy settings. Settlement and account effects need separate evidence."""

    spans: tuple[tuple[int, int], tuple[int, int], tuple[int, int]]
    settlement: Literal["NEXT_EXCHANGE_SESSION"]
    tick_size_fen: int
    special_state_restrictions: Literal["BLOCK_UNVERIFIED"]


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithTradingRules(Schema11OfflineSourceAnalysis):
    trading_rules: Schema11OfflineTradingRulesAnalysis
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineSignalPolicyAnalysis:
    spans: tuple[tuple[int, int], ...]
    fields: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithSignalPolicy(Schema11OfflineSourceAnalysis):
    signal_policy: Schema11OfflineSignalPolicyAnalysis
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineHistoricalBuyExclusion:
    """The tail is context. The earlier history only identifies what it refers to."""

    history_span: tuple[int, int]
    span: tuple[int, int]
    group_id: str
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithHistoricalBuyExclusion(Schema11OfflineSourceAnalysis):
    historical_buy_exclusion: Schema11OfflineHistoricalBuyExclusion
    signal_policy: Schema11OfflineSignalPolicyAnalysis | None
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineHistoricalBuy:
    """Classification of a historical sentence in the retained source."""

    span: tuple[int, int]
    context: Literal["HISTORICAL_TRADE_EN"] = field(default="HISTORICAL_TRADE_EN", init=False)
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithHistoricalBuy(Schema11OfflineSourceAnalysis):
    historical_buy: Schema11OfflineHistoricalBuy
    historical_buy_exclusion: Schema11OfflineHistoricalBuyExclusion | None
    signal_policy: Schema11OfflineSignalPolicyAnalysis | None
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineReportedZeroHoldings:
    """Classification of the retained report, without an account snapshot."""

    span: tuple[int, int]
    context: Literal["ACCOUNT_ZERO_EN"] = field(default="ACCOUNT_ZERO_EN", init=False)
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithReportedZeroHoldings(Schema11OfflineSourceAnalysis):
    reported_zero_holdings: Schema11OfflineReportedZeroHoldings
    historical_buy: Schema11OfflineHistoricalBuy | None
    historical_buy_exclusion: Schema11OfflineHistoricalBuyExclusion | None
    signal_policy: Schema11OfflineSignalPolicyAnalysis | None
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineCloseFloorRestatement:
    """B context tied to the original hard close floor in A."""

    original_floor_span: tuple[int, int]
    span: tuple[int, int]
    floor_fen: int
    comparator: Literal["GTE"] = field(default="GTE", init=False)
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithCloseFloorRestatement(Schema11OfflineSourceAnalysis):
    close_floor_restatement: Schema11OfflineCloseFloorRestatement
    reported_zero_holdings: Schema11OfflineReportedZeroHoldings | None
    historical_buy: Schema11OfflineHistoricalBuy | None
    historical_buy_exclusion: Schema11OfflineHistoricalBuyExclusion | None
    signal_policy: Schema11OfflineSignalPolicyAnalysis | None
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineInstrumentAnalysis:
    span: tuple[int, int]
    symbol: str
    market: str


@dataclass(frozen=True, slots=True)
class Schema11OfflinePriceDenomination:
    span: tuple[int, int]
    currency: Literal["CNY"] = field(default="CNY", init=False)
    source_unit: Literal["YUAN"] = field(default="YUAN", init=False)
    normalized_unit: Literal["FEN"] = field(default="FEN", init=False)
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithPreambleDeclarations(Schema11OfflineSourceAnalysis):
    instrument: Schema11OfflineInstrumentAnalysis | None
    price_denomination: Schema11OfflinePriceDenomination | None
    close_floor_restatement: Schema11OfflineCloseFloorRestatement | None
    reported_zero_holdings: Schema11OfflineReportedZeroHoldings | None
    historical_buy: Schema11OfflineHistoricalBuy | None
    historical_buy_exclusion: Schema11OfflineHistoricalBuyExclusion | None
    signal_policy: Schema11OfflineSignalPolicyAnalysis | None
    trading_rules: Schema11OfflineTradingRulesAnalysis | None
    preamble: Schema11OfflinePreambleAnalysis | None
    alert: Schema11OfflineAlertAnalysis | None
    buy_policy: Schema11OfflineBuyPolicyAnalysis | None


@dataclass(frozen=True, slots=True)
class Schema11OfflinePlanDeclaration:
    span: tuple[int, int]
    context: Literal[
        "NO_BROKER_ORDER_AUTHORITY", "SIMULATION_ONLY", "NO_ACCOUNT_INITIALIZATION",
        "HUMAN_ENABLEMENT_REQUIRED", "EXCHANGE_SESSION_OFFSETS",
    ]
    state: Literal["CONTEXT_VERIFIED"] = field(default="CONTEXT_VERIFIED", init=False)
    paths: tuple[()] = field(default=(), init=False)


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithPlanDeclarations(Schema11OfflineSourceWithPreambleDeclarations):
    no_order: Schema11OfflinePlanDeclaration | None
    simulation_declaration: Schema11OfflinePlanDeclaration | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithAccountInitializationExclusion(Schema11OfflineSourceWithPlanDeclarations):
    account_initialization_exclusion: Schema11OfflinePlanDeclaration


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithHumanEnablement(Schema11OfflineSourceWithPlanDeclarations):
    human_enablement: Schema11OfflinePlanDeclaration
    account_initialization_exclusion: Schema11OfflinePlanDeclaration | None


@dataclass(frozen=True, slots=True)
class Schema11OfflineSourceWithSessionOffsets(Schema11OfflineSourceWithPlanDeclarations):
    session_offsets: Schema11OfflinePlanDeclaration
    account_initialization_exclusion: Schema11OfflinePlanDeclaration | None
    human_enablement: Schema11OfflinePlanDeclaration | None


def analyze_schema11_source_offline(
    draft: Schema11PlanDraft,
    source_bytes: bytes,
    *,
    source_sha256: str,
    relationship_span: tuple[int, int],
    rsi_span: tuple[int, int],
    alert_span: tuple[int, int] | None = None,
    buy_policy_spans: tuple[tuple[int, int], tuple[int, int]] | None = None,
    preamble_spans: tuple[tuple[int, int], tuple[int, int]] | None = None,
    trading_rule_spans: tuple[tuple[int, int], tuple[int, int], tuple[int, int]] | None = None,
    signal_policy_spans: tuple[tuple[int, int], tuple[int, int], tuple[int, int]] | None = None,
    historical_buy_exclusion_spans: tuple[tuple[int, int], tuple[int, int]] | None = None,
    historical_buy_span: tuple[int, int] | None = None,
    reported_zero_holdings_span: tuple[int, int] | None = None,
    close_floor_restatement_spans: tuple[tuple[int, int], tuple[int, int]] | None = None,
    instrument_span: tuple[int, int] | None = None,
    price_denomination_span: tuple[int, int] | None = None,
    no_order_span: tuple[int, int] | None = None,
    simulation_declaration_span: tuple[int, int] | None = None,
    account_initialization_exclusion_span: tuple[int, int] | None = None,
    human_enablement_span: tuple[int, int] | None = None,
    session_offsets_span: tuple[int, int] | None = None,
) -> Schema11OfflineSourceAnalysis:
    """Verify the retained X09 buy relationship and explicitly selected source obligations."""
    if type(source_bytes) is not bytes:
        raise TypeError("offline source analysis needs exact UTF-8 bytes")
    if (len(source_bytes) != 1749 or source_sha256 != _X09_SOURCE_SHA256
            or sha256(source_bytes).hexdigest() != _X09_SOURCE_SHA256):
        raise ValueError("offline source analysis needs the retained X09 UTF-8 source and SHA-256")
    if (relationship_span != _X09_RELATIONSHIP or rsi_span != _X09_RSI
            or any(type(bound) is not int for bound in (*relationship_span, *rsi_span))):
        raise ValueError("offline source analysis needs the exact retained X09 spans")

    source = source_bytes.decode("utf-8")
    expected = x09_daily_relationship(source, relationship_span, rsi_span)
    candidate = load_schema11_draft_json(dump_schema11_draft_json(draft))
    symbol, market = x09_source_identity(source)
    if (candidate.symbol, candidate.market) != (symbol, market):
        raise ValueError("candidate does not match the retained X09 source security and market")
    instrument = None
    if instrument_span is not None:
        if (instrument_span != _X09_INSTRUMENT_SPAN
                or any(type(bound) is not int for bound in instrument_span)
                or source[slice(*instrument_span)] != f"证券{symbol}，市场{market}"):
            raise ValueError("offline source analysis needs the exact retained X09 instrument span")
        instrument = Schema11OfflineInstrumentAnalysis(instrument_span, symbol, market)
    plan = candidate.to_offline_plan()
    if plan is None:
        raise ValueError("X09 daily relationship needs a complete offline Schema11 candidate")
    buy_rules = [(i, rule) for i, rule in enumerate(plan.ordinary_rules) if rule.side == "BUY"]
    if len(buy_rules) != 1:
        raise ValueError("X09 daily relationship needs exactly one ordinary buy rule")
    index, buy = buy_rules[0]
    if (buy.confirmation.kind != "OFFICIAL_DAILY_CLOSE"
            or _relationship_values(buy.condition.model_dump(mode="python")) != expected):
        raise ValueError("candidate does not match the retained X09 daily relationship")

    price_denomination = None
    if price_denomination_span is not None:
        price_denomination = _analyze_x09_price_denomination(
            source, price_denomination_span, expected["conditions"][0]["reference"],
        )
    human_enablement = None
    if human_enablement_span is not None:
        if (human_enablement_span != _X09_HUMAN_ENABLEMENT_SPAN
                or any(type(bound) is not int for bound in human_enablement_span)
                or source[slice(*human_enablement_span)] != "须人工显式启用"):
            raise ValueError(
                "offline source analysis needs the exact retained X09 human enablement declaration span"
            )
        human_enablement = Schema11OfflinePlanDeclaration(
            human_enablement_span, "HUMAN_ENABLEMENT_REQUIRED",
        )
    no_order = None
    if no_order_span is not None:
        if (no_order_span != _X09_NO_ORDER_SPAN
                or any(type(bound) is not int for bound in no_order_span)
                or source[slice(*no_order_span)] != "不是下单指令"):
            raise ValueError("offline source analysis needs the exact retained X09 no-order declaration span")
        no_order = Schema11OfflinePlanDeclaration(no_order_span, "NO_BROKER_ORDER_AUTHORITY")
    simulation_declaration = None
    if simulation_declaration_span is not None:
        if (simulation_declaration_span != _X09_SIMULATION_DECLARATION_SPAN
                or any(type(bound) is not int for bound in simulation_declaration_span)
                or source[slice(*simulation_declaration_span)] != "独立模拟监控计划"):
            raise ValueError("offline source analysis needs the exact retained X09 simulation declaration span")
        simulation_declaration = Schema11OfflinePlanDeclaration(simulation_declaration_span, "SIMULATION_ONLY")
    account_initialization_exclusion = None
    if account_initialization_exclusion_span is not None:
        if (account_initialization_exclusion_span != _X09_ACCOUNT_INITIALIZATION_EXCLUSION_SPAN
                or any(type(bound) is not int for bound in account_initialization_exclusion_span)
                or source[slice(*account_initialization_exclusion_span)]
                != "本源不确认账户持仓、现金或成本，不能初始化库存。"):
            raise ValueError(
                "offline source analysis needs the exact retained X09 account initialization exclusion span"
            )
        account_initialization_exclusion = Schema11OfflinePlanDeclaration(
            account_initialization_exclusion_span, "NO_ACCOUNT_INITIALIZATION",
        )
    session_offsets = None
    if session_offsets_span is not None:
        if (session_offsets_span != _X09_SESSION_OFFSETS_SPAN
                or any(type(bound) is not int for bound in session_offsets_span)
                or source[slice(*session_offsets_span)] != "D是本日，D-1是前日。"):
            raise ValueError(
                "offline source analysis needs the exact retained X09 "
                "session offsets declaration span"
            )
        session_offsets = Schema11OfflinePlanDeclaration(
            session_offsets_span, "EXCHANGE_SESSION_OFFSETS",
        )
    preamble = None
    if preamble_spans is not None:
        preamble = _analyze_x09_preamble(plan, source, preamble_spans)
    alert = None if alert_span is None else _analyze_x09_alert(plan, source, alert_span)
    buy_policy = None
    if buy_policy_spans is not None:
        buy_policy = _analyze_x09_buy_policy(plan, buy, source, buy_policy_spans)
    trading_rules = None
    if trading_rule_spans is not None:
        trading_rules = _analyze_x09_trading_rules(plan, source, trading_rule_spans)
    signal_policy = None
    if signal_policy_spans is not None:
        signal_policy = _analyze_x09_signal_policy(plan, buy, index, source, signal_policy_spans)
    historical_buy_exclusion = None
    if historical_buy_exclusion_spans is not None:
        historical_buy_exclusion = _analyze_x09_historical_buy_exclusion(
            source, historical_buy_exclusion_spans,
        )
    historical_buy = None
    if historical_buy_span is not None:
        historical_buy = _analyze_x09_historical_buy(source, historical_buy_span)
    reported_zero_holdings = None
    if reported_zero_holdings_span is not None:
        reported_zero_holdings = _analyze_x09_reported_zero_holdings(
            source, reported_zero_holdings_span,
        )
    close_floor_restatement = None
    if close_floor_restatement_spans is not None:
        close_floor_restatement = _analyze_x09_close_floor_restatement(
            source, close_floor_restatement_spans, expected["conditions"][0],
        )
    evidence = dict(
        source_sha256=_X09_SOURCE_SHA256,
        candidate_content_hash=schema11_plan_content_sha256(plan),
        schema_version=plan.schema_version,
        execution_version=plan.execution_version,
        relationship_span=relationship_span,
        rsi_span=rsi_span,
        rsi_excerpt=source[slice(*rsi_span)],
        condition_path=f"ordinary_rules[{index}].condition",
        unverified_source_spans=_unverified_x09_spans(
            len(source), relationship_span, alert, buy_policy, preamble, trading_rules, signal_policy,
            historical_buy_exclusion, historical_buy, reported_zero_holdings, close_floor_restatement,
            instrument, price_denomination, no_order, simulation_declaration,
            account_initialization_exclusion, human_enablement, session_offsets,
        ),
    )
    has_plan_declaration = any(proof is not None for proof in (
        no_order, simulation_declaration, account_initialization_exclusion,
        human_enablement, session_offsets,
    ))
    if instrument is not None or price_denomination is not None or has_plan_declaration:
        preamble_evidence = dict(
            **evidence, instrument=instrument, price_denomination=price_denomination,
            close_floor_restatement=close_floor_restatement, reported_zero_holdings=reported_zero_holdings,
            historical_buy=historical_buy, historical_buy_exclusion=historical_buy_exclusion,
            signal_policy=signal_policy,
            trading_rules=trading_rules, preamble=preamble, alert=alert, buy_policy=buy_policy,
        )
        if has_plan_declaration:
            plan_evidence = dict(
                **preamble_evidence, no_order=no_order, simulation_declaration=simulation_declaration,
            )
            if session_offsets is not None:
                return Schema11OfflineSourceWithSessionOffsets(
                    **plan_evidence, session_offsets=session_offsets,
                    account_initialization_exclusion=account_initialization_exclusion,
                    human_enablement=human_enablement,
                )
            if human_enablement is not None:
                return Schema11OfflineSourceWithHumanEnablement(
                    **plan_evidence, human_enablement=human_enablement,
                    account_initialization_exclusion=account_initialization_exclusion,
                )
            if account_initialization_exclusion is not None:
                return Schema11OfflineSourceWithAccountInitializationExclusion(
                    **plan_evidence, account_initialization_exclusion=account_initialization_exclusion,
                )
            return Schema11OfflineSourceWithPlanDeclarations(**plan_evidence)
        return Schema11OfflineSourceWithPreambleDeclarations(**preamble_evidence)
    if close_floor_restatement is not None:
        return Schema11OfflineSourceWithCloseFloorRestatement(
            **evidence, close_floor_restatement=close_floor_restatement,
            reported_zero_holdings=reported_zero_holdings, historical_buy=historical_buy,
            historical_buy_exclusion=historical_buy_exclusion, signal_policy=signal_policy,
            trading_rules=trading_rules, preamble=preamble, alert=alert, buy_policy=buy_policy,
        )
    if reported_zero_holdings is not None:
        return Schema11OfflineSourceWithReportedZeroHoldings(
            **evidence, reported_zero_holdings=reported_zero_holdings, historical_buy=historical_buy,
            historical_buy_exclusion=historical_buy_exclusion, signal_policy=signal_policy,
            trading_rules=trading_rules, preamble=preamble, alert=alert, buy_policy=buy_policy,
        )
    if historical_buy is not None:
        return Schema11OfflineSourceWithHistoricalBuy(
            **evidence, historical_buy=historical_buy, historical_buy_exclusion=historical_buy_exclusion,
            signal_policy=signal_policy, trading_rules=trading_rules, preamble=preamble,
            alert=alert, buy_policy=buy_policy,
        )
    if historical_buy_exclusion is not None:
        return Schema11OfflineSourceWithHistoricalBuyExclusion(
            **evidence, historical_buy_exclusion=historical_buy_exclusion, signal_policy=signal_policy,
            trading_rules=trading_rules, preamble=preamble, alert=alert, buy_policy=buy_policy,
        )
    if signal_policy is not None:
        return Schema11OfflineSourceWithSignalPolicy(
            **evidence, signal_policy=signal_policy, trading_rules=trading_rules, preamble=preamble,
            alert=alert, buy_policy=buy_policy,
        )
    if trading_rules is not None:
        return Schema11OfflineSourceWithTradingRules(
            **evidence, trading_rules=trading_rules, preamble=preamble, alert=alert,
            buy_policy=buy_policy,
        )
    if preamble is not None:
        return Schema11OfflineSourceWithPreamble(
            **evidence, preamble=preamble, alert=alert, buy_policy=buy_policy,
        )
    if buy_policy is not None:
        return Schema11OfflineSourceWithBuyPolicy(**evidence, buy_policy=buy_policy, alert=alert)
    if alert is not None:
        return Schema11OfflineSourceWithAlert(**evidence, alert=alert)
    return Schema11OfflineSourceAnalysis(**evidence)


def analyze_x09_alert_purpose_offline(
    draft: Schema11PlanDraft,
    source_bytes: bytes,
    *,
    source_sha256: str,
    purpose_span: tuple[int, int],
) -> X09OfflineAlertPurposeAnalysis:
    """Bind the exact source purpose to the retained advisory reminder."""
    if purpose_span != _X09_ALERT_PURPOSE_SPAN or any(type(v) is not int for v in purpose_span):
        raise ValueError("offline source analysis needs the exact retained X09 alert purpose span")
    proof = analyze_schema11_source_offline(
        draft, source_bytes, source_sha256=source_sha256,
        relationship_span=_X09_RELATIONSHIP, rsi_span=_X09_RSI, alert_span=_X09_ALERT,
    )
    if proof.candidate_content_hash != _X09_PINNED_CANDIDATE_HASH:
        raise ValueError(
            "offline source analysis needs the exact retained X09 candidate content hash"
        )
    if not isinstance(proof, Schema11OfflineSourceWithAlert) or (
        (proof.alert.purpose_span, proof.alert.purpose_excerpt) != (purpose_span, "取消买入计划")
    ):
        raise ValueError("offline source analysis needs the exact retained X09 alert purpose")
    return X09OfflineAlertPurposeAnalysis(proof.source_sha256, proof.candidate_content_hash,
                                          proof.alert)


def analyze_x09_buy_grid_offline(
    draft: Schema11PlanDraft,
    source_bytes: bytes,
    *,
    source_sha256: str,
    grid_span: tuple[int, int],
    rule_date: date,
) -> Schema11OfflineBuyGridAnalysis:
    """Check the fixed X09 BUY quantity on a dated grid without resizing it."""
    if grid_span != _X09_BUY_GRID_SPAN or any(type(bound) is not int for bound in grid_span):
        raise ValueError("offline source analysis needs the exact retained X09 buy grid span")
    proof = analyze_schema11_source_offline(
        draft, source_bytes, source_sha256=source_sha256,
        relationship_span=_X09_RELATIONSHIP, rsi_span=_X09_RSI,
        buy_policy_spans=_X09_BUY_POLICY_SPANS,
    )
    if proof.candidate_content_hash != _X09_PINNED_CANDIDATE_HASH:
        raise ValueError(
            "offline source analysis needs the exact retained X09 candidate content hash"
        )

    source = source_bytes.decode("utf-8")
    _, buy = x09_buy_policy(source, *_X09_BUY_POLICY_SPANS)
    quantity = int(buy["quantity"])
    market_rules = market_quantity_rules.official_buy_grid(draft.symbol, rule_date)
    outcome: Literal["SATISFIED", "UNSATISFIED", "MISSING_INPUT"] = "MISSING_INPUT"
    if market_rules is not None:
        floor = legal_quantity_floor(
            quantity, minimum=market_rules.minimum, increment=market_rules.increment,
        )
        outcome = "SATISFIED" if floor == quantity else "UNSATISFIED"
    return Schema11OfflineBuyGridAnalysis(
        proof.source_sha256, proof.candidate_content_hash, grid_span, rule_date,
        quantity, market_rules, outcome,
    )


def _analyze_x09_alert(plan, source, alert_span):
    if alert_span != _X09_ALERT or any(type(bound) is not int for bound in alert_span):
        raise ValueError("offline source analysis needs the exact retained X09 alert span")
    match, expected = x09_daily_alert(source, alert_span)
    if len(plan.alert_rules) != 1 or len(plan.ordinary_rules) != 1 or plan.risk_branches:
        raise ValueError("the retained X09 daily alert requires one reminder and no sell authority")
    rule = plan.alert_rules[0]
    if (rule.kind != match["kind"] or rule.confirmation.kind != "OFFICIAL_DAILY_CLOSE"
            or _relationship_values(rule.condition.model_dump(mode="python")) != expected):
        raise ValueError("candidate does not match the retained X09 daily alert")

    def span(name):
        start, end = match.span(name)
        return alert_span[0] + start, alert_span[0] + end

    return Schema11OfflineAlertAnalysis(
        span=alert_span,
        trigger_span=span("trigger"),
        reminder_span=span("reminder"),
        purpose_span=span("purpose"),
        purpose_excerpt=match["purpose"],
        non_liquidation_span=span("non_liquidation"),
        alert_path="alert_rules[0]",
    )


def _analyze_x09_buy_policy(plan, buy, source, spans):
    if spans != _X09_BUY_POLICY_SPANS or any(type(v) is not int for span in spans for v in span):
        raise ValueError("offline source analysis needs the exact retained X09 buy policy spans")
    position_span, rule_span = spans
    maximum, declared = x09_buy_policy(source, position_span, rule_span)
    expiry = date.fromisoformat(declared["expiry"])
    if (plan.position.max_qty != maximum or len(plan.ordinary_rules) != 1 or plan.risk_branches
            or buy.status != "ENABLED" or buy.side != "BUY" or buy.bucket != declared["bucket"]
            or buy.quantity != int(declared["quantity"])
            or buy.independent_signal.mode != declared["mode"]
            or buy.confirmation.kind != "OFFICIAL_DAILY_CLOSE"
            or buy.execution_window != "NEXT_EXCHANGE_SESSION_ONLY"
            or plan.execution_policy.same_signal != "ONE_PLANNED_QUANTITY"):
        raise ValueError("candidate does not match the retained X09 buy policy declarations")
    if (buy.validity.mode != "DATE_RANGE" or plan.activation.mode != "DATE_RANGE"
            or buy.validity.end_date != expiry or plan.activation.end_date != expiry):
        raise ValueError("candidate does not match the retained X09 buy policy expiry")
    return Schema11OfflineBuyPolicyAnalysis(
        position_span=position_span,
        rule_span=rule_span,
        position_path="position.max_qty",
        rule_path="ordinary_rules[0]",
        whole_quantity_path="execution_policy.same_signal",
        expiry_date=expiry,
    )


def _analyze_x09_preamble(plan, source, spans):
    if spans != _X09_PREAMBLE_SPANS or any(type(v) is not int for span in spans for v in span):
        raise ValueError("offline source analysis needs the exact retained X09 preamble spans")
    activation_span, monitoring_span = spans
    dates, declared = x09_plan_preamble(source, activation_span, monitoring_span)
    start = date.fromisoformat(dates["start"])
    end = date.fromisoformat(dates["end"])
    activation = plan.activation
    if (activation.mode != "DATE_RANGE"
            or (activation.start_date, activation.end_date) != (start, end)):
        raise ValueError("candidate does not match the retained X09 preamble activation")

    expected = {
        "price_basis": "QFQ",
        "source_requirement": "ONE_VERIFIED_PROVIDER",
        "comparability_requirement": "CURRENT_QUOTE_BASIS",
        "indicator_formula_version": declared["formula"],
        "macd_min_observations": int(declared["macd"]),
    }
    if plan.monitoring is None or plan.monitoring.model_dump() != expected:
        raise ValueError("candidate does not match the retained X09 preamble monitoring")

    from trade_plan_monitor.market_data.daily_indicators import PARAMETERS

    periods = tuple((name, int(declared[name])) for name in ("MA20", "MA60", "RSI14"))
    if any(PARAMETERS.get(name) != {"period": period} for name, period in periods):
        raise ValueError("formula differs from the retained X09 preamble indicator periods")
    return Schema11OfflinePreambleAnalysis(
        activation_span=activation_span,
        monitoring_span=monitoring_span,
        activation_path="activation",
        monitoring_path="monitoring",
        date_range=(start, end),
        indicator_periods=periods,
    )


def _analyze_x09_trading_rules(plan, source, spans):
    if spans != _X09_TRADING_RULE_SPANS or any(type(v) is not int for span in spans for v in span):
        raise ValueError("offline source analysis needs the exact retained X09 trading rule spans")
    expected = x09_trading_rules(source, spans)
    if plan.trading_rules.model_dump() != expected:
        raise ValueError("candidate does not match the retained X09 trading rule declarations")
    return Schema11OfflineTradingRulesAnalysis(spans=spans, **expected)


def _analyze_x09_signal_policy(plan, buy, index, source, spans):
    if spans != _X09_SIGNAL_POLICY_SPANS or any(type(value) is not int for span in spans for value in span):
        raise ValueError("offline source analysis needs the exact retained X09 signal policy spans")
    if tuple(source[start:end] for start, end in spans) != (
        "普通买卖同时满足则双边阻断", "严重风险先于普通风险", "风险或复核失效取消待执行信号。",
    ):
        raise ValueError("retained X09 signal policy text differs")
    if (plan.execution_policy.ordinary_conflict, plan.execution_policy.risk_priority, buy.invalidation) != (
        "BLOCK_BOTH", "SEVERE_THEN_ORDINARY", "RISK_OR_REVIEWED_INVALIDATION",
    ):
        raise ValueError("candidate does not match the retained X09 signal policies")
    return Schema11OfflineSignalPolicyAnalysis(spans, (
        ("execution_policy.ordinary_conflict", "BLOCK_BOTH"),
        ("execution_policy.risk_priority", "SEVERE_THEN_ORDINARY"),
        (f"ordinary_rules[{index}].invalidation", "RISK_OR_REVIEWED_INVALIDATION"),
    ))


def _analyze_x09_historical_buy_exclusion(source, spans):
    if (spans != _X09_HISTORICAL_BUY_EXCLUSION_SPANS
            or any(type(value) is not int for span in spans for value in span)):
        raise ValueError("offline source analysis needs the exact retained X09 historical buy exclusion spans")
    history_span, tail_span = spans
    matches = _x09_historical_buy_exclusion(source, _X09_SOURCE_SHA256)
    if len(matches) != 1:
        raise ValueError("retained X09 historical buy exclusion was not verified")
    match, = matches
    if ((match.start, match.end) != tail_span or match.context != "X09_HISTORICAL_BUY_EXCLUSION"
            or match.expected or match.atoms or match.collection_sizes):
        raise ValueError("retained X09 historical buy exclusion was not verified")
    return Schema11OfflineHistoricalBuyExclusion(history_span, tail_span, match.group_id)


def _analyze_x09_historical_buy(source, span):
    if span != _X09_HISTORICAL_BUY_SPAN or any(type(value) is not int for value in span):
        raise ValueError("offline source analysis needs the exact retained X09 historical buy span")
    start, end = span
    if (partition_at(source_partitions(source), start) != "B"
            or positive_context(source[start:end]) != "HISTORICAL_TRADE_EN"):
        raise ValueError("retained X09 historical buy was not verified as background context")
    return Schema11OfflineHistoricalBuy(span)


def _analyze_x09_reported_zero_holdings(source, span):
    if span != _X09_REPORTED_ZERO_HOLDINGS_SPAN or any(type(value) is not int for value in span):
        raise ValueError("offline source analysis needs the exact retained X09 reported zero holdings span")
    start, end = span
    if (partition_at(source_partitions(source), start) != "B"
            or positive_context(source[start:end]) != "ACCOUNT_ZERO_EN"):
        raise ValueError("retained X09 zero holdings report was not verified as background context")
    return Schema11OfflineReportedZeroHoldings(span)


def _analyze_x09_close_floor_restatement(source, spans, outer_floor):
    if (spans != _X09_CLOSE_FLOOR_RESTATEMENT_SPANS
            or any(type(value) is not int for span in spans for value in span)):
        raise ValueError("offline source analysis needs the exact retained X09 close floor restatement spans")
    original_floor_span, span = spans
    partitions = source_partitions(source)
    floor_fen = outer_floor["reference"]["value"]
    yuan, cents = divmod(floor_fen, 100)
    floor_text = f"收盘>={yuan}.{cents:02d}元"
    if (outer_floor["comparator"] != "GTE"
            or partition_at(partitions, original_floor_span[0]) != "A"
            or partition_at(partitions, span[0]) != "B"
            or source[slice(*original_floor_span)] != f"官方日K{floor_text}"
            or source[slice(*span)] != f"A规定{floor_text}；此处只是完全相同条件的说明，不新增条件。"):
        raise ValueError("retained X09 close floor restatement does not match the A floor")
    return Schema11OfflineCloseFloorRestatement(original_floor_span, span, floor_fen)


def _analyze_x09_price_denomination(source, span, parsed_price):
    if span != _X09_PRICE_DENOMINATION_SPAN or any(type(bound) is not int for bound in span):
        raise ValueError("offline source analysis needs the exact retained X09 price denomination span")
    if (source[slice(*span)] != "价格为人民币元，精确到分。"
            or parsed_price["unit"] != "FEN" or type(parsed_price["value"]) is not int):
        raise ValueError("retained X09 price denomination does not match the parsed source price")
    return Schema11OfflinePriceDenomination(span)


def _unverified_x09_spans(
    source_length, relationship_span, alert, buy_policy, preamble, trading_rules, signal_policy,
    historical_buy_exclusion, historical_buy, reported_zero_holdings, close_floor_restatement, instrument,
    price_denomination, no_order, simulation_declaration, account_initialization_exclusion, human_enablement,
    session_offsets,
):
    verified = [relationship_span]
    if alert is not None:
        # The native reminder has no field corresponding to the quoted purpose.
        verified.extend(((alert.span[0], alert.purpose_span[0]),
                         (alert.purpose_span[1], alert.span[1])))
    if buy_policy is not None:
        verified.extend((buy_policy.position_span, buy_policy.rule_span))
    if preamble is not None:
        verified.extend((preamble.activation_span, preamble.monitoring_span))
    if trading_rules is not None:
        verified.extend(trading_rules.spans)
    if signal_policy is not None:
        verified.extend(signal_policy.spans)
    if historical_buy_exclusion is not None:
        verified.append(historical_buy_exclusion.span)
    if historical_buy is not None:
        verified.append(historical_buy.span)
    if reported_zero_holdings is not None:
        verified.append(reported_zero_holdings.span)
    if close_floor_restatement is not None:
        verified.append(close_floor_restatement.span)
    if instrument is not None:
        verified.append(instrument.span)
    if price_denomination is not None:
        verified.append(price_denomination.span)
    if no_order is not None:
        verified.append(no_order.span)
    if simulation_declaration is not None:
        verified.append(simulation_declaration.span)
    if account_initialization_exclusion is not None:
        verified.append(account_initialization_exclusion.span)
    if human_enablement is not None:
        verified.append(human_enablement.span)
    if session_offsets is not None:
        verified.append(session_offsets.span)
    cursor = 0
    unresolved = []
    for start, end in sorted(verified):
        if cursor < start:
            unresolved.append((cursor, start))
        cursor = end
    if cursor < source_length:
        unresolved.append((cursor, source_length))
    return tuple(unresolved)


def _relationship_values(condition):
    """Keep native conditions and the RSI citation. Price source labels are unproven."""
    if condition["type"] == "DAILY_PRICE_COMPARE":
        condition["reference"].pop("source", None)
    elif condition["type"] in {"ALL", "ANY"}:
        for child in condition["conditions"]:
            _relationship_values(child)
    return condition
