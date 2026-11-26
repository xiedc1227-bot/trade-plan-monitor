"""X02-R06 deferred risk exits using a pinned plan and isolated accounting."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from tests.unit.test_x02_admission_gap import pinned

from trade_plan_monitor.decision.daily_risk import advance_daily_risks, risk_execution
from trade_plan_monitor.domain.risk_scope import risk_fulfilled
from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote
from trade_plan_monitor.state.daily_accounting import SIMULATION_VERSION, DailyAccounting
from trade_plan_monitor.state.database import (
    create_session_factory,
    create_sqlite_engine,
    upgrade_database,
)
from trade_plan_monitor.state.models import TradingCalendar
from trade_plan_monitor.state.repositories import RevisionConflictError
from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork

__all__ = ["pinned"]

_DAYS = tuple(date(2026, 11, day) for day in (2, 3, 4, 5, 6))
_SHANGHAI = ZoneInfo("Asia/Shanghai")


def _at(day):
    return datetime.combine(day, time(10), _SHANGHAI)


@pytest.fixture
def isolated_work(tmp_path):
    engine = create_sqlite_engine(tmp_path / "x02-r06.sqlite")
    try:
        upgrade_database(engine)
        with engine.begin() as connection:
            connection.execute(TradingCalendar.__table__.insert(), [
                {"exchange": "SSE", "cal_date": day, "is_open": True,
                 "previous_trade_date": previous}
                for previous, day in zip((date(2026, 10, 30), *_DAYS[:-1]), _DAYS, strict=True)
            ])
        sessions = create_session_factory(engine)

        def work(day):
            return SqlAlchemyUnitOfWork(sessions, clock=lambda: _at(day))

        yield work
    finally:
        engine.dispose()


def _advance(plan, previous, day, price, suspended=()):
    return advance_daily_risks(
        plan, previous=previous, close_date=day, close_fen=price, basis_id="x02-r06-qfq",
        session_dates=_DAYS, suspended_dates=suspended, facts=(),
    )


def _opening(account, symbol, core_sellable):
    # Test-only retained opening evidence for 300 CORE and 100 TACTICAL shares.
    account.repo.save(
        "simulation-position-" + symbol, kind="POSITION", symbol=symbol, lineage=symbol,
        expected_revision=0,
        payload={
            "simulation_version": SIMULATION_VERSION,
            "initialized_at": _at(_DAYS[0]).isoformat(),
            "initial_core_qty": 300,
            "initial_tactical_qty": 100,
            "batches": [
                {"origin": "monitor-loop-opening-v1", "id": bucket, "bucket": bucket,
                 "quantity": qty, "sellable_quantity": sellable, "acquired_trade_date": None,
                 "observed_trade_date": str(_DAYS[0])}
                for bucket, qty, sellable in (("CORE", 300, core_sellable), ("TACTICAL", 100, 100))
            ],
        },
    )


def _offer(plan, risks, inventory, day, *, tradable=True, liquidity_available=True):
    now = _at(day)
    quote = DailyExecutionQuote(
        symbol=plan.symbol, price_fen=910, quote_at=now, available_at=now, evaluated_at=now,
        tradable=tradable, special_state_verified=True, liquidity_available=liquidity_available,
    )
    return risk_execution(
        risks, plan=plan, inventory=inventory, evaluated_at=now,
        tradable=quote.tradable and quote.special_state_verified and quote.liquidity_available,
    )


def _amounts(offer):
    return tuple(offer[key] for key in (
        "core_qty", "tactical_qty", "unavailable_core_qty", "unavailable_tactical_qty",
    ))


def _record_fill(account, symbol, inventory, day, core, tactical, *, identity):
    # Apply the isolated confirmed fill quantity through the native lot debit.
    account.simulate(
        symbol=symbol, identity=identity, side="SELL",
        quantities={"CORE": core, "TACTICAL": tactical},
        expected_revision=inventory["revision"], now=_at(day),
    )


@pytest.mark.parametrize("reason", ["suspended", "restricted", "partial-fill"])
def test_x02_r06_carries_only_verified_remaining_exit(pinned, isolated_work, reason):
    _, plan, _ = pinned
    first_close, second_close, next_day, resume, later = _DAYS
    first = _advance(plan, (), first_close, 899)
    confirmed = _advance(plan, first, second_close, 898)
    assert confirmed[0]["status"] == "CONFIRMED"
    assert confirmed[0]["earliest_execution_date"] == str(next_day)
    assert (confirmed[0]["target_core_qty"], confirmed[0]["target_tactical_qty"]) == (0, 0)
    identity = "x02-r06-confirmed"
    confirmed = ({**confirmed[0], "risk_id": identity},)

    partial = reason == "partial-fill"
    with isolated_work(next_day) as work:
        account = DailyAccounting(work.daily)
        _opening(account, plan.symbol, core_sellable=200 if partial else 300)
        work.daily.save(identity, kind="RISK", symbol=plan.symbol, lineage=plan.symbol,
                        payload=confirmed[0], expected_revision=0)
        before = account.snapshot(plan.symbol, next_day)
        offer = _offer(
            plan, confirmed, before, next_day,
            tradable=reason != "suspended", liquidity_available=reason != "restricted",
        )
        assert offer["status"] == "RISK_EXIT"
        if partial:
            assert _amounts(offer) == (200, 100, 100, 0)
            _record_fill(account, plan.symbol, before, next_day, 100, 0, identity="first-fill")
        else:
            assert _amounts(offer) == (0, 0, 300, 100)
            assert offer["blockers"] == ["WAIT_FOR_CERTIFIED_TRADABILITY"]
        work.commit()

    with isolated_work(resume) as work:
        account = DailyAccounting(work.daily)
        saved = work.daily.get(identity)
        past_close = None if reason == "suspended" else next_day
        suspended = (next_day,) if past_close is None else ()
        carried = _advance(plan, (saved["payload"],), past_close,
                           None if past_close is None else 910, suspended=suspended)
        assert carried == confirmed
        remaining = account.snapshot(plan.symbol, resume)
        assert remaining["total_qty"] == (300 if partial else 400)
        assert remaining["sellable_core"] == (100 if partial else 300)
        if partial:
            with pytest.raises(RevisionConflictError):
                _record_fill(account, plan.symbol, before, next_day, 100, 0, identity="first-fill")
            assert account.snapshot(plan.symbol, resume) == remaining
        action = _offer(plan, carried, remaining, resume)
        assert action["cause_id"] == identity
        assert _amounts(action) == ((100, 100, 100, 0) if partial else (300, 100, 0, 0))
        _record_fill(account, plan.symbol, remaining, resume, action["core_qty"],
                     action["tactical_qty"], identity="resumed-fill")
        work.commit()

    with isolated_work(later) as work:
        account = DailyAccounting(work.daily)
        current = account.snapshot(plan.symbol, later)
        assert current["total_qty"] == (100 if partial else 0)
        assert risk_fulfilled(carried[0], current, account.lots(plan.symbol, later)) is not partial
        assert _amounts(_offer(plan, carried, current, later)) == (
            (0, 0, 100, 0) if partial else (0, 0, 0, 0)
        )
