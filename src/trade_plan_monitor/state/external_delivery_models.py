"""SQLAlchemy metadata for independent, recipient-bound external notification delivery."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from trade_plan_monitor.state.models import Base


class NotificationTarget(Base):
    __tablename__ = "notification_targets"
    __table_args__ = (
        CheckConstraint(
            "revision > 0 AND destination_revision > 0 AND cursor >= 0",
            name="ck_notification_target_revision",
        ),
        CheckConstraint(
            "length(binding_ref) BETWEEN 15 AND 142 AND "
            "substr(binding_ref,1,14) = 'notifications/' AND "
            "substr(binding_ref,15) NOT GLOB '*[^-A-Za-z0-9_]*'",
            name="ck_notification_local_ref",
        ),
    )
    target_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(16))
    alias: Mapped[str] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(Boolean)
    active: Mapped[bool] = mapped_column(Boolean)
    categories: Mapped[str] = mapped_column(Text)
    symbols: Mapped[str] = mapped_column(Text)
    destination_id: Mapped[str] = mapped_column(String(128))
    destination_revision: Mapped[int] = mapped_column(Integer)
    credential_ref: Mapped[str] = mapped_column("binding_ref", String(142))
    cursor: Mapped[int] = mapped_column(Integer)


class ExternalDelivery(Base):
    __tablename__ = "external_deliveries"
    __table_args__ = (
        UniqueConstraint("event_id", "target_id", name="uq_external_event_target"),
        CheckConstraint(
            "revision > 0 AND target_revision > 0 AND destination_revision > 0 AND attempts >= 0",
            name="ck_external_delivery_revision",
        ),
        CheckConstraint(
            "status IN ('PENDING','HOLD','CLAIMED','SENT','RETRY_WAIT','FAILED',"
            "'SUPPRESSED','UNKNOWN')",
            name="ck_external_delivery_status",
        ),
        CheckConstraint(
            "(status = 'CLAIMED' AND lease_id IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (status != 'CLAIMED' AND lease_id IS NULL AND lease_until IS NULL"
            " AND started_at IS NULL)",
            name="ck_external_delivery_lease",
        ),
        Index("ix_external_due", "status", "next_attempt_at", "target_id"),
        Index("ix_external_target", "target_id", "status"),
        Index("ix_external_lease", "status", "lease_until"),
    )
    delivery_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("alert_event.id"))
    target_id: Mapped[str] = mapped_column(ForeignKey("notification_targets.target_id"))
    target_revision: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(16))
    alias: Mapped[str] = mapped_column(String(128))
    destination_id: Mapped[str] = mapped_column(String(128))
    destination_revision: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer)
    manual: Mapped[bool] = mapped_column(Boolean)
    next_attempt_at: Mapped[str | None] = mapped_column(String(40))
    lease_id: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[str | None] = mapped_column(String(40))
    started_at: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))


class ExternalDeliveryAttempt(Base):
    __tablename__ = "external_delivery_attempts"
    __table_args__ = (
        CheckConstraint(
            "number > 0 AND destination_revision > 0", name="ck_external_attempt_number"
        ),
        CheckConstraint(
            "status IN ('IN_FLIGHT','SENT','FAILED','RETRY_WAIT','UNKNOWN')",
            name="ck_external_attempt_status",
        ),
    )
    delivery_id: Mapped[str] = mapped_column(
        ForeignKey("external_deliveries.delivery_id"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    destination_id: Mapped[str] = mapped_column(String(128))
    destination_revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[str] = mapped_column(String(40))
    finished_at: Mapped[str | None] = mapped_column(String(40))
