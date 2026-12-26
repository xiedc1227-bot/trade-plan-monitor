"""Durable external notifications. Each write owns a short, independent SQLite transaction."""

import json
import re
from collections.abc import Callable
from dataclasses import asdict, fields
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.notifications.daily_models import DailyAlertEvent
from trade_plan_monitor.notifications.external_models import Attempt, Delivery, Target
from trade_plan_monitor.notifications.external_scan import read_daily, scan_target
from trade_plan_monitor.state.external_delivery_models import (
    ExternalDelivery as Job,
)
from trade_plan_monitor.state.external_delivery_models import (
    ExternalDeliveryAttempt as History,
)
from trade_plan_monitor.state.external_delivery_models import (
    NotificationTarget as Subscription,
)
from trade_plan_monitor.state.models import AlertEvent, AuditLog, RequestIdempotency
from trade_plan_monitor.state.repositories import (
    IdempotencyInProgressError,
    IdempotencyKeyReuseError,
    IdempotencyRepository,
)

_READY = ("PENDING", "RETRY_WAIT", "HOLD")
_RETRY_SECONDS = (30, 60, 300)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_CLOSE_INTENT = "EXTERNAL_TARGET_CLOSE"
Guard = Callable[[], None]


def _close_intent_id(target_id: str, revision: int) -> str:
    # Deterministic per (target, revision): the write is idempotent and the lookup
    # is a primary-key read, never a scan of the audit history.
    return str(
        uuid5(
            NAMESPACE_URL,
            f"trade-plan-monitor:external-target-close:v1:{target_id}:{int(revision)}",
        )
    )


class ExternalConflict(ValueError):
    """The command, target revision or lease no longer owns this operation."""


class ExternalNotFound(LookupError):
    """No target or delivery matches the requested identifier."""


