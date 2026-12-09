"""Offline source correspondence for the retained X02 ordinary technical risk."""

import re
from dataclasses import dataclass, field
from typing import Literal

from trade_plan_monitor.ai.source_literal_sentences import LiteralSentence
from trade_plan_monitor.ai.source_x02_sell_offline import _SOURCE_SHA256, _read_x02_rule_source
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_models import DailyZone
from trade_plan_monitor.domain.plan_hash import unified_plan_content_sha256
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

_RISK_SPAN = (1432, 1977)
_RISK_PRIORITY_SPAN = (1978, 2031)
_ORDINARY_CONFLICT_SPAN = (2032, 2071)
_ORDINARY_CONFLICT = re.compile(r"ordinary BUY/SELL conflict blocks both\.")
_YUAN = r"[0-9]+(?:\.[0-9]{1,2})?"
_RISK = re.compile(
    rf"(?P<levels>(?P<low_buy_clause>Low-buy zone is(?P<buy_low>{_YUAN}) "
    rf"to(?P<buy_high>{_YUAN}) inclusive,) "
    rf"(?P<pressure_clause>pressure is(?P<pressure_low>{_YUAN}) "
    rf"to(?P<pressure_high>{_YUAN}) inclusive,) "
    rf"and the risk line is(?P<risk>{_YUAN})\.) "
    r"(?P<close_pair>A separate ordinary technical-risk branch requires a first official "
    r"close <(?P=risk) followed by the next exchange-session official close also<(?P=risk)\.) "
    r"(?P<exit>Only after both, "
    r"(?P<exit_session>exit all CORE and TACTICAL in the following exchange session,) "
    r"(?P<retained_targets>retained targets (?P<core>[0-9]+)/(?P<tactical>[0-9]+)\.)) "
    r"(?P<suspension>(?P<suspension_antecedent>If the stock is suspended between confirmations,) "
    r"(?P<resumption_clause>continue with its first official close after resumption;) "
    r"(?P<no_restart>do not restart the adjacentpair\.)) "
    r"(?P<exclusions>There is no severe one-close risk branch and no alert rule\.)"
)


@dataclass(frozen=True, slots=True)
class X02RiskOfflineSourceEvidence:
    """Matched risk declarations, with only the native earliest-session boundary supported."""

    source_sha256: str
    candidate_content_hash: str
    schema_version: Literal[5]
    execution_version: Literal["condition-plan-v1"]
    branch_path: str
    low_buy_path: str
    pressure_path: str
    declared_risk_line_path: str
    effective_risk_line_path: str
    effective_risk_comparison_path: str
    source_span: tuple[int, int]
    levels_span: tuple[int, int]
    close_pair_span: tuple[int, int]
    exit_span: tuple[int, int]
    suspension_span: tuple[int, int]
    exclusions_span: tuple[int, int]
    unverified_source_spans: tuple[tuple[int, int], ...]
    execution_timing: Literal["EARLIEST_FOLLOWING_EXCHANGE_SESSION"] = field(
        default="EARLIEST_FOLLOWING_EXCHANGE_SESSION", init=False,
    )
    # The native engine can still offer an unfilled risk exit after its earliest date.
    open_checks: tuple[Literal["LATER_RISK_ELIGIBILITY"]] = field(
        default=("LATER_RISK_ELIGIBILITY",), init=False,
    )
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _fen(value: str) -> int:
    yuan, _, cents = value.partition(".")
    return int(yuan) * 100 + int(cents.ljust(2, "0"))


def _matches_zone(zone: DailyZone | None, low: str, high: str) -> bool:
    return (zone is not None and zone.include_low and zone.include_high
            and zone.low_fen == _fen(low) and zone.high_fen == _fen(high))


def x02_risk_scope_binding_matches(source_hash, binding, owners, clauses) -> bool:
    if source_hash != _SOURCE_SHA256 or binding.path != "risk_branches[0].scope_evidence":
        return True
    ordered = tuple(row.clause_id for row in sorted(clauses, key=lambda row: row.start)
                    if row.clause_id in owners)
    return (len(ordered) == 3 and binding.origin == "SOURCE" and binding.unit == "TEXT"
            and binding.clause_ids == ordered)


