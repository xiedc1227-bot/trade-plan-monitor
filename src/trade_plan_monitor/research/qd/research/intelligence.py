# Modified for trade-plan-monitor from QuantDinger. See qd/PROVENANCE.json and LICENSE.
"""Auditable, deterministic research calculations over collected evidence."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from .workflows import resolve_workflow


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except TypeError, ValueError:
        return None
    return result if math.isfinite(result) else None


def _closes(payload: Mapping[str, Any]) -> list[float]:
    values: list[float] = []
    for row in payload.get("kline") or []:
        if not isinstance(row, Mapping):
            continue
        value = _number(row.get("close"))
        if value is not None and value > 0:
            values.append(value)
    return values


def _returns(values: list[float]) -> list[float]:
    return [
        values[index] / values[index - 1] - 1
        for index in range(1, len(values))
        if values[index - 1] > 0
    ]


def _performance(payload: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    values = _closes(payload)
    audit: list[dict[str, Any]] = []
    if len(values) < 2:
        return {}, audit
    returns = _returns(values)
    metrics: dict[str, Any] = {
        "sample_bars": len(values),
        "period_return_pct": round((values[-1] / values[0] - 1) * 100, 4),
    }
    audit.append(
        {
            "metric": "period_return_pct",
            "formula": "(last_close / first_close - 1) * 100",
            "inputs": {"first_close": values[0], "last_close": values[-1]},
        }
    )
    if returns:
        mean = sum(returns) / len(returns)
        variance = sum((item - mean) ** 2 for item in returns) / max(1, len(returns) - 1)
        metrics["realized_volatility_per_bar_pct"] = round(math.sqrt(variance) * 100, 4)
        audit.append(
            {
                "metric": "realized_volatility_per_bar_pct",
                "formula": "sample_std(close_to_close_returns) * 100",
                "inputs": {"return_count": len(returns)},
            }
        )
    peak = values[0]
    max_drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        max_drawdown = min(max_drawdown, value / peak - 1)
    metrics["max_drawdown_pct"] = round(max_drawdown * 100, 4)
    audit.append(
        {
            "metric": "max_drawdown_pct",
            "formula": "min(close / running_peak - 1) * 100",
            "inputs": {"bar_count": len(values)},
        }
    )
    return metrics, audit


def _available_capabilities(market: str, payload: Mapping[str, Any]) -> set[str]:
    available = {"price_history"} if payload.get("kline") else set()
    if payload.get("fundamental"):
        available.add("financials")
    if market == "CNStock":
        company = payload.get("company") or {}
        if company.get("name") or company.get("company_name"):
            available.add("company_profile")
        if any(
            isinstance(item, Mapping) and item.get("asset_relevance") in {"direct", "material"}
            for item in payload.get("news") or []
        ):
            available.add("company_news")
    return available


def build_research_intelligence(
    payload: Mapping[str, Any],
    *,
    quality: Mapping[str, Any],
    evidence: list[Mapping[str, Any]],
) -> dict[str, Any]:
    from ..professional_report.features.equity import build_equity_features

    market = payload["market"]
    workflow = resolve_workflow(market)
    available = _available_capabilities(market, payload)
    required = workflow["required_capabilities"]
    optional = workflow["optional_capabilities"]
    features = build_equity_features(market, payload, evidence)
    available.update(
        key for key, status in features["capability_status"].items() if status == "available"
    )
    missing_required = [item for item in required if item not in available]
    missing_optional = [item for item in optional if item not in available]
    performance, audit = _performance(payload)
    quality_score = _number((quality or {}).get("quality_score")) or 0.0
    if missing_required or quality_score < 0.45:
        posture = "insufficient"
    elif missing_optional or quality_score < 0.75:
        posture = "conditional"
    else:
        posture = "decision_ready"
    return {
        **workflow,
        "readiness_posture": posture,
        "missing_required_capabilities": missing_required,
        "missing_optional_capabilities": missing_optional,
        "capability_status": features["capability_status"],
        "performance": performance,
        "calculation_audit": audit,
    }
