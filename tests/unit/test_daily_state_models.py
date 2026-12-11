"""Corrupt stored enums, quantities and future evidence fail closed."""

from datetime import datetime

import pytest

from trade_plan_monitor.decision.daily_lifecycle import expire_daily_signal
from trade_plan_monitor.state.daily_state_models import DailyFactState, DailySignalState
from trade_plan_monitor.web.routers.daily_plans import DailySignalApiView


def signal_payload():
    return {
        "signal_id": "signal",
        "rule_id": "low-buy",
        "side": "BUY",
        "bucket": "TACTICAL",
        "lineage": "synthetic-daily",
        "state": "READY",
        "planned_qty": 100,
        "simulated_qty": 0,
        "confirmed_trade_date": "2026-09-18",
        "execution_date": "2026-09-22",
        "evidence_fingerprint": "a" * 64,
        "evidence": [],
        "plan_version_id": "synthetic-version",
        "review_id": "synthetic-review",
        "basis_id": "synthetic-basis",
        "executable_qty": 100,
        "blockers": [],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"state": "GUESS_READY"},
        {"simulated_qty": 101},
        {"simulated_qty": True},
        {"remaining_qty": 100},
        {"executable_qty": 101},
    ],
)
def test_signal_record_rejects_corrupt_consumption_and_enum(change):
    with pytest.raises(ValueError):
        DailySignalState.model_validate({**signal_payload(), **change})


@pytest.fixture
def intraday_signal_payload():
    return {
        **signal_payload(),
        "confirmed_at": "2026-09-18T10:00:00+08:00",
        "confirmation_kind": "COMPLETED_BAR_CLOSE",
        "execution_date": "2026-09-18",
        "execution_window": "CURRENT_SESSION",
        "execution_expires_at": "2026-09-18T10:15:00+08:00",
    }


def test_signal_round_trips_optional_intraday_cutoff_and_expires_at_boundary(
    intraday_signal_payload,
):
    legacy = DailySignalState.model_validate(signal_payload()).model_dump()
    assert "execution_expires_at" not in legacy
    assert "executionExpiresAt" not in DailySignalApiView.model_validate(legacy).model_dump(
        mode="json", by_alias=True,
    )

    signal = DailySignalState.model_validate(intraday_signal_payload)
    stored = signal.model_dump(mode="json")
    cutoff = intraday_signal_payload["execution_expires_at"]
    assert stored["execution_expires_at"] == cutoff
    response = DailySignalApiView.model_validate(signal.model_dump()).model_dump(
        mode="json", by_alias=True,
    )
    assert response["executionExpiresAt"] == cutoff
    assert "execution_expires_at" not in response

    assert (
        expire_daily_signal(stored, datetime.fromisoformat("2026-09-18T10:14:59+08:00")) == stored
    )
    expired = DailySignalState.model_validate(
        expire_daily_signal(stored, datetime.fromisoformat(cutoff))
    )
    assert expired.state == "EXPIRED"
    assert expired.executable_qty == 0
    assert expired.execution_expires_at == datetime.fromisoformat(cutoff)


@pytest.mark.parametrize("change", [
    {"confirmed_at": None},
    {"execution_window": "NEXT_EXCHANGE_SESSION_ONLY", "execution_date": "2026-09-22",
     "execution_expires_at": "2026-09-22T10:15:00+08:00"},
    {"execution_expires_at": "2026-09-22T10:15:00+08:00"},
    {"execution_expires_at": "2026-09-18T10:00:00+08:00"},
])
def test_signal_rejects_inconsistent_intraday_cutoff(intraday_signal_payload, change):
    with pytest.raises(ValueError, match="inconsistent atomic consumption/window"):
        DailySignalState.model_validate({**intraday_signal_payload, **change})


def test_fact_verification_time_cannot_precede_publication_or_availability():
    with pytest.raises(ValueError):
        DailyFactState.model_validate(
            {
                "plan_version_id": "version",
                "content_hash": "a" * 64,
                "kind": "TRADABILITY",
                "trade_date": "2026-09-22",
                "signal_id": None,
                "prior_signal_id": None,
                "evidence": "Synthetic official verification evidence",
                "verified": True,
                "verified_at": "2026-09-22T10:00:00+08:00",
                "available_at": "2026-09-22T09:00:00+08:00",
                "official_evidence": {
                    "issuer": "Synthetic exchange",
                    "document_title": "Synthetic document",
                    "document_url": "https://exchange.example.test/notice",
                    "published_at": "2026-09-22T11:00:00+08:00",
                    "verified_at": "2026-09-22T10:00:00+08:00",
                    "applicable_assertion": "Synthetic official thesis invalidation.",
                },
            }
        )
