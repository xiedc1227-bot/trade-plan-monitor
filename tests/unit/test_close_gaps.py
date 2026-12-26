"""Synthetic regression cases for official-close coverage classification."""

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from trade_plan_monitor.runtime.close_gaps import CloseCoverage, classify_closes

SHANGHAI = ZoneInfo("Asia/Shanghai")


def d(day: int) -> date:
    return date(2026, 3, day)


def at(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 3, day, hour, minute, second, tzinfo=SHANGHAI)


# Sessions on 2, 3 and 5 March; 4 March is a midweek holiday.
CALENDAR = [
    (d(2), True, date(2026, 2, 27)),
    (d(3), True, d(2)),
    (d(4), False, d(3)),
    (d(5), True, d(3)),
]


def classify(**overrides) -> CloseCoverage:
    arguments = {
        "start": d(2),
        "now": at(6, 9),
        "calendar": CALENDAR,
        "eligible": lambda day: True,
        "observations": [],
        "final_attempt": time(15, 30),
    }
    return classify_closes(**(arguments | overrides))


def classify_one(*observations: tuple[bool, datetime]) -> CloseCoverage:
    """Classify 2 March alone, as seen on 3 March at 09:00."""
    return classify(
        now=at(3, 9),
        observations=[(d(2), complete, when) for complete, when in observations],
    )


def test_open_days_expected_and_holiday_skipped():
    result = classify(observations=[(d(3), True, at(3, 15, 10))])
    assert result == CloseCoverage(
        expected=(d(2), d(3), d(5)),
        missing=(d(2), d(5)),
        incomplete=(),
        late=(),
        unknown_calendar=(),
    )


def test_result_is_frozen():
    with pytest.raises(FrozenInstanceError):
        classify().expected = ()


def test_input_order_is_irrelevant():
    assert classify(calendar=reversed(CALENDAR)) == classify()


def test_weekend_open_follows_calendar():
    result = classify(
        start=d(7),
        now=at(8, 9),
        calendar=[(d(6), True, d(5)), (d(7), True, d(6))],
    )
    assert result.expected == (d(7),)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (at(3, 15, 34, 59), (d(2),)),
        (at(3, 15, 35), (d(2), d(3))),
        (at(3, 15, 35).astimezone(UTC), (d(2), d(3))),
        (at(3, 23, 59, 59), (d(2), d(3))),
        (at(4, 0), (d(2), d(3))),
    ],
)
def test_grace_boundary_and_midnight(now, expected):
    assert classify(now=now).expected == expected


def test_custom_grace():
    result = classify(now=at(3, 15, 30), grace=timedelta(0))
    assert result.expected == (d(2), d(3))


def test_start_after_last_due_day_is_empty():
    assert classify(start=d(6)) == CloseCoverage((), (), (), (), ())


def test_only_eligible_open_dates_are_expected():
    result = classify(eligible=lambda day: day >= d(4))
    assert result.expected == result.missing == (d(5),)


@pytest.mark.parametrize(
    "calendar",
    [
        [row for row in CALENDAR if row[0] != d(4)],
        [*CALENDAR, CALENDAR[2]],
    ],
    ids=["missing", "duplicate"],
)
def test_calendar_gap_is_unknown_and_resets_continuity(calendar):
    # After the gap, the link of the next open day cannot be contradicted.
    calendar = [row for row in calendar if row[0] != d(5)] + [
        (d(5), True, d(4)),
        (d(6), True, d(3)),
    ]
    result = classify(now=at(7, 9), calendar=calendar)
    assert result.unknown_calendar == (d(4), d(6))
    assert result.expected == (d(2), d(3), d(5))


@pytest.mark.parametrize("previous", [None, d(2), d(4)])
def test_bad_previous_link_is_unknown_not_expected(previous):
    calendar = [*CALENDAR[:3], (d(5), True, previous), (d(6), True, d(5))]
    result = classify(now=at(7, 9), calendar=calendar)
    assert result.unknown_calendar == (d(5),)
    assert result.expected == (d(2), d(3), d(6))


def test_rows_before_start_anchor_link_but_are_not_reported():
    calendar = [(d(2), True, None), (d(3), True, date(2026, 2, 27))]
    result = classify(start=d(3), now=at(4, 9), calendar=calendar)
    assert result.unknown_calendar == (d(3),)
    assert result.expected == ()


def test_failed_retries_count_once():
    result = classify_one((False, at(2, 15, 5)), (False, at(2, 15, 30)))
    assert result.incomplete == (d(2),)
    assert result.missing == result.late == ()


@pytest.mark.parametrize(
    "observations",
    [
        [(False, at(2, 15, 5)), (True, at(2, 15, 30))],
        [(True, at(2, 15, 5)), (True, at(2, 15, 5))],
        [(True, at(3, 8)), (True, at(2, 23, 59))],
        [(True, at(2, 15))],
        [(True, at(2, 15).astimezone(UTC))],
    ],
    ids=["retry", "duplicate", "same-day-dominates", "at-close", "utc"],
)
def test_same_day_success_has_no_gap(observations):
    result = classify_one(*observations)
    assert result.expected == (d(2),)
    assert result.missing == result.incomplete == result.late == ()


@pytest.mark.parametrize(
    "when", [at(2, 14, 59, 59), at(3, 9, 0, 1)], ids=["early", "future"]
)
def test_early_or_future_success_is_only_an_attempt(when):
    result = classify_one((True, when))
    assert result.incomplete == (d(2),)
    assert result.missing == result.late == ()


def test_success_after_local_midnight_is_late_once():
    # 00:00 Shanghai is still the session date in UTC.
    result = classify_one(
        (False, at(2, 15, 30)),
        (True, at(3, 0).astimezone(UTC)),
        (True, at(3, 9)),
    )
    assert result.late == (d(2),)
    assert result.missing == result.incomplete == ()


def test_attempt_for_another_session_gives_no_credit():
    result = classify(now=at(4, 9), observations=[(d(3), True, at(3, 15, 10))])
    assert result.missing == (d(2),)


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError):
        classify(now=datetime(2026, 3, 6, 9))
    with pytest.raises(ValueError):
        classify_one((True, datetime(2026, 3, 2, 16)))
