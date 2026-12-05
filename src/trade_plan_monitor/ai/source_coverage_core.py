"""Bounded whole-source analysis; callers separately prove full or inherited coverage."""

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Literal

from trade_plan_monitor.ai.ai_treatment_guards import binding_supported, trading_directive
from trade_plan_monitor.ai.daily_review import DailyMapping, semantic_values
from trade_plan_monitor.ai.source_august_13_position_update import (
    B_RETEST_STOCK_OBLIGATION_ID,
    august_13_report_fields,
    bound_august_13_b_retest_supplements,
)
from trade_plan_monitor.ai.source_boundaries import (
    partition_at,
    repeats_executable,
    source_partitions,
)
from trade_plan_monitor.ai.source_context import positive_context
from trade_plan_monitor.ai.source_control_models import SourceControlAnalysis
from trade_plan_monitor.ai.source_coverage_models import (
    COMPLETE_STATES,
    CoverageIssue,
    RulesVersion,
    SourceObligation,
)
from trade_plan_monitor.ai.source_first_buy_board import (
    first_buy_board_obligations,
    is_first_buy_board_path,
)
from trade_plan_monitor.ai.source_literal_sentences import (
    literal_sentences,
    simulated_plan_preamble,
)
from trade_plan_monitor.ai.source_native_support import native_support_issues
from trade_plan_monitor.ai.source_obligations import (
    MISSING,
    bounded_clauses,
    declarations,
    source_scope,
    value_at,
)
from trade_plan_monitor.ai.source_policy_text import declaration_text_supported
from trade_plan_monitor.ai.source_risk_control_models import SourceRiskControlAnalysis
from trade_plan_monitor.ai.source_risk_table_coverage import (
    RiskTableCoverage,
    validate_risk_table_coverage,
)
from trade_plan_monitor.ai.source_semantic_atoms import semantic_atoms
from trade_plan_monitor.ai.source_semantics import (
    declaration_relations,
    declared_paths,
    equal_declaration,
    relation_groups,
)
from trade_plan_monitor.ai.source_treatments import (
    buy_suspension_coverage,
    buy_suspension_obligation,
    buy_suspension_parts,
    deadline_supplement,
    missing_value_supplement,
    source_parts,
)
from trade_plan_monitor.ai.source_x02_buy_offline import (
    x02_buy_declaration_sentence,
    x02_buy_execution_sentence,
    x02_buy_reference_formula_field,
)
from trade_plan_monitor.ai.source_x02_risk_offline import (
    x02_ordinary_conflict_sentence,
    x02_risk_confirmation_sentence,
)
from trade_plan_monitor.ai.source_x02_sell_offline import x02_sell_sentence
from trade_plan_monitor.domain.daily_hash import canonical
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash
from trade_plan_monitor.domain.risk_scope import risk_identity


@dataclass(frozen=True, slots=True)
class SourceAnalysis:
    mapping: DailyMapping
    source_hash: str
    normalization_hash: str | None
    obligations: tuple[SourceObligation, ...]
    issues: tuple[CoverageIssue, ...]
    proven_paths: dict[str, frozenset[str]]
    authority_granted: Literal[False] = False
    rules_version: RulesVersion = "source-coverage-rules-v1"


def _integrity(draft, mapping, clauses):
    mapping = DailyMapping.model_validate(mapping.model_dump())
    if mapping.candidate_content_hash != daily_draft_content_sha256(draft):
        raise ValueError("mapping candidate content changed")
    if len(mapping.clauses) != len(clauses) or any(
        any(getattr(actual, key) != getattr(expected, key)
            for key in ("clause_id", "start", "end", "excerpt"))
        for actual, expected in zip(mapping.clauses, clauses, strict=True)
    ):
        raise ValueError("source clause differs from exact original source")
    return mapping


