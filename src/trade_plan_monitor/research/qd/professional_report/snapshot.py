# Modified for trade-plan-monitor from QuantDinger. See qd/PROVENANCE.json and LICENSE.
"""Collect dated, normalized CNStock observations without consulting a clock or provider."""

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, NamedTuple
from zoneinfo import ZoneInfo

from ..research.fundamentals import finite_number, normalize_fundamentals
from .contracts import EvidenceObservation, EvidenceSnapshotV1
from .features.equity import _COMMON_METRICS
from .narrative import normalize_report_text

_SHANGHAI = ZoneInfo("Asia/Shanghai")
_REQUIRED = (
    "quote.price",
    "ohlcv.latest_bar",
    "indicator.rsi.value",
    "indicator.moving_averages.trend",
    "market_cap",
    "revenue_growth",
    "profit_margin",
    "company.name",
)
_FRESHNESS = {
    "market": 172_800,
    "technical": 172_800,
    "fundamental": 15_552_000,
    "news": 1_209_600,
}


class TechnicalObservation(NamedTuple):
    """Locally calculated technicals on the admitted price basis, before ID allocation."""

    metric: str
    value: Decimal
    as_of: datetime
    unit: Literal["price", "ratio", "shares"]


def _text(value: Any, field: str) -> str:
    """An outbound text field must never carry a caller-owned object."""
    if not isinstance(value, str) or not normalize_report_text(value):
        raise ValueError(f"{field} requires a nonempty string")
    return value.strip()


def _digest(value: Any) -> str:
    raw = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _timestamp(value: Any) -> datetime:
    instant = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    if instant.utcoffset() is None:
        raise ValueError("evidence requires an explicit timezone")
    return instant.astimezone(_SHANGHAI)


class _ObservationCollector:
    def __init__(self, payload: Mapping[str, Any]):
        self.symbol = payload["symbol"]
        self.retrieved_at = _timestamp(payload["collected_at"])
        self.cutoff = _timestamp(payload["cutoff"])
        if self.cutoff > self.retrieved_at:
            raise ValueError("cutoff exceeds retrieval time")
        self.items: list[EvidenceObservation] = []
        self.flags: set[str] = set()

    def add(
        self,
        metric: str,
        value: Any,
        category: str,
        *,
        as_of: Any,
        source: str | None,
        unit: str | None = None,
        currency: str | None = None,
        period: str | None = None,
        period_start: str | None = None,
        period_end: str | None = None,
    ) -> None:
        if value is None or value == "":
            return
        if not source:
            self.flags.add("unknown_source_evidence_excluded")
            return
        try:
            observed = _timestamp(as_of)
        except ValueError, OverflowError:
            self.flags.add("unknown_timestamp_evidence_excluded")
            return
        if observed > self.cutoff:
            self.flags.add("future_timestamp_evidence_excluded")
            return
        # Retrieval time affects freshness, never the identity of an observed fact.
        digest = _digest(
            [
                "CNStock",
                self.symbol,
                metric,
                source,
                observed.isoformat(),
                value,
                unit,
                currency,
                period,
                period_start,
                period_end,
            ]
        )
        self.items.append(
            EvidenceObservation(
                evidence_id="ev_" + digest[:20],
                metric=metric,
                value=value,
                category=category,
                source=source,
                as_of=observed,
                retrieved_at=self.retrieved_at,
                unit=unit,
                currency=currency,
                period=period,
                period_start=period_start,
                period_end=period_end,
                required=metric in _REQUIRED,
                freshness_limit_seconds=_FRESHNESS[category],
            )
        )


