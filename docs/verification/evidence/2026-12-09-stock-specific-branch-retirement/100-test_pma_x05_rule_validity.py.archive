"""Compare X05 rule validity using the existing offline guards."""

import json
from datetime import date

import pytest
from tests.unit.test_pma_x05_activation_source import CANDIDATE_SHA256
from tests.unit.test_pma_x05_next_session_validity import _row
from tests.unit.test_pma_x05_sizing_order import FIXTURES, SOURCE_SHA256
from tests.unit.test_pma_x05_sizing_order import schema12_payload as schema12_payload
from tests.unit.test_pma_x05_sizing_order import schema12_plan as schema12_plan
from tests.unit.test_pma_x05_sizing_order import x05 as x05

from trade_plan_monitor.ai.source_x05_offline import (
    analyze_x05_activation_source_offline,
    analyze_x05_next_session_validity_offline,
    analyze_x05_signal_quantity_freeze_offline,
)
from trade_plan_monitor.domain.plan_codec import dump_schema12_plan_json, load_schema12_plan_json
from trade_plan_monitor.domain.plan_hash import schema12_plan_content_sha256
from trade_plan_monitor.runtime.daily_service import _eligible

_PRIOR = date(2026, 12, 30)
_LAST = date(2026, 12, 31)
_NEXT = date(2027, 1, 4)
# Structurally verified test calendar. The rows are synthetic, including the next open date.
_SYNTHETIC_CALENDAR = (
    _row(_PRIOR, True, date(2026, 12, 29)),
    _row(_LAST, True, _PRIOR),
    *(_row(date(2027, 1, day), False, _LAST) for day in (1, 2, 3)),
    _row(_NEXT, True, _LAST),
)


@pytest.fixture(scope="module")
def retained_source():
    return (FIXTURES / "pma-x05-source.txt").read_bytes()


@pytest.fixture(params=["DATE_RANGE", "PLAN_ACTIVE"])
def validity_plan(schema12_plan, request):
    original = dump_schema12_plan_json(schema12_plan)
    payload = json.loads(original)
    assert payload["ordinary_rules"][0]["validity"] == payload["activation"]
    if request.param == "PLAN_ACTIVE":
        payload["ordinary_rules"][0]["validity"] = {"mode": "PLAN_ACTIVE"}
    variant = load_schema12_plan_json(json.dumps(payload))
    encoded = dump_schema12_plan_json(variant)
    assert json.loads(encoded) == payload
    assert load_schema12_plan_json(encoded) == variant
    assert dump_schema12_plan_json(schema12_plan) == original
    assert schema12_plan_content_sha256(schema12_plan) == CANDIDATE_SHA256
    assert schema12_plan_content_sha256(variant) == {
        "DATE_RANGE": CANDIDATE_SHA256,
        "PLAN_ACTIVE": "3e7964bbe38fa4d15419241f944a82533ceaefd4c720a9402609e11a250adb5a",
    }[request.param]
    return variant


def _frozen_signal(plan, source, buy_session):
    return analyze_x05_signal_quantity_freeze_offline(
        plan, source, freeze_span=(802, 808), signal_id="x05-validity-offline",
        buy_session=buy_session, confirmed_quantity=100, total_qty=0,
    )


