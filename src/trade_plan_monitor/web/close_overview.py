"""Read-only context for daily plans, independent of evaluation and eligibility."""

from datetime import datetime, time, timedelta
from decimal import InvalidOperation

from pydantic import ValidationError

from trade_plan_monitor.domain.daily_plan_models import DailyPriceCompare, FixedDailyReference
from trade_plan_monitor.domain.unified_plan_models import condition_leaves
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.state.repositories import MarketHistoryRepository, MarketReferenceRepository
from trade_plan_monitor.web.close_schedule import is_close_only, next_close_schedule
from trade_plan_monitor.web.runtime_status_models import (
    CloseOverviewView,
    CloseScheduleView,
    OfficialCloseView,
)


def _price_levels(plan):
    """Only current-close fixed levels can be compared directly in integer fen."""
    levels = set()
    for rule in (*plan.ordinary_rules, *plan.alert_rules, *plan.risk_branches):
        if rule.condition is None:
            continue
        for leaf in condition_leaves(rule.condition):
            if (isinstance(leaf, DailyPriceCompare) and leaf.field == "close" and leaf.offset == 0
                    and isinstance(leaf.reference, FixedDailyReference)
                    and leaf.reference.unit == "FEN"):
                level = leaf.reference.value
                if 0 < level < 2**53 and level == int(level):
                    levels.add(int(level))
    return tuple(sorted(levels))


def _latest_close(session, plan, last_session, observed, display_bar, series):
    """Prefer the latest confirmed session. Never promote a provisional minute or bar."""
    if last_session is None:
        return None
    start = last_session - timedelta(days=31)
    candidates = []

    def consider(day, received, price, volume):
        if (start <= day <= last_session
                and datetime.combine(day, time(15), SHANGHAI) <= received <= observed
                and 0 < price < 2**53 and int(price) == price and 0 <= volume < 2**53):
            candidates.append(OfficialCloseView(
                trade_date=day, received_at=received, close_fen=int(price), volume_shares=volume,
            ))

    if series is not None and series.symbol == plan.symbol and series.cutoff <= observed:
        bar = series.bars[-1]
        # QFQ equals the raw close only on the actual adjustment anchor.
        if (bar.symbol == plan.symbol and bar.official
                and bar.trade_date == bar.adjustment_as_of == series.adjustment_as_of):
            consider(bar.trade_date, bar.received_at, bar.close, bar.volume_shares)
    if (display_bar is not None and display_bar.symbol == plan.symbol
            and display_bar.is_official and display_bar.trade_date == last_session):
        consider(last_session, display_bar.received_at, display_bar.close_fen,
                 display_bar.volume_shares)
    if any(row.trade_date == last_session for row in candidates):
        return max(candidates, key=lambda row: (row.trade_date, row.received_at))

    try:
        rows = MarketHistoryRepository(session).list_daily_bars(
            plan.symbol, start=start, end=last_session,
        )
    except (ValueError, InvalidOperation):
        # A malformed optional history row must not hide the plan or its schedule.
        rows = ()
    for raw in rows:
        if raw.symbol == plan.symbol and raw.is_official:
            consider(raw.trade_date, raw.received_at, raw.close_fen, raw.volume_shares)
    if not candidates:
        return None
    if any(row.trade_date == last_session for row in candidates):
        return max(candidates, key=lambda row: (row.trade_date, row.received_at))
    try:
        days = MarketReferenceRepository(session).list_trading_days(
            plan.market, start, last_session,
        )
    except ValidationError:
        return None
    opened = {row.cal_date for row in days if row.is_open and row.cal_date.weekday() < 5}
    return max((row for row in candidates if row.trade_date in opened),
               key=lambda row: (row.trade_date, row.received_at), default=None)


def close_overview(session, *, plan, activated_at, observed, display_bar, runtime):
    """Project existing facts only. Reading this section never requests market data."""
    if not is_close_only(plan):
        return None
    from trade_plan_monitor.runtime.stock_display_close import latest_close_day

    try:
        last_session = latest_close_day(MarketReferenceRepository(session), plan.market, observed)
    except ValidationError:
        last_session = None
    series = None if runtime is None else runtime.daily_evidence
    evaluated = None
    if (series is not None and runtime.official_trade_date is not None
            and not runtime.data_blockers and runtime.evaluated_at <= observed
            and series.bars[-1].trade_date == runtime.official_trade_date):
        evaluated = runtime.official_trade_date
    schedule = next_close_schedule(
        session, plan=plan, activated_at=activated_at, observed_at=observed,
        evaluated_trade_date=evaluated,
    )
    return CloseOverviewView(
        last_session=last_session,
        latest_close=_latest_close(session, plan, last_session, observed, display_bar, series),
        price_levels_fen=_price_levels(plan),
        next_judgment=None if schedule is None else CloseScheduleView(
            close_at=schedule.close_at, attempt_at=schedule.attempt_at,
            retry_times=schedule.retry_times,
        ),
    )
