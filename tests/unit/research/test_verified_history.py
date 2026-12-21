"""Offline daily verification, including gaps around an exchange holiday."""

from datetime import datetime
from decimal import Decimal

import pytest

from trade_plan_monitor.market_data.verified_history import (
    ResearchMarketError,
    history_is_current,
    rebuild_verified_history,
)
from trade_plan_monitor.runtime.clock import SHANGHAI


def _bar(day, symbol):
    return {
        "symbol": symbol,
        "trade_date": day,
        "open_fen": 1000,
        "close_fen": 1001,
        "high_fen": 1020,
        "low_fen": 980,
        "volume_shares": 500,
        "amount_yuan": "5000",
        "is_official": True,
        "received_at": "2026-09-22T09:30:00+08:00",
    }


@pytest.fixture
def sample():
    sessions = ["2026-09-16", "2026-09-17", "2026-09-18"]
    previous = "2026-09-15"
    calendar = []
    for n in range(16, 23):
        day = f"2026-09-{n}"
        opened = day in sessions or n == 22
        calendar.append({
            "exchange": "SZSE", "cal_date": day, "is_open": opened,
            "previous_trade_date": previous,
        })
        if opened:
            previous = day
    return {
        "symbol": "001234.SZ",
        "identity": None,
        "provider": "Tushare",
        "calendar": calendar,
        "calendarThrough": "2026-09-22",
        "cutoff": "2026-09-22T09:30:00+08:00",
        "raw": [_bar(day, "001234.SZ") for day in sessions],
        "sessionDates": sessions,
        "suspendedDates": [],
        "factors": {sessions[0]: "1", sessions[1]: "1.2", sessions[2]: "2"},
        "adjustmentAsOf": sessions[-1],
        "quoteBasisFactor": "2",
    }


@pytest.mark.parametrize(("symbol", "exchange"), [("600000.SH", "SSE"), ("001234.SZ", "SZSE")])
def test_rebuild_uses_confirmed_basis_and_latest_closed_session(sample, symbol, exchange):
    sample["symbol"] = symbol
    for row in sample["raw"]:
        row["symbol"] = symbol
    for row in sample["calendar"]:
        row["exchange"] = exchange
    payload = rebuild_verified_history(sample)
    series = payload["series"]
    assert series["symbol"] == symbol
    assert series["bars"][-1]["trade_date"] == "2026-09-18"
    assert Decimal(series["bars"][0]["close"]) == Decimal("500.5")
    assert series["session_dates"] == sample["sessionDates"]
    assert rebuild_verified_history(payload) == payload
    assert "series" not in sample
    assert history_is_current(payload, datetime(2026, 9, 22, 14, 59, tzinfo=SHANGHAI))
    assert not history_is_current(payload, datetime(2026, 9, 22, 15, tzinfo=SHANGHAI))
    assert not history_is_current(payload, datetime(2026, 9, 23, 9, tzinfo=SHANGHAI))


def test_holiday_keeps_previous_official_close(sample):
    sample["calendar"][-1]["is_open"] = False
    payload = rebuild_verified_history(sample)
    assert history_is_current(payload, datetime(2026, 9, 22, 17, tzinfo=SHANGHAI))


def test_calendar_must_cover_every_day_with_one_exchange_and_correct_links(sample):
    rows = sample["calendar"]
    for bad in [
        rows[:1] + rows[2:],
        rows[:-1],
        [*rows[:-1], {**rows[-1], "exchange": "SSE"}],
        [*rows[:-1], {**rows[-1], "previous_trade_date": "2026-09-17"}],
    ]:
        with pytest.raises(ResearchMarketError, match="DAILY_CALENDAR_GAP"):
            rebuild_verified_history({**sample, "calendar": bad})


def test_unknown_gap_is_not_inferred_to_be_suspension(sample):
    sample["raw"].pop(1)
    with pytest.raises(ResearchMarketError, match="DAILY_SESSION_OR_SUSPENSION_UNVERIFIED"):
        rebuild_verified_history(sample)
    sample["suspendedDates"] = ["2026-09-17"]
    result = rebuild_verified_history(sample)
    assert result["series"]["suspended_dates"] == ["2026-09-17"]
    assert len(result["series"]["bars"]) == 2


