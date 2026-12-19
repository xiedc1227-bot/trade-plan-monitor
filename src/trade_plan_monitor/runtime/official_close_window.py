"""Calendar bounds for live official-close evidence and replay."""

from datetime import date, datetime, time, timedelta

from trade_plan_monitor.domain.daily_plan_models import (
    DailyPriceCompare,
    DailyVolumeRatio,
    FixedDailyReference,
    required_daily_observations,
)
from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan, plan_condition_leaves
from trade_plan_monitor.market_data.daily_data import DailyAdmissionError
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.runtime.clock import SHANGHAI


def verify_daily_window(
    bars: tuple[DailyBar, ...], *, target: date, required_dates: tuple[date, ...] | None,
    sessions: tuple[date, ...], suspended: tuple[date, ...],
) -> None:
    """Identify missing observations before requesting factors, without inferring why."""
    dates = tuple(bar.trade_date for bar in bars)
    if required_dates is None:
        # A general history may start on a later listing date. Only require
        # continuity from the first returned bar, plus a non-suspended target.
        skipped = set(suspended)
        first = dates[0] if dates else target
        required_dates = tuple(day for day in sessions if first <= day <= target
                               and day not in skipped)
    if (any(not bar.is_official for bar in bars) or dates != tuple(sorted(set(dates)))
            or set(dates).difference(required_dates)):
        raise DailyAdmissionError("DAILY_BAR_RESPONSE_INVALID")
    if target in required_dates and target not in dates:
        raise DailyAdmissionError("DAILY_TARGET_BAR_MISSING")
    if dates != required_dates:
        raise DailyAdmissionError("DAILY_HISTORY_BAR_MISSING")


def is_close_only(plan: object) -> bool:
    """Use the same dependency classification as the live pipeline."""
    from trade_plan_monitor.runtime.production import (
        _unified_daily_required,
        _unified_minute_required,
    )

    return (isinstance(plan, UnifiedTradePlan) and _unified_daily_required(plan)
            and not _unified_minute_required(plan))


def first_close_date(plan, activated_at: datetime) -> date:
    """Earliest possible date, subject to the exchange calendar and plan end."""
    local = activated_at.astimezone(SHANGHAI)
    first = local.date() + timedelta(days=int(local.time() > time(15)))
    policy = plan.activation
    if policy.mode in {"TRADING_DAY", "FROM_TRADING_DAY"}:
        return max(first, policy.trading_day)
    if policy.mode == "DATE_RANGE":
        return max(first, policy.start_date)
    return first


def before_first_close(plan, activated_at: datetime, day: date | None) -> bool:
    return day is not None and day < first_close_date(plan, activated_at)


def eligible_close(plan, activated_at: datetime, day: date) -> bool:
    """A late activation cannot acquire authority over an earlier session close."""
    return (activated_at <= datetime.combine(day, time(15), SHANGHAI)
            and activation_is_eligible_on(plan.activation, day))


def fixed_close_window(
    plan, *, activated_at: datetime, target: date, sessions: tuple[date, ...],
    suspended: tuple[date, ...], limit: int,
) -> tuple[date, ...] | None:
    """Keep every possible risk replay day and the earliest target's full warmup.

    None leaves the normal history policy in force. This narrower policy only
    applies to fixed daily price/volume rules with no other history consumers.
    """
    if (not isinstance(plan, UnifiedTradePlan) or plan.schema_version != 5
            or plan.ordinary_rules or getattr(plan, "buy_suspension", None) is not None
            or any(r.kind != "SEVERE_TECHNICAL" for r in plan.risk_branches)
            or any(r.confirmation.kind != "OFFICIAL_DAILY_CLOSE" for r in plan.alert_rules)):
        return None
    leaves = tuple(plan_condition_leaves(plan))
    if not leaves or not all(
        isinstance(leaf, DailyVolumeRatio)
        or (isinstance(leaf, DailyPriceCompare) and leaf.field == "close"
            and isinstance(leaf.reference, FixedDailyReference) and leaf.reference.unit == "FEN")
        for leaf in leaves
    ):
        return None
    required = max(required_daily_observations(leaf, limit) for leaf in leaves)
    skipped = set(suspended)
    days = tuple(day for day in sessions if day <= target and day not in skipped)
    if not days or days[-1] != target:
        return None
    first = next((i for i, day in enumerate(days) if eligible_close(plan, activated_at, day)),
                 len(days) - 1)
    return days[max(0, first + 1 - required, len(days) - limit):]
