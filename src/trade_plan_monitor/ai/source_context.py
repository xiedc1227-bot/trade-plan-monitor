"""Finite complete-span non-policy syntax, never a market or inventory attestation."""

import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal

from trade_plan_monitor.ai.source_boundaries import PARTITION_MARKERS
from trade_plan_monitor.domain.daily_hash import canonical

_MAX_SAFE_QUANTITY = 9_007_199_254_740_991
_HISTORY_ZH = re.compile(
    r"历史记录：(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})(?P<side>买入|卖出)"
    r"(?P<quantity>0|[1-9][0-9]{0,15})股。"
)
_HISTORY_EN = re.compile(
    r"Historical record: (?P<side>bought|sold) (?P<quantity>0|[1-9][0-9]{0,15}) shares on "
    r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})\."
)
_METADATA_LINE = re.compile(
    r"(?P<path>plan_id|version|name|metadata\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)"
    r"[ \t]*=[ \t]*(?P<value>.+)"
)
_TITLE_VALUE = re.compile(
    r"(?:Synthetic )?(?:Reviewed|Trade|Trading|Observation|Monitor|Monitoring) plan"
    r"|Synthetic continuity plan|交易计划|观察计划|监控计划", re.I,
)
_ACCOUNT_QUANTITY = re.compile(r"(?:实际|CORE|TACTICAL)持仓(?P<quantity>0|[1-9][0-9]{0,15})股。")
_ACCOUNT_CASH = re.compile(
    r"(?:持仓)?账户现金余额(?P<amount>(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,2})?)元。"
)
_ACCOUNT_COST = re.compile(
    r"每股成本(?P<cost>(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,64})?)元/股。"
)
_ACCOUNT_SNAPSHOT = re.compile(
    r"(?:持仓)?账户快照(?P<at>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+08:00)。"
)
_ACCOUNT_ACQUIRED_DATE = re.compile(r"持仓取得日期(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})。")
_ACCOUNT_SELLABLE = re.compile(r"持仓可卖(?P<quantity>0|[1-9][0-9]{0,15})股。")
_CITATION_MARKER = re.compile(r':chatgpt-content-reference\{index="(?:0|[1-9][0-9]{0,5})"\}')
_EXACT_CONTEXT = {
    "# Trade plan": "TITLE_EN",
    "# 交易计划": "TITLE_ZH",
    "账户记录：当前持仓0股。": "ACCOUNT_ZERO_ZH",
    "当前账户持仓0股。": "ACCOUNT_ZERO_ZH",
    "账户持仓：0股。": "ACCOUNT_ZERO_ZH",
    "你没有持仓。": "ACCOUNT_ZERO_ZH",
    "你目前0股。": "ACCOUNT_ZERO_ZH",
    "你当前0股。": "ACCOUNT_ZERO_ZH",
    "Account record: current holdings are 0 shares.": "ACCOUNT_ZERO_EN",
    "Current account holdings: 0 shares.": "ACCOUNT_ZERO_EN",
    "Account holdings: 0 shares.": "ACCOUNT_ZERO_EN",
    "You currently hold 0 shares.": "ACCOUNT_ZERO_EN",
}


def _historical_trade(text):
    for pattern, identity in (
        (_HISTORY_ZH, "HISTORICAL_TRADE_ZH"),
        (_HISTORY_EN, "HISTORICAL_TRADE_EN"),
    ):
        match = pattern.fullmatch(text)
        if match is None:
            continue
        try:
            date.fromisoformat(match["day"])
        except ValueError:
            return None
        if int(match["quantity"]) <= _MAX_SAFE_QUANTITY:
            return match, identity
    return None


def historical_purchase_quantity(text: str) -> int | None:
    """Return an explicit historical BUY quantity, without attesting a fill."""
    record = _historical_trade(text)
    if record is not None and record[0]["side"] in {"买入", "bought"}:
        return int(record[0]["quantity"])
    return None


def _account_record(text: str) -> str | None:
    """Recognize exact factual syntax; account truth/initialization is a separate owner."""
    if match := _ACCOUNT_QUANTITY.fullmatch(text):
        return "ACCOUNT_QUANTITY_ZH" if int(match["quantity"]) <= _MAX_SAFE_QUANTITY else None
    if match := _ACCOUNT_SELLABLE.fullmatch(text):
        return "ACCOUNT_SELLABLE_ZH" if int(match["quantity"]) <= _MAX_SAFE_QUANTITY else None
    if match := _ACCOUNT_ACQUIRED_DATE.fullmatch(text):
        try:
            date.fromisoformat(match["day"])
        except ValueError:
            return None
        return "ACCOUNT_ACQUIRED_DATE_ZH"
    if match := _ACCOUNT_CASH.fullmatch(text):
        yuan, _, fraction = match["amount"].partition(".")
        fen = int(yuan) * 100 + int(fraction.ljust(2, "0"))
        return "ACCOUNT_CASH_ZH" if fen <= _MAX_SAFE_QUANTITY else None
    if match := _ACCOUNT_COST.fullmatch(text):
        return "ACCOUNT_UNIT_COST_ZH" if Decimal(match["cost"]) <= _MAX_SAFE_QUANTITY else None
    if match := _ACCOUNT_SNAPSHOT.fullmatch(text):
        try:
            snapshot = datetime.fromisoformat(match["at"])
        except ValueError:
            return None
        if snapshot.utcoffset() == timedelta(hours=8) and snapshot.isoformat() == match["at"]:
            return "ACCOUNT_SNAPSHOT_ZH"
    return None


def _matching_metadata(text: str, metadata: Mapping[str, object] | None) -> bool:
    if not isinstance(metadata, Mapping) or (match := _METADATA_LINE.fullmatch(text)) is None:
        return False
    value = metadata
    for part in match["path"].split("."):
        if not isinstance(value, Mapping) or part not in value:
            return False
        value = value[part]
    if match["path"] == "name" and (
        not isinstance(value, str) or _TITLE_VALUE.fullmatch(value) is None
    ):
        return False
    try:
        return match["value"] == canonical(value)
    except (TypeError, ValueError, RecursionError):
        return False


def positive_context(
    text: str, *, metadata: Mapping[str, object] | None = None, include_report_forms: bool = True,
) -> str | None:
    """Return a registry ID only for a fully consumed positive non-policy form.

    ``metadata`` is the validated candidate's JSON-mode full dump. Historical
    quantities need no simulation buy-grid alignment: recognizing a statement
    never confirms holdings, a trade, a cost, an approval or the statement's truth.
    Outer whitespace is immaterial; additional statements remain unrecognized.
    """
    if not isinstance(text, str):
        return None
    text = text.strip()
    if text in PARTITION_MARKERS:
        return "PARTITION_MARKER_" + PARTITION_MARKERS[text]
    if identity := _EXACT_CONTEXT.get(text):
        return identity
    if include_report_forms:
        if text == "**":
            return "MARKDOWN_EMPHASIS_MARKER"
        if _CITATION_MARKER.fullmatch(text):
            return "CITATION_MARKER"
    if record := _historical_trade(text):
        return record[1]
    if identity := _account_record(text):
        return identity
    if _matching_metadata(text, metadata):
        return "METADATA_EXACT_JSON"
    return None
