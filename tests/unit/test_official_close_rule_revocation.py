from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from trade_plan_monitor.decision.official_close_revocation import official_close_triggers
from trade_plan_monitor.domain.unified_plan_models import OfficialCloseRuleRevocation
from trade_plan_monitor.market_data.models import DailyBar

DAY = date(2026, 9, 24)
CLOSE = datetime(2026, 9, 24, 15, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.mark.parametrize(
    ("trade_date", "price", "official", "expected"),
    [
        (DAY, 2569, True, True),
        (DAY, 2599, True, False),
        (DAY, 2600, True, False),
        (DAY, 2569, False, False),
        (date(2026, 9, 23), 2569, True, False),
    ],
)
def test_exact_official_close_and_strict_threshold(trade_date, price, official, expected):
    definition = OfficialCloseRuleRevocation(trade_date=DAY, price_fen=2599)
    bar = DailyBar(
        symbol="600000.SH", trade_date=trade_date, open_fen=2600, high_fen=2600,
        low_fen=2569, close_fen=price, volume_shares=100, amount_yuan=Decimal(2500),
        is_official=official, received_at=CLOSE,
    )
    assert official_close_triggers(definition, "600000.SH", bar, CLOSE) is expected
    assert not official_close_triggers(definition, "600001.SH", bar, CLOSE)


def test_contract_rejects_an_inclusive_comparator():
    with pytest.raises(ValidationError):
        OfficialCloseRuleRevocation(trade_date=DAY, price_fen=2599, comparator="LTE")