def _risk_parts(source, parts, controls):
    if not controls:
        return parts
    result = []
    for part in parts:
        cuts = {part.start, part.end}
        for row in controls:
            cuts.update(point for point in (row.start, row.end) if part.start < point < part.end)
        ordered = sorted(cuts)
        for start, end in zip(ordered, ordered[1:], strict=False):
            if source[start:end].strip(" 。；，,;、.!?！？\n\r\t"):
                result.append(replace(part, start=start, end=end, excerpt=source[start:end]))
    if len(result) > 4096 or any(count > 64 for count in Counter(
        row.clause_id for row in result).values()
    ):
        raise ValueError("SOURCE_COVERAGE_LIMIT_EXCEEDED")
    return tuple(result)


def _cross_control_conflicts(controls, risk_controls):
    ordinals = {}
    for registry in (controls, risk_controls):
        if registry is None:
            continue
        for row in registry.controls:
            excerpt = row.excerpt
            normalized = excerpt[2:-2] if excerpt.startswith("**") and excerpt.endswith("**") else (
                excerpt)
            match = re.match(r"operations\[(0|[1-9][0-9]?)\][ \t]*=", normalized)
            if match:
                ordinals.setdefault(int(match[1]), []).append(row.control_id)
    return {identity for identities in ordinals.values() if len(identities) > 1
            for identity in identities}


