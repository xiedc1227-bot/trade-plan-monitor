"""Offline source and synthetic lot evidence for the retained X09 inventory suffix."""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import TypeAdapter

from trade_plan_monitor.ai.source_coverage import (
    _X09_PINNED_CANDIDATE_HASH,
    _X09_RELATIONSHIP,
    _X09_RSI,
    _X09_TRADING_RULE_SPANS,
    analyze_schema11_source_offline,
)
from trade_plan_monitor.decision.market_regime import Truth, predicate
from trade_plan_monitor.domain.daily_plan_models import PositiveWholeQty
from trade_plan_monitor.domain.unified_plan_validation import Schema11PlanDraft
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.state.daily_state_models import DailyOpeningSimulationBatch

_INVENTORY_SPAN = (226, 231)
_SETTLEMENT_SPAN = _X09_TRADING_RULE_SPANS[0]
_REQUESTED_QUANTITY = TypeAdapter(PositiveWholeQty)


@dataclass(frozen=True, slots=True)
class X09OfflineSellableInventoryAnalysis:
    """A source-bound check of one supplied synthetic lot."""

    source_sha256: str
    candidate_content_hash: str
    inventory_span: tuple[int, int]
    settlement_span: tuple[int, int]
    batch: DailyOpeningSimulationBatch | None
    requested_quantity: int | None
    calendar: tuple[TradingDay, ...]
    outcome: Truth
    status: Literal["PARTIAL_OFFLINE"] = field(default="PARTIAL_OFFLINE", init=False)
    authority_granted: Literal[False] = field(default=False, init=False)


def _verified_quantity(batch, calendar, exchange):
    if batch is None or batch.acquired_trade_date is None:
        return None
    acquired, observed = batch.acquired_trade_date, batch.observed_trade_date
    days = {acquired, observed}
    matches = tuple(row for row in calendar if row.exchange == exchange and row.cal_date in days)
    if len(matches) != len(days) or {row.cal_date for row in matches} != days:
        return None
    if any(not row.is_open for row in matches):
        return None
    observed_row = next(row for row in matches if row.cal_date == observed)
    if observed > acquired and observed_row.previous_trade_date < acquired:
        return None
    # The lot validator enforces zero sellability on the acquisition date.
    return batch.sellable_quantity


def analyze_x09_sellable_inventory_offline(
    draft: Schema11PlanDraft,
    source_bytes: bytes,
    *,
    source_sha256: str,
    inventory_span: tuple[int, int],
    batch: DailyOpeningSimulationBatch | None,
    requested_quantity: int | None,
    calendar: tuple[TradingDay, ...],
) -> X09OfflineSellableInventoryAnalysis:
    """Check a hypothetical whole-lot request under the retained T+1 declaration."""
    if inventory_span != _INVENTORY_SPAN or any(type(bound) is not int for bound in inventory_span):
        raise ValueError(
            "offline source analysis needs the exact retained X09 sellable inventory span"
        )
    proof = analyze_schema11_source_offline(
        draft, source_bytes, source_sha256=source_sha256,
        relationship_span=_X09_RELATIONSHIP, rsi_span=_X09_RSI,
        trading_rule_spans=_X09_TRADING_RULE_SPANS,
    )
    if proof.candidate_content_hash != _X09_PINNED_CANDIDATE_HASH:
        raise ValueError(
            "offline source analysis needs the exact retained X09 candidate content hash"
        )
    if source_bytes.decode("utf-8")[slice(*inventory_span)] != "和可卖库存":
        raise ValueError(
            "offline source analysis needs the exact retained X09 sellable inventory text"
        )

    if requested_quantity is not None:
        requested_quantity = _REQUESTED_QUANTITY.validate_python(requested_quantity)
    if batch is not None:
        batch = DailyOpeningSimulationBatch.model_validate(dict(batch))
    calendar = tuple(TradingDay.model_validate(dict(row)) for row in calendar)
    available = _verified_quantity(batch, calendar, draft.market)
    outcome = predicate(requested_quantity, available, inclusive=True)
    return X09OfflineSellableInventoryAnalysis(
        proof.source_sha256, proof.candidate_content_hash, inventory_span, _SETTLEMENT_SPAN,
        batch, requested_quantity, calendar, outcome,
    )
