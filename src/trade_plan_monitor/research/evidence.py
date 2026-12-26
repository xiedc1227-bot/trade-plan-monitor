"""Build a read-only JSON snapshot from certified daily prices and dated issuer inputs."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic.alias_generators import to_camel

from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.market_data.daily_indicators import PARAMETERS, calculate_daily_ta_v2
from trade_plan_monitor.market_data.sessions import SHANGHAI

from .adapter import TechnicalObservation, prepare_research
from .levels import explain_levels, official_close, prior_extremes
from .supplements import SupplementError, SupplementIn, admit_supplement


def _camel(data: Any) -> Any:
    if isinstance(data, dict):
        return {to_camel(key): _camel(value) for key, value in data.items()}
    if isinstance(data, list):
        return [_camel(item) for item in data]
    return data


def _trend(close: Decimal, row: dict[str, Decimal | None]) -> str | None:
    short, long = row["MA20"], row["MA60"]
    if short is None or long is None:
        return None
    if close > short > long:
        return "upward"
    if close < short < long:
        return "downward"
    return "sideways"


def _volume(series: DailySeries) -> Decimal | None:
    prior = series.bars[-6:-1]
    total = sum(bar.volume_shares for bar in prior)
    if len(prior) != 5 or total == 0:
        return None
    return Decimal(series.bars[-1].volume_shares * 5) / total


def build_evidence(
    series: DailySeries,
    *,
    retrieved_at: datetime,
    supplement: SupplementIn | None,
    identity: dict[str, str],
    indicators: tuple[dict[str, Decimal | None], ...] | None = None,
    provider_diagnostics: tuple[dict[str, str], ...] = (),
) -> dict:
    """Use the exact series revision's cached daily-ta-v2 result when supplied by the caller."""
    if retrieved_at.utcoffset() is None or retrieved_at < series.cutoff:
        raise SupplementError("RESEARCH_TIME_INVALID")
    retrieved_at = retrieved_at.astimezone(SHANGHAI)
    anchor = series.bars[-1]
    closed = official_close(anchor.trade_date)
    admitted = admit_supplement(supplement, symbol=series.symbol, cutoff=closed, identity=identity)
    admitted.diagnostics.extend(provider_diagnostics)
    if any(
        item["field"] == "anns_d"
        and item["code"] in {"SUPPLEMENT_DENIED", "SUPPLEMENT_FETCH_FAILED"}
        for item in provider_diagnostics
    ):
        admitted.news_status = "fetch_failed"
    if indicators is None:
        indicators = calculate_daily_ta_v2(series)
    if (
        len(indicators) != len(series.bars)
        or indicators[-1].keys() != PARAMETERS.keys()
        or any(
            value is not None and (not isinstance(value, Decimal) or not value.is_finite())
            for value in indicators[-1].values()
        )
    ):
        raise SupplementError("RESEARCH_INDICATORS_INVALID")
    row = {**indicators[-1], "VOLUME_RATIO5": _volume(series)}
    displayed = {k: format(v, "f") if v is not None else None for k, v in row.items()}
    # Certified prices are decimal fen. Daily indicators are already in yuan.
    ohlc = {k: format(getattr(anchor, k) / 100, "f") for k in ("open", "high", "low", "close")}
    payload = {
        "market": "CNStock",
        "timeframe": "1D",
        "symbol": series.symbol,
        "collected_at": retrieved_at,
        "cutoff": closed,
        "basis_id": series.basis_id,
        "formula_version": "daily-ta-v2",
        "price": {"source": series.provider, "as_of": closed, "price": ohlc["close"]},
        "kline": [
            {**ohlc, "source": series.provider, "timestamp": closed, "volume": anchor.volume_shares}
        ],
        "indicators": {
            "as_of": closed,
            "rsi": {"value": displayed["RSI14"]},
            "atr": {"value": displayed["ATR14"]},
            "moving_averages": {"trend": _trend(anchor.close / 100, row)},
        },
        "company": admitted.company,
        "fundamental": admitted.fundamental,
        "news": admitted.news,
    }
    extremes = prior_extremes(series)
    technical = [extreme.observation() for extreme in extremes]
    if len(series.bars) >= 6:
        technical.extend(
            TechnicalObservation(
                f"structure.prior_volume.{bar.trade_date.isoformat()}",
                Decimal(bar.volume_shares),
                official_close(bar.trade_date),
                "shares",
            )
            for bar in series.bars[-6:-1]
        )
    for name, value in row.items():
        if value is None or name in {"RSI14", "ATR14"}:
            continue
        unit = "ratio" if name in {"BOLL_BANDWIDTH", "VOLUME_RATIO5"} else "price"
        technical.append(TechnicalObservation("indicator." + name.lower(), value, closed, unit))
    prepared = prepare_research(
        payload,
        technical=tuple(technical),
        news_status=admitted.news_status,
        conflicting_metrics=frozenset(admitted.conflicting_metrics),
    )
    snapshot = prepared.snapshot
    quality = prepared.quality
    refs = {o.metric: o.evidence_id for o in snapshot.observations}
    levels, ranges = explain_levels(series, extremes, refs, displayed)
    gaps = list(quality.missing_metrics)
    gaps.extend("indicator." + k.lower() for k, value in displayed.items() if value is None)
    gaps.extend("identity." + k for k in ("name", "board") if not admitted.identity.get(k))
    gaps.extend(f"structure.prior_{n}" for n in (20, 60) if len(series.bars) <= n)
    return {
        "evidence": _camel(
            snapshot.model_dump(mode="json", exclude={"snapshot_id"}, exclude_none=True)
        ),
        "quality": _camel(quality.model_dump(mode="json")),
        "identity": admitted.identity,
        "gaps": gaps,
        "levels": levels,
        "ranges": ranges,
        "indicators": displayed,
        "financials": admitted.financials,
        "newsStatus": admitted.news_status,
        "readinessPosture": prepared.readiness_posture,
        "diagnostics": admitted.diagnostics,
    }
