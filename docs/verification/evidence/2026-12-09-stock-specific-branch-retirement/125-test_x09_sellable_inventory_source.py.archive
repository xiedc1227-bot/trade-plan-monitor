"""Check the retained X09 sellable-inventory suffix with synthetic lots."""

import json
from datetime import date
from hashlib import sha256

import pytest
from pydantic import ValidationError
from tests.unit.test_unified_plan_domain import _assert_x09_truth_source, _schema11_x09, _x09_truth

from trade_plan_monitor.ai.source_coverage import analyze_schema11_source_offline
from trade_plan_monitor.domain.daily_plan_validation import load_schema11_draft_json
from trade_plan_monitor.market_data.models import TradingDay
from trade_plan_monitor.state.daily_state_models import DailyOpeningSimulationBatch

_SPAN = (226, 231)
_SETTLEMENT = (219, 226)
_CANDIDATE_HASH = "226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7"
_FRIDAY = date(2026, 11, 6)
_MONDAY = date(2026, 11, 9)
_ACQUIRED = TradingDay(exchange="SSE", cal_date=_FRIDAY, is_open=True,
                      previous_trade_date=date(2026, 11, 5))
_OBSERVED = TradingDay(exchange="SSE", cal_date=_MONDAY, is_open=True,
                      previous_trade_date=_FRIDAY)


def _batch(available, *, acquired=_FRIDAY, observed=_MONDAY):
    return DailyOpeningSimulationBatch(
        origin="monitor-loop-opening-v1", id="synthetic-x09-lot", bucket="TACTICAL",
        quantity=200, acquired_trade_date=acquired, observed_trade_date=observed,
        sellable_quantity=available,
    )


def _analyze(raw, source, **changes):
    from trade_plan_monitor.ai.source_x09_sellable_offline import (
        analyze_x09_sellable_inventory_offline,
    )

    kwargs = {
        "source_sha256": sha256(source).hexdigest(),
        "inventory_span": _SPAN,
        "batch": _batch(100),
        "requested_quantity": 100,
        "calendar": (_ACQUIRED, _OBSERVED),
    }
    return analyze_x09_sellable_inventory_offline(
        load_schema11_draft_json(json.dumps(raw)), source, **(kwargs | changes),
    )


@pytest.mark.parametrize(("available", "requested", "outcome"), [
    (None, 100, "MISSING_INPUT"),
    (0, 100, "UNSATISFIED"),
    (100, 200, "UNSATISFIED"),
    (100, 100, "SATISFIED"),
    (200, 100, "SATISFIED"),
], ids=["unknown", "zero", "one-lot-short", "exact", "enough"])
def test_x09_sellable_inventory_binds_the_suffix_candidate_and_synthetic_batch(
    available, requested, outcome,
):
    truth, source = _x09_truth()
    _assert_x09_truth_source(truth, source)
    obligation, = (row for row in truth["obligations"] if row["id"] == "P-SETTLEMENT")
    assert tuple(obligation["span"]) == (_SETTLEMENT[0], _SPAN[1])
    assert obligation["candidate_fields"] == {"/trading_rules/settlement": "NEXT_EXCHANGE_SESSION"}
    assert source.decode("utf-8")[slice(*_SPAN)] == "和可卖库存"
    batch = _batch(available)

    proof = _analyze(_schema11_x09(), source, batch=batch, requested_quantity=requested)

    assert (proof.inventory_span, proof.settlement_span) == (_SPAN, _SETTLEMENT)
    assert proof.source_sha256 == truth["source"]["sha256"]
    assert proof.candidate_content_hash == _CANDIDATE_HASH
    assert (proof.batch, proof.requested_quantity, proof.calendar) == (
        batch, requested, (_ACQUIRED, _OBSERVED),
    )
    assert proof.outcome == outcome
    assert proof.status == "PARTIAL_OFFLINE" and proof.authority_granted is False


