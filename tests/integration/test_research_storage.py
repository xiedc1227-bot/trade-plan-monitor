"""M1 durable document integrity, claims and append-only ancestry."""

from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.research_models import ResearchDocument, ResearchJob
from trade_plan_monitor.state.research_repository import (
    ResearchRepository,
    canonical_json,
    content_hash,
)

NOW = "2026-11-09T09:00:00+08:00"


@pytest.fixture
def sessions(tmp_path):
    engine = create_sqlite_engine(tmp_path / "research.sqlite")
    try:
        upgrade_database(engine)
        yield create_session_factory(engine)
    finally:
        engine.dispose()


def _document(identifier, kind="PLAN_INPUT", parent=None):
    payload = {"price": Decimal("10.2000"), "evidence": ["open"]}
    return ResearchDocument(
        document_id=identifier,
        kind=kind,
        parent_id=parent,
        symbol="001234.SZ",
        as_of=NOW,
        schema_version="v1",
        created_at=NOW,
        content_hash=content_hash(payload),
        payload=canonical_json(payload),
    )


def test_decimal_hash_is_stable_and_document_resists_replacement(sessions):
    assert canonical_json({"z": "甲", "a": Decimal("1.200")}) == '{"a":"1.2","z":"甲"}'
    assert content_hash(Decimal("1.2")) == content_hash(Decimal("1.200"))
    with pytest.raises(ValueError):
        content_hash(Decimal("NaN"))
    with sessions.begin() as session:
        ResearchRepository(session).append_document(_document("input"))
    with sessions.begin() as session:
        saved = ResearchRepository(session).get_document("input")
        assert saved.payload == _document("input").payload
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.execute(text("UPDATE research_documents SET payload='{}'"))
    with pytest.raises(ValueError), sessions.begin() as session:
        bad = _document("bad")
        bad.payload = "{}"
        ResearchRepository(session).append_document(bad)


def test_confirmation_has_one_successor_and_parent_must_be_current(sessions):
    with sessions.begin() as session:
        repo = ResearchRepository(session)
        repo.append_document(_document("input"))
        repo.append_document(_document("accepted", "CONFIRMED_INPUT", "input"))
        repo.append_document(_document("revised", "CONFIRMED_INPUT", "accepted"))
    with pytest.raises(ValueError), sessions.begin() as session:
        ResearchRepository(session).append_document(_document("stale", "CONFIRMED_INPUT", "input"))


def test_integrity_checked_on_reopen_and_nested_credentials_never_persist(sessions):
    forbidden = {"metadata": {"api_key": "synthetic"}}
    with pytest.raises(ValueError, match="credential"), sessions.begin() as session:
        item = _document("unsafe")
        item.payload = canonical_json(forbidden)
        item.content_hash = content_hash(forbidden)
        ResearchRepository(session).append_document(item)
    with sessions.begin() as session:
        # Deliberately bypass the application writer to simulate corrupt input at rest.
        item = _document("bad")
        item.content_hash = "0" * 64
        session.add(item)
    with sessions() as session:
        repo = ResearchRepository(session)
        assert repo.get_document("unsafe") is None
        with pytest.raises(ValueError, match="hash mismatch"):
            repo.get_document("bad")


def test_job_idempotency_scoped_by_operation(sessions):
    def job(identifier, kind="SNAPSHOT"):
        return ResearchJob(
            job_id=identifier,
            kind=kind,
            status="QUEUED",
            stage="PREPARE",
            idempotency_key="key",
            request_hash=content_hash({}),
            created_at=NOW,
        )

    with sessions.begin() as session:
        session.add_all([job("one"), job("report", "REPORT")])
    with pytest.raises(IntegrityError), sessions.begin() as session:
        session.add(job("retry"))
    with sessions() as session:
        assert session.get(ResearchJob, "one").dispatch_started_at is None
