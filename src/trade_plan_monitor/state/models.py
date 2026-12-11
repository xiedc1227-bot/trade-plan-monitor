"""SQLAlchemy metadata for the monitor's approved SQLite baseline."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ID_LENGTH = 36
HASH_LENGTH = 64
SYMBOL_LENGTH = 9
TIMESTAMP_LENGTH = 40


class PlanVersionStatus(StrEnum):
    """Lifecycle metadata for immutable plan-version payloads."""

    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"


class PlanReviewOrigin(StrEnum):
    """How one immutable plan version obtained its activation-review state."""

    LEGACY_PENDING = "LEGACY_PENDING"
    MANUAL = "MANUAL"
    AI_EXTRACTION = "AI_EXTRACTION"
    AI_EDITED = "AI_EDITED"
    AI_REIMPORT = "AI_REIMPORT"


class IdempotencyStatus(StrEnum):
    """Durable request-claim lifecycle."""

    PENDING = "PENDING"
    COMPLETED = "COMPLETED"


class PositionBucket(StrEnum):
    """User-maintained lot bucket used by deterministic position policies."""

    CORE = "CORE"
    TACTICAL = "TACTICAL"


class EvaluationKind(StrEnum):
    """Lossless persisted discriminator for decision evaluation identities."""

    INTRADAY = "INTRADAY"
    OFFICIAL_CLOSE = "OFFICIAL_CLOSE"


class SymbolHealthStatus(StrEnum):
    """Runtime-owned per-symbol health vocabulary persisted by strategy state."""

    STARTING = "STARTING"
    LIVE = "LIVE"
    STALE = "STALE"
    GAPPED = "GAPPED"
    DEGRADED = "DEGRADED"
    BLOCKED = "BLOCKED"
    CLOSE_PENDING = "CLOSE_PENDING"


class Base(DeclarativeBase):
    """Declarative base shared by all persistence models."""


class PlanSource(Base):
    __tablename__ = "plan_source"

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    source_text: Mapped[str] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class PlanVersion(Base):
    __tablename__ = "plan_version"
    __table_args__ = (
        UniqueConstraint("plan_id", "version", name="uq_plan_version_identity"),
        CheckConstraint("version >= 1", name="ck_plan_version_version_positive"),
        CheckConstraint("revision >= 0", name="ck_plan_version_revision_nonnegative"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(128))
    version: Mapped[int] = mapped_column(Integer)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH))
    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    status: Mapped[str] = mapped_column(String(32))
    payload_json: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(ForeignKey("plan_source.id"))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class PlanVersionReview(Base):
    """Persist bounded review state without changing immutable plan bytes."""

    __tablename__ = "plan_version_review"

    plan_version_id: Mapped[str] = mapped_column(
        ForeignKey("plan_version.id", ondelete="CASCADE"),
        primary_key=True,
    )
    review_issues_json: Mapped[str] = mapped_column(Text)


class OfficialCloseRuleWithdrawal(Base):
    __tablename__ = "official_close_rule_withdrawal"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner_plan_version_id: Mapped[str] = mapped_column(ForeignKey("plan_version.id"))
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), index=True)
    rule_id: Mapped[str] = mapped_column(String(128))
    evidence_json: Mapped[str] = mapped_column(Text)
    evidence_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))


class FrozenRuleRecovery(Base):
    __tablename__ = "frozen_rule_recovery"

    plan_version_id: Mapped[str] = mapped_column(ForeignKey("plan_version.id"), primary_key=True)
    binding_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))


class StoredPlanExtractionReview(Base):
    """Immutable server-owned review facts for one successful AI extraction."""

    __tablename__ = "plan_extraction_review"
    __table_args__ = (Index("ix_plan_extraction_review_draft_hash", "draft_hash"),)

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    model: Mapped[str] = mapped_column(String(200))
    prompt_version: Mapped[str] = mapped_column(String(64))
    source_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    draft_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    review_issues_json: Mapped[str] = mapped_column(Text)
    mapping_json: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    review_evidence_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    required_issues_json: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class PlanReviewProvenance(Base):
    """Source/content binding and trusted confirmation for one plan version."""

    __tablename__ = "plan_review_provenance"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('LEGACY_PENDING', 'MANUAL', 'AI_EXTRACTION', 'AI_EDITED', 'AI_REIMPORT')",
            name="ck_plan_review_provenance_origin",
        ),
        CheckConstraint(
            "(origin IN ('LEGACY_PENDING', 'MANUAL') AND extraction_id IS NULL) OR "
            "(origin IN ('AI_EXTRACTION', 'AI_EDITED', 'AI_REIMPORT') "
            "AND extraction_id IS NOT NULL)",
            name="ck_plan_review_provenance_extraction_identity",
        ),
        Index("uq_plan_review_provenance_review_id", "review_id", unique=True),
    )

    plan_version_id: Mapped[str] = mapped_column(
        ForeignKey("plan_version.id", ondelete="CASCADE"),
        primary_key=True,
    )
    origin: Mapped[str] = mapped_column(String(32))
    extraction_id: Mapped[str | None] = mapped_column(
        ForeignKey("plan_extraction_review.id"),
    )
    source_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    draft_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    confirmed_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    content_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    review_evidence_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    mapping_json: Mapped[str | None] = mapped_column(Text)
    required_issues_json: Mapped[str | None] = mapped_column(Text)
    resolutions_json: Mapped[str | None] = mapped_column(Text)
    review_id: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    review_revision: Mapped[int] = mapped_column(Integer, default=0)


class PlanActivationState(Base):
    """Retain the monotone activation revision while a symbol is inactive."""

    __tablename__ = "plan_activation_state"
    __table_args__ = (
        CheckConstraint(
            "revision >= 0",
            name="ck_plan_activation_state_revision_nonnegative",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    plan_version_id: Mapped[str | None] = mapped_column(ForeignKey("plan_version.id"))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    changed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class ActivePlan(Base):
    __tablename__ = "active_plan"
    __table_args__ = (CheckConstraint("revision >= 0", name="ck_active_plan_revision_nonnegative"),)

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    plan_version_id: Mapped[str] = mapped_column(ForeignKey("plan_version.id"), unique=True)
    activated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    revision: Mapped[int] = mapped_column(Integer, default=0)


class AlertEvent(Base):
    __tablename__ = "alert_event"
    __table_args__ = (
        UniqueConstraint("sequence", name="uq_alert_event_sequence"),
        UniqueConstraint("dedup_key", name="uq_alert_event_dedup_key"),
        CheckConstraint("sequence >= 1", name="ck_alert_event_sequence_positive"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer)
    dedup_key: Mapped[str] = mapped_column(String(HASH_LENGTH))
    payload_json: Mapped[str] = mapped_column(Text)
    message_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    acknowledged_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))


class AlertDeliveryEligibility(Base):
    """Recovery classification receipts, never standing channel-send permits."""

    __tablename__ = "alert_delivery_eligibility"
    __table_args__ = (
        CheckConstraint("schema_version = 1", name="ck_delivery_eligibility_schema"),
        CheckConstraint("revision >= 0", name="ck_delivery_eligibility_revision"),
        CheckConstraint(
            "status IN ('HOLD', 'ELIGIBLE', 'SUPPRESS')", name="ck_delivery_eligibility_status",
        ),
        CheckConstraint(
            "delivery_class IN ('INTRADAY_ACTIONABLE', 'STATE_RISK')",
            name="ck_delivery_eligibility_class",
        ),
        CheckConstraint(
            "status != 'ELIGIBLE' OR (barrier_json IS NOT NULL AND result_hash IS NOT NULL)",
            name="ck_delivery_eligibility_evidence",
        ),
        CheckConstraint(
            "delivery_class != 'STATE_RISK' OR expires_at IS NULL",
            name="ck_delivery_eligibility_risk_expiry",
        ),
    )

    event_id: Mapped[str] = mapped_column(ForeignKey("alert_event.id"), primary_key=True)
    schema_version: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    delivery_class: Mapped[str] = mapped_column(String(32))
    source_cutoff: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    expires_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(64))
    barrier_json: Mapped[str | None] = mapped_column(Text)
    result_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class MonitorEvent(Base):
    """Append-only business event used for durable monitor invalidation."""

    __tablename__ = "monitor_event"
    __table_args__ = (
        Index("ix_monitor_event_aggregate_sequence", "aggregate_id", "sequence"),
        UniqueConstraint("sequence", name="uq_monitor_event_sequence"),
        CheckConstraint("sequence >= 1", name="ck_monitor_event_sequence_positive"),
        CheckConstraint(
            "event_type IN ("
            "'symbol.snapshot.updated', "
            "'symbol.health.updated', "
            "'alert.created', "
            "'alert.acknowledged', "
            "'plan.extraction.updated', "
            "'plan.activated', "
            "'plan.deactivated', "
            "'position.updated', "
            "'ai.provider.updated', "
            "'system.health.updated', "
            "'market.index.updated')",
            name="ck_monitor_event_type",
        ),
        CheckConstraint("schema_version = 1", name="ck_monitor_event_schema_version"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[int] = mapped_column(Integer)
    aggregate_id: Mapped[str] = mapped_column(String(128))
    payload_json: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class MonitorSequence(Base):
    """Singleton high-water mark that survives monitor-event retention."""

    __tablename__ = "monitor_sequence"
    __table_args__ = (
        CheckConstraint("singleton_id = 1", name="ck_monitor_sequence_singleton"),
        CheckConstraint("last_sequence >= 0", name="ck_monitor_sequence_nonnegative"),
    )

    singleton_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_sequence: Mapped[int] = mapped_column(Integer)


class DeliveryAttempt(Base):
    __tablename__ = "delivery_attempt"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "channel",
            "attempt",
            name="uq_delivery_attempt_identity",
        ),
        CheckConstraint("attempt >= 1", name="ck_delivery_attempt_attempt_positive"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("alert_event.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(16))
    attempt: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32))
    response_code: Mapped[int | None] = mapped_column(Integer)
    next_retry_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    delivered_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    error_code: Mapped[str | None] = mapped_column(String(64))


class PositionLot(Base):
    __tablename__ = "position_lot"
    __table_args__ = (
        Index("ix_position_lot_symbol", "symbol"),
        CheckConstraint("bucket IN ('CORE', 'TACTICAL')", name="ck_position_lot_bucket"),
        CheckConstraint("quantity > 0", name="ck_position_lot_quantity_positive"),
        CheckConstraint(
            "remaining_qty >= 0 AND remaining_qty <= quantity",
            name="ck_position_lot_remaining_range",
        ),
        CheckConstraint("cost_fen > 0", name="ck_position_lot_cost_positive"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH))
    bucket: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[int] = mapped_column(Integer)
    remaining_qty: Mapped[int] = mapped_column(Integer)
    acquired_trade_date: Mapped[date] = mapped_column(Date)
    cost_fen: Mapped[int] = mapped_column(Integer)
    related_alert_id: Mapped[str | None] = mapped_column(ForeignKey("alert_event.id"))
    closed_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))


class PositionInventoryState(Base):
    """Monotonic ledger revision used to fence inventory-dependent decisions."""

    __tablename__ = "position_inventory_state"
    __table_args__ = (
        CheckConstraint("revision >= 0", name="ck_position_inventory_state_revision"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)


class PositionOpeningBalance(Base):
    """Ordinary settled opening inventory without fabricated trade facts."""

    __tablename__ = "position_opening_balance"
    __table_args__ = (
        CheckConstraint("original_qty > 0", name="ck_position_opening_balance_positive"),
        CheckConstraint(
            "remaining_qty >= 0 AND remaining_qty <= original_qty",
            name="ck_position_opening_balance_remaining",
        ),
        CheckConstraint("revision >= 0", name="ck_position_opening_balance_revision"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), index=True)
    original_qty: Mapped[int] = mapped_column(Integer)
    remaining_qty: Mapped[int] = mapped_column(Integer)
    sellable_from: Mapped[date] = mapped_column(Date)
    confirmation_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    closed_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))


class PositionInventoryConfirmation(Base):
    """Latest complete-ledger assertion for one symbol."""

    __tablename__ = "position_inventory_confirmation"
    __table_args__ = (
        CheckConstraint("total_qty >= 0", name="ck_inventory_confirmation_total"),
        CheckConstraint(
            "sellable_qty >= 0 AND sellable_qty <= total_qty",
            name="ck_inventory_confirmation_sellable",
        ),
        CheckConstraint(
            "inventory_revision >= 0",
            name="ck_inventory_confirmation_revision",
        ),
        CheckConstraint(
            "complete_registration = 1",
            name="ck_inventory_confirmation_complete",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    confirmation_id: Mapped[str] = mapped_column(String(ID_LENGTH), unique=True)
    as_of_trade_date: Mapped[date] = mapped_column(Date)
    confirmed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    inventory_revision: Mapped[int] = mapped_column(Integer)
    total_qty: Mapped[int] = mapped_column(Integer)
    sellable_qty: Mapped[int] = mapped_column(Integer)
    included_lot_ids_json: Mapped[str] = mapped_column(Text)
    opening_balance_ids_json: Mapped[str] = mapped_column(Text)
    complete_registration: Mapped[bool] = mapped_column(Boolean)


class ZoneEpisode(Base):
    __tablename__ = "zone_episode"
    __table_args__ = (
        CheckConstraint("episode_low_fen > 0", name="ck_zone_episode_low_positive"),
        CheckConstraint("bars_since_low >= 0", name="ck_zone_episode_bars_nonnegative"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH))
    zone: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    episode_low_fen: Mapped[int] = mapped_column(Integer)
    bars_since_low: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32))
    alerted_signal: Mapped[str | None] = mapped_column(String(64))
    last_processed_bucket_end: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class RiskState(Base):
    __tablename__ = "risk_state"
    __table_args__ = (
        CheckConstraint("prior_close_fen > 0", name="ck_risk_state_close_positive"),
        CheckConstraint("revision >= 0", name="ck_risk_state_revision_nonnegative"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    status: Mapped[str] = mapped_column(String(32))
    breach_trade_date: Mapped[date | None] = mapped_column(Date)
    prior_close_fen: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class ManualEventRisk(Base):
    """A user-confirmed event-risk assertion scoped to one plan content revision."""

    __tablename__ = "manual_event_risk"
    __table_args__ = (
        CheckConstraint(
            "status IN ('CLEAR', 'RISK_PRESENT')",
            name="ck_manual_event_risk_status",
        ),
        CheckConstraint(
            "revision >= 0",
            name="ck_manual_event_risk_revision_nonnegative",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    status: Mapped[str] = mapped_column(String(16))
    expires_on: Mapped[date] = mapped_column(Date)
    confirmed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    revision: Mapped[int] = mapped_column(Integer, default=0)


class EvaluationLedger(Base):
    __tablename__ = "evaluation_ledger"
    __table_args__ = (
        Index(
            "uq_evaluation_ledger_identity_hash",
            "plan_hash",
            "symbol",
            "evaluation_kind",
            "target_value",
            "formula_version",
            "result_hash",
            unique=True,
        ),
        CheckConstraint(
            "evaluation_kind IN ('INTRADAY', 'OFFICIAL_CLOSE')",
            name="ck_evaluation_ledger_kind",
        ),
        CheckConstraint(
            "(evaluation_kind = 'INTRADAY' "
            "AND length(target_value) = 25 "
            "AND substr(target_value, 11, 1) = 'T' "
            "AND substr(target_value, 20, 6) = '+08:00') "
            "OR (evaluation_kind = 'OFFICIAL_CLOSE' "
            "AND length(target_value) = 10 "
            "AND substr(target_value, 5, 1) = '-' "
            "AND substr(target_value, 8, 1) = '-')",
            name="ck_evaluation_ledger_target_shape",
        ),
    )

    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    evaluation_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    target_value: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    formula_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    result_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    evaluated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class ExplicitEvaluationLedger(Base):
    """Immutable explicit-rules-v1 result keyed by activation-aware target identity."""

    __tablename__ = "explicit_evaluation_ledger"
    __table_args__ = (
        CheckConstraint(
            "execution_version = 'explicit-rules-v1'",
            name="ck_explicit_evaluation_execution_version",
        ),
        CheckConstraint(
            "activation_revision >= 0 AND (inventory_revision IS NULL OR inventory_revision >= 0)",
            name="ck_explicit_evaluation_revisions",
        ),
        CheckConstraint(
            "manual_event_risk_revision IS NULL OR manual_event_risk_revision >= 0",
            name="ck_explicit_evaluation_manual_risk_revision",
        ),
        CheckConstraint(
            "length(plan_hash) = 64 AND length(result_hash) = 64",
            name="ck_explicit_evaluation_hashes",
        ),
    )

    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    target_value: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    execution_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    activation_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    result_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    result_json: Mapped[str] = mapped_column(Text)
    inventory_revision: Mapped[int | None] = mapped_column(Integer)
    manual_event_risk_revision: Mapped[int | None] = mapped_column(Integer)
    evaluated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class ExplicitRuleOccurrenceState(Base):
    """Durable repeat-policy state scoped to one active explicit plan revision."""

    __tablename__ = "explicit_rule_occurrence_state"
    __table_args__ = (
        CheckConstraint(
            "activation_revision >= 0 AND revision >= 1",
            name="ck_explicit_rule_occurrence_revisions",
        ),
        CheckConstraint(
            "has_emitted = 1 AND last_emitted_bucket_end IS NOT NULL",
            name="ck_explicit_rule_occurrence_emitted",
        ),
    )

    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    activation_revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    has_emitted: Mapped[bool] = mapped_column(Boolean)
    last_emitted_bucket_end: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class EvaluationResult(Base):
    """Immutable complete decision result attached to an existing ledger claim."""

    __tablename__ = "evaluation_result"
    __table_args__ = (
        ForeignKeyConstraint(
            (
                "plan_hash",
                "symbol",
                "evaluation_kind",
                "target_value",
                "formula_version",
                "result_hash",
            ),
            (
                "evaluation_ledger.plan_hash",
                "evaluation_ledger.symbol",
                "evaluation_ledger.evaluation_kind",
                "evaluation_ledger.target_value",
                "evaluation_ledger.formula_version",
                "evaluation_ledger.result_hash",
            ),
            name="fk_evaluation_result_ledger",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "plan_hash",
            "symbol",
            "evaluation_kind",
            "target_value",
            "formula_version",
            "result_hash",
            name="uq_evaluation_result_identity_hash",
        ),
        CheckConstraint(
            "evaluation_kind IN ('INTRADAY', 'OFFICIAL_CLOSE')",
            name="ck_evaluation_result_kind",
        ),
        CheckConstraint(
            "(evaluation_kind = 'INTRADAY' "
            "AND length(target_value) = 25 "
            "AND substr(target_value, 11, 1) = 'T' "
            "AND substr(target_value, 20, 6) = '+08:00') "
            "OR (evaluation_kind = 'OFFICIAL_CLOSE' "
            "AND length(target_value) = 10 "
            "AND substr(target_value, 5, 1) = '-' "
            "AND substr(target_value, 8, 1) = '-')",
            name="ck_evaluation_result_target_shape",
        ),
        CheckConstraint("length(result_hash) = 64", name="ck_evaluation_result_hash"),
        CheckConstraint("schema_version = 1", name="ck_evaluation_result_schema_version"),
    )

    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    evaluation_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    target_value: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    formula_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    result_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    result_json: Mapped[str] = mapped_column(Text)
    position_lots_json: Mapped[str] = mapped_column(Text)
    evaluated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    source_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    schema_version: Mapped[int] = mapped_column(Integer)


class SymbolDecisionHead(Base):
    """Current complete decision result and committed event for one symbol."""

    __tablename__ = "symbol_decision_head"
    __table_args__ = (
        ForeignKeyConstraint(
            (
                "plan_hash",
                "symbol",
                "evaluation_kind",
                "target_value",
                "formula_version",
                "result_hash",
            ),
            (
                "evaluation_result.plan_hash",
                "evaluation_result.symbol",
                "evaluation_result.evaluation_kind",
                "evaluation_result.target_value",
                "evaluation_result.formula_version",
                "evaluation_result.result_hash",
            ),
            name="fk_symbol_decision_head_result",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "event_sequence",
            name="uq_symbol_decision_head_event_sequence",
        ),
        CheckConstraint(
            "evaluation_kind IN ('INTRADAY', 'OFFICIAL_CLOSE')",
            name="ck_symbol_decision_head_kind",
        ),
        CheckConstraint(
            "(evaluation_kind = 'INTRADAY' "
            "AND length(target_value) = 25 "
            "AND substr(target_value, 11, 1) = 'T' "
            "AND substr(target_value, 20, 6) = '+08:00') "
            "OR (evaluation_kind = 'OFFICIAL_CLOSE' "
            "AND length(target_value) = 10 "
            "AND substr(target_value, 5, 1) = '-' "
            "AND substr(target_value, 8, 1) = '-')",
            name="ck_symbol_decision_head_target_shape",
        ),
        CheckConstraint(
            "event_sequence >= 1",
            name="ck_symbol_decision_head_event_sequence_positive",
        ),
        CheckConstraint(
            "activation_revision >= 1",
            name="ck_symbol_decision_head_activation_revision_positive",
        ),
        CheckConstraint(
            "length(result_hash) = 64",
            name="ck_symbol_decision_head_result_hash",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    evaluation_kind: Mapped[str] = mapped_column(String(16))
    target_value: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    formula_version: Mapped[str] = mapped_column(String(32))
    result_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    activation_revision: Mapped[int] = mapped_column(Integer)
    event_sequence: Mapped[int] = mapped_column(
        ForeignKey("monitor_event.sequence", ondelete="RESTRICT")
    )
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class SymbolHealthProjection(Base):
    """Complete current public health projection with a monotonic revision."""

    __tablename__ = "symbol_health_projection"
    __table_args__ = (
        CheckConstraint(
            "revision >= 1",
            name="ck_symbol_health_projection_revision_positive",
        ),
        CheckConstraint(
            "schema_version = 1",
            name="ck_symbol_health_projection_schema_version",
        ),
        CheckConstraint(
            "activation_revision >= 1",
            name="ck_symbol_health_projection_activation_revision_positive",
        ),
        CheckConstraint(
            "length(runtime_generation) = 36",
            name="ck_symbol_health_projection_runtime_generation_uuid",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    activation_revision: Mapped[int] = mapped_column(Integer)
    runtime_generation: Mapped[str] = mapped_column(String(36))
    projection_json: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    schema_version: Mapped[int] = mapped_column(Integer)


class PendingOfficialClose(Base):
    """Recoverable unresolved official-close identity and resume payload."""

    __tablename__ = "pending_official_close"
    __table_args__ = (
        UniqueConstraint("symbol", name="uq_pending_official_close_symbol"),
        CheckConstraint(
            "length(plan_hash) = 64",
            name="ck_pending_official_close_plan_hash",
        ),
    )

    plan_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    formula_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    pending_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class MarketIndexSnapshot(Base):
    """Immutable canonical market-index payload and all source identities."""

    __tablename__ = "market_index_snapshot"
    __table_args__ = (
        UniqueConstraint(
            "mapping_version",
            "index_code",
            "decision_cutoff",
            "request_set_hash",
            "provider_content_revision",
            name="uq_market_index_snapshot_cache_identity",
        ),
        UniqueConstraint(
            "mapping_version",
            "index_code",
            "decision_cutoff",
            "request_set_hash",
            "provider_content_revision",
            "snapshot_hash",
            name="uq_market_index_snapshot_head_target",
        ),
        CheckConstraint(
            "provider_content_revision >= 1",
            name="ck_market_index_snapshot_provider_revision_positive",
        ),
        CheckConstraint(
            "revision >= 1",
            name="ck_market_index_snapshot_revision_positive",
        ),
        CheckConstraint(
            "length(snapshot_hash) = 64 "
            "AND length(request_set_hash) = 64 "
            "AND length(bar_set_hash) = 64 "
            "AND length(formula_definition_hash) = 64",
            name="ck_market_index_snapshot_hashes",
        ),
        CheckConstraint(
            "schema_version = 1",
            name="ck_market_index_snapshot_schema_version",
        ),
    )

    snapshot_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    mapping_version: Mapped[str] = mapped_column(String(32))
    index_code: Mapped[str] = mapped_column(String(16))
    decision_cutoff: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    request_set_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    provider_content_revision: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    bar_set_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    formula_definition_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    snapshot_json: Mapped[str] = mapped_column(Text)
    observed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    schema_version: Mapped[int] = mapped_column(Integer)


class MarketIndexSnapshotHead(Base):
    """Current snapshot per mapping/index/cutoff/request-set domain."""

    __tablename__ = "market_index_snapshot_head"
    __table_args__ = (
        ForeignKeyConstraint(
            (
                "mapping_version",
                "index_code",
                "decision_cutoff",
                "request_set_hash",
                "provider_content_revision",
                "snapshot_hash",
            ),
            (
                "market_index_snapshot.mapping_version",
                "market_index_snapshot.index_code",
                "market_index_snapshot.decision_cutoff",
                "market_index_snapshot.request_set_hash",
                "market_index_snapshot.provider_content_revision",
                "market_index_snapshot.snapshot_hash",
            ),
            name="fk_market_index_snapshot_head_payload",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "provider_content_revision >= 1",
            name="ck_market_index_snapshot_head_provider_revision_positive",
        ),
        CheckConstraint(
            "length(snapshot_hash) = 64 AND length(request_set_hash) = 64",
            name="ck_market_index_snapshot_head_hashes",
        ),
    )

    mapping_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    index_code: Mapped[str] = mapped_column(String(16), primary_key=True)
    decision_cutoff: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    request_set_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    provider_content_revision: Mapped[int] = mapped_column(Integer)
    snapshot_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class MarketIndexAcquisitionState(Base):
    """Bounded latest attempt, separate from the effective quotation head."""

    __tablename__ = "market_index_acquisition_state"
    mapping_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    index_code: Mapped[str] = mapped_column(String(16), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(HASH_LENGTH))
    decision_cutoff: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    request_set_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    observed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    snapshot_hash: Mapped[str] = mapped_column(
        String(HASH_LENGTH), ForeignKey("market_index_snapshot.snapshot_hash", ondelete="RESTRICT")
    )
    health: Mapped[str] = mapped_column(String(16))
    issues_json: Mapped[str] = mapped_column(Text)
    sequence: Mapped[int] = mapped_column(Integer)
    source_identity: Mapped[str | None] = mapped_column(String(HASH_LENGTH), nullable=True)
    effective_source_identity: Mapped[str | None] = mapped_column(
        String(HASH_LENGTH), nullable=True
    )
    effective_snapshot_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH), nullable=True)


class MarketIndexRecoveryState(Base):
    """Bounded transient retry budget persisted across runtime restarts."""

    __tablename__ = "market_index_recovery_state"
    __table_args__ = (
        CheckConstraint("attempts BETWEEN 0 AND 3", name="ck_index_recovery_attempts"),
    )

    index_code: Mapped[str] = mapped_column(String(16), primary_key=True)
    decision_cutoff: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    first_failed_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    attempts: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    kind: Mapped[str] = mapped_column(String(32), default="TRANSIENT", server_default="TRANSIENT")
    source_identity: Mapped[str | None] = mapped_column(String(HASH_LENGTH), nullable=True)


class AIProviderConfiguration(Base):
    """Persist only non-secret AI settings and secret lookup references."""

    __tablename__ = "ai_provider_configuration"
    __table_args__ = (
        CheckConstraint(
            "provider_type = 'OPENAI_COMPATIBLE'",
            name="ck_ai_provider_configuration_type",
        ),
        CheckConstraint(
            "key_ref GLOB 'ai/provider/*' AND length(key_ref) BETWEEN 13 AND 140",
            name="ck_ai_provider_configuration_key_ref",
        ),
        CheckConstraint(
            "environment_variable IS NULL OR ("
            "length(environment_variable) BETWEEN 1 AND 128 "
            "AND environment_variable NOT GLOB '*[^A-Za-z0-9_]*' "
            "AND substr(environment_variable, 1, 1) GLOB '[A-Za-z_]')",
            name="ck_ai_provider_configuration_environment_ref",
        ),
        CheckConstraint(
            "timeout_seconds BETWEEN 1 AND 120",
            name="ck_ai_provider_configuration_timeout",
        ),
        CheckConstraint(
            "max_retries BETWEEN 0 AND 2",
            name="ck_ai_provider_configuration_retries",
        ),
        CheckConstraint(
            "max_input_chars BETWEEN 1 AND 200000",
            name="ck_ai_provider_configuration_input_chars",
        ),
        CheckConstraint(
            "max_output_tokens BETWEEN 1 AND 16384",
            name="ck_ai_provider_configuration_output_tokens",
        ),
        CheckConstraint(
            "temperature_milli BETWEEN 0 AND 300",
            name="ck_ai_provider_configuration_temperature",
        ),
        CheckConstraint("enabled IN (0, 1)", name="ck_ai_provider_configuration_enabled"),
        CheckConstraint("revision >= 0", name="ck_ai_provider_configuration_revision"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100))
    provider_type: Mapped[str] = mapped_column(String(32))
    base_url: Mapped[str] = mapped_column(String(2048))
    model_name: Mapped[str] = mapped_column(String(200))
    key_ref: Mapped[str] = mapped_column(String(140))
    environment_variable: Mapped[str | None] = mapped_column(String(128))
    timeout_seconds: Mapped[int] = mapped_column(Integer)
    max_retries: Mapped[int] = mapped_column(Integer)
    max_input_chars: Mapped[int] = mapped_column(Integer)
    max_output_tokens: Mapped[int] = mapped_column(Integer)
    temperature_milli: Mapped[int] = mapped_column(Integer)
    prompt_version: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class ProviderHealth(Base):
    __tablename__ = "provider_health"
    __table_args__ = (
        CheckConstraint("latency_ms >= 0", name="ck_provider_health_latency_nonnegative"),
    )

    capability: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32))
    checked_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    latency_ms: Mapped[int] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(64))
    next_retry_at: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))


class SymbolHealth(Base):
    __tablename__ = "symbol_health"
    __table_args__ = (
        CheckConstraint("data_age_seconds >= 0", name="ck_symbol_health_age_nonnegative"),
        CheckConstraint("error_streak >= 0", name="ck_symbol_health_streak_nonnegative"),
        CheckConstraint("revision >= 0", name="ck_symbol_health_revision_nonnegative"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    status: Mapped[str] = mapped_column(String(32))
    latest_bar_end: Mapped[str | None] = mapped_column(String(TIMESTAMP_LENGTH))
    data_age_seconds: Mapped[int] = mapped_column(Integer)
    gap_json: Mapped[str] = mapped_column(Text)
    error_streak: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer, default=0)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str] = mapped_column(String(128))
    before_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    after_hash: Mapped[str | None] = mapped_column(String(HASH_LENGTH))
    details_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class MinuteBar(Base):
    """Durable normalized minute history keyed by source bar identity."""

    __tablename__ = "minute_bar"
    __table_args__ = (
        CheckConstraint(
            "low_fen > 0 AND low_fen <= open_fen AND low_fen <= close_fen "
            "AND high_fen >= open_fen AND high_fen >= close_fen",
            name="ck_minute_bar_ohlc",
        ),
        CheckConstraint("volume_shares >= 0", name="ck_minute_bar_volume_nonnegative"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    bar_end: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    open_fen: Mapped[int] = mapped_column(Integer)
    high_fen: Mapped[int] = mapped_column(Integer)
    low_fen: Mapped[int] = mapped_column(Integer)
    close_fen: Mapped[int] = mapped_column(Integer)
    volume_shares: Mapped[int] = mapped_column(Integer)
    amount_yuan: Mapped[str] = mapped_column(String(128))
    received_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class FiveMinuteBar(Base):
    """Deterministic derived bar keyed by end time and formula version."""

    __tablename__ = "five_minute_bar"
    __table_args__ = (
        CheckConstraint(
            "low_fen > 0 AND low_fen <= open_fen AND low_fen <= close_fen "
            "AND high_fen >= open_fen AND high_fen >= close_fen",
            name="ck_five_minute_bar_ohlc",
        ),
        CheckConstraint("volume_shares >= 0", name="ck_five_minute_bar_volume_nonnegative"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    bar_end: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH), primary_key=True)
    formula_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    open_fen: Mapped[int] = mapped_column(Integer)
    high_fen: Mapped[int] = mapped_column(Integer)
    low_fen: Mapped[int] = mapped_column(Integer)
    close_fen: Mapped[int] = mapped_column(Integer)
    volume_shares: Mapped[int] = mapped_column(Integer)
    amount_yuan: Mapped[str] = mapped_column(String(128))


class DailyBar(Base):
    """Provisional or official daily history kept as separate identities."""

    __tablename__ = "daily_bar"
    __table_args__ = (
        CheckConstraint("is_official IN (0, 1)", name="ck_daily_bar_is_official"),
        CheckConstraint(
            "low_fen > 0 AND low_fen <= open_fen AND low_fen <= close_fen "
            "AND high_fen >= open_fen AND high_fen >= close_fen",
            name="ck_daily_bar_ohlc",
        ),
        CheckConstraint("volume_shares >= 0", name="ck_daily_bar_volume_nonnegative"),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    is_official: Mapped[bool] = mapped_column(Boolean, primary_key=True)
    open_fen: Mapped[int] = mapped_column(Integer)
    high_fen: Mapped[int] = mapped_column(Integer)
    low_fen: Mapped[int] = mapped_column(Integer)
    close_fen: Mapped[int] = mapped_column(Integer)
    volume_shares: Mapped[int] = mapped_column(Integer)
    amount_yuan: Mapped[str] = mapped_column(String(128))
    received_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class TradingCalendar(Base):
    """Provider-supplied exchange calendar fact."""

    __tablename__ = "trading_calendar"
    __table_args__ = (CheckConstraint("is_open IN (0, 1)", name="ck_trading_calendar_is_open"),)

    exchange: Mapped[str] = mapped_column(String(8), primary_key=True)
    cal_date: Mapped[date] = mapped_column(Date, primary_key=True)
    is_open: Mapped[bool] = mapped_column(Boolean)
    previous_trade_date: Mapped[date | None] = mapped_column(Date)


class DailyPriceLimit(Base):
    """Provider-supplied daily price limits in integer fen."""

    __tablename__ = "daily_price_limit"
    __table_args__ = (
        CheckConstraint(
            "down_limit_fen > 0 AND up_limit_fen > down_limit_fen",
            name="ck_daily_price_limit_range",
        ),
    )

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    up_limit_fen: Mapped[int] = mapped_column(Integer)
    down_limit_fen: Mapped[int] = mapped_column(Integer)
    received_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class LatestQuote(Base):
    """Replaceable latest-minute projection; this table is not quote history."""

    __tablename__ = "latest_quote"
    __table_args__ = (CheckConstraint("price_fen > 0", name="ck_latest_quote_price_positive"),)

    symbol: Mapped[str] = mapped_column(String(SYMBOL_LENGTH), primary_key=True)
    price_fen: Mapped[int] = mapped_column(Integer)
    bar_end: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    received_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class RequestIdempotency(Base):
    __tablename__ = "request_idempotency"

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(HASH_LENGTH))
    status: Mapped[str] = mapped_column(String(32))
    response_code: Mapped[int | None] = mapped_column(Integer)
    response_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    updated_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


class RuntimeLiveness(Base):
    """One durable local-owner heartbeat, independent of provider availability."""

    __tablename__ = "runtime_liveness"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_runtime_liveness_singleton"),
        CheckConstraint("schema_version = 1", name="ck_runtime_liveness_schema"),
        CheckConstraint("revision >= 0", name="ck_runtime_liveness_revision"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    schema_version: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    last_alive_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))


__all__ = [
    "ActivePlan",
    "AIProviderConfiguration",
    "AlertEvent",
    "AuditLog",
    "Base",
    "DailyBar",
    "DailyPriceLimit",
    "DeliveryAttempt",
    "EvaluationKind",
    "EvaluationLedger",
    "EvaluationResult",
    "ExplicitEvaluationLedger",
    "ExplicitRuleOccurrenceState",
    "FiveMinuteBar",
    "LatestQuote",
    "MarketIndexSnapshot",
    "MarketIndexSnapshotHead",
    "MarketIndexAcquisitionState",
    "MarketIndexRecoveryState",
    "MinuteBar",
    "MonitorEvent",
    "MonitorSequence",
    "PlanActivationState",
    "PlanReviewOrigin",
    "PlanReviewProvenance",
    "PlanSource",
    "StoredPlanExtractionReview",
    "PlanVersion",
    "PlanVersionReview",
    "PlanVersionStatus",
    "PendingOfficialClose",
    "PositionBucket",
    "PositionInventoryConfirmation",
    "PositionInventoryState",
    "PositionLot",
    "PositionOpeningBalance",
    "ProviderHealth",
    "RequestIdempotency",
    "IdempotencyStatus",
    "RiskState",
    "RuntimeLiveness",
    "SymbolHealth",
    "SymbolDecisionHead",
    "SymbolHealthProjection",
    "SymbolHealthStatus",
    "TradingCalendar",
    "ZoneEpisode",
]


class ProviderRecoveryCheckpoint(Base):
    """Only bounded timing facts; no credentials, payloads, or provider messages."""

    __tablename__ = "provider_recovery_checkpoint"
    __table_args__ = (
        CheckConstraint("schema_version = 1", name="ck_provider_recovery_version"),
        CheckConstraint("failures BETWEEN 0 AND 16", name="ck_provider_recovery_failures"),
        CheckConstraint(
            "kind IN ('cooldown', 'permission', 'backoff')", name="ck_provider_recovery_kind"
        ),
    )

    provider_identity: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    scope_key: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    schema_version: Mapped[int] = mapped_column(Integer)
    retry_at: Mapped[str] = mapped_column(String(TIMESTAMP_LENGTH))
    failures: Mapped[int] = mapped_column(Integer)
    reason_code: Mapped[str] = mapped_column(String(32))
