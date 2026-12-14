"""Read-only one-minute price observations, independent of five-minute trade decisions."""

from datetime import datetime, timedelta

from trade_plan_monitor.domain.plan_models import activation_is_eligible_on
from trade_plan_monitor.domain.unified_plan_models import MinutePriceThreshold, UnifiedTradePlan
from trade_plan_monitor.market_data.sessions import is_minute_usable
from trade_plan_monitor.state.daily_repository import daily_hash
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.state.repositories import MarketHistoryRepository


def minute_rules(plan):
    if not isinstance(plan, UnifiedTradePlan):
        return ()
    return tuple(r for r in plan.alert_rules if isinstance(r.condition, MinutePriceThreshold))


def minute_only(plan):
    rules = minute_rules(plan)
    return (bool(rules) and not plan.ordinary_rules and not plan.risk_branches
            and len(rules) == len(plan.alert_rules))


def observation_cause(version_id, rule_id, trade_date):
    return daily_hash("minute-price-observation-v1", [version_id, rule_id, str(trade_date)])


def persisted_minute(session, plan, active, target, evaluated_at):
    """Require the exact current session row both at acquisition and again at delivery."""
    if (target.date() != evaluated_at.date() or active.activated_at > target
            or not activation_is_eligible_on(plan.activation, target.date())):
        return None
    calendar = session.get(TradingCalendar, (plan.market, target.date()))
    if calendar is None or not is_minute_usable(
        target, as_of=evaluated_at, is_open=calendar.is_open, grace=timedelta(0)
    ):
        return None
    rows = MarketHistoryRepository(session).list_minutes(plan.symbol, start=target, end=target)
    if len(rows) != 1 or rows[0].received_at > evaluated_at:
        return None
    return rows[0]


def minute_evidence(condition, bar):
    observed = {"HIGH": bar.high_fen, "LOW": bar.low_fen, "CLOSE": bar.close_fen}[condition.field]
    if (condition.operator == "GTE" and observed < condition.price_fen
            or condition.operator == "LTE" and observed > condition.price_fen):
        return None
    return {
        **condition.model_dump(mode="json"),
        "observed_fen": observed,
        "bar_end": bar.bar_end.isoformat(),
        "received_at": bar.received_at.isoformat(),
        "delay_seconds": (bar.received_at - bar.bar_end).total_seconds(),
    }


def minute_reminder_current(session, source, rule, event, now):
    if (event.alert_kind != rule.kind or event.confirmed_trade_date != now.date()
            or event.trading_date != now.date() or len(event.evidence) != 1
            or not event.evaluated_at <= now < event.evaluated_at + timedelta(minutes=5)
            or event.cause_id != observation_cause(
                event.plan_version_id, rule.rule_id, now.date())):
        return False
    try:
        target = datetime.fromisoformat(event.evidence[0]["bar_end"])
        bar = persisted_minute(session, source.plan, source.active, target, event.evaluated_at)
        return bar is not None and minute_evidence(rule.condition, bar) == event.evidence[0]
    except (KeyError, ValueError, TypeError):
        return False
