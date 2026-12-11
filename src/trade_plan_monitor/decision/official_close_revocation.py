"""Evaluate the single official close owned by an ordinary BUY rule."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

_SHANGHAI = ZoneInfo("Asia/Shanghai")
RULE_REVOKED = "OFFICIAL_CLOSE_RULE_REVOKED"
CLOSE_REQUIRED = "OFFICIAL_CLOSE_REVOCATION_EVIDENCE_REQUIRED"


def revocation_close_at(definition):
    return datetime.combine(definition.trade_date, time(15), _SHANGHAI)


def official_close_is_usable(definition, symbol, bar, cutoff):
    close_at = revocation_close_at(definition)
    return (
        bar is not None
        and bar.symbol == symbol
        and bar.trade_date == definition.trade_date
        and bar.is_official
        and close_at <= bar.received_at <= cutoff
    )


def official_close_triggers(definition, symbol, bar, cutoff):
    return (
        official_close_is_usable(definition, symbol, bar, cutoff)
        and bar.close_fen < definition.price_fen
    )
