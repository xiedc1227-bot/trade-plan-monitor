"""Offline Tushare mappings. The caller owns permission checks, I/O and expiry."""

from datetime import date, datetime
from decimal import DecimalException

from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.market_index.identity import Board, resolve_board_reference
from trade_plan_monitor.research.supplements import SupplementError, SupplementIn

from .company import FundamentalSource
from .news import NewsSource

SOURCES = (*FundamentalSource.fields, *NewsSource.fields)


def _adapter(source: str, symbol: str, trade_date: date):
    if (
        source not in SOURCES
        or type(trade_date) is not date
        or resolve_board_reference(symbol).board == Board.BSE
    ):
        raise ValueError
    return NewsSource if source in NewsSource.fields else FundamentalSource


def queries(source: str, symbol: str, trade_date: date) -> dict[str, dict]:
    """Each source requires precisely one controller-managed request."""
    try:
        adapter = _adapter(source, symbol, trade_date)
        return {
            source: {
                "ts_code": symbol,
                "fields": adapter.fields[source],
                **adapter.parameters(source, trade_date),
            }
        }
    except ValueError, TypeError, OverflowError:
        raise SupplementError("RESEARCH_PROVIDER_INVALID") from None


def normalize(
    source: str, symbol: str, trade_date: date, rows: list[dict], *, fetched_at: datetime
) -> SupplementIn:
    """Only allow-listed, typed fields leave this boundary. Never echo bad rows."""
    try:
        adapter = _adapter(source, symbol, trade_date)
        if (
            not isinstance(fetched_at, datetime)
            or fetched_at.utcoffset() is None
            or not isinstance(rows, list)
            or any(not isinstance(row, dict) for row in rows)
        ):
            raise ValueError
        data = adapter.map_rows(source, symbol, trade_date, rows, fetched_at.astimezone(SHANGHAI))
        return SupplementIn.model_validate(
            {
                "schemaVersion": "research-supplement-v1",
                "symbol": symbol,
                **data,
            }
        )
    except DecimalException, KeyError, OverflowError, TypeError, ValueError:
        raise SupplementError("RESEARCH_PROVIDER_INVALID") from None
