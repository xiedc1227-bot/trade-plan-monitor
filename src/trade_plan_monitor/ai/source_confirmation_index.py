"""Exact v14 source declarations for a fixed-quantity confirmation index gate."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_obligations import declarations
from trade_plan_monitor.domain.unified_plan_models import DailyConfirmationIndexGate

_GATE_PATH = re.compile(
    r"ordinary_rules\[([01])\]\.confirmation_index_gate(?:\.(mode|index_code|max_lag_bps))?",
)


def confirmation_index_declarations(source):
    if "confirmation_index_gate" not in source:
        return ()
    partitions = source_partitions(source)
    return tuple(
        declaration for declaration in declarations(source)
        if _GATE_PATH.fullmatch(declaration.path)
        and partition_at(partitions, declaration.start) == "A"
    )


def is_confirmation_index_gate_path(path):
    return _GATE_PATH.fullmatch(path) is not None


def declared_confirmation_index_gates(rows):
    """Read complete typed gates, with one unambiguous declaration per field."""
    by_rule = {}
    for row in rows:
        ordinal, field = _GATE_PATH.fullmatch(row.path).groups()
        values = by_rule.setdefault(int(ordinal), {})
        fields = {field: row.value} if field else row.value
        if (not isinstance(fields, dict) or not fields or values.keys() & fields.keys()
                or any(value is None for value in fields.values())):
            raise ValueError("invalid or duplicated index gate source declaration")
        values.update(fields)
    return {ordinal: DailyConfirmationIndexGate.model_validate(values)
            for ordinal, values in by_rule.items()}