def _stamp(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("timezone-aware external notification clock required")
    return value.astimezone(_SHANGHAI).isoformat(timespec="microseconds")


def _reason(value: str) -> str:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", value):
        raise ValueError("a sanitized reason code is required")
    return value


def _snapshot(cls, source):
    """Read detached immutable DTOs from storage or their idempotency snapshots."""
    values = {}
    for field in fields(cls):
        name = field.name
        value = source[name] if isinstance(source, dict) else getattr(source, name)
        if value is not None and name.endswith(("_at", "_until")):
            value = datetime.fromisoformat(value)
        if name in ("categories", "symbols"):
            value = tuple(json.loads(value) if isinstance(value, str) else value)
        values[name] = value
    return cls(**values)


def _receipt(raw: str) -> Target | Delivery:
    data = json.loads(raw)
    if "notificationTarget" in data:
        return _snapshot(Target, data["notificationTarget"])
    if "externalDelivery" in data:
        return _snapshot(Delivery, data["externalDelivery"])
    raise ExternalConflict


def _commit_command(
    session: Session,
    key: str | None,
    request_hash: str | None,
    now: datetime,
    write: Callable[[], Target | Delivery],
) -> Target | Delivery:
    """Claim and complete idempotency in the same transaction as the actual change."""
    if key is None:
        return write()
    if not request_hash:
        raise ExternalConflict
    idem = IdempotencyRepository(session, clock=lambda: now)
    try:
        claimed = idem.claim(key, request_hash)
    except IdempotencyKeyReuseError, IdempotencyInProgressError:
        raise ExternalConflict from None
    if claimed.status == "COMPLETED":
        return _receipt(claimed.response_json)
    result = write()
    payload = asdict(result)
    if isinstance(result, Target):
        payload["credential_ref"] = "notifications/redacted"
        body = {"notificationTarget": payload}
    else:
        body = {
            "externalDelivery": {
                field: _stamp(value) if isinstance(value, datetime) else value
                for field, value in payload.items()
            }
        }
    idem.complete(key, request_hash, response_code=200, response=body)
    return result


def _target(session: Session, target_id: str) -> Subscription:
    item = session.get(Subscription, target_id)
    if item is None:
        raise ExternalNotFound
    return item


def _job(session: Session, delivery_id: str) -> Job:
    row = session.get(Job, delivery_id)
    if row is None:
        raise ExternalNotFound
    return row


def _take_writer(session: Session) -> None:
    # Acquire the WAL writer before reading revisions. Idle scans and idle recovery
    # never take this path. A no-op DML avoids upgrading a stale read snapshot.
    session.execute(update(Subscription).where(False).values(cursor=Subscription.cursor))


def _owned(session: Session, delivery: Delivery, statuses: tuple[str, ...]) -> Job:
    _take_writer(session)
    row = _job(session, delivery.delivery_id)
    if (
        row.revision != delivery.revision
        or row.status not in statuses
        or row.lease_id != delivery.lease_id
    ):
        raise ExternalConflict
    return row


def _current(session: Session, row: Job) -> bool:
    target = _target(session, row.target_id)
    return (
        target.active
        and target.enabled
        and target.revision == row.target_revision
        and target.destination_id == row.destination_id
        and target.destination_revision == row.destination_revision
        and target.alias == row.alias
        and target.channel == row.channel
    )


def _release(row: Job, now: datetime, status: str, reason: str, delay: int = 0) -> Delivery:
    row.revision += 1
    row.status, row.reason, row.updated_at = status, _reason(reason), _stamp(now)
    row.lease_id = row.lease_until = row.started_at = None
    row.next_attempt_at = _stamp(now + timedelta(seconds=delay)) if status in _READY else None
    return _snapshot(Delivery, row)


def _complete(session: Session, row: Job, now: datetime, status: str, reason: str) -> Delivery:
    attempt = session.get(History, (row.delivery_id, row.attempts))
    if not row.started_at or not attempt or attempt.status != "IN_FLIGHT":
        raise ExternalConflict
    delay = 0
    if status == "RETRY_WAIT":
        if row.manual or row.attempts > len(_RETRY_SECONDS):
            status = "FAILED"
        else:
            delay = _RETRY_SECONDS[row.attempts - 1]
    attempt.status, attempt.reason, attempt.finished_at = status, _reason(reason), _stamp(now)
    if status == "RETRY_WAIT" and not _current(session, row):
        return _release(row, now, "SUPPRESSED", "TARGET_CHANGED")
    return _release(row, now, status, reason, delay)


class ExternalStore:
    """The only mutable state is in SQLite. No transaction crosses a network await."""

    def __init__(self, sessions: sessionmaker[Session]):
        self.sessions = sessions

    def replay(self, key: str, request_hash: str) -> Target | Delivery | None:
        with self.sessions() as session:
            row = session.get(RequestIdempotency, key)
            if row is None:
                return None
            if row.request_hash != request_hash or row.status != "COMPLETED":
                raise ExternalConflict
            return _receipt(row.response_json)

    def targets(self) -> list[Target]:
        with self.sessions() as session:
            return [
                _snapshot(Target, row)
                for row in session.scalars(
                    select(Subscription).order_by(Subscription.alias, Subscription.target_id)
                )
            ]

    def target(self, target_id: str) -> Target:
        with self.sessions() as session:
            return _snapshot(Target, _target(session, target_id))

    def delivery(self, delivery_id: str) -> Delivery:
        with self.sessions() as session:
            return _snapshot(Delivery, _job(session, delivery_id))

    def deliveries(self, event_id: str) -> list[Delivery]:
        with self.sessions() as session:
            return [
                _snapshot(Delivery, row)
                for row in session.scalars(
                    select(Job)
                    .where(Job.event_id == str(event_id))
                    .order_by(Job.alias, Job.target_id)
                )
            ]

    def attempts(self, delivery_id: str) -> list[Attempt]:
        with self.sessions() as session:
            return [
                _snapshot(Attempt, row)
                for row in session.scalars(
                    select(History)
                    .where(History.delivery_id == delivery_id)
                    .order_by(History.number)
                )
            ]

    def event(self, event_id: str) -> DailyAlertEvent | None:
        with self.sessions() as session:
            return read_daily(session.get(AlertEvent, str(event_id)))

    @staticmethod
    def read_event(session: Session, event_id: str) -> DailyAlertEvent | None:
        """Read the event in a caller-owned transaction, e.g. the send-start writer."""
        return read_daily(session.get(AlertEvent, str(event_id)))

    @staticmethod
    def bound(session: Session, delivery: Delivery) -> bool:
        """Whether the stored target still matches this delivery's recipient snapshot."""
        return _current(session, _job(session, delivery.delivery_id))

    def save(
        self,
        *,
        channel: str,
        alias: str,
        enabled: bool,
        categories,
        symbols,
        destination_id: str,
        destination_revision: int,
        credential_ref: str,
        now: datetime,
        target_id: str | None = None,
        expected_revision: int | None = None,
        active: bool = True,
        key: str | None = None,
        request_hash: str | None = None,
        guard: Guard | None = None,
    ) -> Target:
        """Bind the target to the event high-water mark in the same transaction as the edit."""
        values = dict(
            channel=channel,
            alias=alias,
            enabled=enabled,
            active=active,
            categories=json.dumps(sorted(set(categories))),
            symbols=json.dumps(sorted(set(symbols))),
            destination_id=destination_id,
            destination_revision=destination_revision,
            credential_ref=credential_ref,
        )
        with self.sessions.begin() as session:

            def write() -> Target:
                _take_writer(session)
                if target_id is None:
                    row = Subscription(target_id=str(uuid4()), revision=0)
                else:
                    row = _target(session, target_id)
                    if row.revision != expected_revision:
                        raise ExternalConflict
                if guard:
                    guard()
                if row.revision and all(getattr(row, k) == v for k, v in values.items()):
                    return _snapshot(Target, row)
                if row.revision:
                    # A dispatched attempt retains its original recipient and result.
                    # A lease which has not started I/O can be cancelled immediately.
                    session.execute(
                        update(Job)
                        .where(
                            Job.target_id == row.target_id,
                            Job.started_at.is_(None),
                            Job.status.in_((*_READY, "CLAIMED")),
                        )
                        .values(
                            status="SUPPRESSED",
                            reason="TARGET_CHANGED" if active and enabled else "DISABLED",
                            revision=Job.revision + 1,
                            updated_at=_stamp(now),
                            lease_id=None,
                            lease_until=None,
                            next_attempt_at=None,
                        )
                    )
                row.cursor = session.scalar(select(func.max(AlertEvent.sequence))) or 0
                for name, value in values.items():
                    setattr(row, name, value)
                row.revision += 1
                result = _snapshot(Target, row)
                session.add(row)
                return result

            return _commit_command(session, key, request_hash, now, write)

    def reconcile(
        self,
        target: Target,
        now: datetime,
        *,
        active: bool,
        destination_id: str | None = None,
        destination_revision: int | None = None,
        credential_ref: str | None = None,
    ) -> Target:
        """Keep ordinary restart cursors intact. A changed recipient starts a new epoch."""
        destination_id = target.destination_id if destination_id is None else destination_id
        destination_revision = (
            target.destination_revision if destination_revision is None else destination_revision
        )
        credential_ref = target.credential_ref if credential_ref is None else credential_ref
        if (
            target.active == active
            and target.destination_id == destination_id
            and target.destination_revision == destination_revision
            and target.credential_ref == credential_ref
        ):
            return target
        return self.save(
            target_id=target.target_id,
            expected_revision=target.revision,
            alias=target.alias,
            channel=target.channel,
            enabled=target.enabled,
            active=active,
            categories=target.categories,
            symbols=target.symbols,
            credential_ref=credential_ref,
            destination_id=destination_id,
            destination_revision=destination_revision,
            now=now,
        )

    def request_close(self, target: Target, now: datetime) -> None:
        """Durably record the intent to close exactly this target revision.

        Commits on its own, before the deactivation is attempted, so a failed close
        survives a crash. Only the target id and its revision are stored, never a
        recipient. Completion needs no cleanup: the close itself, or any later edit,
        advances the revision and retires the intent.
        """
        key = _close_intent_id(target.target_id, target.revision)
        with self.sessions.begin() as session:
            if session.get(AuditLog, key) is not None:
                return
            session.add(
                AuditLog(
                    id=key,
                    action="EXTERNAL_TARGET_CLOSE_REQUESTED",
                    entity_type=_CLOSE_INTENT,
                    entity_id=target.target_id,
                    before_hash=None,
                    after_hash=None,
                    details_json=json.dumps({"revision": int(target.revision)}),
                    created_at=_stamp(now),
                )
            )

    def pending_closes(self) -> dict[str, int]:
        """Active targets whose current revision still carries an unfinished close.

        One primary-key lookup per active target. Historical intents for superseded
        revisions are never read.
        """
        with self.sessions() as session:
            active = session.execute(
                select(Subscription.target_id, Subscription.revision).where(
                    Subscription.active.is_(True)
                )
            ).all()
            return {
                target_id: revision
                for target_id, revision in active
                if session.get(AuditLog, _close_intent_id(target_id, revision)) is not None
            }

    def scan(self, target: Target, now: datetime, limit: int = 100) -> int:
        return scan_target(self.sessions, target, _stamp(now), limit)

    def due(self, now: datetime, limit: int = 100) -> list[Delivery]:
        if not 1 <= limit <= 1000:
            raise ValueError("invalid external delivery limit")
        # Interleave targets before limiting. A large backlog on one target must not
        # occupy the entire page while other destinations are ready.
        rank = func.row_number().over(
            partition_by=Job.target_id,
            order_by=(Job.next_attempt_at, Job.created_at, Job.delivery_id),
        )
        with self.sessions() as session:
            return [
                _snapshot(Delivery, row)
                for row in session.scalars(
                    select(Job)
                    .where(Job.status.in_(_READY), Job.next_attempt_at <= _stamp(now))
                    .order_by(rank, Job.next_attempt_at, Job.target_id)
                    .limit(limit)
                )
            ]

    def retry(
        self,
        delivery: Delivery,
        now: datetime,
        *,
        key: str | None = None,
        request_hash: str | None = None,
        guard: Guard | None = None,
    ) -> Delivery:
        """Record a single human-confirmed retry. Do not reset the attempt history."""
        with self.sessions.begin() as session:

            def write() -> Delivery:
                row = _owned(session, delivery, ("FAILED", "UNKNOWN"))
                if not _current(session, row):
                    raise ExternalConflict
                if guard:
                    guard()
                row.manual = True
                return _release(row, now, "PENDING", "MANUAL_RETRY")

            return _commit_command(session, key, request_hash, now, write)

    def claim(
        self,
        delivery: Delivery,
        now: datetime,
        lease_seconds: int = 60,
        *,
        guard: Guard | None = None,
    ) -> Delivery:
        with self.sessions.begin() as session:
            row = _owned(session, delivery, _READY)
            if (
                not _current(session, row)
                or not row.next_attempt_at
                or row.next_attempt_at > _stamp(now)
                or lease_seconds <= 0
            ):
                raise ExternalConflict
            if guard:
                guard()
            row.revision += 1
            row.status, row.reason = "CLAIMED", "CLAIMED"
            row.lease_id = str(uuid4())
            row.lease_until = _stamp(now + timedelta(seconds=lease_seconds))
            row.updated_at = _stamp(now)
            row.next_attempt_at = None
            return _snapshot(Delivery, row)

    def defer(
        self,
        delivery: Delivery,
        now: datetime,
        status: str,
        reason: str,
        seconds: int = 30,
    ) -> Delivery:
        if status not in ("HOLD", "SUPPRESSED"):
            raise ValueError("invalid admission decision")
        with self.sessions.begin() as session:
            row = _owned(session, delivery, (*_READY, "CLAIMED"))
            if row.started_at:
                raise ExternalConflict
            return _release(row, now, status, reason, seconds)

    def start(
        self,
        delivery: Delivery,
        now: datetime,
        *,
        guard: Guard | None = None,
    ) -> Delivery:
        """The intent to send must commit before any transport can see the message."""
        with self.sessions.begin() as session:
            row = _owned(session, delivery, ("CLAIMED",))
            if row.started_at or row.lease_until <= _stamp(now) or not _current(session, row):
                raise ExternalConflict
            if guard:
                guard()
            row.revision += 1
            row.attempts += 1
            row.reason = "IN_FLIGHT"
            row.started_at = row.updated_at = _stamp(now)
            session.add(
                History(
                    delivery_id=row.delivery_id,
                    number=row.attempts,
                    destination_id=row.destination_id,
                    destination_revision=row.destination_revision,
                    status="IN_FLIGHT",
                    reason="IN_FLIGHT",
                    started_at=row.started_at,
                )
            )
            return _snapshot(Delivery, row)

    def commence(
        self,
        delivery: Delivery,
        now: datetime,
        *,
        guard: Callable[[Session], None],
    ) -> Delivery:
        """The send-start boundary, committed immediately before transport I/O.

        Target edits, revocations and recovery need the same SQLite writer. Any of
        them committed earlier is visible to ``guard`` and denies the send. Any later
        one is ordered after this commit. Only this returned revision may finish.
        The transaction closes before the caller awaits the network.
        """
        with self.sessions.begin() as session:
            row = _owned(session, delivery, ("CLAIMED",))
            attempt = session.get(History, (row.delivery_id, row.attempts))
            if not row.started_at or not attempt or attempt.status != "IN_FLIGHT":
                raise ExternalConflict
            guard(session)
            row.revision += 1
            row.updated_at = _stamp(now)
            return _snapshot(Delivery, row)

    def admit(
        self,
        delivery: Delivery,
        *,
        guard: Callable[[Session], None],
    ) -> None:
        """Final pre-content admission for exactly this committed send-start lease.

        Runs after transport setup, before any content is submitted. The lease, its
        revision and the ``guard`` are checked in one short writer transaction, so a
        recovery, revocation or target edit is either visible here or ordered after
        it. Nothing is written: the revision stays the one ``finish`` must present.
        The transaction closes before the caller resumes transport I/O.
        """
        with self.sessions.begin() as session:
            row = _owned(session, delivery, ("CLAIMED",))
            attempt = session.get(History, (row.delivery_id, row.attempts))
            if (
                not row.started_at
                or not attempt
                or attempt.status != "IN_FLIGHT"
                or _snapshot(Delivery, row) != delivery
            ):
                raise ExternalConflict
            guard(session)

    def abort_unsent(
        self,
        delivery: Delivery,
        now: datetime,
        status: str,
        reason: str,
    ) -> Delivery:
        """Undo only this lease's intent, before a transport was called. Never used on recovery."""
        if status not in ("HOLD", "SUPPRESSED"):
            raise ValueError("invalid admission decision")
        with self.sessions.begin() as session:
            row = _owned(session, delivery, ("CLAIMED",))
            attempt = session.get(History, (row.delivery_id, row.attempts))
            if not row.started_at or not attempt or attempt.status != "IN_FLIGHT":
                raise ExternalConflict
            session.delete(attempt)
            row.attempts -= 1
            if not _current(session, row):
                return _release(row, now, "SUPPRESSED", "TARGET_CHANGED")
            return _release(row, now, status, reason, 30)

    def finish(
        self,
        delivery: Delivery,
        now: datetime,
        status: str,
        reason: str,
    ) -> Delivery:
        if status not in ("SENT", "FAILED", "RETRY_WAIT", "UNKNOWN"):
            raise ValueError("invalid external transport outcome")
        with self.sessions.begin() as session:
            row = _owned(session, delivery, ("CLAIMED",))
            return _complete(session, row, now, status, reason)

    def recover(self, now: datetime, *, startup: bool = False) -> int:
        """At owner startup all old leases are orphaned. Never auto-resend a started attempt."""
        query = select(Job).where(Job.status == "CLAIMED")
        if not startup:
            query = query.where(Job.lease_until <= _stamp(now))
        with self.sessions() as session:
            if not session.scalar(query.limit(1)):
                return 0
        with self.sessions.begin() as session:
            _take_writer(session)
            abandoned = session.scalars(query).all()
            reason = "INTERRUPTED" if startup else "LEASE_EXPIRED"
            for row in abandoned:
                if row.started_at:
                    _complete(session, row, now, "UNKNOWN", reason)
                elif _current(session, row):
                    _release(row, now, "PENDING", reason)
                else:
                    _release(row, now, "SUPPRESSED", "TARGET_CHANGED")
            return len(abandoned)
