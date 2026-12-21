"""Verify immutable research history from normalized, same-source daily inputs."""

import json
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal, DecimalException
from itertools import pairwise

from pydantic import TypeAdapter

from trade_plan_monitor.market_data.daily_data import DailyAdmissionError, admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar, TradingDay
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.official_close_window import verify_daily_window

_CALENDAR = TypeAdapter(tuple[TradingDay, ...])
_BARS = TypeAdapter(tuple[DailyBar, ...])
_CLOSE = time(15)


class ResearchMarketError(RuntimeError):
    """A stable preparation failure without SDK payloads, credentials or exception text."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def exchange_for(symbol: str) -> str:
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", symbol):
        raise ResearchMarketError("UNSUPPORTED_SYMBOL")
    return "SSE" if symbol.endswith(".SH") else "SZSE"


def closed_sessions(
    calendar: Sequence[TradingDay], exchange: str, cutoff: datetime,
) -> tuple[date, ...]:
    """Require complete calendar proof through today, including closed exchange days."""
    local = cutoff.astimezone(SHANGHAI)
    if (
        not calendar
        or calendar[-1].cal_date != local.date()
        or any(row.exchange != exchange for row in calendar)
        or any(
            b.cal_date != a.cal_date + timedelta(days=1)
            or b.previous_trade_date != (a.cal_date if a.is_open else a.previous_trade_date)
            for a, b in pairwise(calendar)
        )
    ):
        raise ResearchMarketError("DAILY_CALENDAR_GAP")
    sessions = tuple(
        row.cal_date for row in calendar
        if row.is_open and (row.cal_date < local.date() or local.time() >= _CLOSE)
    )[-500:]
    if not sessions:
        raise ResearchMarketError("OFFICIAL_CLOSE_UNAVAILABLE")
    return sessions


def history_is_current(payload: Mapping, now: datetime) -> bool:
    """Reuse a published series only while its calendar still proves the last close."""
    try:
        local = now.astimezone(SHANGHAI)
        cutoff = datetime.fromisoformat(payload["cutoff"])
        today = local.date().isoformat()
        last = payload["calendar"][-1]
        if (
            now.utcoffset() is None
            or cutoff.utcoffset() is None
            or cutoff > local
            or payload["calendarThrough"] != today
            or last["cal_date"] != today
        ):
            return False
        closed_today = last["is_open"] and local.time() >= _CLOSE
        expected = today if closed_today else last["previous_trade_date"]
        return payload["adjustmentAsOf"] == expected
    except (IndexError, KeyError, TypeError, ValueError):
        return False


def _factor(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except (DecimalException, TypeError, ValueError):
        raise ResearchMarketError("PRICE_BASIS_UNVERIFIED") from None
    if not number.is_finite() or number <= 0:
        raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")
    return number


def _verify_duplicate_evidence(payload: Mapping, factors: Mapping[date, Decimal]) -> None:
    """Every recorded duplicate text must be a valid factor equal to the collapsed value."""
    if "factorDuplicateEvidence" not in payload:
        return
    evidence = payload["factorDuplicateEvidence"]
    if not isinstance(evidence, dict) or not evidence:
        raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")
    for stamp, forms in evidence.items():
        if type(stamp) is not str:
            raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")
        day = date.fromisoformat(stamp)
        if (
            day.isoformat() != stamp
            or day not in factors
            or type(forms) is not list
            or len(forms) < 2
            or any(type(form) is not str for form in forms)
            or any(_factor(form) != factors[day] for form in forms)
        ):
            raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")


def verify_official_bars(
    raw: tuple[DailyBar, ...],
    symbol: str,
    sessions: tuple[date, ...],
    suspended: tuple[date, ...],
) -> None:
    """Reject unavailable closes and unexplained gaps before asking for adjustment data."""
    if not raw:
        raise ResearchMarketError("OFFICIAL_CLOSE_UNAVAILABLE")
    if any(bar.symbol != symbol for bar in raw):
        raise ResearchMarketError("DAILY_SOURCE_MISMATCH")
    if tuple(sorted(set(suspended))) != suspended or not set(suspended) <= set(sessions):
        raise ResearchMarketError("DAILY_SESSION_OR_SUSPENSION_UNVERIFIED")
    try:
        verify_daily_window(
            raw, target=sessions[-1], required_dates=None, sessions=sessions, suspended=suspended,
        )
    except DailyAdmissionError as error:
        code = {
            "DAILY_TARGET_BAR_MISSING": "OFFICIAL_CLOSE_UNAVAILABLE",
            "DAILY_HISTORY_BAR_MISSING": "DAILY_SESSION_OR_SUSPENSION_UNVERIFIED",
        }.get(error.code, error.code)
        raise ResearchMarketError(code) from None


def rebuild_verified_history(payload: Mapping) -> dict:
    """Recompute QFQ values from the raw proof, ignoring any previous derived series."""
    try:
        symbol = payload["symbol"]
        exchange = exchange_for(symbol)
        cutoff = datetime.fromisoformat(payload["cutoff"])
        if (
            cutoff.utcoffset() is None
            or payload["calendarThrough"] != cutoff.astimezone(SHANGHAI).date().isoformat()
        ):
            raise ResearchMarketError("DAILY_CALENDAR_GAP")
        calendar = _CALENDAR.validate_json(json.dumps(payload["calendar"]))
        sessions = closed_sessions(calendar, exchange, cutoff)
        suspended = tuple(date.fromisoformat(day) for day in payload["suspendedDates"])
        if "providerSuspendedDates" in payload:
            # Provider-proven days are a labelled subset; they never widen the claim.
            proven = tuple(date.fromisoformat(day) for day in payload["providerSuspendedDates"])
            if (
                not proven
                or tuple(sorted(set(proven))) != proven
                or not set(proven) <= set(suspended)
            ):
                raise ResearchMarketError("DAILY_SESSION_OR_SUSPENSION_UNVERIFIED")
        target = sessions[-1]
        raw = _BARS.validate_json(json.dumps(payload["raw"]))
        if payload["provider"] != "Tushare":
            raise ResearchMarketError("DAILY_SOURCE_MISMATCH")
        verify_official_bars(raw, symbol, sessions, suspended)
        factors = {date.fromisoformat(d): _factor(f) for d, f in payload["factors"].items()}
        if payload["adjustmentAsOf"] != target.isoformat() or any(d > target for d in factors):
            raise ResearchMarketError("PRICE_BASIS_UNVERIFIED")
        _verify_duplicate_evidence(payload, factors)
        series = admit_qfq_daily(
            raw_bars=raw,
            factors=factors,
            adjustment_as_of=target,
            quote_basis_factor=_factor(payload["quoteBasisFactor"]),
            provider=payload["provider"],
            session_dates=sessions,
            suspended_dates=suspended,
            cutoff=cutoff,
        )
        return {
            **payload,
            "sessionDates": [d.isoformat() for d in sessions],
            "series": series.model_dump(mode="json"),
        }
    except DailyAdmissionError as error:
        raise ResearchMarketError(error.code) from None
    except (AttributeError, KeyError, TypeError, ValueError, DecimalException):
        raise ResearchMarketError("INVALID_MARKET_EVIDENCE") from None
