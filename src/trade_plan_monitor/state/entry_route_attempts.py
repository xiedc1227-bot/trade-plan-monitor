"""Read the two exact route attempts of one active plan version."""

from trade_plan_monitor.decision.entry_route_lifecycle import (
    entry_lifecycle_rule,
    lifecycle_route_ids,
)


def read_entry_route_attempts(repository, plan, version_id):
    """A missing attempt is normal; inconsistent owner data cannot rearm A1."""
    rule = entry_lifecycle_rule(plan)
    if rule is None:
        return ()
    found = []
    for identity in lifecycle_route_ids(plan, rule, version_id):
        row = repository.get(identity)
        if row is None:
            continue
        if (row["id"] != identity or row["kind"] != "SIGNAL"
                or (row["symbol"], row["lineage"]) != (plan.symbol, plan.plan_id)
                or row["payload"]["signal_id"] != identity):
            return None
        found.append(row["payload"])
    return tuple(found)
