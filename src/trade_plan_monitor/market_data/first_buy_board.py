"""Trusted, timestamped board evidence for the dated first-buy routes."""

from datetime import time
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from trade_plan_monitor.domain.daily_plan_models import DailyValue
from trade_plan_monitor.market_data.models import ShanghaiDatetime


class FirstBuyBoardBar(DailyValue):
    index_code: Literal["90.BK0968"]
    source: Literal["EASTMONEY", "TUSHARE_EASTMONEY"]
    interval: Literal["FIVE_MINUTE", "OFFICIAL_DAILY"]
    bar_end: ShanghaiDatetime
    close_points: Decimal = Field(gt=0, allow_inf_nan=False, max_digits=28, decimal_places=10)
    volume: Decimal | None = Field(
        default=None, ge=0, allow_inf_nan=False, max_digits=28, decimal_places=10
    )
    volume_unit: Literal["SHARES", "LOTS"] | None = None
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    published_at: ShanghaiDatetime | None = None
    received_at: ShanghaiDatetime | None = None

    @model_validator(mode="after")
    def timestamp_order(self):
        end = self.bar_end
        clock = end.time()
        if (
            end.second
            or end.microsecond
            or end.minute % 5
            or self.interval == "OFFICIAL_DAILY"
            and clock != time(15)
            or self.interval == "FIVE_MINUTE"
            and not (time(9, 35) <= clock <= time(11, 30) or time(13, 5) <= clock <= time(15))
            or any(
                stamp < end for stamp in (self.published_at, self.received_at) if stamp is not None
            )
        ):
            raise ValueError("first-buy board evidence requires a completed, timestamped bar")
        return self

    @property
    def known_at(self):
        return max(
            (stamp for stamp in (self.published_at, self.received_at) if stamp is not None),
            default=None,
        )
