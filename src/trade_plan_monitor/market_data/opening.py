"""Opening-only evidence, separate from the stream of completed strategy bars."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from trade_plan_monitor.market_data.models import AShareSymbol, PositiveFen, ShanghaiDatetime
from trade_plan_monitor.market_data.sessions import DEFAULT_DATA_GRACE

if TYPE_CHECKING:
    from trade_plan_monitor.market_data.historical_provider import HistoricalOpeningSpecial
    from trade_plan_monitor.market_data.models import DailyBar


class OfficialSessionOpen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    symbol: AShareSymbol
    trade_date: date
    price_fen: PositiveFen
    observed_at: ShanghaiDatetime
    available_at: ShanghaiDatetime
    source: Literal["TUSHARE_OPENING_SNAPSHOT", "FROZEN_TUSHARE_OPENING_SNAPSHOT"]

    @model_validator(mode="after")
    def bound(self) -> Self:
        if (self.observed_at.date() != self.trade_date or self.observed_at.time() != time(9, 30)
                or self.available_at < self.observed_at
                or self.available_at.date() != self.trade_date):
            raise ValueError("opening proof must identify the same day's available 09:30 snapshot")
        if (self.source == "FROZEN_TUSHARE_OPENING_SNAPSHOT"
                and self.available_at != self.observed_at + DEFAULT_DATA_GRACE):
            raise ValueError("frozen opening proof must use the verified historical grace")
        return self


def frozen_session_open(
    opening: HistoricalOpeningSpecial | None, bars: tuple[DailyBar, ...],
) -> OfficialSessionOpen | None:
    """Certify the isolated archived print against its official nominal daily open."""
    if opening is None or not bars or opening.volume_shares == 0 or (
        opening.open_fen != opening.high_fen
        or opening.open_fen != opening.low_fen
        or opening.open_fen != opening.close_fen
    ):
        return None
    day = opening.source_time.date()
    if opening.source_time.time() != time(9, 30) or any(
        not bar.is_official or bar.symbol != opening.symbol or bar.trade_date != day
        or bar.open_fen != opening.open_fen
        or bar.received_at < datetime.combine(day, time(15), bar.received_at.tzinfo)
        for bar in bars
    ):
        return None
    return OfficialSessionOpen(
        symbol=opening.symbol, trade_date=day, price_fen=opening.open_fen,
        observed_at=opening.source_time, available_at=opening.source_time + DEFAULT_DATA_GRACE,
        source="FROZEN_TUSHARE_OPENING_SNAPSHOT",
    )
