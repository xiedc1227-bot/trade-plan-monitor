"""Project only approved daily signal fields onto an external notification."""

from trade_plan_monitor.notifications.daily_models import DailyAlertEvent
from trade_plan_monitor.notifications.external_models import SYMBOL

NOTICE = "模拟交易 · 仅提醒，不会自动下单"
_CATEGORIES = {"BUY": "TRADE", "SELL": "TRADE", "RISK_EXIT": "RISK", "REMINDER": "REMINDER"}
_LABELS = {"BUY": "买入", "SELL": "卖出", "RISK_EXIT": "风险退出", "REMINDER": "提醒"}


def external_category(event: object) -> str | None:
    if type(event) is not DailyAlertEvent or not SYMBOL.fullmatch(event.symbol):
        return None
    return _CATEGORIES.get(event.signal_type)


def render_external(event: DailyAlertEvent) -> str:
    """Never forward the original message, which can include private position information."""
    if not external_category(event):
        raise ValueError("external notification requires a current daily signal")
    label = (
        "例外买入待审核"
        if event.signal_type == "REMINDER" and event.alert_kind == "EXCEPTION_REVIEW"
        else _LABELS[event.signal_type]
    )
    return (
        f"{event.symbol} · {label}\n"
        f"时间 {event.evaluated_at.isoformat(timespec='seconds')}\n"
        f"事件编号 {event.event_id}\n{NOTICE}"
    )
