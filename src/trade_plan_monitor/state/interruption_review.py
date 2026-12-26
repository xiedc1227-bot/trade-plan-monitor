"""Explicit same-day review gate for restarting after more than 120 hours of downtime.

Callers own a fresh transaction for every operation, including commit and rollback.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from trade_plan_monitor.runtime.clock import _canonical_shanghai
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.models import (
    ActivePlan,
    AuditLog,
    PlanActivationState,
    PlanVersion,
    PlanVersionStatus,
    PositionInventoryState,
    RuntimeLiveness,
)
from trade_plan_monitor.state.runtime_liveness import (
    InterruptionDecision,
    LivenessSnapshot,
    RuntimeLivenessError,
    classify_interruption,
    liveness_snapshot,
)

MAX_REVIEW_PLANS = 10
REVIEW_ACTION = "INTERRUPTED_MONITOR_REVIEWED"
PAUSE_ACTION = "INTERRUPTED_MONITOR_PAUSED"


class InterruptionReviewRequired(RuntimeLivenessError):
    """Active plans need explicit confirmation before monitoring may resume."""


class ReviewConflict(RuntimeLivenessError):
    """Review evidence is invalid, stale, or not applicable."""


@dataclass(frozen=True, slots=True)
class ReviewPlan:
    symbol: str
    plan_version_id: str
    revision: int


@dataclass(frozen=True, slots=True)
class Review:
    last_alive_at: datetime
    fingerprint: str
    confirmed: bool
    plans: tuple[ReviewPlan, ...]


def preview_review(session: Session, now: datetime) -> Review:
    with _conflicts():
        return _preview(session, _canonical_shanghai(now))


def confirm_review(session: Session, now: datetime, expected_fingerprint: str) -> Review:
    with _conflicts():
        observed = _canonical_shanghai(now)
        _lock(session)
        review = _preview(session, observed)
        if not review.plans or review.confirmed or review.fingerprint != expected_fingerprint:
            raise ReviewConflict("interruption review is stale, duplicate, or unnecessary")
        plans = [[p.symbol, p.plan_version_id, p.revision] for p in review.plans]
        session.add(
            AuditLog(
                id=str(uuid4()),
                action=REVIEW_ACTION,
                entity_type="RUNTIME",
                entity_id="local",
                before_hash=review.fingerprint,
                after_hash=None,
                details_json=_canonical_json({"plans": plans}),
                created_at=observed.isoformat(),
            )
        )
        session.flush()
        return replace(review, confirmed=True)


def _pause_key(current: LivenessSnapshot) -> str:
    return _digest(f"{current.revision}/{current.last_alive_at.isoformat()}")


def _paused(session, current):
    return session.scalar(select(AuditLog.id).where(
        AuditLog.entity_type == "INTERRUPTION",
        AuditLog.entity_id == _pause_key(current),
        AuditLog.action == PAUSE_ACTION,
    ).limit(1)) is not None


def admit_startup(
    session: Session, now: datetime, expected_revision: int,
) -> LivenessSnapshot | None:
    """Persist the pause before returning None. A clock correction cannot clear it."""
    with _conflicts():
        if type(expected_revision) is not int or expected_revision < 0:
            raise ReviewConflict("invalid expected liveness revision")
        observed = _canonical_shanghai(now)
        _lock(session)
        current = _heartbeat(session)
        if current.revision != expected_revision:
            raise ReviewConflict("runtime liveness changed")
        latched = _paused(session, current)
        decision = classify_interruption(current.last_alive_at, observed)
        if decision is InterruptionDecision.UNKNOWN:
            raise ReviewConflict("runtime clock moved backwards")
        if latched or decision is InterruptionDecision.EXPIRED:
            review = _review(session, observed, current)
            if review.plans and not review.confirmed:
                if not latched:
                    details = {"lastAliveAt": current.last_alive_at.isoformat()}
                    session.add(AuditLog(
                        id=str(uuid4()), action=PAUSE_ACTION, entity_type="INTERRUPTION",
                        entity_id=_pause_key(current), before_hash=None, after_hash=None,
                        details_json=_canonical_json(details), created_at=observed.isoformat(),
                    ))
                return None
        _update_liveness(
            session,
            RuntimeLiveness.revision == expected_revision,
            revision=expected_revision + 1,
            last_alive_at=observed.isoformat(),
        )
        return LivenessSnapshot(expected_revision + 1, observed)


@contextmanager
def _conflicts() -> Iterator[None]:
    try:
        yield
    except RuntimeLivenessError:
        raise
    except Exception:
        raise ReviewConflict("invalid interruption review state") from None


def _update_liveness(session: Session, *conditions, **values) -> None:
    changed = session.execute(
        update(RuntimeLiveness)
        .where(RuntimeLiveness.id == 1, *conditions)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        raise ReviewConflict("runtime liveness changed")


def _lock(session: Session) -> None:
    """Take SQLite's write lock before reading, without changing the heartbeat."""
    _update_liveness(session, revision=RuntimeLiveness.revision)


