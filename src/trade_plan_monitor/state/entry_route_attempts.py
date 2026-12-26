"""Read entry attempts and completed tactical fills of one active plan version."""

import json
from hashlib import sha256

from sqlalchemy import func, select

from trade_plan_monitor.decision.entry_route_lifecycle import (
    entry_lifecycle_rule,
    lifecycle_route_ids,
)
from trade_plan_monitor.domain.unified_plan_models import capped_pullback, carried_second_entry
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import ActivePlan, AuditLog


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


_BINDING_KEYS = frozenset(
    {"sourcePlanVersionId", "simulationId", "inventoryRevision", "receiptDigest"}
)


def _receipt_digest(row):
    """Digest the immutable receipt row without storing its position values."""
    material = json.dumps(
        [row.id, row.kind, row.symbol, row.lineage, row.revision, row.created_at,
         row.payload_json],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return sha256(material.encode("utf-8")).hexdigest()


def _latest_receipts(executor, symbol, revision):
    """Return at most two SIMULATION rows produced by one inventory revision."""
    return executor.execute(
        select(
            DailyRecord.id,
            DailyRecord.kind,
            DailyRecord.symbol,
            DailyRecord.lineage,
            DailyRecord.revision,
            DailyRecord.created_at,
            DailyRecord.payload_json,
        ).where(
            DailyRecord.kind == "SIMULATION",
            DailyRecord.symbol == symbol,
            func.json_extract(DailyRecord.payload_json, "$.inventory_revision") == revision,
        ).limit(2)
    ).all()


def _position_revision(executor, symbol):
    return executor.execute(
        select(DailyRecord.revision).where(
            DailyRecord.id == "simulation-position-" + symbol,
            DailyRecord.kind == "POSITION",
            DailyRecord.symbol == symbol,
        )
    ).scalar_one_or_none()


def freeze_carried_first_fill(executor, plan):
    """Freeze the current active version's latest A1 receipt for a half-position draft.

    ``executor`` may be a Session or the flushing Connection. Only identities,
    the inventory revision and a receipt digest are stored, never quantities.
    Any inconsistency returns None so the draft can never be activated.
    """
    if carried_second_entry(plan) is None:
        return None
    source = executor.execute(
        select(ActivePlan.plan_version_id).where(ActivePlan.symbol == plan.symbol)
    ).scalar_one_or_none()
    revision = _position_revision(executor, plan.symbol)
    if not source or type(revision) is not int:
        return None
    rows = _latest_receipts(executor, plan.symbol, revision)
    if len(rows) != 1:
        return None
    row = rows[0]
    try:
        fill = json.loads(row.payload_json)
    except ValueError:
        return None
    if (
        not isinstance(fill, dict)
        or row.revision != 1
        or fill.get("simulation_id") != row.id
        or fill.get("side") != "BUY"
        or fill.get("plan_version_id") != source
        or fill.get("inventory_revision") != revision
        or not fill.get("signal_id")
    ):
        return None
    signal = executor.execute(
        select(DailyRecord.payload_json).where(
            DailyRecord.id == fill["signal_id"],
            DailyRecord.kind == "SIGNAL",
            DailyRecord.symbol == plan.symbol,
        )
    ).scalar_one_or_none()
    try:
        signal = None if signal is None else json.loads(signal)
    except ValueError:
        return None
    if (
        not isinstance(signal, dict)
        or signal.get("signal_id") != fill["signal_id"]
        or signal.get("rule_id") != "A1"
        or signal.get("state") != "SIMULATED"
        or signal.get("plan_version_id") != source
    ):
        return None
    return {
        "sourcePlanVersionId": source,
        "simulationId": row.id,
        "inventoryRevision": revision,
        "receiptDigest": _receipt_digest(row),
    }


def frozen_carried_binding(session, version_id):
    """Read the binding frozen when this exact draft version was saved."""
    documents = session.execute(
        select(AuditLog.details_json).where(
            AuditLog.action == "PLAN_DRAFT_SAVED",
            AuditLog.entity_type == "PLAN_VERSION",
            AuditLog.entity_id == version_id,
        ).limit(2)
    ).scalars().all()
    if len(documents) != 1:
        return None
    try:
        details = json.loads(documents[0])
    except ValueError:
        return None
    if not isinstance(details, dict) or details.get("planVersionId") != version_id:
        return None
    binding = details.get("carriedFirstFill")
    if (
        not isinstance(binding, dict)
        or set(binding) != _BINDING_KEYS
        or not isinstance(binding["sourcePlanVersionId"], str)
        or not isinstance(binding["simulationId"], str)
        or type(binding["inventoryRevision"]) is not int
        or not isinstance(binding["receiptDigest"], str)
        or binding["sourcePlanVersionId"] == version_id
    ):
        return None
    return binding


def carried_first_fill(repository, plan, version_id):
    """Bind a half-position A2 to the earlier version's unreversed, receipted A1.

    The A1 receipt identity is frozen when the draft is saved; it is never
    re-resolved from the latest inventory change. The frozen receipt must still
    be byte-identical and the latest inventory change, so a reversal, a later
    trade, a replaced or missing receipt, or a draft without a frozen binding
    leaves no verified first fill.
    """
    if carried_second_entry(plan) is None or not version_id:
        return None
    binding = frozen_carried_binding(repository.session, version_id)
    if binding is None:
        return None
    position = repository.get("simulation-position-" + plan.symbol)
    if position is None:
        return None
    revision = position["revision"]
    if revision != binding["inventoryRevision"]:
        return None
    rows = _latest_receipts(repository.session, plan.symbol, revision)
    if (
        len(rows) != 1
        or rows[0].id != binding["simulationId"]
        or _receipt_digest(rows[0]) != binding["receiptDigest"]
    ):
        return None
    receipt = repository.get(binding["simulationId"])
    if receipt is None:
        return None
    fill = receipt["payload"]
    source = fill.get("plan_version_id")
    after = fill.get("inventory") or {}
    tranche = plan.position.tactical_target_qty
    if (
        receipt["revision"] != 1
        or receipt["id"] != binding["simulationId"]
        or source != binding["sourcePlanVersionId"]
        or fill.get("simulation_id") != receipt["id"]
        or fill.get("side") != "BUY"
        or fill.get("inventory_revision") != revision
        or not source
        or source == version_id
        or after.get("core_qty") != plan.position.core_target_qty
        or after.get("tactical_qty") != tranche
    ):
        return None
    signals, fills, exited = version_entry_history(repository, plan.symbol, source)
    first = first_tactical_fill(signals, fills, tranche)
    if (
        first is None
        or exited
        or fills[0]["simulation_id"] != receipt["id"]
        or first.get("plan_version_id") != source
        or first.get("rule_id") != "A1"
        or first.get("side") != "BUY"
    ):
        return None
    return {
        **first,
        "carried_simulation_id": receipt["id"],
        "carried_inventory_revision": revision,
    }


def read_entry_route_attempts(repository, plan, version_id):
    """A missing attempt is normal; inconsistent owner data cannot rearm A1."""
    if carried_second_entry(plan) is not None:
        carried = carried_first_fill(repository, plan, version_id)
        return () if carried is None else (carried,)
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
