"""Store an immutable rule revocation and its reviewed successor binding."""

import sqlalchemy as sa
from alembic import op

revision = "0031_official_close_revocation"
down_revision = "0030_buy_suspension"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "official_close_rule_withdrawal",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("owner_plan_version_id", sa.String(36), sa.ForeignKey("plan_version.id"),
                  nullable=False),
        sa.Column("symbol", sa.String(9), nullable=False),
        sa.Column("rule_id", sa.String(128), nullable=False),
        sa.Column("evidence_json", sa.Text, nullable=False),
        sa.Column("evidence_hash", sa.String(64), nullable=False),
    )
    op.create_index("ix_official_close_rule_withdrawal_symbol",
                    "official_close_rule_withdrawal", ["symbol"])
    op.create_table(
        "frozen_rule_recovery",
        sa.Column("plan_version_id", sa.String(36), sa.ForeignKey("plan_version.id"),
                  primary_key=True),
        sa.Column("binding_hash", sa.String(64), nullable=False),
    )


def downgrade():
    for table in ("official_close_rule_withdrawal", "frozen_rule_recovery"):
        if op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
            raise RuntimeError("downgrade would discard official close revocation evidence")
    op.drop_table("frozen_rule_recovery")
    op.drop_table("official_close_rule_withdrawal")
