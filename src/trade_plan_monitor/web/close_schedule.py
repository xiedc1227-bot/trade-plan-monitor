"""Display the next scheduled close attempt without claiming a completed evaluation."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from pydantic import ValidationError
from sqlalchemy.orm import Session

from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.runtime.clock import SHANGHAI, _canonical_shanghai
from trade_plan_monitor.runtime.official_close_window import is_close_only
from trade_plan_monitor.runtime.plan_calendar import LOOKAROUND
from trade_plan_monitor.runtime.scheduler import DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
from trade_plan_monitor.state.repositories import MarketReferenceRepository


@dataclass(frozen=True, slots=True)
class CloseSchedule:
    close_at: datetime
    attempt_at: datetime
    retry_times: tuple[datetime, ...]


def _has_rule_on(plan: UnifiedTradePlan, day: date) -> bool:
    return activation_is_eligible_on(plan.activation, day) and (
        bool(plan.alert_rules or plan.risk_branches)
        or any(
            rule.validity.mode == "PLAN_ACTIVE"
            or rule.validity.start_date <= day <= rule.validity.end_date
            for rule in plan.ordinary_rules
        )
    )


def next_close_schedule(
    session: Session,
    *,
    plan: UnifiedTradePlan,
    activated_at: datetime,
    observed_at: datetime,
    evaluated_trade_date: date | None = None,
) -> CloseSchedule | None:
    """Forecast only from a continuous exchange calendar and an active revision.

    The caller supplies a completed official trade date only for this activation.
    A later retry slot can never admit a close that preceded activation.
    """
    if not is_close_only(plan):
        return None
    now = _canonical_shanghai(observed_at)
    activated = _canonical_shanghai(activated_at)
    today = now.date()
    if activated > now or (evaluated_trade_date is not None and evaluated_trade_date > today):
        return None
    try:
        with session.no_autoflush:
            days = MarketReferenceRepository(session).list_trading_days(
                plan.market, today, today + LOOKAROUND,
            )
    except ValidationError:
        # Incomplete calendar facts cannot certify a forecast or invalidate the plan.
        return None
    previous_open = None
    for offset, row in enumerate(days):
        day = row.cal_date
        if day != today + timedelta(days=offset):
            return None
        if previous_open is not None and row.previous_trade_date != previous_open:
            return None
        if not row.is_open:
            previous_open = row.previous_trade_date
            continue
        if day.weekday() >= 5:
            return None
        previous_open = day
        close = datetime.combine(day, time(15), SHANGHAI)
        if close < activated or day == evaluated_trade_date or not _has_rule_on(plan, day):
            continue
        attempts = tuple(
            datetime.combine(day, slot, SHANGHAI) for slot in DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
            if day > today or slot >= now.time()
        )
        if attempts:
            return CloseSchedule(close, attempts[0], attempts[1:])
    return None
