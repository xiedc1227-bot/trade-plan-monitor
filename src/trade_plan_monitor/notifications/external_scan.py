"""Project committed outbox rows onto the local subscriptions, without any dispatch I/O."""

import json
from uuid import uuid4

from sqlalchemy import inspect, select, text, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from trade_plan_monitor.notifications.daily_models import DailyAlertEvent
from trade_plan_monitor.notifications.external_models import Target
from trade_plan_monitor.notifications.external_render import external_category
from trade_plan_monitor.notifications.outbox import OutboxStorageError, _event_from_row
from trade_plan_monitor.state.external_delivery_models import ExternalDelivery, NotificationTarget
from trade_plan_monitor.state.models import AlertEvent


def read_daily(row: AlertEvent | None) -> DailyAlertEvent | None:
    """Reuse the outbox identity and rendering checks. Historical formats have no authority."""
    if row is None:
        return None
    try:
        payload = json.loads(row.payload_json)
        if not isinstance(payload, dict) or payload.get("payload_schema_version") != (
            "daily-simulation-alert-v1"
        ):
            return None
        event = _event_from_row(row)
    except OutboxStorageError, ValueError, KeyError, TypeError, RecursionError:
        return None
    return event if type(event) is DailyAlertEvent else None


def scan_target(sessions: sessionmaker[Session], target: Target, at: str, limit: int) -> int:
    """Decode before writing. Only the original subscription and cursor may advance."""
    if not 1 <= limit <= 1000:
        raise ValueError("invalid external scan limit")
    filters = (
        NotificationTarget.target_id == target.target_id,
        NotificationTarget.revision == target.revision,
        NotificationTarget.active.is_(True),
        NotificationTarget.enabled.is_(True),
    )
    with sessions() as session:
        saved = session.scalar(select(NotificationTarget).where(*filters))
        if saved is None:
            return 0
        cursor = saved.cursor
        rows = session.scalars(
            select(AlertEvent)
            .where(AlertEvent.sequence > cursor)
            .order_by(AlertEvent.sequence)
            .limit(limit)
        ).all()
        if not rows:
            return 0
        # A private replay also uses the native outbox schema. Only the monitor's
        # migrated database is a source of externally deliverable events.
        if not inspect(session.connection()).has_table("alembic_version") or not session.scalar(
            text("SELECT version_num FROM alembic_version LIMIT 1")
        ):
            return 0

    categories = json.loads(saved.categories)
    symbols = json.loads(saved.symbols)
    jobs = []
    for row in rows:
        event = read_daily(row)
        if (
            not event
            or external_category(event) not in categories
            or (symbols and event.symbol not in symbols)
        ):
            continue
        jobs.append(
            dict(
                delivery_id=str(uuid4()),
                event_id=row.id,
                target_id=saved.target_id,
                target_revision=saved.revision,
                alias=saved.alias,
                channel=saved.channel,
                destination_id=saved.destination_id,
                destination_revision=saved.destination_revision,
                revision=1,
                attempts=0,
                manual=False,
                status="PENDING",
                reason="PENDING",
                created_at=at,
                updated_at=at,
                next_attempt_at=at,
            )
        )

    with sessions.begin() as session:
        moved = session.execute(
            update(NotificationTarget)
            .where(*filters, NotificationTarget.cursor == cursor)
            .values(cursor=rows[-1].sequence)
        )
        if not moved.rowcount or not jobs:
            return 0
        table = ExternalDelivery.__table__
        statement = insert(table).on_conflict_do_nothing(index_elements=["event_id", "target_id"])
        return session.execute(statement, jobs).rowcount
