"""Issuer-specific announcement headlines with no article download or inferred summary."""

from datetime import date, datetime, time, timedelta

from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.research.levels import official_close

from .company import missing, vendor_day

_DAYS = 7


def _published(day, raw):
    """The documented midnight sentinel conveys a date only."""
    if missing(raw):
        return None
    if isinstance(raw, datetime):
        stamp = raw
    elif len(raw) == 8 and raw[2] == ":":
        stamp = datetime.combine(day, time.fromisoformat(raw))
    else:
        stamp = datetime.fromisoformat(raw)
    if stamp.utcoffset() is None:
        stamp = stamp.replace(tzinfo=SHANGHAI)
    stamp = stamp.astimezone(SHANGHAI)
    if stamp.date() != day:
        raise ValueError
    return stamp if stamp.time() != time.min else None


class NewsSource:
    """Only ts_code-linked announcements can be labelled direct by this adapter."""

    fields = {"anns_d": "ts_code,ann_date,title,rec_time"}

    @staticmethod
    def parameters(source: str, day: date) -> dict:
        return {
            "start_date": (day - timedelta(days=_DAYS - 1)).strftime("%Y%m%d"),
            "end_date": day.strftime("%Y%m%d"),
        }

    @staticmethod
    def map_rows(source: str, symbol: str, day: date, rows: list[dict], fetched_at: datetime):
        cutoff = min(official_close(day), fetched_at)
        items = {}
        for row in rows:
            if row["ts_code"] != symbol or missing(row["ann_date"]):
                continue
            announced = vendor_day(row["ann_date"])
            if not 0 <= (day - announced).days < _DAYS:
                continue
            stamp = _published(announced, row.get("rec_time"))
            if stamp is None and announced >= cutoff.date() or stamp and stamp > cutoff:
                continue
            title = row["title"]
            if not isinstance(title, str) or not title.strip():
                raise ValueError
            title = title.strip()
            key = (announced, stamp.isoformat() if stamp else "", title)
            items[key] = {
                "symbol": symbol,
                "source": "Tushare anns_d",
                "assetRelevance": "direct",
                "title": title,
                "publishedOn": announced.isoformat(),
                **({"publishedAt": stamp.isoformat()} if stamp else {}),
            }
        # The wire admits 100 headlines. Sorting after filtering and deduplication
        # yields a deterministic limit even for equal announcement dates.
        return {"news": [items[key] for key in sorted(items, reverse=True)[:100]]}