def analyze_source(draft, mapping, source, *, normalization=None, controls=None,
                   accept_ai_treatments: bool = False,
                   risk_controls: SourceRiskControlAnalysis | None = None,
                   risk_tables: RiskTableCoverage | None = None,
                   allow_buy_suspension_clarifications=True):
    """Classify every canonical span using server grammar, not AI background labels."""
    clauses = bounded_clauses(source)
    mapping = _integrity(draft, mapping, clauses)
    mapped_clauses = {c.clause_id: c for c in mapping.clauses} if accept_ai_treatments else {}
    bindings = {b.path: b for b in mapping.bindings} if accept_ai_treatments else {}
    source_hash = scope_hash(source)
    from trade_plan_monitor.ai.source_treatments import buy_suspension_replacement_proposal

    proposal = (buy_suspension_replacement_proposal(source)
                if draft.schema_version == 10 else None)
    if controls is not None:
        controls = SourceControlAnalysis.model_validate_json(controls.model_dump_json())
        if controls.source_hash != source_hash or controls.source_length != len(source) or any(
            source[row.start:row.end] != row.excerpt for row in controls.controls
        ):
            raise ValueError("source controls differ from the exact original source")
    if risk_controls is not None:
        risk_controls = SourceRiskControlAnalysis.model_validate_json(
            risk_controls.model_dump_json())
        if (risk_controls.source_hash != source_hash or risk_controls.source_length != len(source)
                or any(source[row.start:row.end] != row.excerpt for row in (
                    *risk_controls.controls, *risk_controls.unresolved))):
            raise ValueError("risk source controls differ from the exact original source")
    if risk_tables is not None:
        risk_tables = validate_risk_table_coverage(risk_tables, source)
    table_groups = (() if risk_tables is None else risk_tables.analysis.groups)
    table_by_control = {row.scope_control.control_id: row for row in table_groups}
    table_dependencies = ({} if risk_tables is None else {
        row.reference.group_id: row for row in risk_tables.references})
    all_risks = (*(() if risk_controls is None else risk_controls.controls),
                 *(row.scope_control for row in table_groups))
    if len(all_risks) > 64:
        raise ValueError("SOURCE_COVERAGE_LIMIT_EXCEEDED")
    control_conflicts = _cross_control_conflicts(controls, risk_controls)
    risk_counts = Counter(row.rule_id for row in all_risks)
    risk_conflicts = {row.control_id for row in all_risks if risk_counts[row.rule_id] > 1}
    control_conflicts.update(risk_conflicts)
    values = semantic_values(draft)
    payload = draft.executable_payload()
    metadata = draft.model_dump(mode="json")
    preamble = simulated_plan_preamble(
        source, buy_reference_formula=x02_buy_reference_formula_field(draft, source, source_hash),
    ) if draft.schema_version == 5 else ()
    buy_declaration = x02_buy_declaration_sentence(draft, source, source_hash)
    ordinary_conflict = x02_ordinary_conflict_sentence(draft, source, source_hash)
    include_report_forms = draft.schema_version == 10
    sentences = (*literal_sentences(source, include_report_forms=include_report_forms), *preamble,
                 *x02_sell_sentence(draft, source, source_hash),
                 *buy_declaration, *x02_buy_execution_sentence(draft, source, source_hash),
                 *x02_risk_confirmation_sentence(draft, source, source_hash), *ordinary_conflict)
    parsed = declarations(source)
    report_fields = august_13_report_fields(source) if draft.schema_version == 10 else ()
    sentences = (*sentences, *report_fields)
    human_sides = {}
    for declaration in parsed:
        if declaration.path.endswith(".side"):
            supplement = missing_value_supplement(declaration, draft, mapping)
            if supplement is not None:
                human_sides[declaration.path] = supplement.value
    partitions = source_partitions(source)
    groups = relation_groups(parsed, source_hash)
    proven_paths = {}
    obligations, issues = [], []
    accepted_proposals = set()
    parts = _risk_parts(source, buy_suspension_parts(source, source_parts(source, clauses)),
                        (*all_risks, *preamble, *report_fields, *ordinary_conflict, *buy_declaration))
    base_counts = Counter(row.clause_id for row in parts)
    expanded_counts = Counter()
    atom_cache, total_expanded = {}, 0
    normalization_hash = None
    if control_conflicts:
        issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
            message=("Independent source risk controls repeat the same predecessor target."
                     if risk_conflicts else
                     "Independent source control registries repeat an operation ordinal.")))
    if risk_tables is not None:
        issues.extend(risk_tables.issues)
    if normalization is not None:
        from trade_plan_monitor.ai.source_normalization import validate_policy_preservation

        try:
            validate_policy_preservation(normalization, draft, source)
        except (ValueError, TypeError, RecursionError):
            issues.append(CoverageIssue(code="SOURCE_NORMALIZATION_LOSS",
                message="The original candidate or complete normalization trace is unproven."))
        else:
            normalization_hash = normalization.evidence_hash
    for clause in parts:
        if proposal is not None and not clause.excluded and not clause.limited and any(
            start <= clause.start < clause.end <= end
            for start, end in ((proposal["start"], proposal["end"]), proposal["start_span"])
        ):
            valid = (partition_at(partitions, clause.start) != "B"
                     and any(r.side == "BUY" and r.status == "ENABLED"
                             for r in draft.ordinary_rules)
                     and (proposal["retire_predecessor_guard"]
                          or draft.buy_suspension is not None))
            obligations.append(SourceObligation.build(source_hash=source_hash,
                clause_id=clause.clause_id, start=clause.start, end=clause.end,
                excerpt=clause.excerpt, kind="RELATION", scope="BUY",
                state="MAPPED" if valid else "CONFLICT", paths=(),
                semantics_json=canonical(dict(treatment="BUY_SUSPENSION_REPLACEMENT_PROPOSAL",
                                              proposal=proposal))))
            if not valid:
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    start=clause.start, end=clause.end,
                    message="A replacement proposal requires explicit new BUY and guard scope."))
            continue
        suspension = buy_suspension_obligation(clause, source_hash)
        if suspension is not None and not clause.excluded and not clause.limited:
            code, supplements = buy_suspension_coverage(suspension, draft, mapping, parsed,
                allow_clarifications=allow_buy_suspension_clarifications,
                include_v2=accept_ai_treatments)
            if partition_at(partitions, clause.start) == "B":
                code = "SOURCE_RELATION_MISMATCH"
            if code is not None:
                issues.append(CoverageIssue(code=code, path="buy_suspension",
                    start=clause.start, end=clause.end,
                    message="The complete persistent BUY obligation needs its exact guard, "
                            "explicit period/start and source-bound human clarification."))
            else:
                paths = tuple(p for p in values if p.startswith("buy_suspension."))
                suspension = suspension.model_copy(update={
                    "state": "MAPPED_WITH_REGISTERED_SUPPLEMENT" if supplements else "MAPPED",
                    "paths": paths,
                })
                for path in paths:
                    proven_paths.setdefault(path, set()).add(clause.clause_id)
            obligations.append(suspension)
            continue
        control = None if controls is None else next((row for row in controls.controls
            if row.start <= clause.start < clause.end <= row.end), None)
        risk_control = next((row for row in all_risks
            if row.start <= clause.start < clause.end <= row.end), None)
        frame = None if risk_tables is None else next((row for row in risk_tables.framing
            if row.start <= clause.start < clause.end <= row.end), None)
        declaration = next((d for d in parsed
                            if d.start <= clause.start < clause.end <= d.end), None)
        sentence = next((row for row in sentences
                         if row.start <= clause.start < clause.end <= row.end), None)
        mapped = mapped_clauses.get(clause.clause_id)
        path, group, meaning, relations = (), None, None, ()
        deadline = deadline_supplement(clause.excerpt, draft, mapping)
        if clause.excluded or clause.limited:
            kind, scope = ("UNKNOWN", "UNKNOWN") if clause.limited else ("SCOPE_EXCLUSION", "PLAN")
            state = "UNRESOLVED" if clause.limited else "SCOPE_EXCLUDED"
            meaning = canonical(dict(treatment="FUNDAMENTALS_REVIEWED_AT_PLAN_GENERATION"))
            if clause.limited:
                issues.append(CoverageIssue(code="SOURCE_COVERAGE_LIMIT_EXCEEDED",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="Complete source partition exceeds the bounded obligation contract."))
        elif control is not None:
            kind, scope, state = "PREDICATE", control.scope, "MAPPED"
            group = control.control_id
            meaning = canonical(dict(treatment="REGISTERED_SOURCE_CONTROL",
                                     source_control=control.model_dump(mode="json")))
            if control.control_id in control_conflicts:
                state = "CONFLICT"
            if partition_at(partitions, clause.start) == "B":
                state = "CONFLICT"
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="A new background control cannot authorize executable policy."))
        elif risk_control is not None:
            kind, scope, state = "PREDICATE", "RISK", "MAPPED"
            group = risk_control.control_id
            meaning = canonical(dict(treatment="REGISTERED_SOURCE_RISK_CONTROL",
                                     source_risk_control=risk_control.model_dump(mode="json")))
            if (risk_control.control_id in control_conflicts
                    or partition_at(partitions, clause.start) == "B"):
                state = "CONFLICT"
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="A conflicting or background risk control cannot supply policy."))
            if risk_control.action == "MODIFY":
                index = next((index for index, branch in enumerate(draft.risk_branches)
                              if risk_identity(branch) == risk_control.rule_id), None)
                actual = (None if index is None else
                          draft.risk_branches[index].model_dump(mode="json"))
                if canonical(actual) != canonical(risk_control.after.model_dump(mode="json")):
                    state = "CONFLICT"
                    issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                        path="risk_branches", start=clause.start, end=clause.end,
                        message="The full proposed risk branch differs from the exact control."))
                elif state == "MAPPED":
                    prefix = f"risk_branches[{index}].holding_scope."
                    path = tuple(own for own in values if own.startswith(prefix))
                    for proven in path:
                        proven_paths.setdefault(proven, set()).add(clause.clause_id)
        elif frame is not None:
            kind, scope, state = "CONTEXT", "PLAN", "CONTEXT_VERIFIED"
            meaning = canonical(dict(treatment="REGISTERED_RISK_TABLE_SYNTAX",
                                     framing=frame.model_dump(mode="json")))
        elif declaration is not None:
            actual = values.get(declaration.path, MISSING)
            if actual is MISSING:
                actual = value_at(payload, declaration.path)
            identity = declaration.path in {"plan_id", "version", "name"} or (
                declaration.path.startswith("metadata.")
            )
            if identity:
                actual = value_at(metadata, declaration.path)
            if identity:
                literal = declaration.path + " = " + canonical(declaration.value)
                matched = bool(positive_context(literal, metadata=metadata,
                                                include_report_forms=include_report_forms))
            else:
                matched = equal_declaration(declaration, values, payload)
            supplement = None if identity else missing_value_supplement(declaration, draft, mapping)
            matched = matched or supplement is not None
            treatment_declaration = (replace(declaration, value=supplement.value)
                                     if supplement is not None else declaration)
            text_supported = identity or declaration_text_supported(treatment_declaration, values)
            own, relations = declaration_relations(declaration, groups)
            kind = "CONTEXT" if identity else "RELATION" if own else "PREDICATE"
            scope = source_scope(declaration.path, payload, parsed, human_sides, values)
            state = ("CONTEXT_VERIFIED" if identity else "MAPPED") if matched else "CONFLICT"
            if supplement is not None:
                state = "MAPPED_WITH_REGISTERED_SUPPLEMENT"
            ai_binding = (mapped is not None and matched and not text_supported
                          and supplement is None and binding_supported(
                              mapped, bindings, values, declared_paths(declaration, values),
                              source_excerpt=source[declaration.start:declaration.end]))
            if not text_supported and not ai_binding:
                state = "UNRESOLVED" if matched else "CONFLICT"
                scope = "UNKNOWN"
                issues.append(CoverageIssue(code="SOURCE_CONTEXT_UNVERIFIED",
                    path=declaration.path, start=clause.start, end=clause.end,
                    message="Policy prose has no complete registered executable meaning."))
            in_background = partition_at(partitions, clause.start) == "B" and not identity
            partition_conflict = in_background and not repeats_executable(
                declaration, parsed, partitions)
            if partition_conflict:
                state = "CONFLICT"
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    path=declaration.path, start=clause.start, end=clause.end,
                    message="A new policy in background cannot supply executable A authority."))
            path, group = (declaration.path,), own or declaration.group_id
            meaning = canonical(dict(path=declaration.path, value=declaration.value))
            if isinstance(declaration.value, (dict, list)) and declaration.value:
                meaning = canonical(dict(path=declaration.path,
                    treatment="COMPLETE_JSON_DECLARATION", source_start=declaration.start,
                    source_end=declaration.end, container_hash=declaration.group_id))
            if supplement is not None:
                meaning = canonical(dict(path=declaration.path, value=declaration.value,
                    supplement=supplement.model_dump(mode="json")))
            if ai_binding and not partition_conflict:
                meaning = canonical(dict(path=declaration.path, treatment="AI_ACCEPTED_BINDING",
                                         reason=mapped.reason))
            if (matched and (text_supported or ai_binding)
                    and not identity and not partition_conflict):
                for proven in declared_paths(declaration, values):
                    proven_paths.setdefault(proven, set()).add(clause.clause_id)
            if not matched:
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    path=declaration.path, start=clause.start, end=clause.end,
                    message="The complete source declaration differs from the candidate."))
        elif sentence is not None and sentence.constraint is not None:
            kind, scope, state = "RELATION", sentence.scope, "UNRESOLVED"
            group, relations = sentence.group_id, (sentence.group_id,)
            meaning = sentence.constraint.semantics_json
            issues.append(CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
                path="source." + clause.clause_id, start=clause.start, end=clause.end,
                message=sentence.constraint.reason))
        elif sentence is not None:
            matched = sentence.matched(payload, metadata)
            context = sentence.context is not None
            scope = sentence.scope
            kind = "RELATION" if sentence.workflow else (
                "CONTEXT" if context else "PREDICATE"
            )
            path = sentence.paths_at(clause.start, clause.end)
            group = sentence.group_id
            relations = () if context else (group,)
            state = ("CONTEXT_VERIFIED" if context else "MAPPED") if matched else "CONFLICT"
            if not context and partition_at(partitions, clause.start) == "B":
                state = "CONFLICT"
            treatment = sentence.workflow or sentence.context or "COMPLETE_LITERAL_SENTENCE"
            meaning = canonical(dict(treatment=treatment,
                                     expected=sentence.expected, group_id=group,
                                     collection_sizes=sentence.collection_sizes))
            if state == "MAPPED":
                for proven in path:
                    proven_paths.setdefault(proven, set()).add(clause.clause_id)
            if state == "CONFLICT":
                issues.append(CoverageIssue(code="SOURCE_RELATION_MISMATCH",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="The complete literal sentence differs from the candidate policy."))
        elif deadline is not None and partition_at(partitions, clause.start) == "A":
            kind, state = "PREDICATE", "MAPPED_WITH_REGISTERED_SUPPLEMENT"
            scope = source_scope(deadline.path, payload, parsed, human_sides, values)
            path = (deadline.path,)
            meaning = canonical(dict(treatment="REGISTERED_DEADLINE_CONVERSION",
                supplement=deadline.model_dump(mode="json")))
        else:
            treatment = positive_context(clause.excerpt, metadata=metadata,
                                         include_report_forms=include_report_forms)
            kind, scope = ("CONTEXT", "PLAN") if treatment else ("UNKNOWN", "UNKNOWN")
            state = "CONTEXT_VERIFIED" if treatment else "UNRESOLVED"
            meaning = None if treatment is None else canonical(dict(treatment=treatment))
            if (not treatment and mapped is not None and mapped.disposition == "CONTEXT"
                    and mapped.semantic_role in {"HISTORICAL", "ACCOUNT", "COMMENTARY"}
                    and not mapped.paths and mapped.reason and mapped.reason.strip()
                    and not trading_directive(mapped.excerpt)):
                kind, scope, state = "CONTEXT", "PLAN", "CONTEXT_VERIFIED"
                meaning = canonical(dict(treatment="AI_ACCEPTED_CONTEXT",
                                         role=mapped.semantic_role, reason=mapped.reason))
            elif (not treatment and mapped is not None and clause.excerpt == mapped.excerpt
                  and partition_at(partitions, clause.start) != "B"
                  and binding_supported(mapped, bindings, values, mapped.paths,
                                        source_excerpt=clause.excerpt, quantification=True)):
                path = mapped.paths
                scopes = {source_scope(p, payload, parsed, human_sides, values) for p in path}
                scope = scopes.pop() if len(scopes) == 1 else "UNKNOWN"
                kind, state = "PREDICATE", "MAPPED"
                meaning = canonical(dict(treatment="AI_PROPOSED_QUANTIFICATION",
                                         reason=mapped.reason))
                accepted_proposals.update((p, mapped.clause_id) for p in path)
            elif not treatment:
                issues.append(CoverageIssue(code="SOURCE_CONTEXT_UNVERIFIED",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="This source span has no proven complete policy or context treatment."))
        if meaning is not None and len(meaning) > 8192 or len(relations) > 64:
            kind, scope, state, meaning, relations = "UNKNOWN", "UNKNOWN", "UNRESOLVED", None, ()
            issues.append(CoverageIssue(code="SOURCE_COVERAGE_LIMIT_EXCEEDED",
                path="source." + clause.clause_id, start=clause.start, end=clause.end,
                message="The complete source meaning exceeds the bounded evidence contract."))
        obligations.append(SourceObligation.build(source_hash=source_hash,
            clause_id=clause.clause_id, start=clause.start, end=clause.end,
            excerpt=source[clause.start:clause.end], kind=kind, scope=scope, state=state,
            semantics_json=meaning, group_id=group, relation_ids=relations, paths=path))

        table_group = (None if risk_control is None else
                       table_by_control.get(risk_control.control_id))
        if table_group is not None:
            dependency = table_dependencies.get(table_group.group_id)
            relation_state = "MAPPED" if dependency is not None else "UNRESOLVED"
            if (risk_control.control_id in control_conflicts
                    or partition_at(partitions, clause.start) == "B"):
                relation_state = "CONFLICT"
            relation_meaning = canonical(dict(treatment="REGISTERED_STRUCTURAL_RECOVERY_REFERENCE",
                structural_reference=table_group.structural_reference.model_dump(mode="json"),
                price_dependency=(None if dependency is None else
                                  dependency.model_dump(mode="json"))))
            if len(relation_meaning) > 8192:
                relation_meaning, relation_state = None, "UNRESOLVED"
                issues.append(CoverageIssue(code="SOURCE_COVERAGE_LIMIT_EXCEEDED",
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="The complete structural relationship exceeds its evidence bound."))
            if (base_counts[clause.clause_id] + expanded_counts[clause.clause_id] + 1 > 64
                    or len(parts) + total_expanded + 1 > 4096):
                raise ValueError("SOURCE_COVERAGE_LIMIT_EXCEEDED")
            obligations.append(SourceObligation.build(source_hash=source_hash,
                clause_id=clause.clause_id, start=clause.start, end=clause.end,
                excerpt=clause.excerpt,
                kind="RELATION", scope="RISK", state=relation_state, paths=(),
                semantics_json=relation_meaning, group_id=table_group.group_id,
                relation_ids=(risk_control.control_id,)))
            expanded_counts[clause.clause_id] += 1
            total_expanded += 1

        if (control is None and risk_control is None and frame is None
                and declaration is not None and kind == "PREDICATE"
                and isinstance(declaration.value, (dict, list)) and declaration.value):
            try:
                if declaration.group_id not in atom_cache:
                    atom_cache[declaration.group_id] = "SOURCE_COVERAGE_UNSUPPORTED"
                    atom_cache[declaration.group_id] = semantic_atoms(source, declaration)
                atoms = atom_cache[declaration.group_id]
                if isinstance(atoms, str):
                    raise ValueError(atoms)
                atoms = tuple(atom for atom in atoms if atom.start < clause.end
                              and atom.end > clause.start)
                if (base_counts[clause.clause_id] + expanded_counts[clause.clause_id]
                        + len(atoms) > 64 or len(parts) + total_expanded + len(atoms) > 4096):
                    raise ValueError("SOURCE_COVERAGE_LIMIT_EXCEEDED")
                expanded = []
                for atom in atoms:
                    begin, end = max(atom.start, clause.start), min(atom.end, clause.end)
                    atom_text_supported = atom.kind == "RELATION" or declaration_text_supported(
                        replace(declaration, path=atom.path, value=atom.value), values)
                    expanded.append(SourceObligation.build(source_hash=source_hash,
                        clause_id=clause.clause_id, start=begin, end=end,
                        excerpt=source[begin:end], kind=atom.kind,
                        scope=(source_scope(atom.path, payload, parsed, human_sides, values)
                               if atom_text_supported else "UNKNOWN"), state=state,
                        semantics_json=canonical(dict(path=atom.path, value=atom.value)),
                        group_id=atom.group_id, relation_ids=atom.relation_ids,
                        paths=(atom.path,)))
            except (ValueError, TypeError, RecursionError) as error:
                code = ("SOURCE_COVERAGE_LIMIT_EXCEEDED" if
                        str(error) == "SOURCE_COVERAGE_LIMIT_EXCEEDED"
                        else "SOURCE_COVERAGE_UNSUPPORTED")
                atom_cache[declaration.group_id] = code
                issues.append(CoverageIssue(code=code,
                    path="source." + clause.clause_id, start=clause.start, end=clause.end,
                    message="The complete native source graph is unproven within its contract."))
            else:
                obligations.extend(expanded)
                expanded_counts[clause.clause_id] += len(expanded)
                total_expanded += len(expanded)

    if allow_buy_suspension_clarifications:
        retest_supplements = bound_august_13_b_retest_supplements(draft, source, mapping)
        if retest_supplements:
            issues = _apply_august_13_b_retest(obligations, issues, retest_supplements)
        pending_approvals = {path for path in values if is_first_buy_board_path(path)}
        for supplement in mapping.supplements:
            if not is_first_buy_board_path(supplement.path) or not any(
                binding.path == supplement.path and binding.origin == "HUMAN_SUPPLEMENT"
                and not binding.clause_ids and binding.supplement_id == supplement.supplement_id
                and binding.value == supplement.value for binding in mapping.bindings
            ):
                continue
            confirmed = first_buy_board_obligations(draft, source, obligations, supplement)
            if not confirmed:
                continue
            ids = {row.obligation_id for row in confirmed}
            spans = {("source." + row.clause_id, row.start, row.end) for row in confirmed}
            obligations = [
                row.model_copy(update={
                    "state": "MAPPED_WITH_REGISTERED_SUPPLEMENT", "paths": (supplement.path,),
                }) if row.obligation_id in ids else row for row in obligations
            ]
            issues = [issue for issue in issues if not (
                issue.code == "SOURCE_COVERAGE_REQUIRED"
                and (issue.path, issue.start, issue.end) in spans
            )]
            pending_approvals.discard(supplement.path)
        for path in sorted(pending_approvals):
            issues.append(CoverageIssue(
                code="SOURCE_COVERAGE_REQUIRED", path=path,
                message="Dated first-buy board gate requires approval of the exact source and route.",
            ))
    for binding in mapping.bindings:
        if binding.origin == "AI_PROPOSED":
            if not accept_ai_treatments:
                issues.append(CoverageIssue.proposal_requires_v2(binding.path))
            elif not all((binding.path, c) in accepted_proposals for c in binding.clause_ids):
                issues.append(CoverageIssue(code="SOURCE_COVERAGE_REQUIRED", path=binding.path,
                    message="Every proposal citation requires a verified quantification clause."))
    native_issues = native_support_issues(payload, source, parsed)
    issues.extend(native_issues)
    if native_issues:
        obligations = [row.model_copy(update={"state": "UNSUPPORTED"}) if (
            row.state in COMPLETE_STATES and any(
                path == issue.path or issue.path.startswith(path + ".")
                or path.startswith(issue.path + ".")
                for path in row.paths for issue in native_issues
            )
        ) else row for row in obligations]
    rules_version: RulesVersion = (
        "source-coverage-rules-v2" if accept_ai_treatments else "source-coverage-rules-v1"
    )
    if accept_ai_treatments:
        obligations = [SourceObligation.build(
            **row.model_dump(exclude={"obligation_id", "rules_version"}),
            rules_version=rules_version,
        ) for row in obligations]
    return SourceAnalysis(mapping=mapping, source_hash=source_hash, rules_version=rules_version,
        normalization_hash=normalization_hash, obligations=tuple(obligations), issues=tuple(issues),
        proven_paths={path: frozenset(ids) for path, ids in proven_paths.items()})


