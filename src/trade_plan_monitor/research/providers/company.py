"""Map dated issuer records, raw valuations and consolidated CNY statements."""

import math
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext

from trade_plan_monitor.market_index.identity import Board, resolve_board_reference

# Stock codes map to the same labels that the local proposal renderer checks.
_BOARDS = {
    Board.SSE_MAIN: ("主板", "沪市主板"),
    Board.SZSE_MAIN: ("主板", "深市主板"),
    Board.CHINEXT: ("创业板", "创业板"),
    Board.STAR_MARKET: ("科创板", "科创板"),
}
_QUARTERS = {(3, 31): 1, (6, 30): 2, (9, 30): 3, (12, 31): 4}
_FINANCIAL_DAYS = 400
_MARKET_DAYS = 10


def missing(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value)) or value == ""


def vendor_day(raw: str) -> date:
    if not re.fullmatch(r"[0-9]{8}", raw):
        raise ValueError
    return date.fromisoformat(raw)


def _number(raw) -> Decimal | None:
    if missing(raw):
        return None
    value = Decimal(str(raw))
    if not value.is_finite() or abs(value.as_tuple().exponent) > 40 or value.adjusted() > 23:
        raise ValueError
    return value


def _company(source, symbol, day, rows, fetched_at):
    market, board = _BOARDS[resolve_board_reference(symbol).board]
    exchange = "SSE" if symbol.endswith(".SH") else "SZSE"
    matches = set()
    for row in rows:
        if source == "stock_basic":
            if (
                row["market"] != market
                or row["exchange"] != exchange
                or row["list_status"] != "L"
                or row["curr_type"] != "CNY"
            ):
                raise ValueError
            if vendor_day(row["list_date"]) > day:
                continue
            # A live directory lookup has no historical name disclosure. Never backdate
            # that observation to the listing date or the previous official close.
            stamp = fetched_at.isoformat()
        else:
            if missing(row["ann_date"]) or missing(row["start_date"]):
                continue
            effective = max(vendor_day(row["start_date"]), vendor_day(row["ann_date"]))
            if effective >= day or (
                not missing(row["end_date"]) and vendor_day(row["end_date"]) < day
            ):
                continue
            stamp = effective.isoformat()
        matches.add((row["name"], stamp))
    if not matches:
        return {}
    ((name, stamp),) = matches
    return {
        "company": {
            "name": name,
            "board": board,
            "exchange": exchange,
            "source": f"Tushare {source}",
            "asOf": stamp,
        }
    }


def _market(day, rows):
    # daily_basic is refreshed between 15:00 and 17:00. Its date alone cannot prove
    # availability at 15:00. Select the latest prior trading day without filling gaps.
    dated = [(vendor_day(row["trade_date"]), row) for row in rows]
    latest = max(
        (stamp for stamp, _ in dated if 0 < (day - stamp).days <= _MARKET_DAYS), default=None
    )
    for stamp, row in dated:
        if stamp != latest:
            continue
        for key, metric, unit in (
            ("total_mv", "market_cap", "CNY"),
            ("pe", "pe_ratio", "multiple"),
            ("pb", "pb_ratio", "multiple"),
        ):
            value = _number(row[key])
            if value is None:
                continue
            if key == "total_mv":
                value = value * 10_000
            yield {
                "source": f"Tushare daily_basic {key}",
                "asOf": stamp.isoformat(),
                "metric": metric,
                "unit": unit,
                "value": format(value, "f"),
            }


def _statement(source, day, row):
    if missing(row["ann_date"]) or missing(row["end_date"]):
        return
    release = vendor_day(row["ann_date"])
    if source == "income":
        if row["report_type"] != "1" or row["comp_type"] != "1" or missing(row["f_ann_date"]):
            return
        release = max(release, vendor_day(row["f_ann_date"]))
    end = vendor_day(row["end_date"])
    if not end <= release < day or (day - end).days > _FINANCIAL_DAYS:
        return
    quarter = _QUARTERS[end.month, end.day]
    period = f"{end.year}FY" if quarter == 4 else f"{end.year}Q{quarter}_YTD"
    base = {"period": period, "publishedOn": release.isoformat()}
    if source == "income":
        profit, revenue = _number(row["n_income"]), _number(row["revenue"])
        if profit is None or revenue is None or revenue <= 0:
            return
        # Same consolidated period, same currency. Only the derived percentage is stored.
        with localcontext() as context:
            context.prec = 56
            percent = (profit * 100 / revenue).quantize(Decimal("1e-18")).normalize()
        yield {
            **base,
            "source": "Tushare income n_income / revenue",
            "metric": "profit_margin",
            "unit": "percent",
            "value": format(percent, "f"),
        }
        return
    for key, metric in (
        ("or_yoy", "revenue_growth"),
        ("roe", "roe"),
        ("current_ratio", "current_ratio"),
    ):
        value = _number(row[key])
        if value is None:
            continue
        point = key == "current_ratio"
        yield {
            **base,
            "period": f"{end.year}Q{quarter}" if point else period,
            "source": f"Tushare fina_indicator {key}",
            "metric": metric,
            "unit": "multiple" if point else "percent",
            "value": format(value, "f"),
        }


class FundamentalSource:
    """Independent entitlements for each endpoint. No inference from quote access."""

    fields = {
        "stock_basic": "ts_code,name,exchange,market,list_status,list_date,curr_type",
        "namechange": "ts_code,name,start_date,end_date,ann_date",
        "daily_basic": "ts_code,trade_date,total_mv,pe,pb",
        "fina_indicator": "ts_code,end_date,ann_date,or_yoy,roe,current_ratio",
        "income": "ts_code,end_date,ann_date,f_ann_date,report_type,comp_type,revenue,n_income",
    }

    @staticmethod
    def parameters(source: str, day: date) -> dict:
        if source == "stock_basic":
            return {"list_status": "L"}
        if source == "namechange":
            return {}
        days = _MARKET_DAYS if source == "daily_basic" else _FINANCIAL_DAYS
        return {
            "start_date": (day - timedelta(days=days)).strftime("%Y%m%d"),
            "end_date": (day - timedelta(days=1)).strftime("%Y%m%d"),
            **({"report_type": "1", "comp_type": "1"} if source == "income" else {}),
        }

    @staticmethod
    def map_rows(source: str, symbol: str, day: date, rows: list[dict], fetched_at: datetime):
        if any(row["ts_code"] != symbol for row in rows):
            raise ValueError
        if source in {"stock_basic", "namechange"}:
            return _company(source, symbol, day, rows, fetched_at)
        if source == "daily_basic":
            return {"financials": list(_market(day, rows))}
        return {"financials": [item for row in rows for item in _statement(source, day, row)]}
