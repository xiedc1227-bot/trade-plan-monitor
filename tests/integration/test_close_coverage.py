"""Audit recorded closes offline without changing the ledger or calling a provider."""

import pytest
from sqlalchemy import text
from tests.integration.test_completed_close_restart import (  # noqa: F401
    CLOSE,
    SYMBOL,
    activate,
    chain,
)

from trade_plan_monitor.runtime import close_coverage

FRIDAY = CLOSE.date()
NIGHT = CLOSE.replace(hour=23, minute=30)
MONDAY = CLOSE.replace(day=21, hour=15, minute=20)
SET = "UPDATE daily_plan_record SET payload_json = {} WHERE kind = 'EVALUATION'"


def audit(chain, now=NIGHT):  # noqa: F811
    ledger, calls = chain.ledger(), list(chain.sdk.calls)
    with chain.plans._unit_of_work() as work:
        result = close_coverage.audit_closes(work, now)
    assert chain.ledger() == ledger
    assert list(chain.sdk.calls) == calls
    assert set(result) == {SYMBOL}
    return result[SYMBOL]


def mutate(chain, statement):  # noqa: F811
    with chain.plans._unit_of_work() as work:
        assert work.daily.session.execute(text(statement)).rowcount > 0
        work.commit()


def assert_covered(coverage):
    assert coverage.expected == (FRIDAY,)
    assert not (coverage.missing or coverage.incomplete or coverage.late
                or coverage.unknown_calendar)


@pytest.mark.parametrize("close", ["14.98", "12.29", "11.20"], ids=["clear", "reminder", "risk"])
def test_proven_outcomes_cover_the_session(chain, close):  # noqa: F811
    chain.sdk.close = close
    with chain.client:
        activate(chain)
        assert audit(chain, CLOSE.replace(hour=14, minute=30)).expected == ()
        chain.evaluate_close()
        assert_covered(audit(chain))


def test_current_head_does_not_hide_a_missed_session(chain):  # noqa: F811
    with chain.client:
        activate(chain)
        chain.evaluate_close(MONDAY)
        coverage = audit(chain, NIGHT.replace(day=21))
        assert coverage.expected == (FRIDAY, MONDAY.date())
        assert coverage.missing == (FRIDAY,)


def test_failed_attempt_stays_a_gap_until_a_retry_succeeds(chain):  # noqa: F811
    with chain.client:
        activate(chain)
        chain.sdk.failure = "missing"
        chain.evaluate_close(CLOSE.replace(hour=16))
        coverage = audit(chain)
        assert coverage.missing + coverage.incomplete == (FRIDAY,)
        chain.sdk.failure = None
        chain.evaluate_close()
        assert_covered(audit(chain))


@pytest.mark.parametrize("statement", [
    pytest.param("DELETE FROM daily_plan_record WHERE kind = 'EVALUATION' "
                 "AND id NOT LIKE 'evaluation-head-%'", id="only-mutable-head"),
    *(pytest.param(SET.format(f"json_set(payload_json, '$.{key}', {value})"), id=key)
      for key, value in {
          "activation_revision": "999", "plan_version_id": "'other'", "plan_hash": "'other'",
          "symbol": "'000001.SZ'", "content_hash": "'other'",
          "review_id": "'other'", "minute_target": "json('{}')",
      }.items()),
])
def test_unrelated_records_leave_the_session_missing(chain, statement):  # noqa: F811
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        assert_covered(audit(chain))
        mutate(chain, statement)
        assert audit(chain).missing == (FRIDAY,)


@pytest.mark.parametrize("expression", [
    pytest.param("json_set(payload_json, '$.risk_evaluations[0].activation_revision', 999)",
                 id="risk-from-another-activation"),
    pytest.param("json_set(payload_json, '$.alerts[0].evidence[0].operands[0]', '99999')",
                 id="unrelated-price"),
    pytest.param("json_set(payload_json, '$.daily_evidence.bars[#-1].volume_shares', 31415926)",
                 id="different-volume-same-bar-id"),
    pytest.param("json_remove(payload_json, '$.risk_evaluations')", id="clear-without-proof"),
    pytest.param("json_set(payload_json, '$.alerts[0].evidence', json('[]'))",
                 id="empty-reminder-evidence"),
    pytest.param("json_set(payload_json, '$.alerts[0].evidence[0].bar_ids[0]', 'other')",
                 id="unrelated-bar"),
    pytest.param("json_set(payload_json, '$.daily_evidence.symbol', '000001.SZ')",
                 id="other-symbol"),
    pytest.param("json_set(payload_json, '$.daily_evidence', 'malformed')", id="malformed"),
    pytest.param("json_remove(payload_json, '$.runtime_generation')", id="no-generation"),
    pytest.param("json_set(payload_json, '$.evaluated_at', '2026-12-18T15:19:59+08:00')",
                 id="before-first-attempt"),
])
def test_unproven_evidence_is_never_complete(chain, expression):  # noqa: F811
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        assert_covered(audit(chain))
        mutate(chain, SET.format(expression))
        coverage = audit(chain)
        assert coverage.expected == (FRIDAY,)
        assert coverage.missing + coverage.incomplete == (FRIDAY,)


@pytest.mark.parametrize("limit", ["MAX_PLANS", "MAX_EVALUATIONS"])
def test_overflow_fails_closed(chain, monkeypatch, limit):  # noqa: F811
    with chain.client:
        activate(chain)
        chain.evaluate_close()
        monkeypatch.setattr(close_coverage, limit, 0)
        with pytest.raises(ValueError, match="CLOSE_COVERAGE_.*_LIMIT"):
            audit(chain)
