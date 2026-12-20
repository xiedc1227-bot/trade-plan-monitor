"""Read entry attempts and completed tactical fills of one active plan version."""

from sqlalchemy import func, select

from trade_plan_monitor.decision.entry_route_lifecycle import (
    entry_lifecycle_rule,
    lifecycle_route_ids,
)
from trade_plan_monitor.domain.unified_plan_models import capped_pullback
from trade_plan_monitor.state.daily_models import DailyRecord


def version_entry_history(repository, symbol, version_id):
    """Verify row timestamps and payload ownership before using the private ledger."""
    signals, fills = [], []
    exited = False
    if version_id:
        identities = repository.session.scalars(
            select(DailyRecord.id).where(
                DailyRecord.kind.in_(("SIGNAL", "SIMULATION")),
                DailyRecord.symbol == symbol,
                func.json_extract(DailyRecord.payload_json, "$.plan_version_id") == version_id,
            )
        )
        for identity in identities:
            row = repository.get(identity)
            data = row["payload"]
            signal = row["kind"] == "SIGNAL"
            if identity != data["signal_id" if signal else "simulation_id"]:
                raise ValueError("ledger row identity differs from entry evidence")
            if data["side"] == "BUY":
                (signals if signal else fills).append(data)
            elif not signal and data["signal_id"] is None:
                exited = True
    return signals, fills, exited


def first_tactical_fill(signals, fills, planned):
    """A simulated signal and the separate fill receipt must agree on the full order."""
    first = [item for item in signals if item["rule_id"] == "A1"]
    if len(first) != 1 or len(fills) != 1:
        return None
    signal, fill = first[0], fills[0]
    if (
        signal["state"] == "SIMULATED"
        and signal["bucket"] == "TACTICAL"
        and signal["signal_id"] == fill["signal_id"] == fill["cause_id"]
        and signal["planned_qty"] == signal["simulated_qty"] == fill["quantity"] == planned
        and signal["execution_date"] == fill["simulated_at"][:10]
    ):
        return signal
    return None


def read_entry_route_attempts(repository, plan, version_id):
    """A missing attempt is normal; inconsistent owner data cannot rearm A1."""
    if capped_pullback(plan) and sum(rule.side == "BUY" for rule in plan.ordinary_rules) == 2:
        signals, fills, exited = version_entry_history(repository, plan.symbol, version_id)
        first = first_tactical_fill(signals, fills, plan.ordinary_rules[0].quantity)
        return (first,) if first and not exited else ()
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
