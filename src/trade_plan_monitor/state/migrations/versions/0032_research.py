"""Freeze verified series, research jobs, evidence and draft provenance."""

from alembic import op
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)

revision = "0032_research"
down_revision = "0031_official_close_revocation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "market_series",
        Column("series_hash", String(64), primary_key=True),
        Column("symbol", String(9), nullable=False),
        Column("interval", String(16), nullable=False),
        Column("source", String(64), nullable=False),
        Column("basis_id", String(128), nullable=False),
        Column("cutoff", String(40), nullable=False),
        Column("payload", Text, nullable=False),
        Column("created_at", String(40), nullable=False),
    )
    op.create_table(
        "market_series_heads",
        Column("symbol", String(9), primary_key=True),
        Column("interval", String(16), primary_key=True),
        Column("source", String(64), primary_key=True),
        Column("source_revision", Integer, nullable=False),
        Column("published_revision", Integer, nullable=False),
        Column("dirty", Boolean, nullable=False),
        Column("series_hash", String(64), ForeignKey("market_series.series_hash"), nullable=False),
        Column("changes_json", Text, nullable=False),
        Column("first_date", String(10), nullable=False),
        Column("last_date", String(10), nullable=False),
        CheckConstraint(
            "published_revision >= 1 AND source_revision >= published_revision",
            name="ck_market_series_revision",
        ),
        CheckConstraint(
            "(dirty = 1 AND source_revision > published_revision) OR "
            "(dirty = 0 AND source_revision = published_revision)",
            name="ck_market_series_dirty",
        ),
    )
    op.create_table(
        "research_documents",
        Column("document_id", String(36), primary_key=True),
        Column("kind", String(32), nullable=False),
        Column("parent_id", String(36), ForeignKey("research_documents.document_id")),
        Column("symbol", String(9), nullable=False),
        Column("as_of", String(40), nullable=False),
        Column("schema_version", String(64), nullable=False),
        Column("content_hash", String(64), nullable=False),
        Column("payload", Text, nullable=False),
        Column("series_hash", String(64), ForeignKey("market_series.series_hash")),
        Column("created_at", String(40), nullable=False),
        CheckConstraint(
            "kind IN ('SNAPSHOT','REPORT_PREVIEW','REPORT','PLAN_INPUT',"
            "'CONFIRMED_INPUT','PROPOSAL')",
            name="ck_research_document_kind",
        ),
        CheckConstraint(
            "kind <> 'CONFIRMED_INPUT' OR parent_id IS NOT NULL", name="ck_confirmation_parent"
        ),
    )
    op.create_index(
        "ix_research_documents_symbol_date",
        "research_documents",
        ["symbol", "as_of", "document_id"],
    )
    op.create_index(
        "uq_research_confirmed_child",
        "research_documents",
        ["parent_id"],
        unique=True,
        sqlite_where=text("kind = 'CONFIRMED_INPUT'"),
    )
    op.create_table(
        "research_jobs",
        Column("job_id", String(36), primary_key=True),
        Column("kind", String(32), nullable=False),
        Column("idempotency_key", String(128), nullable=False),
        Column("request_hash", String(64), nullable=False),
        Column("request_id", String(128), nullable=False),
        Column("request_json", Text, nullable=False),
        Column("status", String(32), nullable=False),
        Column("stage", String(64), nullable=False),
        Column("warnings_json", Text, nullable=False),
        Column("created_at", String(40), nullable=False),
        Column("result_id", String(36), ForeignKey("research_documents.document_id")),
        Column("provider_id", String(36)),
        Column("model_binding_hash", String(64)),
        Column("preview_hash", String(64)),
        Column("request_document_id", String(36), ForeignKey("research_documents.document_id")),
        Column("dispatch_started_at", String(40)),
        Column("started_at", String(40)),
        Column("finished_at", String(40)),
        Column("usage", Text, nullable=False),
        Column("error_code", String(128)),
        UniqueConstraint("kind", "idempotency_key", name="uq_research_job_request"),
    )
    op.create_index("ix_research_jobs_status", "research_jobs", ["status", "created_at"])
    op.create_table(
        "research_imports",
        Column("import_id", String(36), primary_key=True),
        Column(
            "proposal_id", String(36), ForeignKey("research_documents.document_id"), nullable=False
        ),
        Column("provider_id", String(36), nullable=False),
        Column("model_binding_hash", String(64), nullable=False),
        Column("original_source_hash", String(64), nullable=False),
        Column("submitted_source_hash", String(64)),
        Column("extraction_id", String(36)),
        Column("plan_version_id", String(36), ForeignKey("plan_version.id")),
        Column("edited", Boolean, nullable=False),
        UniqueConstraint("plan_version_id", name="uq_research_import_draft"),
    )
    for table in ("market_series", "research_documents"):
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER immutable_{table}_{operation} BEFORE {operation} ON {table} "
                "BEGIN SELECT RAISE(ABORT, 'immutable research evidence'); END"
            )
    op.execute(
        "CREATE TRIGGER immutable_import_binding BEFORE UPDATE OF plan_version_id "
        "ON research_imports WHEN OLD.plan_version_id IS NOT NULL "
        "AND NEW.plan_version_id IS NOT OLD.plan_version_id "
        "BEGIN SELECT RAISE(ABORT, 'research import already bound'); END"
    )


def downgrade():
    tables = (
        "research_imports",
        "research_jobs",
        "research_documents",
        "market_series_heads",
        "market_series",
    )
    for table in tables:
        if op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() is not None:
            raise RuntimeError("0032 refuses to discard market or research evidence")
    for table in tables:
        op.drop_table(table)
