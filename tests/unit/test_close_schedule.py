"""Read-only close forecasts use a synthetic plan, in-memory calendar and fixed clocks."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from tests.unit.test_official_close_source import expanded, review
from tests.unit.test_unified_plan_domain import unified_payload

from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.web.close_schedule import CloseSchedule, is_close_only, next_close_schedule


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=SHANGHAI)


@pytest.fixture
def plan():
    draft, _ = review(expanded())
    return draft.to_executable()


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    TradingCalendar.__table__.create(engine)
    with Session(engine) as session:
        previous = date(2026, 12, 15)
        for day in range(16, 23):
            current = date(2026, 12, day)
            opened = day not in {18, 19, 20}  # Synthetic holiday before a weekend.
            session.add(TradingCalendar(exchange="SSE", cal_date=current, is_open=opened,
                                        previous_trade_date=previous))
            if opened:
                previous = current
        session.commit()
        yield session
    engine.dispose()


def test_activation_after_close_never_schedules_that_close_even_before_first_attempt(session, plan):
    assert is_close_only(plan)
    expected = CloseSchedule(at(17, 15), at(17, 15, 20), (at(17, 16), at(17, 17)))
    for observed in (at(16, 15, 4), at(16, 19), at(17, 9)):
        assert next_close_schedule(
            session, plan=plan, activated_at=at(16, 15, 1), observed_at=observed,
        ) == expected


@pytest.mark.parametrize(("observed", "attempt", "retries"), [
    (at(16, 15, 20), at(16, 15, 20), (at(16, 16), at(16, 17))),
    (at(16, 15, 20) + timedelta(microseconds=1), at(16, 16), (at(16, 17),)),
    (at(16, 17), at(16, 17), ()),
    (at(16, 17, 1), at(17, 15, 20), (at(17, 16), at(17, 17))),
])
def test_session_close_and_attempt_bounds_are_inclusive(session, plan, observed, attempt, retries):
    result = next_close_schedule(
        session, plan=plan, activated_at=at(16, 15), observed_at=observed,
    )
    assert result == CloseSchedule(at(attempt.day, 15), attempt, retries)


def test_completed_close_never_retries_and_skips_all_verified_closed_days(session, plan):
    result = next_close_schedule(
        session, plan=plan, activated_at=at(16, 9), observed_at=at(17, 15, 25),
        evaluated_trade_date=date(2026, 12, 17),
    )
    assert result.attempt_at == at(21, 15, 20)


@pytest.mark.parametrize(("activation", "day"), [
    ({"mode": "FROM_TRADING_DAY", "trading_day": "2026-12-18"}, 21),
    ({"mode": "TRADING_DAY", "trading_day": "2026-12-16"}, None),
    ({"mode": "TRADING_DAY", "trading_day": "2026-12-18"}, None),
    ({"mode": "DATE_RANGE", "start_date": "2026-12-18", "end_date": "2026-12-21"}, 21),
    ({"mode": "DATE_RANGE", "start_date": "2026-12-18", "end_date": "2026-12-20"}, None),
])
def test_plan_dates_bound_the_estimate(session, plan, activation, day):
    plan = plan.model_copy(update={"activation": activation})
    result = next_close_schedule(
        session, plan=plan, activated_at=at(16, 18), observed_at=at(16, 19),
    )
    assert (None if result is None else result.close_at) == (None if day is None else at(day, 15))


@pytest.mark.parametrize("fault", ["gap", "wrong_exchange", "bad_link", "missing_today", "null"])
def test_no_forecast_across_missing_or_conflicting_calendar_data(session, plan, fault):
    day = date(2026, 12, 17 if fault == "missing_today" else 18)
    row = session.get(TradingCalendar, ("SSE", day))
    if fault == "bad_link":
        row.previous_trade_date = date(2026, 12, 16)
    elif fault == "wrong_exchange":
        row.exchange = "SZSE"
    elif fault == "null":
        row.previous_trade_date = None
    else:
        session.delete(row)
    session.commit()
    assert next_close_schedule(
        session, plan=plan, activated_at=at(17, 18), observed_at=at(17, 19),
    ) is None


def test_use_only_the_activated_exchange_even_if_other_calendar_disagrees(session, plan):
    shenzhen = plan.model_copy(update={"market": "SZSE", "symbol": "001234.SZ"})
    assert next_close_schedule(
        session, plan=shenzhen, activated_at=at(16, 19), observed_at=at(16, 19),
    ) is None
    for day in (16, 17, 18):
        session.add(TradingCalendar(exchange="SZSE", cal_date=date(2026, 12, day),
                                    is_open=day != 17,
                                    previous_trade_date=date(2026, 12, 15 if day == 16 else 16)))
    session.commit()
    assert next_close_schedule(
        session, plan=shenzhen, activated_at=at(16, 19), observed_at=at(16, 19),
    ).close_at == at(18, 15)


def test_intraday_rules_cannot_inherit_a_daily_only_forecast(session, plan):
    alert = {
        "kind": "RISK_ALERT", "rule_id": "minute-alert",
        "condition": {"type": "MINUTE_PRICE_THRESHOLD", "timeframe_minutes": 1,
                      "field": "LOW", "operator": "LTE", "price_fen": 700},
        "confirmation": {"kind": "COMPLETED_BAR_CLOSE", "timeframe_minutes": 1},
    }
    mixed = plan.model_copy(update={"alert_rules": (*plan.alert_rules, alert)})
    assert not is_close_only(mixed)
    assert not is_close_only(None)
    assert next_close_schedule(
        session, plan=mixed, activated_at=at(16, 9), observed_at=at(16, 10),
    ) is None


def test_ordinary_rules_respect_their_own_date_window(session):
    payload = unified_payload()
    payload["risk_branches"] = []
    payload["ordinary_rules"][0]["validity"] = {
        "mode": "DATE_RANGE", "start_date": "2026-12-17", "end_date": "2026-12-17",
    }
    plan = UnifiedTradePlan.model_validate(payload)
    assert next_close_schedule(
        session, plan=plan, activated_at=at(16, 9), observed_at=at(16, 10),
    ).close_at == at(17, 15)
    assert next_close_schedule(
        session, plan=plan, activated_at=at(16, 9), observed_at=at(17, 18),
    ) is None


def test_forecast_only_reads_calendar_and_never_flushes_pending_changes(session, plan):
    statements = []

    @event.listens_for(session.bind, "before_cursor_execute")
    def record(_conn, _cursor, statement, _params, _context, _many):
        statements.append(statement)

    session.add(TradingCalendar(exchange="SSE", cal_date=date(2026, 12, 23), is_open=True,
                                previous_trade_date=date(2026, 12, 22)))
    assert next_close_schedule(
        session, plan=plan, activated_at=at(16, 9), observed_at=at(16, 10),
    ).close_at == at(16, 15)
    assert len(statements) == 1
    assert statements[0].startswith("SELECT") and "trading_calendar" in statements[0]
