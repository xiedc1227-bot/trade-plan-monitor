"""Explicit, symbol-wide inventory review without replacing any ledger entries."""

import json

from sqlalchemy import literal_column, select

from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.daily_repository import canonical, daily_hash
from trade_plan_monitor.state.models import AuditLog
from trade_plan_monitor.state.repositories import PlanVersionNotFoundError, RevisionConflictError

REVIEW_PENDING = "INVENTORY_REVIEW_PENDING"
_ENTITY = "INVENTORY_REVIEW"


def latest_review(repo, symbol):
    # Append order is authoritative even if the wall clock moves backwards.
    return repo.session.scalar(
        select(AuditLog).where(AuditLog.entity_type == _ENTITY, AuditLog.entity_id == symbol)
        .order_by(literal_column("rowid").desc()).limit(1)
    )


def inventory_paused(repo, symbol):
    row = latest_review(repo, symbol)
    return row is not None and row.action != "RESUME"


def block_ordinary(signals):
    return [
        {**s, "executable_qty": 0, "blockers": [*s["blockers"], REVIEW_PENDING]}
        if s.get("executable_qty") else s
        for s in signals
    ]


def _review(repo, symbol):
    latest = latest_review(repo, symbol)
    data = {} if latest is None else json.loads(latest.details_json)
    position = repo.session.get(DailyRecord, "simulation-position-" + symbol)
    return {
        "revision": data.get("revision", 0),
        "inventory_revision": 0 if position is None else position.revision,
        "paused": latest is not None and latest.action != "RESUME",
        "reason": data.get("reason"),
    }


def _owner(work, version_id, *, lock=False):
    version = work.plans.get_version_details(version_id)
    if version is None:
        raise PlanVersionNotFoundError("plan version is missing")
    if lock:
        work.daily.lock_symbol(version.symbol)
    active = work.plans.get_active(version.symbol)
    if active is None or active.plan_version_id != version_id:
        raise PlanVersionNotFoundError("current plan version required")
    return version.symbol


def read_review(work, version_id):
    return _review(work.daily, _owner(work, version_id))


def change_review(work, command, now):
    version_id = str(command.plan_version_id)
    symbol = _owner(work, version_id, lock=True)
    before = _review(work.daily, symbol)
    if (command.expected_revision != before["revision"] or command.paused == before["paused"]):
        raise RevisionConflictError(before["revision"])
    if command.expected_inventory_revision != before["inventory_revision"]:
        raise RevisionConflictError(before["inventory_revision"])
    current = {**before, "revision": before["revision"] + 1, "paused": command.paused,
               "reason": command.reason.strip()}
    work.daily.session.add(AuditLog(
        id=work.daily.id_factory(), action="PAUSE" if command.paused else "RESUME",
        entity_type=_ENTITY, entity_id=symbol, created_at=now.isoformat(),
        before_hash=daily_hash("inventory-review-v1", before),
        after_hash=daily_hash("inventory-review-v1", current),
        details_json=canonical({**current, "plan_version_id": version_id}),
    ))
    return current