def build_evidence_snapshot(
    payload: Mapping[str, Any],
    *,
    technical: tuple[TechnicalObservation, ...] = (),
    news_status: str = "not_checked",
    conflicting_metrics: frozenset[str] = frozenset(),
) -> EvidenceSnapshotV1:
    """Use the monitor's verified daily close and last actual indicator input timestamps."""
    if payload.get("market") != "CNStock" or payload.get("timeframe") != "1D":
        raise ValueError("only CNStock daily snapshots are supported")
    symbol = _text(payload.get("symbol"), "symbol")
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ)", symbol):
        raise ValueError("expected an SH or SZ symbol")
    basis = {k: _text(payload.get(k), k) for k in ("basis_id", "formula_version")}

    collector = _ObservationCollector(payload)
    price = payload.get("price") or {}
    if (finite_number(price.get("price")) or 0) > 0:
        collector.add(
            "quote.price",
            price["price"],
            "market",
            source=price.get("source"),
            as_of=price.get("as_of"),
            unit="price",
            currency="CNY",
        )
    bars = payload.get("kline") or []
    if bars:
        bar = bars[-1]
        values = {k: bar.get(k) for k in ("open", "high", "low", "close", "volume")}
        if all(finite_number(v) is not None for v in values.values()):
            collector.add(
                "ohlcv.latest_bar",
                values,
                "market",
                source=bar.get("source") or price.get("source"),
                as_of=bar.get("timestamp") or bar.get("time"),
                unit="ohlcv",
                currency="CNY",
            )

    indicators = payload.get("indicators") or {}
    for section, key, unit in (
        ("rsi", "value", "percent"),
        ("moving_averages", "trend", None),
        ("atr", "value", "price"),
    ):
        field = indicators.get(section) or {}
        value = field.get(key)
        if key == "value" and finite_number(value) is None:
            continue
        if key == "trend" and value is not None:
            value = _text(value, "indicator.moving_averages.trend")
        collector.add(
            f"indicator.{section}.{key}",
            value,
            "technical",
            source=basis["formula_version"],
            as_of=field.get("as_of", indicators.get("as_of")),
            unit=unit,
            currency="CNY" if unit == "price" else None,
        )

    for item in technical:
        if (
            not item.metric.startswith(("indicator.", "structure."))
            or item.metric in _REQUIRED
            or not item.value.is_finite()
        ):
            raise ValueError("invalid supplemental technical observation")
        collector.add(
            item.metric,
            format(item.value, "f"),
            "technical",
            source=price.get("source")
            if item.metric.startswith("structure.")
            else basis["formula_version"],
            as_of=item.as_of,
            unit=item.unit,
            currency="CNY" if item.unit == "price" else None,
        )

    company = payload.get("company") or {}
    name = company.get("name")
    collector.add(
        "company.name",
        _text(name, "company.name") if name is not None else None,
        "fundamental",
        source=company.get("source"),
        as_of=company.get("as_of"),
    )
    fundamental = normalize_fundamentals(payload.get("fundamental"))
    for key in _COMMON_METRICS:
        if finite_number(fundamental.get(key)) is None:
            continue
        metadata = (fundamental.get("field_metadata") or {}).get(key) or {}
        collector.add(
            key,
            fundamental[key],
            "fundamental",
            source=metadata.get("source") or fundamental.get("source"),
            as_of=metadata.get("published_at") or metadata.get("as_of"),
            unit=metadata.get("unit"),
            currency=metadata.get("currency"),
            period=metadata.get("period_type"),
            period_start=metadata.get("period_start"),
            period_end=metadata.get("period_end"),
        )

    for idx, item in enumerate(payload.get("news") or []):
        relevance = item.get("asset_relevance")
        if relevance not in ("direct", "material"):
            continue
        if item.get("symbol", symbol) != symbol:
            continue
        summary = item.get("summary")
        collector.add(
            f"news.{idx}",
            {
                "title": _text(item.get("title"), "news.title"),
                "summary": _text(summary, "news.summary") if summary is not None else None,
                "asset_relevance": relevance,
                "published_on": _text(item["published_on"], "news.published_on")
                if item.get("published_on")
                else None,
            },
            "news",
            source=item.get("source"),
            as_of=item.get("published_at"),
        )

    instrument = {
        "market": "CNStock",
        "symbol": symbol,
        "canonical_symbol": symbol,
        "exchange": "SSE" if symbol.endswith(".SH") else "SZSE",
        "quote_currency": "CNY",
        "timezone": "Asia/Shanghai",
        "asset_type": "equity",
    }
    if company.get("exchange", instrument["exchange"]) != instrument["exchange"]:
        raise ValueError("exchange differs from symbol suffix")
    if conflicting_metrics:
        if not conflicting_metrics.issubset(_COMMON_METRICS):
            raise ValueError("unsupported conflicting metric")
        basis["conflicting_metrics"] = sorted(conflicting_metrics)
    if news_status != "not_checked":
        if news_status not in {
            "not_configured",
            "no_matches",
            "fetch_failed",
            "available",
            "headline_only",
        }:
            raise ValueError("invalid news status")
        basis["news"] = {"status": news_status}
    snapshot_hash = _digest(
        [
            instrument,
            basis,
            collector.cutoff.isoformat(),
            collector.retrieved_at.isoformat(),
            [item.evidence_id for item in collector.items],
            sorted(collector.flags),
        ]
    )
    return EvidenceSnapshotV1(
        snapshot_id="snap_" + snapshot_hash,
        instrument=instrument,
        timeframe="1D",
        as_of=collector.cutoff,
        retrieved_at=collector.retrieved_at,
        observations=collector.items,
        required_metrics=list(_REQUIRED),
        quality_flags=sorted(collector.flags),
        collection=basis,
    )
