"""Resolve a filled route from its reviewed ANY alternatives and the native receipt."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from tests.unit.test_route_stop_contract import route_payload
from tests.unit.test_source_tranches import confirm

from trade_plan_monitor.decision.unified_conditions import UnifiedConditionEvidence
from trade_plan_monitor.decision.unified_lifecycle import _signal_occurrence_id
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.state.daily_repository import daily_hash

FILL = datetime(2026, 6, 2, 10, tzinfo=SHANGHAI)


def route_plan():
    raw = route_payload()
    raw["ordinary_rules"][0]["quantity"] = 200
    return UnifiedTradePlan.model_validate(raw)


def proof(rule, outcomes):
    children = tuple(
        UnifiedConditionEvidence(condition=child, outcome=status, bar_ids=("bar-" + str(i),))
        for i, (child, status) in enumerate(zip(rule.condition.conditions, outcomes, strict=True))
    )
    return UnifiedConditionEvidence(
        condition=rule.condition, outcome="SATISFIED", children=children)


@pytest.mark.parametrize(("outcomes", "expected"), [
    (("SATISFIED", "UNSATISFIED"), 0), (("UNSATISFIED", "SATISFIED"), 1),
    (("SATISFIED", "SATISFIED"), None), (("MISSING_INPUT", "SATISFIED"), None),
    (("SATISFIED", "MISSING_INPUT"), None),
])
def test_entry_attribution_requires_one_decisive_verified_branch(outcomes, expected):
    from trade_plan_monitor.decision.unified_conditions import entry_route_index

    rule = route_plan().ordinary_rules[0]
    evidence = proof(rule, outcomes)
    assert entry_route_index(rule, evidence) == expected
    assert entry_route_index(rule, evidence.model_copy(update={
        "children": tuple(reversed(evidence.children))})) is None


def filled_entry(plan):
    rule = plan.ordinary_rules[0]
    key = _signal_occurrence_id(plan, rule)
    roots = [proof(rule, ("UNSATISFIED", "SATISFIED")).model_dump(mode="json")]
    # A partial registration consumes its signal and assigns only the registered board lot.
    signal = dict(signal_id=key, rule_id=rule.rule_id, side="BUY", bucket="TACTICAL",
                  state="SIMULATED", lineage=plan.plan_id, plan_version_id="v1",
                  planned_qty=200, simulated_qty=100, confirmation_kind=rule.confirmation.kind,
                  execution_window=rule.execution_window, execution_date=str(FILL.date()),
                  confirmed_trade_date="2026-06-01", confirmed_at=None, evidence=roots,
                  evidence_fingerprint=daily_hash("condition-signal-evidence-v1", roots))
    sim = dict(simulation_id="fill", cause_id=key, signal_id=key, cause_revision=1, side="BUY",
               quantity=100, plan_version_id="v1", simulated_at=FILL.isoformat())
    owner = {"symbol": plan.symbol, "lineage": plan.plan_id}
    rows = {
        "fill": dict(id="fill", **owner, kind="SIMULATION", revision=1, payload=sim),
        key: dict(id=key, **owner, kind="SIGNAL", revision=2, payload=signal),
    }
    lot = dict(id="fill", bucket="TACTICAL", quantity=100, baseline=False,
               acquired_trade_date=str(FILL.date()), plan_version_id="v1")
    return rows, sim, signal, lot


@pytest.mark.parametrize("mismatch", ["", "plan", "signal", "unfilled", "fingerprint",
                                      "quantity", "join", "sold", "baseline", "lot_date", "policy"])
def test_held_lot_route_uses_original_registered_fill(mismatch):
    from trade_plan_monitor.state.entry_route_fills import held_entry_route_fills

    plan = route_plan()
    rows, sim, signal, lot = filled_entry(plan)
    changes = {
        "plan": (sim, "plan_version_id", "old"), "signal": (signal, "plan_version_id", "old"),
        "unfilled": (signal, "state", "READY"), "fingerprint": (signal, "evidence_fingerprint", ""),
        "quantity": (sim, "quantity", 200), "join": (sim, "cause_id", "other"),
        "baseline": (lot, "baseline", True), "lot_date": (lot, "acquired_trade_date", "2026-06-01"),
    }
    if mismatch == "policy":
        signal["capital_execution"] = {"mode": "reserved"}
    if mismatch in changes:
        item, key, value = changes[mismatch]
        item[key] = value
    stop = plan.risk_branches[0].route_stop
    fills = held_entry_route_fills(SimpleNamespace(get=rows.get), plan, "v1", stop,
                                  [] if mismatch == "sold" else [lot])
    assert [(f.rule_id, f.signal_id, f.child_index, f.at) for f in fills] == (
        [] if mismatch else [("A1", signal["signal_id"], 1, FILL)])


@pytest.mark.parametrize("outcomes", [("SATISFIED", "SATISFIED"), ("MISSING_INPUT", "SATISFIED")])
def test_ambiguous_routes_cannot_confirm_or_execute(monkeypatch, outcomes):
    from trade_plan_monitor.decision import unified_lifecycle as lifecycle

    plan = route_plan()
    rule = plan.ordinary_rules[0]
    monkeypatch.setattr(lifecycle, "evaluate_unified_condition",
                        lambda *args, **kwargs: proof(rule, outcomes))
    old_signal = confirm(plan.model_copy(update={"risk_branches": ()}), 0)
    assert old_signal is not None
    assert confirm(plan, 0) is None
    check = lifecycle.check_execution(plan, old_signal, inventory={"known": True, "total_qty": 0},
        quote_fen=1850, evaluated_at=FILL, tradable=True, risk_blocked=False, risk_known=True)
    assert check["executable_qty"] == 0
    assert "ENTRY_ROUTE_UNVERIFIED" in check["blockers"]


def test_catch_up_uses_fill_instants_at_or_before_each_close():
    from trade_plan_monitor.state.entry_route_fills import EntryRouteFill, route_fills_at_close

    at_close = FILL.replace(hour=15)
    fills = (EntryRouteFill("A1", "first", 1, at_close),
             EntryRouteFill("A2", "second", None, at_close + timedelta(microseconds=1)))
    assert route_fills_at_close(fills, at_close.date() - timedelta(days=1)) == {}
    assert route_fills_at_close(fills, at_close.date()) == {"A1": ("first", 1)}
    assert route_fills_at_close(fills, at_close.date() + timedelta(days=1)) == {
        "A1": ("first", 1), "A2": ("second", None)}


def test_other_branch_unverified_false_cannot_choose_a_route():
    from trade_plan_monitor.decision.unified_conditions import entry_route_index

    rule = route_plan().ordinary_rules[0]
    root = proof(rule, ("SATISFIED", "UNSATISFIED"))
    unverified = root.children[1].model_copy(update={"bar_ids": ()})
    assert entry_route_index(rule, root.model_copy(update={
        "children": (root.children[0], unverified)})) is None


@pytest.mark.parametrize("change", [
    "none", "different_second", "missing", "different_version", "moved_session",
])
def test_confirmed_source_requires_original_evaluation_even_after_lots_were_sold(change):
    from trade_plan_monitor.state.entry_route_fills import confirmed_route_fills_match

    plan = route_plan()
    rows, _, signal, _ = filled_entry(plan)
    risk = {"risk_id": "risk", "rule_id": "stop", "confirmed_trade_date": "2026-06-02",
            "status": "CONFIRMED", "entry_route_index": 1, "entry_signal_id": signal["signal_id"],
            "risk_line_fen": 1970, "basis_id": "basis", "origin_evaluation_id": "birth"}
    if change == "moved_session":
        risk["earliest_execution_date"] = "2026-06-05"
    origin = dict(risk)
    if change == "different_second":
        origin["second_entry_signal_id"] = "then-held-A2"
    if change != "missing":
        rows["birth"] = {
            "id": "birth", "kind": "EVALUATION", "revision": 1, "symbol": plan.symbol,
            "lineage": plan.plan_id, "created_at": FILL.isoformat(), "updated_at": FILL.isoformat(),
            "payload": {"plan_version_id": "other" if change == "different_version" else "v1",
                        "symbol": plan.symbol, "risks": [origin]}}
    repo = SimpleNamespace(get=rows.get, session=SimpleNamespace(
        scalars=lambda statement: SimpleNamespace(all=lambda: ["fill"]),
        get=lambda model, key: SimpleNamespace(is_open=True, previous_trade_date=FILL.date()
                                               + timedelta(days=2))))
    assert confirmed_route_fills_match(repo, plan, "v1", plan.risk_branches[0].route_stop,
                                       risk) is (change == "none")


def test_linked_route_requires_the_frozen_full_quantity_and_plan_content():
    from tests.integration.test_market_linkage_runtime import index_snapshot
    from tests.unit.test_market_linkage_contract import linked_payload
    from tests.unit.test_relative_strength import stock_fixture

    from trade_plan_monitor.decision.market_linkage import evaluate_market_linkage
    from trade_plan_monitor.decision.unified_lifecycle import entry_quantity_matches
    from trade_plan_monitor.domain.market_linkage_models import MarketLinkedTradePlan

    raw = linked_payload()
    rule = raw["ordinary_rules"][0]
    rule.update(rule_id="A1", independent_signal={"mode": "ONCE_PER_RULE"},
                condition=route_payload()["ordinary_rules"][0]["condition"])
    rule["condition"]["conditions"][1]["comparator"] = "GT"
    plan = MarketLinkedTradePlan.model_validate(raw)
    snapshot, days = index_snapshot(plan)
    series = stock_fixture(days, snapshot.observed_at)
    decision = evaluate_market_linkage(plan, plan.ordinary_rules[0],
        index_bars=snapshot.official_daily_bars, series=series, session_dates=days,
        decision_session=days[-1], cutoff=snapshot.observed_at,
        inventory={"known": True, "total_qty": 0}, risk="UNSATISFIED")
    quantity = decision.calculation.authorized_quantity
    assert quantity > 0
    signal = dict(planned_qty=quantity, market_linkage=decision.model_dump(mode="json"),
                  confirmed_trade_date=str(days[-1]))
    assert entry_quantity_matches(plan, plan.ordinary_rules[0], signal)
    assert not entry_quantity_matches(plan, plan.ordinary_rules[0], {**signal, "planned_qty": 0})
    raw["ordinary_rules"][0]["quantity_policy"]["base_quantity"] = quantity + 100
    wrong_plan = MarketLinkedTradePlan.model_validate(raw)
    assert not entry_quantity_matches(wrong_plan, wrong_plan.ordinary_rules[0], signal)


def test_replay_ordinary_risk_cannot_bypass_the_persisted_route_birth():
    from trade_plan_monitor.state.entry_route_fills import replay_route_risk_rows

    plan = route_plan()
    row = {"payload": dict(rule_id=plan.risk_branches[0].rule_id, kind="ORDINARY_TECHNICAL",
                           confirmed_trade_date="2026-06-02", status="CONFIRMED",
                           entry_route_index=1, entry_signal_id="original",
                           origin_evaluation_id="missing")}
    repo = SimpleNamespace(get=lambda key: None)
    assert replay_route_risk_rows(repo, plan, "v1", (row,)) == ()
    del row["payload"]["entry_route_index"]
    assert replay_route_risk_rows(repo, plan, "v1", (row,)) == ()


def test_receipt_allocation_for_opt_in_sale_preserves_partial_and_removed_lot_debits():
    from trade_plan_monitor.state.entry_route_fills import sold_lot_allocations

    before = [dict(id=key, bucket=bucket, quantity=qty) for key, bucket, qty in
              [("baseline", "CORE", 100), ("A1", "TACTICAL", 200), ("A2", "TACTICAL", 100)]]
    after = [before[0], dict(**{**before[1], "quantity": 100})]
    assert sold_lot_allocations(before, after) == [
        {"id": "A1", "bucket": "TACTICAL", "quantity": 100},
        {"id": "A2", "bucket": "TACTICAL", "quantity": 100}]


def test_later_a2_exit_keeps_its_route_eligible_only_until_disposal():
    from trade_plan_monitor.state.entry_route_fills import (
        held_entry_route_fills,
        route_fills_at_close,
    )

    plan = route_plan()
    stop = plan.risk_branches[0].route_stop
    rows, a1_sim, a1, lot = filled_entry(plan)
    a1_sim["quantity"] = a1["simulated_qty"] = a1["planned_qty"]
    rule = plan.ordinary_rules[1]
    key = _signal_occurrence_id(plan, rule)
    bought_at = FILL + timedelta(days=2)
    sold_at = bought_at + timedelta(days=1)
    root = UnifiedConditionEvidence(
        condition=rule.condition, outcome="SATISFIED", bar_ids=("close",))
    roots = [root.model_dump(mode="json")]
    owner = {"symbol": plan.symbol, "lineage": plan.plan_id}
    rows[key] = dict(id=key, **owner, kind="SIGNAL", revision=2, payload={
        **a1, "signal_id": key, "rule_id": rule.rule_id, "evidence": roots,
        "planned_qty": rule.quantity, "simulated_qty": rule.quantity,
        "confirmed_trade_date": str(bought_at.date() - timedelta(days=1)),
        "execution_date": str(bought_at.date()), "evidence_fingerprint": daily_hash(
            "condition-signal-evidence-v1", roots)})
    rows["second-fill"] = dict(id="second-fill", **owner, kind="SIMULATION", revision=1, payload={
        **a1_sim, "simulation_id": "second-fill", "cause_id": key, "signal_id": key,
        "quantity": rule.quantity, "simulated_at": bought_at.isoformat()})
    rows["sale"] = dict(id="sale", **owner, kind="SIMULATION", revision=1, payload={
        "simulation_id": "sale", "plan_version_id": "v1", "side": "SELL",
        "quantity": rule.quantity, "simulated_at": sold_at.isoformat(),
        "lot_allocations": [{"bucket": "TACTICAL", "id": "second-fill",
                             "quantity": rule.quantity}]})
    def entries(observed_date=None):
        replies = iter([["second-fill"], ["sale"]])
        repo = SimpleNamespace(get=rows.get, session=SimpleNamespace(
            scalars=lambda q: SimpleNamespace(all=lambda: next(replies))))
        return held_entry_route_fills(repo, plan, "v1", stop, [lot], observed_date=observed_date)

    history = entries()
    assert route_fills_at_close(history, bought_at.date() - timedelta(days=1)) == {
        "A1": (a1["signal_id"], 1)}
    assert route_fills_at_close(history, bought_at.date()) == {
        "A1": (a1["signal_id"], 1), "A2": (key, None)}
    assert route_fills_at_close(history, sold_at.date()) == {"A1": (a1["signal_id"], 1)}
    del rows["sale"]["payload"]["lot_allocations"]
    assert route_fills_at_close(entries(), bought_at.date()) is None
    assert route_fills_at_close(entries(sold_at.date()), sold_at.date()) == {
        "A1": (a1["signal_id"], 1)}
