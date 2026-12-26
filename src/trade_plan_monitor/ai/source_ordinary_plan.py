"""Canonical declarations for a fixed-quantity Schema 5 plan on the normal v14 wire."""

import json
from hashlib import sha256

from trade_plan_monitor.domain.unified_plan_models import (
    UnifiedFixedReference,
    UnifiedPriceCompare,
    capped_pullback,
)
from trade_plan_monitor.domain.unified_plan_validation import UnifiedPlanDraft

_MARKER = 'position.allocation_evidence = "正式收盘持仓 '


def ordinary_plan_id(source: str) -> str:
    """Derive the plan lineage from the final submitted source, independent of model output."""
    return "cn-" + sha256(source.encode("utf-8")).hexdigest()[:32]


def ordinary_source(draft: UnifiedPlanDraft) -> str:
    from trade_plan_monitor.ai.daily_review import semantic_values

    return "\n".join(
        f"{path} = {json.dumps(value, ensure_ascii=False)}"
        for path, value in semantic_values(draft).items()
    )


def declares_ordinary_plan(source: str) -> bool:
    """Select the extended provider schema only for a complete declaration block."""
    return (
        _MARKER in source
        and source.startswith("schema_version = 5\n")
        and '\nactivation.mode = "FROM_TRADING_DAY"\n' in source
        and '\nexecution_policy.ordinary_conflict = "BLOCK_BOTH"' in source
        and all(" = " in line for line in source.splitlines())
    )


def _in_order(draft: UnifiedPlanDraft) -> bool:
    """Price edits may not invert protection, entry and reduction boundaries."""
    prices = []
    for item in (*draft.risk_branches, *draft.ordinary_rules):
        if item.rule_id == "ORDINARY_EXIT":
            price = getattr(item, "risk_line_fen", None)
        elif item.rule_id in {"A1", "A2"}:
            price = getattr(item, "execution_open_max_fen", None)
            if item.rule_id == "A2" and draft.ordinary_rules[0].rule_id == "A1":
                continue
        elif (
            isinstance(item.condition, UnifiedPriceCompare)
            and isinstance(item.condition.reference, UnifiedFixedReference)
            and item.condition.field == "close"
            and item.condition.comparator == ("LT" if item.rule_id == "SEVERE_EXIT" else "GTE")
        ):
            price = item.condition.reference.value
        else:
            return False
        if not price or price <= 0 or (prices and prices[-1] >= price):
            return False
        prices.append(price)
    return True


def matches_ordinary_plan(draft, source: str) -> bool:
    if (
        not isinstance(draft, UnifiedPlanDraft)
        or draft.schema_version != 5
        or draft.to_executable() is None
        or not declares_ordinary_plan(source)
        or source != ordinary_source(draft)
    ):
        return False
    buys = [rule for rule in draft.ordinary_rules if rule.side == "BUY"]
    return (
        draft.plan_id == ordinary_plan_id(source)
        and draft.metadata.reference_price_fen is None
        and draft.metadata.report_at is None
        and draft.levels is None
        and not draft.alert_rules
        and len(draft.risk_branches) <= 2
        and all(r.rule_id in ("SEVERE_EXIT", "ORDINARY_EXIT") for r in draft.risk_branches)
        and all(r.rule_id == "REDUCE" for r in draft.ordinary_rules if r.side == "SELL")
        and (not buys or capped_pullback(draft))
        and _in_order(draft)
        and draft.position.allocation_evidence
        == (
            f"正式收盘持仓 {draft.name} 核心仓{draft.position.core_target_qty}股 "
            f"机动仓{draft.position.tactical_target_qty}股"
        )
    )
