"""Exact source and owner checks for the human-confirmed pressure restriction."""

import json
import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash


def is_pressure_no_chase_path(path):
    return re.fullmatch(r"ordinary_rules\[[01]\]\.pressure_no_chase", path) is not None


def pressure_no_chase_obligations(draft, source, obligations, supplement):
    """Return the two original fragments only when the approval owns the whole restriction."""
    if (draft.schema_version != 10 or supplement.source_hash != scope_hash(source)
            or supplement.candidate_content_hash != daily_draft_content_sha256(draft)):
        return ()
    owners = [(index, row) for index, row in enumerate(draft.ordinary_rules) if row.side == "BUY"]
    if len(owners) != 1:
        return ()
    index, rule = owners[0]
    if (rule.rule_id is None or rule.pressure_no_chase is None
            or supplement.path != f"ordinary_rules[{index}].pressure_no_chase"
            or supplement.value != rule.pressure_no_chase):
        return ()
    zone = None if draft.levels is None else draft.levels.pressure
    if zone is None or zone.include_low is not True or zone.include_high is not True:
        return ()
    parts = tuple(row for row in obligations if row.kind == "RELATION" and row.scope == "BUY"
                  and row.semantics_json is not None
                  and json.loads(row.semantics_json).get("treatment") == "PRESSURE_NO_CHASE")
    if len(parts) != 2:
        return ()
    first, second = parts
    partitions = source_partitions(source)
    if (first.obligation_id != supplement.obligation_id or first.group_id != second.group_id
            or json.loads(first.semantics_json)["range_fen"] != [zone.low_fen, zone.high_fen]
            or any(partition_at(partitions, row.start) == "B" for row in parts)):
        return ()
    return parts
