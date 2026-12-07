"""Follow one reviewed ANY entry from its official close through both manual fills."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from tests.integration.test_daily_plan_chain import FRIDAY, SH, TUESDAY, WEDNESDAY, Chain
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote, admit_qfq_daily
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.runtime.daily_service import DailyRuntimeInputs
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.state.source_action_authority import require_source_action_authority
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError


def route_plan(*, with_second=False):
    raw = unified_payload()
    buy = raw["ordinary_rules"][0]
    reference = dict(mode="FIXED", value="1900", unit="FEN", as_of=str(FRIDAY),
                     source="Synthetic threshold")
    buy.update(rule_id="A1", zone=None, independent_signal={"mode": "ONCE_PER_RULE"},
               condition={"type": "ANY", "conditions": [
                   dict(type="DAILY_PRICE_COMPARE", field="close", offset=0,
                        comparator=op, reference=reference) for op in ("LT", "GT")
               ]})
    raw["levels"] = None
    branch = raw["risk_branches"][0]
    branch.update(rule_id="tactical-stop", involves_core=False, target_core_qty=100,
                  target_tactical_qty=0, evidence_mode="ONE_OFFICIAL_CLOSE",
                  suspension_confirmation_policy=None,
                  route_stop={"entry_rule_id": "A1", "lines_fen": [1855, 1970]})
    if with_second:
        raw["ordinary_rules"].append({
            **buy, "rule_id": "A2",
            "condition": dict(type="DAILY_PRICE_COMPARE", field="close", offset=0,
                              comparator="GT", reference={**reference, "value": "2030"}),
            "independent_signal": {"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "A1"},
        })
        branch["route_stop"]["either_after_rule_id"] = "A2"
    raw["risk_branches"] = [branch]
    return UnifiedTradePlan.model_validate(raw)


@pytest.mark.parametrize(("entry_close", "with_second", "exit_qty"), [
    (1860, False, 0), (1990, False, 100), (1860, True, 200),
])
def test_same_close_after_synced_a1_uses_filled_route_and_preserves_core(
    tmp_path, entry_close, with_second, exit_qty,
):
    chain = Chain(tmp_path)
    chain.plan = route_plan(with_second=with_second)
    thursday = FRIDAY - timedelta(days=1)
    entry_day = thursday if with_second else FRIDAY
    fill_day = FRIDAY if with_second else TUESDAY
    with chain.client:
        chain.now = datetime.combine(entry_day, datetime.min.time(), SH).replace(hour=8)
        chain.activate()
        with chain.plans._unit_of_work() as work:
            for prior, day in ((thursday - timedelta(days=1), thursday), (thursday, FRIDAY),
                               (FRIDAY, TUESDAY), (TUESDAY, WEDNESDAY)):
                work.daily.session.add(TradingCalendar(exchange=chain.plan.market, cal_date=day,
                    is_open=True, previous_trade_date=prior))
            work.commit()
        chain.position(core=100)
        entry = chain.series(entry_day, entry_close)
        chain.now = chain.now.replace(hour=16)
        chain.evaluate(series=entry, official=entry_day)
        chain.now = datetime.combine(fill_day, datetime.min.time(), SH).replace(hour=10)
        ready = chain.evaluate(series=entry, price=1900).snapshot["signals"][0]
        assert ready["executable_qty"] == 100
        first_fill = chain.simulate(ready, actual_price_fen=1900)
        assert first_fill["inventory"]["totalQty"] == 200
        bought_lots = {first_fill["simulationId"]}
        if with_second:
            chain.now = chain.now.replace(hour=16)
            second = chain.series(FRIDAY, 2070)
            chain.evaluate(series=second, official=FRIDAY)
            chain.now = datetime.combine(TUESDAY, datetime.min.time(), SH).replace(hour=10)
            signals = chain.evaluate(series=second, price=2070).snapshot["signals"]
            buy = next(signal for signal in signals if signal["rule_id"] == "A2")
            second_fill = chain.simulate(buy)
            assert second_fill["inventory"]["totalQty"] == 300
            bought_lots.add(second_fill["simulationId"])

    # Both entries have the same fill price and date. Restart before the identical close.
    restarted = Chain(tmp_path)
    restarted.plan, restarted.version = chain.plan, chain.version
    with restarted.client:
        restarted.now = chain.now.replace(hour=16)
        stop_close = restarted.series(TUESDAY, 1900)
        at_close = restarted.evaluate(series=stop_close, official=TUESDAY).snapshot
        assert at_close["risks"][0]["status"] == ("CONFIRMED" if exit_qty else "CLEAR")
        assert at_close["risk_action"]["tactical_qty"] == 0
        restarted.now = datetime.combine(WEDNESDAY, datetime.min.time(), SH).replace(hour=10)
        next_session = restarted.evaluate(series=stop_close, price=1900).snapshot
        action = next_session["risk_action"]
        assert (action["tactical_qty"], action["core_qty"]) == (exit_qty, 0)
        if exit_qty:
            for replacement in ({"entry_signal_id": "unrelated-entry"},
                                {"earliest_execution_date": str(WEDNESDAY + timedelta(days=1))}):
                with restarted.plans._unit_of_work() as work:
                    risk = work.daily.get(action["cause_id"])
                    work.daily.save(risk["id"], kind="RISK", symbol=chain.plan.symbol,
                                    lineage=risk["lineage"], expected_revision=risk["revision"],
                                    payload={**risk["payload"], **replacement})
                    with pytest.raises(SourceCoverageAuthorityError):
                        require_source_action_authority(
                            work, chain.version["id"], cause_id=risk["id"])
            sale = restarted.simulate(action, quantity=exit_qty)
            inventory = sale["inventory"]
            assert (inventory["coreQty"], inventory["tacticalQty"]) == (100, 0)
            with restarted.plans._unit_of_work() as work:
                debits = work.daily.get(sale["simulationId"])["payload"]["lot_allocations"]
            assert sorted((d["id"], d["bucket"], d["quantity"]) for d in debits) == sorted(
                (lot_id, "TACTICAL", 100) for lot_id in bought_lots)
        else:
            assert next_session["inventory"]["core_qty"] == 100
            assert next_session["inventory"]["tactical_qty"] == 100


@pytest.mark.parametrize("refresh", ["new-anchor", "same-close", "legacy-head", "legacy-history"])
@pytest.mark.parametrize("late", [False, True], ids=["on-time", "late"])
def test_route_stop_keeps_previous_official_close_outcome_after_restart(tmp_path, refresh, late):
    wednesday = FRIDAY - timedelta(days=2)
    thursday = FRIDAY - timedelta(days=1)
    monday = FRIDAY + timedelta(days=3)
    sessions = (wednesday, thursday, FRIDAY, monday, TUESDAY)
    chain = Chain(tmp_path)
    chain.plan = route_plan(with_second=True)

    def at(day, hour):
        return datetime.combine(day, time(hour), SH)

    def bar(day, price, received_at=None):
        return DailyBar(symbol=chain.plan.symbol, trade_date=day, open_fen=price,
            high_fen=price + 20, low_fen=price - 20, close_fen=price, volume_shares=1000,
            amount_yuan=Decimal(20000), is_official=True, received_at=received_at or at(day, 16))

    def series(closes, anchor=Decimal(1), *, late_bar=None):
        last = closes[-1][0]
        bars = tuple(bar(day, price) for day, price in closes)
        anchor_date = last if late_bar is None else late_bar.received_at.date()
        cutoff = at(last, 16) if late_bar is None else late_bar.received_at
        if late_bar is not None:
            bars = (*bars[:-1], late_bar)
        factors = {day: anchor if day == last else Decimal(1) for day, _ in closes}
        if late_bar is not None:
            factors[last], factors[anchor_date] = Decimal(1), anchor
        return admit_qfq_daily(raw_bars=bars, factors=factors, adjustment_as_of=anchor_date,
            quote_basis_factor=anchor, provider="offline", session_dates=sessions,
            suspended_dates=(), cutoff=cutoff)

    def evaluate(current, value, official=None, price=None, *, nominal=None):
        quote = None if price is None else DailyExecutionQuote(
            symbol=chain.plan.symbol, price_fen=price, quote_at=current.now,
            available_at=current.now, evaluated_at=current.now, tradable=True,
            special_state_verified=True, liquidity_available=True,
        )
        return current.runtime.run_inputs(plan=current.plan, inputs=DailyRuntimeInputs(
            evaluated_at=current.now, official_trade_date=official, series=value,
            session_dates=sessions, suspended_dates=(), quote=quote, data_blockers=(),
            **({"route_stop_nominal_close": nominal, "runtime_generation": "offline-test"}
               if nominal is not None else {}),
        )).snapshot

    with chain.client:
        chain.now = at(wednesday, 8)
        chain.activate()
        with chain.plans._unit_of_work() as work:
            previous = (wednesday - timedelta(days=1), *sessions[:-1])
            for day, prior in zip(sessions, previous, strict=True):
                work.daily.session.add(TradingCalendar(exchange=chain.plan.market, cal_date=day,
                    is_open=True, previous_trade_date=prior))
            work.commit()
        chain.position(core=100)
        a1 = series(((wednesday, 1990),))
        chain.now = at(wednesday, 16)
        evaluate(chain, a1, official=wednesday)
        chain.now = at(thursday, 10)
        first, = evaluate(chain, a1, price=1990)["signals"]
        assert first["executable_qty"] == 100
        chain.simulate(first)

        a2 = series(((thursday, 2070),))
        chain.now = at(thursday, 16)
        evaluate(chain, a2, official=thursday)
        chain.now = at(FRIDAY, 10)
        second = next(signal for signal in evaluate(chain, a2, price=2070)["signals"]
                      if signal["rule_id"] == "A2")
        assert second["executable_qty"] == 100
        assert chain.simulate(second)["inventory"]["totalQty"] == 300

        chain.now = at(FRIDAY, 16)
        original = evaluate(chain, series(((FRIDAY, 1972),)), official=FRIDAY)
        assert original["risks"][0]["status"] == "CLEAR"
        assert original["risk_action"]["tactical_qty"] == 0
        if refresh.startswith("legacy-"):
            with chain.plans._unit_of_work() as work:
                identities = (original["risks"][0]["risk_id"],
                              "evaluation-head-" + chain.plan.symbol)
                for identity in identities:
                    row = work.daily.get(identity)
                    payload = row["payload"]
                    state = payload if row["kind"] == "RISK" else payload["risks"][0]
                    state.pop("last_evaluated_route_close")
                    if row["kind"] == "EVALUATION" and refresh == "legacy-history":
                        payload["daily_evidence"] = None
                    work.daily.save(identity, kind=row["kind"], symbol=row["symbol"],
                                    lineage=row["lineage"], expected_revision=row["revision"],
                                    payload=payload)
                work.commit()

    restarted = Chain(tmp_path)
    restarted.plan, restarted.version = chain.plan, chain.version
    with restarted.client:
        if refresh != "new-anchor":
            restarted.now = at(FRIDAY, 17)
            refresh = evaluate(restarted, series(((FRIDAY, 1969),)), official=FRIDAY)
            assert refresh["risks"][0]["status"] == "CLEAR"
        nominal = bar(monday, 1960, at(TUESDAY, 8)) if late else None
        rebased = series(((FRIDAY, 1972), (monday, 1960)), anchor=Decimal("1.01"),
                         late_bar=nominal)
        assert rebased.bars[0].close < 1970
        restarted.now = at(monday, 16) if nominal is None else nominal.received_at
        if late:
            restarted.runtime._observe = lambda *_: None
            assert rebased.bars[-1].close != 1960
        new_close = evaluate(restarted, rebased, official=monday, nominal=nominal)
        if late:
            evidence, = new_close["risk_evaluations"]
            assert evidence["ordinary_close"]["close_fen"] == "1960"
            assert evidence["ordinary_close"]["current_basis_id"] != rebased.basis_id
            assert new_close["route_stop_nominal_close"] == nominal.model_dump(mode="json")
        stop, = new_close["risks"]
        assert stop["status"] == "CONFIRMED"
        assert stop["confirmed_trade_date"] == str(monday)
        assert stop["earliest_execution_date"] == str(TUESDAY)
        with restarted.plans._unit_of_work() as work:
            prior = next(row["payload"] for row in work.daily.list(
                symbol=chain.plan.symbol, kind="EVALUATION")
                if row["payload"]["evaluated_at"] == at(FRIDAY, 16).isoformat())
        assert prior["risks"][0]["status"] == "CLEAR"

        restarted.now = at(TUESDAY, 10)
        action = evaluate(restarted, rebased, price=1960)["risk_action"]
        assert action["status"] == "RISK_EXIT"
        assert (action["core_qty"], action["tactical_qty"]) == (0, 200)
        sold = restarted.simulate(action, quantity=200)["inventory"]
        assert (sold["coreQty"], sold["tacticalQty"]) == (100, 0)
