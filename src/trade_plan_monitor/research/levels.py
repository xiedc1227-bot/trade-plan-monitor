"""Dated structure from prior eligible daily bars, with no automatic trade rules."""

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.sessions import SHANGHAI

from .adapter import TechnicalObservation

_CLASSES = {
    "MA20": "MA20",
    "BOLL_MIDDLE": "MA20",
    "MA60": "MA60",
    "BOLL_UPPER": "BOLLINGER",
    "BOLL_LOWER": "BOLLINGER",
    "ATR14": "ATR14",
}


def official_close(day: date) -> datetime:
    return datetime.combine(day, time(15), SHANGHAI)


@dataclass(frozen=True)
class Extreme:
    kind: Literal["low", "high"]
    trade_date: date
    raw_fen: Decimal
    windows: tuple[int, ...]

    def observation(self) -> TechnicalObservation:
        return TechnicalObservation(
            f"structure.prior_{self.kind}.{self.trade_date.isoformat()}",
            self.raw_fen / 100,
            official_close(self.trade_date),
            "price",
        )


def prior_extremes(series: DailySeries) -> tuple[Extreme, ...]:
    """Prefer the most recent tied extreme and count it once across overlapping windows."""
    prior = series.bars[:-1]
    found = {}
    for window in (20, 60):
        if len(prior) < window:
            continue
        bars = prior[-window:]
        low = min(reversed(bars), key=lambda bar: bar.low)
        high = max(reversed(bars), key=lambda bar: bar.high)
        found.setdefault(("low", low.trade_date, low.low), []).append(window)
        found.setdefault(("high", high.trade_date, high.high), []).append(window)
    return tuple(Extreme(*key, tuple(windows)) for key, windows in found.items())


def explain_levels(
    series: DailySeries,
    extremes: tuple[Extreme, ...],
    evidence_ids: dict[str, str],
    indicators: dict[str, str | None],
) -> tuple[list[dict], list[dict]]:
    """Offer secondary evidence for review, without claiming that it confirms a level."""
    options = []
    for name, group in _CLASSES.items():
        if indicators[name] is not None:
            metric = "indicator.atr.value" if name == "ATR14" else "indicator." + name.lower()
            options.append(
                {
                    "name": name,
                    "evidenceClass": group,
                    "evidenceId": evidence_ids[metric],
                    "valueYuan": indicators[name],
                }
            )
    levels = []
    windows = {}
    for item in extremes:
        fact = item.observation()
        ref = evidence_ids[fact.metric]
        level_id = sha256(f"{series.symbol}/{series.basis_id}/{ref}".encode()).hexdigest()
        levels.append(
            {
                "levelId": "level_" + level_id[:20],
                "kind": "prior_" + item.kind,
                "basisId": series.basis_id,
                "tradeDate": item.trade_date.isoformat(),
                "windows": list(item.windows),
                "rawPriceFen": format(item.raw_fen, "f"),
                "priceYuan": format(fact.value, "f"),
                "evidenceRefs": [ref],
                "supportingEvidence": [dict(option) for option in options],
            }
        )
        for window in item.windows:
            record = windows.setdefault(
                window,
                {
                    "sessions": window,
                    "basisId": series.basis_id,
                    "startDate": series.bars[-window - 1].trade_date.isoformat(),
                    "endDate": series.bars[-2].trade_date.isoformat(),
                },
            )
            record[item.kind + "LevelId"] = levels[-1]["levelId"]
            record[item.kind + "Yuan"] = format(fact.value, "f")
    return levels, list(windows.values())