def test_x09_sellable_inventory_same_day_stays_locked():
    _, source = _x09_truth()
    batch = _batch(0, observed=_FRIDAY)
    result = _analyze(_schema11_x09(), source, batch=batch, calendar=(_ACQUIRED,))
    assert result.outcome == "UNSATISFIED"
    forged = DailyOpeningSimulationBatch.model_construct(
        **(dict(batch) | {"sellable_quantity": 100}),
    )
    with pytest.raises(ValidationError, match=r"contradicts observed T\+1"):
        _analyze(_schema11_x09(), source, batch=forged, calendar=(_ACQUIRED,))


@pytest.mark.parametrize("changes", [
    {"batch": None},
    {"batch": _batch(0, acquired=None)},
    {"requested_quantity": None},
    {"calendar": (_OBSERVED,)},
    {"calendar": (_ACQUIRED,)},
    {"calendar": (_ACQUIRED, _OBSERVED, _OBSERVED)},
    {"calendar": (_ACQUIRED, _OBSERVED.model_copy(update={"exchange": "SZSE"}))},
    {"calendar": (
        _ACQUIRED, _OBSERVED.model_copy(update={"previous_trade_date": date(2026, 11, 5)}),
    )},
], ids=["no-lot", "no-acquisition", "no-request", "no-acquired-day", "no-observed-day",
        "duplicate-day", "wrong-exchange", "inconsistent-predecessor"])
def test_x09_sellable_inventory_keeps_incomplete_evidence_unknown(changes):
    _, source = _x09_truth()
    proof = _analyze(_schema11_x09(), source, **changes)
    assert proof.outcome == "MISSING_INPUT" and not proof.authority_granted


@pytest.mark.parametrize("span", [_SETTLEMENT, (219, 231), (232, 240), (226.0, 231)])
def test_x09_sellable_inventory_rejects_misbound_spans(span):
    _, source = _x09_truth()
    with pytest.raises(ValueError, match="exact retained X09 sellable inventory span"):
        _analyze(_schema11_x09(), source, inventory_span=span)


def test_x09_sellable_inventory_rejects_invalid_share_units():
    _, source = _x09_truth()
    with pytest.raises(ValidationError, match="multiple of 100"):
        _analyze(_schema11_x09(), source, requested_quantity=99)
    forged = DailyOpeningSimulationBatch.model_construct(
        **(dict(_batch(100)) | {"sellable_quantity": 99}),
    )
    with pytest.raises(ValidationError, match="multiple of 100"):
        _analyze(_schema11_x09(), source, batch=forged)


def test_x09_sellable_inventory_rejects_rehashed_source_and_changed_candidate():
    _, source = _x09_truth()
    altered = source.replace("和可卖库存".encode(), "和总持库存".encode(), 1)
    assert altered != source and len(altered) == len(source)
    with pytest.raises(ValueError, match="retained X09 UTF-8 source and SHA-256"):
        _analyze(_schema11_x09(), altered)
    raw = _schema11_x09()
    raw["position"]["max_qty"] = 1100
    with pytest.raises(ValueError, match="exact retained X09 candidate content hash"):
        _analyze(raw, source)


def test_x09_sellable_inventory_keeps_existing_source_unverified_spans():
    _, source = _x09_truth()
    raw = _schema11_x09()
    before = analyze_schema11_source_offline(
        load_schema11_draft_json(json.dumps(raw)), source,
        source_sha256=sha256(source).hexdigest(), relationship_span=(433, 588),
        rsi_span=(528, 536), trading_rule_spans=(_SETTLEMENT, (232, 240), (241, 252)),
    )
    assert _analyze(raw, source).outcome == "SATISFIED"
    after = analyze_schema11_source_offline(
        load_schema11_draft_json(json.dumps(raw)), source,
        source_sha256=sha256(source).hexdigest(), relationship_span=(433, 588),
        rsi_span=(528, 536), trading_rule_spans=(_SETTLEMENT, (232, 240), (241, 252)),
    )
    assert after == before
    assert (226, 232) in after.unverified_source_spans