def analyze_x02_risk_source_offline(
    plan: UnifiedTradePlan, source_bytes: bytes, *, source_sha256: str,
) -> X02RiskOfflineSourceEvidence:
    """Compare X02-RS01 through X02-RS05 with the native Schema5 risk settings."""
    candidate, source, declared = _read_x02_rule_source(
        plan, source_bytes, source_sha256=source_sha256,
        side="RISK", span=_RISK_SPAN, pattern=_RISK,
    )
    levels = candidate.levels
    risk_line = _fen(declared["risk"])
    if (
        levels is None
        or not _matches_zone(levels.low_buy, declared["buy_low"], declared["buy_high"])
        or not _matches_zone(levels.pressure, declared["pressure_low"], declared["pressure_high"])
        or levels.risk_line_fen != risk_line
        or levels.risk_comparison not in (None, "LT")
    ):
        raise ValueError("candidate differs from the retained X02 RISK levels declaration")
    if len(candidate.risk_branches) != 1 or candidate.alert_rules:
        raise ValueError("the retained X02 RISK requires one ordinary branch and no alert")
    branch, = candidate.risk_branches
    if (
        branch.kind != "ORDINARY_TECHNICAL"
        or branch.evidence_mode != "TWO_OFFICIAL_CLOSES"
        or branch.condition is not None
        or branch.suspension_confirmation_policy != "RESUME_FIRST_CLOSE"
        or not branch.involves_core
        or branch.holding_scope is not None
        or branch.target_core_qty != int(declared["core"])
        or branch.target_tactical_qty != int(declared["tactical"])
    ):
        raise ValueError("candidate differs from the retained X02 RISK pair or liquidation scope")

    branch_path = "risk_branches[0]"
    if branch.risk_line_fen is not None:
        effective, owner = branch, branch_path
    else:
        effective, owner = levels, "levels"
    if effective.risk_line_fen != risk_line or effective.risk_comparison != "LT":
        raise ValueError("candidate differs from the retained X02 RISK effective strict cutoff")

    start, end = _RISK_SPAN

    def span(name):
        left, right = declared.span(name)
        return start + left, start + right

    return X02RiskOfflineSourceEvidence(
        source_sha256=source_sha256,
        candidate_content_hash=unified_plan_content_sha256(candidate),
        schema_version=candidate.schema_version,
        execution_version=candidate.execution_version,
        branch_path=branch_path,
        low_buy_path="levels.low_buy",
        pressure_path="levels.pressure",
        declared_risk_line_path="levels.risk_line_fen",
        effective_risk_line_path=f"{owner}.risk_line_fen",
        effective_risk_comparison_path=f"{owner}.risk_comparison",
        source_span=_RISK_SPAN,
        levels_span=span("levels"),
        close_pair_span=span("close_pair"),
        exit_span=span("exit"),
        suspension_span=span("suspension"),
        exclusions_span=span("exclusions"),
        unverified_source_spans=((0, start), (end, len(source))),
    )