def _heartbeat(session: Session) -> LivenessSnapshot:
    row = session.get(RuntimeLiveness, 1, populate_existing=True)
    current = liveness_snapshot(row)
    if current is None:
        raise ReviewConflict("missing heartbeat")
    return current


def _preview(session: Session, now: datetime) -> Review:
    current = _heartbeat(session)
    decision = classify_interruption(current.last_alive_at, now)
    if decision is InterruptionDecision.UNKNOWN or (
        decision is InterruptionDecision.ELIGIBLE and not _paused(session, current)
    ):
        raise ReviewConflict("runtime interruption is not eligible for review")
    return _review(session, now, current)


def _review(session: Session, now: datetime, current: LivenessSnapshot) -> Review:
    rows = session.execute(
        select(
            ActivePlan.symbol,
            ActivePlan.plan_version_id,
            ActivePlan.revision,
            ActivePlan.activated_at,
            PlanVersion.symbol.label("version_symbol"),
            PlanVersion.status,
            PlanVersion.plan_hash,
            PlanVersion.revision.label("version_revision"),
        )
        .outerjoin(PlanVersion, PlanVersion.id == ActivePlan.plan_version_id)
        .order_by(ActivePlan.symbol)
        .limit(MAX_REVIEW_PLANS + 1)
    ).all()
    if len(rows) > MAX_REVIEW_PLANS:
        raise ReviewConflict("too many active plans")
    if any(r.status != PlanVersionStatus.ACTIVE or r.version_symbol != r.symbol for r in rows):
        raise ReviewConflict("active plan identity is invalid")
    versions = set(session.scalars(select(PlanVersion.id).where(
        PlanVersion.status == PlanVersionStatus.ACTIVE,
    ).limit(MAX_REVIEW_PLANS + 1)))
    activations = session.execute(select(
        PlanActivationState.symbol, PlanActivationState.plan_version_id,
        PlanActivationState.revision,
    ).where(PlanActivationState.plan_version_id.is_not(None)).limit(MAX_REVIEW_PLANS + 1))
    if versions != {r.plan_version_id for r in rows} or set(activations) != {
        (r.symbol, r.plan_version_id, r.revision) for r in rows
    }:
        raise ReviewConflict("active plan registry is inconsistent")
    evidence = {
        "date": now.date().isoformat(),
        "heartbeat": [current.last_alive_at.isoformat(), current.revision],
        "plans": [
            [r.symbol, r.plan_version_id, r.revision, r.plan_hash, r.version_revision,
             r.activated_at]
            + _position_evidence(session, r.symbol)
            for r in rows
        ],
    }
    fingerprint = _digest(_canonical_json(evidence))
    plans = tuple(ReviewPlan(r.symbol, r.plan_version_id, r.revision) for r in rows)
    confirmed = _is_confirmed(session, fingerprint, current.last_alive_at, now)
    return Review(current.last_alive_at, fingerprint, confirmed, plans)


def _position_evidence(session: Session, symbol: str) -> list[object]:
    inventory = session.scalar(
        select(PositionInventoryState.revision).where(PositionInventoryState.symbol == symbol)
    )
    record = session.execute(
        select(DailyRecord.revision, DailyRecord.payload_json).where(
            DailyRecord.id == f"simulation-position-{symbol}"
        )
    ).one_or_none()
    return [inventory, record and [record.revision, _digest(record.payload_json)]]


def _is_confirmed(session: Session, fingerprint: str, since: datetime, now: datetime) -> bool:
    stamps = session.scalars(
        select(AuditLog.created_at).where(
            AuditLog.action == REVIEW_ACTION,
            AuditLog.entity_type == "RUNTIME",
            AuditLog.entity_id == "local",
            AuditLog.before_hash == fingerprint,
        )
    )
    for stamp in stamps:
        created = _canonical_shanghai(datetime.fromisoformat(stamp))
        if created.isoformat() != stamp:
            raise ReviewConflict("noncanonical review timestamp")
        if since <= created <= now and created.date() == now.date():
            return True
    return False


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()
