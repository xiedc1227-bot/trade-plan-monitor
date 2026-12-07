"""Audit a fixed-quantity BUY's separate, official daily index gate."""

from datetime import date, time
from fractions import Fraction
from json import dumps
from typing import Self

from pydantic import Field, model_validator

from trade_plan_monitor.decision.market_regime import MarketRegimeEvidence, classify_market_regime
from trade_plan_monitor.domain.daily_hash import daily_hash
from trade_plan_monitor.domain.daily_plan_models import DailyValue, Identifier
from trade_plan_monitor.market_data.models import AShareSymbol, ShanghaiDatetime
from trade_plan_monitor.market_index.canonical import validate_market_index_snapshot_integrity
from trade_plan_monitor.market_index.formulas import calculate_linked_index_facts
from trade_plan_monitor.market_index.identity import ReferenceMarketBinding
from trade_plan_monitor.market_index.models import PositivePoints, Sha256Hex

INDEX_UNVERIFIED = "CONFIRMATION_INDEX_UNVERIFIED"
INDEX_RELATIVE_LAG = "CONFIRMATION_INDEX_RELATIVE_LAG"
INDEX_PROOF_INVALID = "CONFIRMATION_INDEX_PROOF_INVALID"


def _lag_matches(stock, index, max_lag_bps):
    """Compare the exact change of two ratios, without rounding boundary values."""
    return Fraction(stock[1]) / Fraction(stock[0]) - (
        Fraction(index[1]) / Fraction(index[0])
    ) >= -Fraction(max_lag_bps, 10_000)


class ConfirmationIndexProof(DailyValue):
    """Private price-gate proof attached only to the admitted signal that owns it."""

    symbol: AShareSymbol
    rule_id: Identifier
    plan_version_id: Identifier
    review_id: Identifier
    signal_id: Sha256Hex
    condition_evidence_fingerprint: Sha256Hex
    decision_session: date
    evidence_cutoff: ShanghaiDatetime
    snapshot_hash: Sha256Hex
    market: MarketRegimeEvidence
    max_lag_bps: int | None = Field(strict=True, ge=0)
    comparison_start: date | None = None
    stock_closes: tuple[PositivePoints, PositivePoints] | None = None
    index_closes: tuple[PositivePoints, PositivePoints] | None = None

    @model_validator(mode="after")
    def validate_gate_admission(self) -> Self:
        market = self.market
        if (
            market != classify_market_regime(market.facts)
            or market.regime != "NORMAL_TRANSITION"
            or market.facts.decision_session != self.decision_session
            or market.facts.evidence_cutoff != self.evidence_cutoff
        ):
            raise ValueError("frozen confirmation index regime does not pass its declared gate")
        has_returns = self.stock_closes is not None or self.index_closes is not None or (
            self.comparison_start is not None
        )
        if self.max_lag_bps is None:
            if has_returns:
                raise ValueError("regime-only confirmation cannot carry a return comparison")
        elif (
            self.comparison_start is None or self.comparison_start >= self.decision_session
            or self.stock_closes is None or self.index_closes is None
            or not _lag_matches(self.stock_closes, self.index_closes, self.max_lag_bps)
        ):
            raise ValueError("frozen relative returns fail the declared lag bound")
        return self


def evaluate_confirmation_index(gate, *, snapshot, series, session_dates, cutoff):
    """Return auditable proof payload and blocker for the candidate's official close."""
    if series is None or cutoff is None or snapshot is None:
        return None, INDEX_UNVERIFIED
    day = series.bars[-1].trade_date
    days = tuple(d for d in session_dates if d <= day)
    if (
        len(days) < 60 or days[-1] != day or days != tuple(sorted(set(days)))
        or cutoff.date() < day or (cutoff.date() == day and cutoff.time() < time(15))
        or snapshot.index_code != gate.index_code
        or snapshot.decision_cutoff.date() < day or snapshot.decision_cutoff > cutoff
        or snapshot.observed_at > cutoff or series.cutoff > cutoff
    ):
        return None, INDEX_UNVERIFIED
    wanted_index = days[-60:]
    bars = tuple(bar for bar in snapshot.official_daily_bars if bar.bar_at.date() in wanted_index)
    if tuple(bar.bar_at.date() for bar in bars) != wanted_index or any(
        bar.observed_at > snapshot.observed_at for bar in bars
    ):
        return None, INDEX_UNVERIFIED
    try:
        validate_market_index_snapshot_integrity(snapshot)
        facts = calculate_linked_index_facts(
            reference_market=ReferenceMarketBinding(index_code=gate.index_code),
            bars=bars,
            session_dates=days,
            decision_session=day,
            evidence_cutoff=cutoff,
        )
    except (TypeError, ValueError):
        return None, INDEX_UNVERIFIED
    market = classify_market_regime(facts)
    if market.regime == "UNKNOWN":
        return None, INDEX_UNVERIFIED
    if market.regime != "NORMAL_TRANSITION":
        return None, "CONFIRMATION_INDEX_" + market.regime
    proof = dict(
        decision_session=day,
        evidence_cutoff=cutoff,
        snapshot_hash=snapshot.snapshot_hash,
        market=market,
        max_lag_bps=gate.max_lag_bps,
    )
    if gate.max_lag_bps is None:
        return proof, None
    wanted_stock = days[-6:]
    stock = tuple(bar for bar in series.bars if bar.trade_date in wanted_stock)
    if tuple(bar.trade_date for bar in stock) != wanted_stock:
        return None, INDEX_UNVERIFIED
    stock_closes = (stock[0].close, stock[-1].close)
    index_closes = (bars[-6].close_points, bars[-1].close_points)
    if not _lag_matches(stock_closes, index_closes, gate.max_lag_bps):
        return None, INDEX_RELATIVE_LAG
    proof.update(
        comparison_start=wanted_stock[0], stock_closes=stock_closes, index_closes=index_closes,
    )
    return proof, None


def confirmation_index_proof_matches(plan, rule, signal, evaluated_at):
    """Require the originally frozen proof before granting any next-session write."""
    gate = getattr(rule, "confirmation_index_gate", None)
    if gate is None:
        return True
    raw = signal.get("confirmation_index_proof")
    if not isinstance(raw, dict):
        return False
    try:
        proof = ConfirmationIndexProof.model_validate_json(
            dumps(raw, ensure_ascii=False)
        )
    except (TypeError, ValueError):
        return False
    return (
        signal["side"] == "BUY"
        and proof.symbol == plan.symbol
        and proof.rule_id == rule.rule_id == signal["rule_id"]
        and proof.plan_version_id == signal["plan_version_id"]
        and proof.review_id == signal["review_id"]
        and proof.signal_id == signal["signal_id"]
        and str(proof.decision_session) == signal["confirmed_trade_date"]
        and proof.evidence_cutoff <= evaluated_at
        and proof.max_lag_bps == gate.max_lag_bps
        and proof.market.facts.reference_market.index_code == gate.index_code
        and proof.condition_evidence_fingerprint == signal["evidence_fingerprint"]
        == daily_hash("condition-signal-evidence-v1", signal["evidence"])
    )
