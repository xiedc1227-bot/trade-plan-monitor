"""Native route-stop declarations bind each price to its exact entry alternative."""

import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.ai.source_obligations import declarations, value_at

_PATH = re.compile(
    r"risk_branches\[\d+\]\.route_stop(?:\.(?:entry_rule_id|either_after_rule_id|lines_fen(?:\[[01]\])?))?"
)


def route_stop_declarations(source):
    if ".route_stop" not in source:
        return ()
    partitions = source_partitions(source)
    return tuple(d for d in declarations(source)
                 if _PATH.fullmatch(d.path) and partition_at(partitions, d.start) == "A")


def supports_exact_declaration_binding(binding, declarations, clauses):
    if binding.origin != "SOURCE" or not binding.clause_ids:
        return False
    for declaration in declarations:
        path = declaration.path
        if binding.path == path:
            value = declaration.value
        elif binding.path.startswith((path + ".", path + "[")):
            value = value_at({"root": declaration.value}, "root" + binding.path[len(path):])
        else:
            continue
        if type(value) is not type(binding.value) or value != binding.value:
            continue
        if all(c in clauses and declaration.start <= clauses[c].start
               and clauses[c].end <= declaration.end for c in binding.clause_ids):
            return True
    return False
