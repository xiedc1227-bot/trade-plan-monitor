"""Official index close is a distinct, frozen gate for both fixed-quantity buys."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from tests.integration.test_daily_a1_routes_runtime import (
    BREAKOUT,
    BREAKOUT_HISTORY,
    BULLISH,
    DAY_3,
    DAY_5,
    DAY_6,
    REFERENCE,
    SESSIONS,
    START,
    _calendar,
    _evaluate,
    _plan,
)
from tests.integration.test_daily_plan_chain import SH, Chain
from tests.integration.test_filled_route_stop import route_plan

from trade_plan_monitor.decision.unified_conditions import entry_route_index, frozen_signal_root
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_index.identity import MarketIndexCode
from trade_plan_monitor.market_index.models import (
    MarketIndexBar,
    MarketIndexInterval,
    MarketIndexSourceKind,
)
from trade_plan_monitor.market_index.snapshots import build_market_index_snapshot

INDEX = MarketIndexCode.SHENZHEN_COMPONENT
CALENDAR = tuple(
    day for offset in range(95, 0, -1)
    if (day := SESSIONS[0] - timedelta(days=offset)).weekday() < 5
) + SESSIONS
PULLBACK = {REFERENCE: (1900, 1920, 1900, 1910, 1000), START: BULLISH}
SECOND_HISTORY = {
    **PULLBACK,
    BREAKOUT: (1995, 2010, 1990, 2000, 1000),
    DAY_5: (2050, 2070, 2040, 2060, 1000),
}


def _indexed_plan(*, enabled=True):
    raw = _plan().model_dump(mode="json")
    raw.update(symbol="000833.SZ", market="SZSE")
    second = route_plan(with_second=True).ordinary_rules[1].model_dump(mode="json")
    raw["ordinary_rules"].append(second)
    if enabled:
        gate = {"mode": "EXCLUDE_WEAK_BROKEN", "index_code": INDEX.value}
        raw["ordinary_rules"][0]["confirmation_index_gate"] = gate
        second["confirmation_index_gate"] = {**gate, "max_lag_bps": 300}
    return UnifiedTradePlan.model_validate(raw)


def _snapshot(day, *, regime="NORMAL_TRANSITION", missing=False, future=False,
              index=INDEX, final_close=1060):
    days = tuple(d for d in CALENDAR if d <= day)
    start_of_change = len(days) - 26
    bars = []
    for pos, d in enumerate(days):
        if missing and d == days[-6]:
            continue
        close = 1200 - (pos - start_of_change) if (
            regime == "WEAK" and pos >= start_of_change
        ) else 1000
        if d == days[-6]:
            close = 1000
        if d == day:
            close = final_close if regime != "BROKEN" else 900
        value = Decimal(close)
        receipt = datetime.combine(d, time(15, 20), SH)
        bars.append(MarketIndexBar(
            index_code=index, interval=MarketIndexInterval.OFFICIAL_DAILY,
            source_kind=MarketIndexSourceKind.OFFICIAL,
            bar_at=datetime.combine(d, time(15), SH), observed_at=receipt,
            provider_revision=1, open_points=value, high_points=value + 1,
            low_points=value - 1, close_points=value,
        ))
    observed = datetime.combine(day, time(16, 5) if future else time(16), SH)
    return build_market_index_snapshot(
        index_code=index, decision_cutoff=datetime.combine(day, time(15), SH),
        requests=(), five_minute_bars=(), official_daily_bars=tuple(bars),
        content_revision=1, observed_at=observed, observed_no_later_than=observed,
    )


def _enable(chain, *, gate=True):
    chain.plan = _indexed_plan(enabled=gate)
    chain.now = datetime.combine(START, time(8), SH)
    chain.activate()
    calendar = _calendar(chain, CALENDAR)
    chain.position()
    return calendar


@pytest.mark.parametrize("sample,code", [
    ("WEAK", "CONFIRMATION_INDEX_WEAK"),
    ("BROKEN", "CONFIRMATION_INDEX_BROKEN"),
    ("missing", "CONFIRMATION_INDEX_UNVERIFIED"),
    ("gap", "CONFIRMATION_INDEX_UNVERIFIED"),
    ("future", "CONFIRMATION_INDEX_UNVERIFIED"),
    ("wrong-index", "CONFIRMATION_INDEX_UNVERIFIED"),
])
def test_a1_requires_dated_and_known_reference_index_state(tmp_path, sample, code):
    chain = Chain(tmp_path)
    with chain.client:
        calendar = _enable(chain)
        chain.now = datetime.combine(START, time(16), SH)
        index = MarketIndexCode.SSE_COMPOSITE if sample == "wrong-index" else INDEX
        source = None if sample == "missing" else _snapshot(
            START, regime=sample, missing=sample == "gap", future=sample == "future", index=index,
        )
        snapshot = _evaluate(chain, calendar, through=START, overrides=PULLBACK,
                             confirmation_index=source)
        assert snapshot["signals"] == []
        assert code in snapshot["data_blockers"]


@pytest.mark.parametrize("day,execute,history,pick", [
    (START, BREAKOUT, PULLBACK, 0),
    (DAY_5, DAY_6, BREAKOUT_HISTORY, 1),
])
def test_a1_both_price_routes_keep_separate_frozen_index_confirmation(
    tmp_path, day, execute, history, pick,
):
    chain = Chain(tmp_path)
    with chain.client:
        calendar = _enable(chain)
        chain.now = datetime.combine(day, time(16), SH)
        snapshot = _evaluate(chain, calendar, through=day, overrides=history,
                             confirmation_index=_snapshot(day))
        signal, = snapshot["signals"]
        rule = chain.plan.ordinary_rules[0]
        assert entry_route_index(rule, frozen_signal_root(rule, signal)) == pick
        assert signal["planned_qty"] == 100
        assert signal["confirmation_index_proof"]["decision_session"] == day.isoformat()
        public = chain.client.get(f"/api/v1/plan-runtime/{chain.plan.symbol}").json()
        assert "confirmationIndexProof" not in public["snapshot"]["signals"][0]
        chain.now = datetime.combine(execute, time(10), SH)
        ready, = _evaluate(chain, calendar, through=day, overrides=history, official=False,
                           price=1900)["signals"]
        assert ready["executable_qty"] == 100
        assert chain.simulate(ready)["inventory"]["tacticalQty"] == 100


@pytest.mark.parametrize("close,sample,blocker", [
    (2061, "NORMAL_TRANSITION", None),
    (2060, "NORMAL_TRANSITION", None),
    (2059, "NORMAL_TRANSITION", "CONFIRMATION_INDEX_RELATIVE_LAG"),
    (2060, "WEAK", "CONFIRMATION_INDEX_WEAK"),
    (2060, "BROKEN", "CONFIRMATION_INDEX_BROKEN"),
    (2060, "missing", "CONFIRMATION_INDEX_UNVERIFIED"),
    (2060, "stock-suspended", "CONFIRMATION_INDEX_UNVERIFIED"),
])
def test_a2_includes_exact_three_point_boundary_and_blocks_missing_or_bad_state(
    tmp_path, close, sample, blocker,
):
    chain = Chain(tmp_path)
    with chain.client:
        calendar = _enable(chain)
        chain.now = datetime.combine(START, time(16), SH)
        _evaluate(chain, calendar, through=START, overrides=PULLBACK,
                  confirmation_index=_snapshot(START))
        chain.now = datetime.combine(BREAKOUT, time(10), SH)
        ready, = _evaluate(chain, calendar, through=START, overrides=PULLBACK, official=False,
                           price=1900)["signals"]
        chain.simulate(ready)

        chain.now = datetime.combine(DAY_5, time(16), SH)
        history = {**SECOND_HISTORY, DAY_5: (2050, 2070, 2040, close, 1000)}
        suspended = (DAY_3,) if sample == "stock-suspended" else ()
        snapshot = _evaluate(
            chain, calendar, through=DAY_5, overrides=history, suspended=suspended,
            confirmation_index=None if sample == "missing" else _snapshot(DAY_5, regime=sample),
        )
        second = next((s for s in snapshot["signals"] if s["rule_id"] == "A2"), None)
        if blocker:
            assert second is None
            assert blocker in snapshot["data_blockers"]
            return
        assert second is not None
        assert second["planned_qty"] == 100
        assert second["confirmation_index_proof"]["max_lag_bps"] == 300
        chain.now = datetime.combine(DAY_6, time(10), SH)
        ready = next(s for s in _evaluate(
            chain, calendar, through=DAY_5, overrides=history, official=False, price=2050,
        )["signals"] if s["rule_id"] == "A2")
        assert chain.simulate(ready)["inventory"]["tacticalQty"] == 200


def test_prior_plan_does_not_require_index_input(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar = _enable(chain, gate=False)
        chain.now = datetime.combine(START, time(16), SH)
        signal, = _evaluate(chain, calendar, through=START, overrides=PULLBACK)["signals"]
        assert "confirmation_index_proof" not in signal


def test_direct_fill_with_removed_frozen_index_proof_fails_closed(tmp_path):
    chain = Chain(tmp_path)
    with chain.client:
        calendar = _enable(chain)
        chain.now = datetime.combine(START, time(16), SH)
        _evaluate(chain, calendar, through=START, overrides=PULLBACK,
                  confirmation_index=_snapshot(START))
        chain.now = datetime.combine(BREAKOUT, time(10), SH)
        ready, = _evaluate(chain, calendar, through=START, overrides=PULLBACK, official=False,
                           price=1900)["signals"]
        assert ready["executable_qty"] == 100
        with chain.plans._unit_of_work() as work:
            row = work.daily.get(ready["signal_id"])
            payload = dict(row["payload"])
            payload.pop("confirmation_index_proof")
            changed = work.daily.save(
                row["id"], kind="SIGNAL", symbol=row["symbol"], lineage=row["lineage"],
                payload=payload, expected_revision=row["revision"],
            )
            work.commit()
        failed = chain.simulate(
            {**ready, "revision": changed["revision"]}, quantity=100, status=409,
        )
        assert failed["error"]["details"][0]["code"] == "DAILY_SIMULATION_SIGNAL_NOT_EXECUTABLE"
        with chain.plans._unit_of_work() as work:
            assert not work.daily.list(symbol=chain.plan.symbol, kind="SIMULATION")


def test_relative_lag_is_exact_when_neither_price_ratio_terminates():
    from trade_plan_monitor.decision.confirmation_index_gate import _lag_matches

    assert _lag_matches((3000, 3070), (3000, 3160), 300)
    assert not _lag_matches((3000, 3069), (3000, 3160), 300)
