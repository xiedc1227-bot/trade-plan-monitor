from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from test_unified_plan_domain import unified_payload

from trade_plan_monitor.decision.daily_risk import (
    DailyRiskBirth,
    OrdinaryRiskCloseObservation,
    advance_daily_risks,
    risk_execution,
)
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan

DAYS = tuple(date(2026, 10, n) for n in (9, 12, 13))
SHANGHAI = ZoneInfo("Asia/Shanghai")


@pytest.fixture
def plan():
    raw = unified_payload()
    first = raw["ordinary_rules"][0]
    children = [
        dict(type="DAILY_PRICE_IN_RANGE", field="close", offset=0, range=raw["levels"][name])
        for name in ("low_buy", "pressure")
    ]
    first.update(rule_id="A1", zone=None, condition=dict(type="ANY", conditions=children),
                 independent_signal={"mode": "ONCE_PER_RULE"})
    second = dict(first, rule_id="A2", condition=children[0],
                  independent_signal={"mode": "AFTER_RULE_COMPLETED", "prior_rule_id": "A1"})
    raw["ordinary_rules"] = [first, second]
    raw["levels"] = None
    ordinary = next(b for b in raw["risk_branches"] if b["kind"] == "ORDINARY_TECHNICAL")
    raw["risk_branches"] = [dict(
        ordinary, rule_id="route-stop", evidence_mode="ONE_OFFICIAL_CLOSE",
        suspension_confirmation_policy=None, involves_core=False,
        target_core_qty=100, target_tactical_qty=0,
        route_stop=dict(entry_rule_id="A1", lines_fen=[1855, 1970], either_after_rule_id="A2"),
    )]
    return UnifiedTradePlan.model_validate(raw)


def evaluate(plan, fills, close, *, previous=(), day=DAYS[0], sessions=DAYS,
             basis="official-basis", births=None, observations=None):
    return advance_daily_risks(
        plan, previous=previous, close_date=day, close_fen=close, basis_id=basis,
        session_dates=sessions, suspended_dates=(), facts=(), entry_route_fills=fills,
        _birth_observer=None if births is None else births.append,
        _evaluation_observer=None if observations is None else observations.append,
    )


def action(plan, risks, day, clock=time(10), *, sellable=200):
    return risk_execution(
        risks, plan=plan, inventory=dict(known=True, core_qty=100, tactical_qty=200,
                                         sellable_core=100, sellable_tactical=sellable),
        evaluated_at=datetime.combine(day, clock, SHANGHAI), tradable=True,
    )


@pytest.mark.parametrize(("index", "close", "expected", "line"), [
    (0, 1800, "CONFIRMED", 1855), (0, 1855, "CLEAR", 1855), (0, 1900, "CLEAR", 1855),
    (1, 1900, "CONFIRMED", 1970), (1, 1970, "CLEAR", 1970),
])
def test_single_official_close_only_uses_the_actually_filled_route(plan, index, close,
                                                                  expected, line):
    observations, births = [], []
    risk, = evaluate(plan, {"A1": ("buy-1", index)}, close,
                     observations=observations, births=births)
    assert risk["status"] == expected
    observation, = observations
    assert observation.entry_route_index == index
    assert observation.risk_line_fen == line
    assert observation.confirmation_close_used is (expected == "CONFIRMED")
    if expected == "CLEAR":
        assert not births and "entry_signal_id" not in risk
        return
    birth, = births
    assert birth.entry_route_index == index and birth.status_after == "CONFIRMED"
    assert risk["entry_route_index"] == index and risk["entry_signal_id"] == "buy-1"
    assert "second_entry_signal_id" not in risk
    assert risk["risk_line_fen"] == line and risk["risk_comparison"] == "LT"
    assert risk["basis_id"] == "official-basis"
    assert risk["breach_trade_date"] == risk["confirmed_trade_date"] == str(DAYS[0])
    assert risk["earliest_execution_date"] == str(DAYS[1])


@pytest.mark.parametrize("fills", [
    None, {}, {"A2": ("buy-2", None)}, {"A1": ("buy-1", None)},
    {"unrelated": ("buy-1", 1)}, {"A1": ("buy-1", True)}, {"A1": ("buy-1", 2)},
])
def test_unknown_or_unfilled_route_creates_no_risk_or_close_evidence(plan, fills):
    births, observations = [], []
    risk, = evaluate(plan, fills, 1800, births=births, observations=observations)
    assert risk["status"] == "CLEAR" and "risk_line_fen" not in risk
    assert not births and not observations