def _apply_august_13_b_retest(obligations, issues, supplements):
    for index, original in enumerate(obligations):
        if (original.obligation_id != B_RETEST_STOCK_OBLIGATION_ID
                or original.state != "UNRESOLVED" or original.paths):
            continue
        obligations[index] = SourceObligation.build(
            source_hash=original.source_hash, clause_id=original.clause_id,
            start=original.start, end=original.end, excerpt=original.excerpt,
            kind="PREDICATE", scope="BUY", state="MAPPED_WITH_REGISTERED_SUPPLEMENT",
            paths=tuple(row.path for row in supplements),
            semantics_json=canonical({
                "treatment": "REGISTERED_AUGUST_13_B_RETEST_STOCK",
                "original_obligation_id": original.obligation_id,
                "rule_id": "yuegui-0813-first-buy",
                "all": {
                    "episode_low_fen_gte": 2075,
                    "confirmation": {"any": ["LOWER_WICK_GTE_0.50", "STABILIZATION_BULLISH"]},
                    "confirmation_volume_ratio_lte": "0.80",
                    "volume_baseline": "PRIOR_FIVE_TRADING_SESSIONS_SAME_FIVE_MINUTE_SLOT",
                },
            }),
        )
        return [issue for issue in issues
                if (issue.code, issue.path, issue.start, issue.end)
                != ("SOURCE_CONTEXT_UNVERIFIED", "source." + original.clause_id,
                    original.start, original.end)]
    return issues
