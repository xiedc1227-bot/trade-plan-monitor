"""Synthetic daily alerts committed using the same outbox as live evaluations."""

from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from trade_plan_monitor.notifications.daily_models import (
    DailyAlertEvent,
    DailyAlertPayload,
    daily_alert_key,
)
from trade_plan_monitor.notifications.outbox import AlertOutbox

NOW = datetime(2026, 11, 3, 10, 15, tzinfo=ZoneInfo("Asia/Shanghai"))


def daily_payload(side="BUY", *, symbol="001234.SZ", now=NOW, exception=False) -> DailyAlertPayload:
    cause = str(uuid4())
    confirmed = now.date() - timedelta(days=1)
    plan_hash = "a" * 64
    reminder = side == "REMINDER"
    qty = None if reminder else 100
    simulated = 0 if reminder else 200
    risk = {"core_qty": 100, "tactical_qty": 0} if side == "RISK_EXIT" else None
    return DailyAlertPayload(
        event_id=uuid4(),
        dedup_key=daily_alert_key(cause, plan_hash, side, simulated, qty, risk, confirmed),
        plan_id="test-plan",
        plan_version=1,
        plan_hash=plan_hash,
        plan_version_id=str(uuid4()),
        review_id=str(uuid4()),
        activation_revision=1,
        symbol=symbol,
        name="Private name",
        signal_type=side,
        severity="RISK" if risk or reminder else "ACTION",
        trading_date=now.date(),
        evaluated_at=now,
        cause_id=cause,
        rule_id="internal-rule",
        alert_kind=("EXCEPTION_REVIEW" if exception else "RISK_ALERT" if reminder else None),
        confirmed_trade_date=confirmed,
        execution_date=None if reminder else now.date(),
        quantity=qty,
        simulated_qty=simulated,
        risk_scope=risk,
        evidence=({"cost": "private evidence", "url": "https://example.invalid/private"},),
        next_step="REVIEW_ALERT"
        if reminder
        else ("REVIEW_RISK_EXIT" if risk else "CONFIRM_SIMULATED_TRADE"),
    )


def append_event(sessions, side="BUY", **kwargs) -> DailyAlertEvent:
    payload = daily_payload(side, **kwargs)
    with sessions.begin() as session:
        return AlertOutbox(
            session, clock=lambda: payload.evaluated_at, id_factory=lambda: str(uuid4())
        ).enqueue_daily(payload)


def save_target(store, **kwargs):
    defaults = {
        "channel": "WEBHOOK",
        "alias": "desk",
        "destination_id": "dest_a",
        "destination_revision": 1,
        "credential_ref": "notifications/desk",
        "enabled": True,
        "categories": ("TRADE", "RISK", "REMINDER"),
        "symbols": (),
        "now": NOW,
    }
    return store.save(**(defaults | kwargs))
