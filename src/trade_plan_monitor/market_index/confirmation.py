"""Index bindings for daily confirmation gates, independent of quantity linkage."""

from trade_plan_monitor.market_index.identity import ReferenceMarketBinding
from trade_plan_monitor.market_index.snapshots import build_market_index_snapshot

CONFIRMATION_INDEX_DAILY_LIMIT = 120


def confirmation_index_binding(plan) -> ReferenceMarketBinding | None:
    """Read the canonical binding from the plan's validated daily confirmation rules."""
    for rule in getattr(plan, "ordinary_rules", ()):
        gate = getattr(rule, "confirmation_index_gate", None)
        if gate is not None:
            return ReferenceMarketBinding(index_code=gate.index_code)
    return None


def build_daily_confirmation_snapshot(
    *, index_code, decision_cutoff, bars, content_revision, observed_at, observed_no_later_than,
):
    """Seal only official daily bars using the existing index snapshot hash.

    Snapshot health is for the intraday dashboard, where LIVE requires a
    five-minute bar. Daily confirmations verify the sealed official bars and
    their exact exchange-calendar windows. They have no minute dependency.
    """
    return build_market_index_snapshot(
        index_code=index_code, decision_cutoff=decision_cutoff, requests=(),
        five_minute_bars=(), official_daily_bars=bars, content_revision=content_revision,
        observed_at=observed_at, observed_no_later_than=observed_no_later_than,
        minimum_official_daily_bar_count=60,
    )