def x02_risk_confirmation_sentence(draft, source, source_hash) -> tuple[LiteralSentence, ...]:
    """Prove the retained X02 levels, double-close risk, and plan risk priority."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    plan = draft.to_executable()
    if plan is None:
        return ()
    try:
        proof = analyze_x02_risk_source_offline(plan, source.encode("utf-8"),
                                               source_sha256=source_hash)
    except (TypeError, ValueError):
        return ()

    declared = _RISK.fullmatch(source, *proof.source_span)
    assert declared is not None  # The offline check above matched these exact bytes.
    zones = []
    for capture, path, zone in (
        ("low_buy_clause", proof.low_buy_path, plan.levels.low_buy),
        ("pressure_clause", proof.pressure_path, plan.levels.pressure),
    ):
        left, right = declared.span(capture)
        fields = tuple((f"{path}.{leaf}", value) for leaf, value in zone.model_dump().items())
        group = daily_hash("source-literal-sentence-v1", dict(
            source_hash=source_hash, start=left, end=right, expected=fields,
            context=None, collection_sizes=[],
        ))
        zones.append(LiteralSentence(
            left, right, group, "PLAN", fields, tuple((leaf, left, right) for leaf, _ in fields),
        ))

    start = source.index("and the risk line is", *proof.levels_span)
    end = proof.exit_span[0] + len("Only after both,")
    evidence_mode = (f"{proof.branch_path}.evidence_mode", "TWO_OFFICIAL_CLOSES")
    scope_text = source[slice(*proof.exit_span)]
    scope_path = f"{proof.branch_path}.scope_evidence"
    scope_fields = ()
    scope_atoms = ()
    if plan.risk_branches[0].scope_evidence == scope_text:
        scope_fields = ((scope_path, scope_text),)
        # The exact exit text crosses the confirmation, session, and retained-target fragments.
        scope_atoms = ((scope_path, *proof.exit_span),)
    pair_fields = (
        (proof.effective_risk_comparison_path, "LT"),
        (f"{proof.branch_path}.kind", "ORDINARY_TECHNICAL"),
        evidence_mode,
    )
    expected = ((proof.declared_risk_line_path, plan.levels.risk_line_fen), *pair_fields, *scope_fields)
    atoms = ((proof.declared_risk_line_path, start, proof.levels_span[1]),
             *((path, *proof.close_pair_span) for path, _ in pair_fields), *scope_atoms)
    workflow = "RETAINED_X02_RISK_DOUBLE_CLOSE"
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=start, end=end, expected=expected,
        context=None, collection_sizes=[], workflow=workflow,
    ))
    confirmation = LiteralSentence(start, end, group_id, "RISK", expected, atoms, workflow=workflow)

    targets = (
        (f"{proof.branch_path}.target_core_qty", int(declared["core"])),
        (f"{proof.branch_path}.target_tactical_qty", int(declared["tactical"])),
    )
    left, right = declared.span("exit_session")
    core_scope = f"{proof.branch_path}.involves_core"
    expected = (evidence_mode, (core_scope, True), *targets, *scope_fields)
    workflow = proof.execution_timing
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[], workflow=workflow,
    ))
    exit_session = LiteralSentence(
        left, right, group_id, "RISK", expected, ((core_scope, left, right), *scope_atoms), workflow=workflow,
    )

    left, targets_end = declared.span("retained_targets")
    right = declared.end("suspension_antecedent")
    # The partition joins the targets with the verified suspension antecedent.
    expected = (*targets, *scope_fields)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    retained_targets = LiteralSentence(
        left, right, group_id, "RISK", expected,
        (*((path, left, targets_end) for path, _ in targets), *scope_atoms),
    )

    left, right = declared.span("resumption_clause")
    policy = f"{proof.branch_path}.suspension_confirmation_policy"
    expected = ((policy, "RESUME_FIRST_CLOSE"),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    resumption = LiteralSentence(left, right, group_id, "RISK", expected, ((policy, left, right),))

    left = declared.start("no_restart")
    exclusions_start, right = proof.exclusions_span
    expected = (
        (policy, "RESUME_FIRST_CLOSE"),
        (f"{proof.branch_path}.kind", "ORDINARY_TECHNICAL"),
        ("alert_rules", []),
    )
    sizes = (("risk_branches", 1),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=sizes,
    ))
    # The existing confirmation clauses own the policy and branch kind.
    exclusions = LiteralSentence(
        left, right, group_id, "RISK", expected, (("alert_rules", exclusions_start, right),),
        collection_sizes=sizes,
    )
    sentences = (*zones, confirmation, exit_session, retained_targets, resumption, exclusions)

    left, right = _RISK_PRIORITY_SPAN
    if source[left:right] != "A severe risk would have priority over ordinary risk;":
        return sentences
    field = "execution_policy.risk_priority"
    expected = ((field, "SEVERE_THEN_ORDINARY"),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    priority = LiteralSentence(left, right, group_id, "PLAN", expected, ((field, left, right),))
    return (*sentences, priority)


def x02_ordinary_conflict_sentence(draft, source, source_hash) -> tuple[LiteralSentence, ...]:
    """Prove the conflict rule before the unresolved account context."""
    if type(draft) is not UnifiedPlanDraft or source_hash != _SOURCE_SHA256:
        return ()
    plan = draft.to_executable()
    if plan is None:
        return ()
    try:
        _read_x02_rule_source(
            plan, source.encode("utf-8"), source_sha256=source_hash, side="RISK",
            span=_ORDINARY_CONFLICT_SPAN, pattern=_ORDINARY_CONFLICT,
        )
    except (TypeError, ValueError):
        return ()

    left, right = _ORDINARY_CONFLICT_SPAN
    field = "execution_policy.ordinary_conflict"
    expected = ((field, "BLOCK_BOTH"),)
    group_id = daily_hash("source-literal-sentence-v1", dict(
        source_hash=source_hash, start=left, end=right, expected=expected,
        context=None, collection_sizes=[],
    ))
    return (LiteralSentence(left, right, group_id, "PLAN", expected, ((field, left, right),)),)
