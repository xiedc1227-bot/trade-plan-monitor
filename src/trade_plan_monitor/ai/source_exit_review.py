"""Review stated holdings and liquidation independently of the proposed policy."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_close_plan import close_plan_proof, declared_position
from trade_plan_monitor.ai.source_resolution import explicit_sale_of_all

_RISK_OWNER = re.compile(
    r"risk_branches\[([0-9]{1,2})\]\.(?:scope_evidence|target_core_qty|target_tactical_qty|"
    r"involves_core|execution_window)"
)
_ATTACHMENT = re.compile(r"(?:#{1,6} +)?(?:\*\*)?B[：:]人工研究附件(?:\*\*)?")


def _liquidation_issues(draft, mapping, source):
    partitions = source_partitions(source)
    for index, clause in enumerate(mapping.clauses):
        if _ATTACHMENT.fullmatch(clause.excerpt):
            break
        if (not explicit_sale_of_all(clause.excerpt)
                or partition_at(partitions, clause.start) == "B"):
            continue
        owners = {int(match[1]) for path in clause.paths if (match := _RISK_OWNER.fullmatch(path))}
        if not owners and len(draft.risk_branches) == 1:
            owners = {0}
        if len(owners) != 1:
            yield dict(path="source." + clause.clause_id, code="FULL_EXIT_OWNER_REQUIRED",
                       reason="卖出全部持仓必须明确对应一条风险退出规则。")
            continue
        owner, = owners
        if owner >= len(draft.risk_branches):
            continue  # Unknown paths are independently rejected by build_daily_review.
        branch = draft.risk_branches[owner]
        root = f"risk_branches[{owner}]"
        if (branch.involves_core is not True or branch.target_core_qty != 0
                or branch.target_tactical_qty != 0 or getattr(branch, "holding_scope", None)):
            yield dict(path=root, code="FULL_EXIT_TARGET_MISMATCH",
                       reason="清仓须包含核心仓，退出后两仓均保留 0 股，且不限持仓批次。")
        following = mapping.clauses[index + 1:index + 3]
        if (clause.excerpt.startswith(("下一交易日", "下一个交易日"))
                and len(following) == 2
                and following[0].excerpt in {"仅执行日有效，", "仅执行日有效,"}
                and following[1].excerpt == "不顺延。"
                and getattr(branch, "execution_window", None) != "NEXT_EXCHANGE_SESSION_ONLY"):
            yield dict(path=root + ".execution_window", code="FULL_EXIT_WINDOW_REQUIRED",
                       reason="原文只允许在确认后的下一交易日执行清仓，逾期不顺延。")


def position_evidence(source, schema_version):
    """Only the fixed, complete A header defines these five policy leaves."""
    if schema_version not in {5, 6, 7, 8, 9, 10}:
        return
    stated = declared_position(source)
    if stated is None:
        return
    cap = "position.limit.max_qty" if schema_version == 9 else "position.max_qty"
    yield stated.limit, {cap: stated.max_qty}
    yield stated.holding, {
        "position.core_target_qty": stated.core_qty,
        "position.tactical_target_qty": stated.tactical_qty,
        "position.allocation_provenance": "EXISTING_CONFIRMED",
        "position.allocation_evidence": stated.holding.excerpt,
    }


def _source_matches(bindings, values, path, expected, owners):
    binding = bindings.get(path)
    return (binding is not None and type(values.get(path)) is type(expected)
            and values[path] == expected and binding.clause_ids == owners
            and binding.origin in {"SOURCE", "SOURCE_SEMANTIC", "SOURCE_INTERPRETATION"})


def exit_review_issues(draft, mapping, source, values, product_values):
    """A contradictory inventory binding or supplement cannot override a full exit."""
    if draft.schema_version not in {5, 6, 7, 8, 9, 10}:
        return
    yield from _liquidation_issues(draft, mapping, source)
    proof = close_plan_proof(source) if draft.schema_version == 5 else None
    bindings = {b.path: b for b in mapping.bindings}
    if proof is None:
        for owner, fields in position_evidence(source, draft.schema_version):
            for path, expected in fields.items():
                if not _source_matches(bindings, values, path, expected, (owner.clause_id,)):
                    yield dict(path=path, code="POSITION_SOURCE_MISMATCH",
                               reason="请按 A 段原文核对持仓上限、当前核心仓及机动仓的股数和出处。")
        return
    if draft.name != proof.name:
        yield dict(path="name", code="CLOSE_PLAN_SOURCE_MISMATCH", reason="标的名称与原文不一致。")
    for path, expected in proof.values.items():
        if not _source_matches(bindings, values, path, expected, proof.citations[path]):
            yield dict(path=path, code="CLOSE_PLAN_SOURCE_MISMATCH",
                       reason="请核对正式收盘规则的参数、所属原文及触发时机。")
    for path in sorted(values.keys() - proof.values.keys()):
        if path not in product_values or values[path] != product_values[path]:
            yield dict(path=path, code="CLOSE_PLAN_SOURCE_MISMATCH",
                       reason="原文没有授权这项额外的交易计划条件。")
