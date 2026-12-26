"""Pure classification of official-close evaluation coverage."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")
MARKET_CLOSE = time(15, 0)


@dataclass(frozen=True, slots=True)
class CloseCoverage:
    """Ascending session dates per outcome; gap fields are disjoint subsets of expected."""

    expected: tuple[date, ...]
    missing: tuple[date, ...]
    incomplete: tuple[date, ...]
    late: tuple[date, ...]
    unknown_calendar: tuple[date, ...]


def classify_closes(
    *,
    start: date,
    now: datetime,
    calendar: Iterable[tuple[date, bool, date | None]],
    eligible: Callable[[date], bool],
    observations: Iterable[tuple[date, bool, datetime]],
    final_attempt: time,
    grace: timedelta = timedelta(minutes=5),
) -> CloseCoverage:
    """Classify due sessions from start, without inferring any calendar fact.

    Calendar rows are (date, is_open, previous_trade_date). Rows before start
    only establish the preceding open session. Unknown calendar dates are
    reported regardless of eligibility and are never expected.
    Raises ValueError for naive timestamps or a non-naive final_attempt.
    """
    if final_attempt.tzinfo is not None:
        raise ValueError("final_attempt must be a naive local time")
    local_now = _to_shanghai(now)
    end = local_now.date()
    if local_now < datetime.combine(end, final_attempt, SHANGHAI) + grace:
        end -= timedelta(days=1)

    expected, unknown = _resolve_sessions(start, end, calendar, eligible)

    attempts: defaultdict[date, list[tuple[bool, datetime]]] = defaultdict(list)
    for session, complete, evaluated_at in observations:
        attempts[session].append((complete, _to_shanghai(evaluated_at)))

    missing: list[date] = []
    incomplete: list[date] = []
    late: list[date] = []
    for day in expected:
        if day not in attempts:
            missing.append(day)
            continue
        closed_at = datetime.combine(day, MARKET_CLOSE, SHANGHAI)
        success_dates = {
            at.date()
            for complete, at in attempts[day]
            if complete and closed_at <= at <= local_now
        }
        if not success_dates:
            incomplete.append(day)
        elif day not in success_dates:
            late.append(day)

    return CloseCoverage(
        expected=tuple(expected),
        missing=tuple(missing),
        incomplete=tuple(incomplete),
        late=tuple(late),
        unknown_calendar=tuple(unknown),
    )


def _to_shanghai(value: datetime) -> datetime:
    """Convert an aware timestamp to Shanghai time, rejecting naive values."""
    if value.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(SHANGHAI)


def _resolve_sessions(
    start: date,
    end: date,
    calendar: Iterable[tuple[date, bool, date | None]],
    eligible: Callable[[date], bool],
) -> tuple[list[date], list[date]]:
    """Return (eligible open dates, unknown dates) between start and end."""
    rows: defaultdict[date, list[tuple[bool, date | None]]] = defaultdict(list)
    for day, is_open, previous in calendar:
        rows[day].append((is_open, previous))

    expected: list[date] = []
    unknown: list[date] = []
    preceding_open: date | None = None
    day = min([start, *rows])
    while day <= end:
        entries = rows.get(day, [])
        if len(entries) != 1:
            preceding_open = None  # Continuity is lost until the next known open.
            if day >= start:
                unknown.append(day)
        else:
            is_open, previous = entries[0]
            if is_open:
                linked = preceding_open is None or previous == preceding_open
                if day >= start:
                    if not linked:
                        unknown.append(day)
                    elif eligible(day):
                        expected.append(day)
                preceding_open = day
        day += timedelta(days=1)
    return expected, unknown