@pytest.mark.parametrize(("confirmed", "execution_day", "plan_eligible"), [
    (_PRIOR, _LAST, True),
    (_LAST, _NEXT, False),
], ids=["execute-on-plan-last-day", "next-session-outside-plan"])
def test_x05_rule_validity_preserves_plan_expiry_on_the_execution_day(
    validity_plan, retained_source, confirmed, execution_day, plan_eligible,
):
    plan = validity_plan
    eligibility = analyze_x05_activation_source_offline(
        plan, retained_source, activation_span=(31, 70),
    )
    assert eligibility.date_range.end_date == _LAST
    assert eligibility.meets_prerequisites_on(confirmed, explicitly_enabled=True)
    assert _eligible(plan, confirmed)
    rule, = plan.ordinary_rules
    if rule.validity.mode == "DATE_RANGE":
        assert rule.validity.start_date <= confirmed <= rule.validity.end_date
    else:
        assert rule.validity.model_dump() == {"mode": "PLAN_ACTIVE"}

    signal = _frozen_signal(plan, retained_source, execution_day)
    window = analyze_x05_next_session_validity_offline(
        plan, retained_source, window_span=(809, 820), signal=signal,
        confirmed_session=confirmed, calendar=_SYNTHETIC_CALENDAR,
    )
    assert (window.confirmed_session, window.valid_session) == (confirmed, execution_day)
    assert window.outcome_on(confirmed) == "UNSATISFIED"
    assert window.outcome_on(execution_day) == "SATISFIED"
    assert _eligible(plan, execution_day) is plan_eligible
    assert eligibility.meets_prerequisites_on(
        execution_day, explicitly_enabled=True,
    ) is plan_eligible
    assert not eligibility.meets_prerequisites_on(execution_day, explicitly_enabled=False)
    # The service requires plan eligibility even when the signal's own window matches.
    date_gates_pass = _eligible(plan, execution_day) and window.outcome_on(
        execution_day,
    ) == "SATISFIED"
    assert date_gates_pass is plan_eligible
    assert signal.planned_quantity == window.planned_quantity == 100
    for proof in (eligibility, signal, window):
        assert proof.candidate_content_hash == schema12_plan_content_sha256(plan)
        assert proof.source_sha256 == SOURCE_SHA256
        assert proof.status == "PARTIAL_OFFLINE"
        assert proof.authority_granted is False


@pytest.mark.parametrize("calendar", [
    (),
    _SYNTHETIC_CALENDAR[:3] + _SYNTHETIC_CALENDAR[4:],
    _SYNTHETIC_CALENDAR[:-1] + (_row(_NEXT, True, _PRIOR),),
    _SYNTHETIC_CALENDAR[:-1] + (_row(_NEXT, True, _LAST, exchange="SZSE"),),
], ids=["missing-all", "missing-closed-day", "wrong-predecessor", "foreign-exchange"])
def test_x05_validity_does_not_guess_an_unverified_next_session(
    validity_plan, retained_source, calendar,
):
    plan = validity_plan
    # Replay the frozen fixture after calendar evidence is removed or invalidated.
    signal = _frozen_signal(plan, retained_source, _NEXT)
    window = analyze_x05_next_session_validity_offline(
        plan, retained_source, window_span=(809, 820), signal=signal,
        confirmed_session=_LAST, calendar=calendar,
    )
    assert window.valid_session is None
    assert window.outcome_on(_NEXT) == "MISSING_INPUT"
    assert not _eligible(plan, _NEXT)
    assert window.planned_quantity == signal.planned_quantity == 100
    assert window.authority_granted is False


def test_x05_rule_validity_variants_cannot_share_a_frozen_signal(
    validity_plan, retained_source,
):
    payload = json.loads(dump_schema12_plan_json(validity_plan))
    rule = payload["ordinary_rules"][0]
    if rule["validity"]["mode"] == "PLAN_ACTIVE":
        rule["validity"] = payload["activation"]
    else:
        rule["validity"] = {"mode": "PLAN_ACTIVE"}
    other = load_schema12_plan_json(json.dumps(payload))
    signal = _frozen_signal(validity_plan, retained_source, _NEXT)
    assert signal.candidate_content_hash != schema12_plan_content_sha256(other)
    with pytest.raises(ValueError, match="retained X05 frozen signal"):
        analyze_x05_next_session_validity_offline(
            other, retained_source, window_span=(809, 820), signal=signal,
            confirmed_session=_LAST, calendar=_SYNTHETIC_CALENDAR,
        )
