# Modified for trade-plan-monitor from QuantDinger. See qd/PROVENANCE.json and LICENSE.
"""Small workflow registry that adds research depth without replacing orchestration."""

from __future__ import annotations

from typing import Any

_WORKFLOWS: dict[str, dict[str, Any]] = {
    "CNStock": {
        "workflow_id": "cn_equity_deep_dive_v1",
        "artifact_type": "equity_research",
        "required_capabilities": ["price_history", "financials", "company_profile"],
        "optional_capabilities": [
            "company_news",
            "exchange_disclosures",
            "northbound_flow",
            "margin_financing",
            "analyst_expectations",
            "cn_macro",
        ],
    },
}


def resolve_workflow(market: str) -> dict[str, Any]:
    if market != "CNStock":
        raise ValueError("only CNStock is supported")
    workflow = _WORKFLOWS[market]
    return {
        **workflow,
        "required_capabilities": list(workflow["required_capabilities"]),
        "optional_capabilities": list(workflow["optional_capabilities"]),
    }
