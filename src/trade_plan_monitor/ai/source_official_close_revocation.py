"""Verify the complete original-source revocation and its registered owner."""

import json
import re

from trade_plan_monitor.ai.source_boundaries import partition_at, source_partitions
from trade_plan_monitor.domain.daily_plan_validation import daily_draft_content_sha256
from trade_plan_monitor.domain.daily_scope import scope_hash


def is_official_close_revocation_path(path):
    return re.fullmatch(r"ordinary_rules\[[01]\]\.official_close_revocation", path) is not None


def official_close_revocation_obligations(draft, source, obligations, supplement):
    if (draft.schema_version != 10 or supplement.source_hash != scope_hash(source)
            or supplement.candidate_content_hash != daily_draft_content_sha256(draft)):
        return ()
    owners = [(i, rule) for i, rule in enumerate(draft.ordinary_rules) if rule.side == "BUY"]
    if len(owners) != 1:
        return ()
    index, rule = owners[0]
    definition = rule.official_close_revocation
    if (rule.rule_id is None or definition is None
            or supplement.path != f"ordinary_rules[{index}].official_close_revocation"
            or supplement.value != definition.model_dump(mode="json")):
        return ()
    parts = tuple(row for row in obligations if row.kind == "RELATION" and row.scope == "BUY"
                  and row.semantics_json is not None
                  and json.loads(row.semantics_json).get("treatment")
                  == "LEFT_SIDE_BUY_CANCELLATION")
    if (len(parts) != 3 or parts[0].obligation_id != supplement.obligation_id
            or len({part.group_id for part in parts}) != 1):
        return ()
    parts_meaning = [json.loads(row.semantics_json) for row in parts]
    expected = {
        "treatment": "LEFT_SIDE_BUY_CANCELLATION", "price_fen": definition.price_fen,
        "comparator": "LT", "event": "OFFICIAL_DAILY_CLOSE",
        "outcome": "REMAIN_FLAT_AND_CANCEL", "requires_rule_owner": True,
    }
    partitions = source_partitions(source)
    if (any(meaning != expected for meaning in parts_meaning)
            or any(partition_at(partitions, row.start) == "B" for row in parts)):
        return ()
    return parts