def test_explicit_second_filled_entry_uses_either_line_and_retains_both_identities(plan):
    for other in ({"other": ("buy-2", None)}, {"A2": ("buy-1", None)}):
        first_only, = evaluate(plan, {"A1": ("buy-1", 0), **other}, 1900)
        assert first_only["status"] == "CLEAR"
    both = {"A1": ("buy-1", 0), "A2": ("buy-2", None)}
    risk, = evaluate(plan, both, 1900)
    assert (risk["entry_route_index"], risk["risk_line_fen"]) == (0, 1970)
    assert (risk["entry_signal_id"], risk["second_entry_signal_id"]) == ("buy-1", "buy-2")
    assert risk["status"] == "CONFIRMED"
    held, = evaluate(plan, {}, 2200, previous=(risk,), day=DAYS[1])
    assert held == risk


def test_routed_exit_is_confined_to_the_exact_next_session_and_retains_core(plan):
    risks = evaluate(plan, {"A1": ("buy-1", 1)}, 1900)
    assert action(plan, risks, DAYS[0])["tactical_qty"] == 0
    for clock in (time(9, 29), time(12)):
        assert action(plan, risks, DAYS[1], clock)["tactical_qty"] == 0
    for clock in (time(9, 30), time(14, 59)):
        valid = action(plan, risks, DAYS[1], clock)
        assert (valid["status"], valid["core_qty"], valid["tactical_qty"]) == ("RISK_EXIT", 0, 200)
        assert valid["target_core_qty"] == 100 and valid["target_tactical_qty"] == 0
    limited = action(plan, risks, DAYS[1], sellable=100)
    assert limited["tactical_qty"] == limited["unavailable_tactical_qty"] == 100
    for day, clock in [(DAYS[1], time(15)), (DAYS[2], time(10))]:
        expired = action(plan, risks, day, clock)
        assert expired["status"] == "WAITING" and expired["tactical_qty"] == 0
        assert "ROUTE_STOP_WINDOW_EXPIRED" in expired["blockers"]


def test_missing_official_close_basis_or_unresolved_calendar_grants_no_execution(plan):
    fills = {"A1": ("buy-1", 1)}
    for close, basis in [(None, "official-basis"), (1900, None)]:
        risk, = evaluate(plan, fills, close, basis=basis)
        assert risk["status"] == "CLEAR"
    risk, = evaluate(plan, fills, 1900, sessions=DAYS[:1])
    assert risk["status"] == "CONFIRMED" and risk["earliest_execution_date"] is None
    assert "TRADING_CALENDAR_MISSING" in risk["blockers"]
    restored, = evaluate(plan, {}, None, previous=(risk,), day=DAYS[1])
    assert restored["earliest_execution_date"] == str(DAYS[1])


def test_legacy_observations_still_reject_direct_single_close_confirmation(plan):
    observations, births = [], []
    evaluate(plan, {"A1": ("buy-1", 0)}, 1800, observations=observations, births=births)
    for model, record in [(DailyRiskBirth, births[0]),
                          (OrdinaryRiskCloseObservation, observations[0])]:
        raw = record.model_dump(exclude={"entry_route_index"})
        with pytest.raises(ValidationError):
            model.model_validate(raw)


def test_expired_route_does_not_release_extra_shares_under_a_valid_legacy_exit():
    legacy = dict(kind="ORDINARY_TECHNICAL", risk_id="legacy", priority=3,
                  status="CONFIRMED", earliest_execution_date=str(DAYS[1]),
                  involves_core=False, target_core_qty=100, target_tactical_qty=100)
    routed = dict(legacy, risk_id="route", entry_route_index=1, entry_signal_id="buy-1",
                  target_tactical_qty=0)
    result = action(None, (routed, legacy), DAYS[2])
    assert result["status"] == "RISK_EXIT" and result["cause_id"] == "legacy"
    assert result["tactical_qty"] == 100 and result["core_qty"] == 0


def test_preexisting_pending_cause_keeps_its_original_two_close_basis(plan):
    raw = plan.model_dump(mode="json")
    branch = raw["risk_branches"][0]
    del branch["route_stop"]
    branch.update(evidence_mode="TWO_OFFICIAL_CLOSES", risk_line_fen=2000, risk_comparison="LT",
                  suspension_confirmation_policy="RESUME_FIRST_CLOSE")
    old = UnifiedTradePlan.model_validate(raw)
    pending = evaluate(old, {}, 1900)
    assert pending[0]["status"] == "PENDING"
    confirmed, = evaluate(plan, {}, 1900, previous=pending, day=DAYS[1])
    assert confirmed["status"] == "CONFIRMED" and "entry_route_index" not in confirmed
    recovered = evaluate(plan, {}, 2200, previous=pending, day=DAYS[1])
    resumed, = evaluate(plan, {}, 1900, previous=recovered, day=DAYS[2])
    assert resumed["status"] == "PENDING"
    assert resumed["suspension_confirmation_policy"] == "RESUME_FIRST_CLOSE"
