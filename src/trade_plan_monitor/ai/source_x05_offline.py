"""Isolated checks of the exact retained X05 source and native candidate."""

from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.domain.x05_single_floor_plan import Schema12OfflinePlan

_SOURCE_SHA256 = "042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29"
_SIZING_SPANS = ((972, 1009), (1010, 1021), (1025, 1073), (1089, 1118))
_SIZING_SUPPORT = ((318, 329), (745, 780), (781, 801))
_PREVIEW_SPANS = ((1163, 1180), (1139, 1162), (1181, 1197), (1212, 1229), (1241, 1257))
_TIERS = (
    (Decimal("0"), Decimal("0.03"), Decimal("1")),
    (Decimal("0.03"), Decimal("0.06"), Decimal("0.5")),
    (Decimal("0.06"), None, Decimal("0.25")),
)


@dataclass(frozen=True, slots=True)
class X05OfflineSourceAnalysis:
    """One matched relation, tied to the exact source and candidate content."""

    source_sha256: str
    candidate_content_hash: str
    relation_id: str
    spans: tuple[tuple[int, int], ...]
    supporting_spans: tuple[tuple[int, int], ...] = ()
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _retained_x05_candidate_hash(plan: Schema12OfflinePlan, source_bytes: bytes) -> str:
    if type(source_bytes) is not bytes:
        raise TypeError("X05 source analysis needs exact UTF-8 bytes")
    if sha256(source_bytes).hexdigest() != _SOURCE_SHA256:
        raise ValueError("source analysis needs the retained X05 source bytes")
    content_hash = schema12_plan_content_sha256(plan)
    if (plan.symbol, plan.market) != ("600000.SH", "SSE"):
        raise ValueError("candidate does not match the retained X05 security and market")
    return content_hash


def analyze_x05_sizing_source_offline(
    plan: Schema12OfflinePlan, source_bytes: bytes,
) -> X05OfflineSourceAnalysis:
    """Check the retained tier, single-floor order and whole-capacity declarations."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    rule, = plan.ordinary_rules
    sizing = rule.pretrade_policy.sizing
    tiers = tuple((band.lower, band.upper, band.multiplier) for band in sizing.tiers)
    # The native model also fixes the market factors, legal floor and full-size capacity policy.
    if (sizing.base_qty, tiers, plan.position.max_qty) != (1000, _TIERS, 3000):
        raise ValueError("candidate does not match the retained X05 sizing and capacity")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-SIZING-SEQUENCE", _SIZING_SPANS, _SIZING_SUPPORT,
    )


def analyze_x05_preview_source_offline(
    plan: Schema12OfflinePlan, source_bytes: bytes,
) -> X05OfflineSourceAnalysis:
    """Check preview mode and price roles independently of fees or review admission."""
    content_hash = _retained_x05_candidate_hash(plan, source_bytes)
    rule, = plan.ordinary_rules
    preview = rule.pretrade_policy.economics
    levels = plan.levels
    if ((preview.target_price_fen, preview.risk_price_fen) != (1200, 800)
            or (levels.pressure, levels.risk_line_fen, levels.risk_comparison)
            != (None, None, None)):
        raise ValueError("candidate does not match the retained X05 preview price roles")
    return X05OfflineSourceAnalysis(
        _SOURCE_SHA256, content_hash, "X05-REL-PREVIEW-ENTRY-AND-LEVELS", _PREVIEW_SPANS,
    )
