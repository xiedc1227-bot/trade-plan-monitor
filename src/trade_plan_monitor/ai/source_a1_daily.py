"""Finite section-A source declarations for the ordered A1 daily entry routes."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_obligations import declarations

A1_ROOT = "ordinary_rules[0].condition.conditions"
_PATH = re.compile(re.escape(A1_ROOT) + r"\[([01])\](?:\.(\w+))?")
_ROUTE_TYPES = ("DAILY_PULLBACK_ROUTE", "DAILY_BREAKOUT_RETEST_ROUTE")


def daily_entry_declarations(source):
    """Return authorizations only if both ordered route types are declared in A."""
    if A1_ROOT not in source:
        return ()
    partitions = source_partitions(source)
    rows = []
    types = [[], []]
    for row in declarations(source):
        match = _PATH.fullmatch(row.path)
        if match is None or partition_at(partitions, row.start) != "A":
            continue
        index, field = match.groups()
        rows.append(row)
        if field == "type":
            types[int(index)].append(row.value)
        elif field is None and isinstance(row.value, dict):
            types[int(index)].append(row.value.get("type"))
    return tuple(rows) if types == [[tag] for tag in _ROUTE_TYPES] else ()
