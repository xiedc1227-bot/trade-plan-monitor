"""Follow one reviewed ANY entry from its official close through both manual fills."""

from datetime import datetime, timedelta

import pytest
from tests.integration.test_daily_plan_chain import FRIDAY, SH, TUESDAY, WEDNESDAY, Chain
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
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