@pytest.mark.parametrize(
    ("proven", "accepted"),
    [
        (["2026-09-17"], True),
        ([], False),
        (["2026-09-16"], False),
        (["2026-09-17", "2026-09-17"], False),
    ],
)
def test_provider_suspension_provenance_is_a_labelled_subset(sample, proven, accepted):
    sample["raw"].pop(1)
    sample["suspendedDates"] = ["2026-09-17"]
    sample["providerSuspendedDates"] = proven
    if accepted:
        result = rebuild_verified_history(sample)
        assert result["providerSuspendedDates"] == proven
        assert rebuild_verified_history(result) == result
    else:
        with pytest.raises(
            ResearchMarketError, match="DAILY_SESSION_OR_SUSPENSION_UNVERIFIED",
        ):
            rebuild_verified_history(sample)
    # Provenance never explains a gap the suspension claim itself does not cover.
    with pytest.raises(ResearchMarketError, match="DAILY_SESSION_OR_SUSPENSION_UNVERIFIED"):
        rebuild_verified_history({**sample, "suspendedDates": []})


@pytest.mark.parametrize("invalid", [None, "0", "NaN", "-1"])
def test_missing_or_invalid_factor_never_falls_back_to_raw_prices(sample, invalid):
    if invalid is None:
        del sample["factors"]["2026-09-17"]
    else:
        sample["factors"]["2026-09-17"] = invalid
    with pytest.raises(ResearchMarketError, match="PRICE_BASIS_UNVERIFIED"):
        rebuild_verified_history(sample)


def test_middle_row_rebuild_ignores_previous_derived_values(sample):
    old = rebuild_verified_history(sample)
    old["raw"][1]["close_fen"] = 1010
    updated = rebuild_verified_history(old)
    assert old["series"]["basis_id"] == updated["series"]["basis_id"]
    assert Decimal(updated["series"]["bars"][1]["close"]) == Decimal("606")
    assert old["series"]["bars"][1]["close"] != updated["series"]["bars"][1]["close"]


def test_unpublished_close_does_not_reuse_yesterdays_bar(sample):
    sample["raw"].pop()
    with pytest.raises(ResearchMarketError, match="OFFICIAL_CLOSE_UNAVAILABLE"):
        rebuild_verified_history(sample)


def test_reject_unverified_sources_and_suspended_session_with_existing_bar(sample):
    for patch in (
        {"quoteBasisFactor": "1.9"},
        {"adjustmentAsOf": "2026-09-17"},
        {"symbol": "430001.BJ"},
        {"symbol": "000001.SZ"},
        {"suspendedDates": ["2026-09-17"]},
        {"raw": [{**sample["raw"][-1], "is_official": False}]},
    ):
        with pytest.raises(ResearchMarketError):
            rebuild_verified_history({**sample, **patch})


def test_same_value_duplicate_factor_evidence_replays_unchanged(sample):
    sample["factors"]["2026-09-17"] = "1.2"
    # Leading zero and reversed order: forms need Decimal equality, not verbatim text.
    sample["factorDuplicateEvidence"] = {"2026-09-17": ["1.20", "1.2", "01.2"]}
    plain = rebuild_verified_history({
        k: v for k, v in sample.items() if k != "factorDuplicateEvidence"
    })
    result = rebuild_verified_history(sample)
    assert result["factorDuplicateEvidence"] == {"2026-09-17": ["1.20", "1.2", "01.2"]}
    assert result["series"] == plain["series"]
    assert rebuild_verified_history(result) == result
    assert "factorDuplicateEvidence" not in plain


@pytest.mark.parametrize(
    "evidence",
    [
        {},
        [],
        {"2026-09-17": ["1.2", "1.3"]},
        {"2026-09-17": ["1.2"]},
        {"2026-09-17": "1.2"},
        {"2026-09-17": ["1.2", 1.2]},
        {"2026-09-17": ["1.20", "1.21"]},
        {"2026-09-17": ["1.2", "NaN"]},
        {"2026-09-17": ["1.2", "0"]},
        {"2026-09-19": ["1", "1.0"]},
        {"2026-09-17T00:00": ["1.2", "1.20"]},
    ],
)
def test_conflicting_or_malformed_duplicate_evidence_is_rejected(sample, evidence):
    sample["factorDuplicateEvidence"] = evidence
    with pytest.raises(ResearchMarketError):
        rebuild_verified_history(sample)


def test_evidence_left_stale_by_a_factor_correction_is_rejected(sample):
    sample["factorDuplicateEvidence"] = {"2026-09-17": ["1.2", "1.20"]}
    rebuild_verified_history(sample)
    sample["factors"]["2026-09-17"] = "1.5"
    with pytest.raises(ResearchMarketError, match="PRICE_BASIS_UNVERIFIED"):
        rebuild_verified_history(sample)
