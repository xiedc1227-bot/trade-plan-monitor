"""External messages never contain trading authority, holdings or evidence."""

import pytest
from tests.integration.external_fixture import NOW, daily_payload

from trade_plan_monitor.notifications.daily_models import (
    DailyAlertEvent,
    ObsoleteDailyAlertEvent,
    render_daily_alert,
)
from trade_plan_monitor.notifications.external_render import external_category, render_external
from trade_plan_monitor.notifications.models import AlertEvent, ExplicitAlertEvent


def _event(side, **kwargs):
    payload = daily_payload(side, **kwargs)
    return DailyAlertEvent(
        **payload.model_dump(),
        sequence=12,
        message_text=render_daily_alert(payload),
        created_at=NOW,
    )


@pytest.mark.parametrize(
    "side,exception,category,label",
    [
        ("BUY", False, "TRADE", "买入"),
        ("SELL", False, "TRADE", "卖出"),
        ("RISK_EXIT", False, "RISK", "风险退出"),
        ("REMINDER", False, "REMINDER", "提醒"),
        ("REMINDER", True, "REMINDER", "例外买入待审核"),
    ],
)
def test_minimal_message_uses_signal_and_never_severity(side, exception, category, label):
    event = _event(side, exception=exception)
    assert external_category(event) == category
    assert render_external(event) == (
        f"001234.SZ · {label}\n时间 2026-11-03T10:15:00+08:00\n事件编号 {event.event_id}\n"
        "模拟交易 · 仅提醒，不会自动下单"
    )
    assert event.message_text not in render_external(event)


@pytest.mark.parametrize("old", [AlertEvent, ExplicitAlertEvent, ObsoleteDailyAlertEvent])
def test_historical_types_never_authorize_an_external_message(old):
    event = old.model_construct(signal_type="BUY", symbol="001234.SZ")
    assert external_category(event) is None
    with pytest.raises(ValueError):
        render_external(event)


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        object(),
        daily_payload(),
        {"signal_type": "BUY"},
        DailyAlertEvent.model_construct(signal_type="OTHER", symbol="001234.SZ"),
        _event("BUY", symbol="001234.SZ\nhttps://example.invalid"),
    ],
)
def test_unsupported_or_uncommitted_payloads_do_not_render(invalid):
    assert external_category(invalid) is None
    with pytest.raises(ValueError):
        render_external(invalid)
