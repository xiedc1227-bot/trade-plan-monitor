"""Store independent external targets, committed event jobs and their network attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0033_external_delivery"
down_revision = "0032_research"
branch_labels = None
depends_on = None


def _destination():
    return (
        sa.Column("destination_id", sa.String(128), nullable=False),
        sa.Column("destination_revision", sa.Integer, nullable=False),
    )


def upgrade():
    op.create_table(
        "notification_targets",
        sa.Column("target_id", sa.String(36), primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("alias", sa.String(128), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("categories", sa.Text, nullable=False),
        sa.Column("symbols", sa.Text, nullable=False),
        *_destination(),
        sa.Column("binding_ref", sa.String(142), nullable=False),
        sa.Column("cursor", sa.Integer, nullable=False),
        sa.CheckConstraint(
            "revision > 0 AND destination_revision > 0 AND cursor >= 0",
            name="ck_notification_target_revision",
        ),
        sa.CheckConstraint(
            "length(binding_ref) BETWEEN 15 AND 142 AND "
            "substr(binding_ref,1,14) = 'notifications/' AND "
            "substr(binding_ref,15) NOT GLOB '*[^-A-Za-z0-9_]*'",
            name="ck_notification_local_ref",
        ),
    )
    op.create_table(
        "external_deliveries",
        sa.Column("delivery_id", sa.String(36), primary_key=True),
        sa.Column("event_id", sa.String(36), sa.ForeignKey("alert_event.id"), nullable=False),
        sa.Column(
            "target_id",
            sa.String(36),
            sa.ForeignKey("notification_targets.target_id"),
            nullable=False,
        ),
        sa.Column("target_revision", sa.Integer, nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("alias", sa.String(128), nullable=False),
        *_destination(),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("manual", sa.Boolean, nullable=False),
        sa.Column("next_attempt_at", sa.String(40)),
        sa.Column("lease_id", sa.String(36)),
        sa.Column("lease_until", sa.String(40)),
        sa.Column("started_at", sa.String(40)),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("event_id", "target_id", name="uq_external_event_target"),
        sa.CheckConstraint(
            "revision > 0 AND target_revision > 0 AND destination_revision > 0 AND attempts >= 0",
            name="ck_external_delivery_revision",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','HOLD','CLAIMED','SENT','RETRY_WAIT','FAILED',"
            "'SUPPRESSED','UNKNOWN')",
            name="ck_external_delivery_status",
        ),
        sa.CheckConstraint(
            "(status = 'CLAIMED' AND lease_id IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (status != 'CLAIMED' AND lease_id IS NULL AND lease_until IS NULL"
            " AND started_at IS NULL)",
            name="ck_external_delivery_lease",
        ),
    )
    op.create_index(
        "ix_external_due", "external_deliveries", ["status", "next_attempt_at", "target_id"]
    )
    op.create_index("ix_external_target", "external_deliveries", ["target_id", "status"])
    op.create_index("ix_external_lease", "external_deliveries", ["status", "lease_until"])
    op.create_table(
        "external_delivery_attempts",
        sa.Column(
            "delivery_id",
            sa.String(36),
            sa.ForeignKey("external_deliveries.delivery_id"),
            primary_key=True,
        ),
        sa.Column("number", sa.Integer, primary_key=True),
        *_destination(),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column("started_at", sa.String(40), nullable=False),
        sa.Column("finished_at", sa.String(40)),
        sa.CheckConstraint(
            "number > 0 AND destination_revision > 0", name="ck_external_attempt_number"
        ),
        sa.CheckConstraint(
            "status IN ('IN_FLIGHT','SENT','FAILED','RETRY_WAIT','UNKNOWN')",
            name="ck_external_attempt_status",
        ),
    )


def downgrade():
    tables = ("external_delivery_attempts", "external_deliveries", "notification_targets")
    for table in tables:
        if op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
            raise RuntimeError("0033 refuses to discard external delivery history")
    for table in tables:
        op.drop_table(table)
