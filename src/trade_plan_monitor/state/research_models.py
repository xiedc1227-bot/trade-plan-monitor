"""Durable research metadata, separate from activation and simulation state."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from trade_plan_monitor.state.models import Base


class MarketSeries(Base):
    __tablename__ = "market_series"
    series_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(9))
    interval: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(64))
    basis_id: Mapped[str] = mapped_column(String(128))
    cutoff: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(40))


class MarketSeriesHead(Base):
    __tablename__ = "market_series_heads"
    __table_args__ = (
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
    symbol: Mapped[str] = mapped_column(String(9), primary_key=True)
    interval: Mapped[str] = mapped_column(String(16), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_revision: Mapped[int] = mapped_column(Integer)
    published_revision: Mapped[int] = mapped_column(Integer)
    dirty: Mapped[bool] = mapped_column(Boolean)
    series_hash: Mapped[str] = mapped_column(String(64), ForeignKey("market_series.series_hash"))
    changes_json: Mapped[str] = mapped_column(Text, default="{}")
    first_date: Mapped[str] = mapped_column(String(10))
    last_date: Mapped[str] = mapped_column(String(10))


class ResearchDocument(Base):
    __tablename__ = "research_documents"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('SNAPSHOT','REPORT_PREVIEW','REPORT','PLAN_INPUT',"
            "'CONFIRMED_INPUT','PROPOSAL')",
            name="ck_research_document_kind",
        ),
        CheckConstraint(
            "kind <> 'CONFIRMED_INPUT' OR parent_id IS NOT NULL", name="ck_confirmation_parent"
        ),
        Index("ix_research_documents_symbol_date", "symbol", "as_of", "document_id"),
        Index(
            "uq_research_confirmed_child",
            "parent_id",
            unique=True,
            sqlite_where=text("kind = 'CONFIRMED_INPUT'"),
        ),
    )
    document_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_documents.document_id")
    )
    symbol: Mapped[str] = mapped_column(String(9))
    as_of: Mapped[str] = mapped_column(String(40))
    schema_version: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[str] = mapped_column(Text)
    series_hash: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("market_series.series_hash")
    )
    created_at: Mapped[str] = mapped_column(String(40))


class ResearchJob(Base):
    __tablename__ = "research_jobs"
    __table_args__ = (
        UniqueConstraint("kind", "idempotency_key", name="uq_research_job_request"),
        Index("ix_research_jobs_status", "status", "created_at"),
    )
    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    request_id: Mapped[str] = mapped_column(String(128), default="")
    request_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(32))
    stage: Mapped[str] = mapped_column(String(64))
    warnings_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[str] = mapped_column(String(40))
    result_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_documents.document_id")
    )
    provider_id: Mapped[str | None] = mapped_column(String(36))
    model_binding_hash: Mapped[str | None] = mapped_column(String(64))
    preview_hash: Mapped[str | None] = mapped_column(String(64))
    request_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("research_documents.document_id")
    )
    dispatch_started_at: Mapped[str | None] = mapped_column(String(40))
    started_at: Mapped[str | None] = mapped_column(String(40))
    finished_at: Mapped[str | None] = mapped_column(String(40))
    usage: Mapped[str] = mapped_column(Text, default="{}")
    error_code: Mapped[str | None] = mapped_column(String(128))


class ResearchImport(Base):
    __tablename__ = "research_imports"
    __table_args__ = (UniqueConstraint("plan_version_id", name="uq_research_import_draft"),)
    import_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    proposal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("research_documents.document_id")
    )
    provider_id: Mapped[str] = mapped_column(String(36))
    model_binding_hash: Mapped[str] = mapped_column(String(64))
    original_source_hash: Mapped[str] = mapped_column(String(64))
    submitted_source_hash: Mapped[str | None] = mapped_column(String(64))
    extraction_id: Mapped[str | None] = mapped_column(String(36))
    plan_version_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("plan_version.id"))
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
