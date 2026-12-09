"""Finite positive meanings for policy prose; text equality is not an evaluator."""

from trade_plan_monitor.ai.source_obligations import MISSING, value_at
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS
from trade_plan_monitor.market_index.identity import resolve_board_reference

# These are complete atomic requirements, never satisfied runtime facts. The
# synthetic forms support deterministic contract fixtures, not real-AI accuracy.
_MANUAL_REQUIREMENTS = {
    "Synthetic reviewer checks complete official evidence",
    "Human verifies the completed five-minute pattern",
    "Review technical evidence for SEVERE_STRUCTURE",
    "Review technical evidence for SEVERE_DETERIORATION",
    "量能不能异常放大",
    "成交不异常放大",
    "明显下影",
}
_INDEPENDENT_REQUIREMENTS = {
    "New structure linked to prior signal",
    "Human confirms a new independent technical event",
    "Explicit reviewed independent event linked to the prior signal; "
    "unchanged true evidence never resets it.",
}
_SCOPE_REQUIREMENTS = {"Synthetic reviewed holding structure invalidation"}
_ANNOTATIONS = {
    ".source": {
        "fixture", "Exact synthetic threshold", "Exact synthetic fixed threshold",
        "Synthetic threshold",
    },
    ".excerpt": {"synthetic, not market rates"},
    ".schedule_id": {"synthetic"},
    ".version": {"test-v1"},
    ".indicator": frozenset(PARAMETERS),
    ".reason": frozenset(),
    ".allocation_evidence": {"Synthetic human proposal"},
}
_ATOM_KINDS = {
    "Human verifies the completed five-minute pattern": {"TECHNICAL"},
    "Review technical evidence for SEVERE_STRUCTURE": {"SEVERE_STRUCTURE"},
    "Review technical evidence for SEVERE_DETERIORATION": {"SEVERE_DETERIORATION"},
    "量能不能异常放大": {"VOLUME_OR_CANDLE"},
    "成交不异常放大": {"VOLUME_OR_CANDLE"},
    "明显下影": {"VOLUME_OR_CANDLE"},
}
_ATOM_TYPES = {
    "Human verifies the completed five-minute pattern": {"REVIEWED_FACT"},
}


def supported_policy_text(path, value, values):
    """Every free prose carrier needs a whole positive production of its own."""
    if not isinstance(value, str):
        return True
    if path.endswith(".scope_evidence"):
        branch = path.removesuffix(".scope_evidence")
        if (value == "保留核心仓并卖出全部机动仓"
                and values.get(branch + ".evidence_mode") == "ONE_OFFICIAL_CLOSE"
                and values.get(branch + ".involves_core") is False
                and values.get(branch + ".target_tactical_qty") == 0):
            return True
        return value in _SCOPE_REQUIREMENTS
    if path.endswith(".independent_signal.evidence_requirement"):
        return value in _INDEPENDENT_REQUIREMENTS
    if path.endswith(".evidence_requirement"):
        required = _ATOM_KINDS.get(value)
        prefix = path.removesuffix("evidence_requirement")
        kind = values.get(prefix + "fact_kind")
        types = _ATOM_TYPES.get(value)
        if value.startswith("相对") and kind in {"TECHNICAL", "TRADE_VIABILITY"}:
            try:
                benchmark = resolve_board_reference(values.get("symbol"))
            except ValueError:
                return False
            return value in {
                f"相对{benchmark.display_name}不再转弱",
                f"相对{benchmark.index_code}不再转弱",
            }
        return (value in _MANUAL_REQUIREMENTS and (required is None or kind in required)
                and (types is None or values.get(prefix + "type") in types))
    for suffix, meanings in _ANNOTATIONS.items():
        if path.endswith(suffix):
            return value in meanings
    return True  # Other string leaves are typed identifiers/enums/decimals.


def declaration_text_supported(declaration, values):
    """A complete JSON container cannot hide prose in a nested annotation."""
    from trade_plan_monitor.ai.source_semantics import declared_paths

    for path in declared_paths(declaration, values):
        value = (declaration.value if path == declaration.path else value_at(
            {"root": declaration.value}, "root" + path[len(declaration.path):]))
        if value is MISSING or not supported_policy_text(path, value, values):
            return False
    return supported_policy_text(declaration.path, declaration.value, values)
