"""Read-only audit of recorded official closes. Never grants readiness."""

from datetime import date, datetime, time, timedelta
from json import loads

from sqlalchemy import select

from trade_plan_monitor.decision.models import OfficialCloseEvaluationTarget
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.plan_hash import plan_sha256
from trade_plan_monitor.domain.unified_plan_models import configured_confirmation_index_gates
from trade_plan_monitor.runtime.clock import SHANGHAI
from trade_plan_monitor.runtime.close_gaps import CloseCoverage, classify_closes
from trade_plan_monitor.runtime.close_recovery import _closed_session_rules, _completed
from trade_plan_monitor.runtime.official_close_window import (
    eligible_close,
    first_close_date,
    fixed_close_window,
    is_close_only,
)
from trade_plan_monitor.runtime.scheduler import DEFAULT_OFFICIAL_CLOSE_ATTEMPTS
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.daily_state_models import DailyEvaluationState
from trade_plan_monitor.state.models import ActivePlan

MAX_PLANS = 10
MAX_EVALUATIONS = 1000  # Per symbol, across the whole window.
WINDOW_DAYS = 32


def _evaluated_at(snapshot):
    try:
        value = datetime.fromisoformat(snapshot["evaluated_at"])
    except (KeyError, TypeError, ValueError):
        return None
    return value if value.utcoffset() is not None else None


def _complete(snapshot, plan, active, day, evaluated_at):
    first_attempt = datetime.combine(day, DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[0], SHANGHAI)
    if evaluated_at is None or evaluated_at < first_attempt:
        return False
    try:
        if (not snapshot.get("runtime_generation")
                or not _completed(snapshot, plan, active, day)
                # Linked-index inputs are not covered by the shared rule proofs.
                or configured_confirmation_index_gates(plan)
                or snapshot.get("market_linkage") or snapshot.get("linked_index_source")):
            return False
        # Validate the owner and timestamp of every child observation. A later
        # adjusted series is not proof of the price basis on the missed day.
        series = DailyEvaluationState.model_validate(snapshot).daily_evidence
        if (series is None or series.symbol != plan.symbol or series.adjustment_as_of != day
                or series.cutoff > evaluated_at or snapshot.get("nominal_price_review_rules")):
            return False
        fixed = fixed_close_window(
            plan, activated_at=active.activated_at, target=day, sessions=series.session_dates,
            suspended=series.suspended_dates, limit=500,
        )
        return _closed_session_rules(
            plan, snapshot, OfficialCloseEvaluationTarget(trade_date=day),
            risk_outcomes=("SATISFIED", "UNSATISFIED"),
            verify_series=series if fixed is not None else None,
        )
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False  # Malformed evidence remains an incomplete observation.


def _observations(session, plan, version, active, start, now):
    payloads = session.scalars(select(DailyRecord.payload_json).where(
        DailyRecord.symbol == plan.symbol, DailyRecord.kind == "EVALUATION",
        DailyRecord.lineage == plan.plan_id, DailyRecord.revision == 1,
        ~DailyRecord.id.startswith("evaluation-head-"),
        DailyRecord.created_at >= datetime.combine(start, time(), SHANGHAI).isoformat(),
    ).limit(MAX_EVALUATIONS + 1).execution_options(yield_per=32))
    observations = []
    for count, payload in enumerate(payloads, 1):
        if count > MAX_EVALUATIONS:
            raise ValueError("CLOSE_COVERAGE_EVALUATION_LIMIT")
        try:
            snapshot = loads(payload)
            day = date.fromisoformat(snapshot["official_trade_date"])
        except (KeyError, TypeError, ValueError, RecursionError):
            continue  # No session can be credited; it stays a visible gap.
        if (not start <= day <= now.date() or snapshot.get("minute_target") is not None
                or snapshot.get("symbol") != plan.symbol
                or snapshot.get("content_hash") != version.content_hash
                or snapshot.get("plan_version_id") != active.plan_version_id
                or snapshot.get("activation_revision") != active.revision
                or snapshot.get("plan_hash") != version.plan_hash
                or snapshot.get("review_id") != version.review_id):
            continue
        evaluated_at = _evaluated_at(snapshot)
        observations.append((day, _complete(snapshot, plan, active, day, evaluated_at),
                             evaluated_at or now))
    return observations


def audit_closes(work, now: datetime) -> dict[str, CloseCoverage]:
    """Classify recent closes of each active close-only plan from immutable records."""
    if now.utcoffset() is None:
        raise ValueError("CLOSE_COVERAGE_NOW_MUST_BE_AWARE")
    now = now.astimezone(SHANGHAI)
    session = work.daily.session
    symbols = session.scalars(
        select(ActivePlan.symbol).order_by(ActivePlan.symbol).limit(MAX_PLANS + 1)).all()
    if len(symbols) > MAX_PLANS:
        raise ValueError("CLOSE_COVERAGE_PLAN_LIMIT")
    result = {}
    for symbol in symbols:
        active = work.plans.get_active(symbol)
        if active is None:
            continue
        version = work.plans.get_version_details(active.plan_version_id)
        if version is None:
            raise ValueError("CLOSE_COVERAGE_PLAN_MISMATCH")
        plan = load_plan_json(version.payload_json)
        if not is_close_only(plan):
            continue
        if plan.symbol != symbol or plan_sha256(plan) != version.plan_hash:
            raise ValueError("CLOSE_COVERAGE_PLAN_MISMATCH")
        start = max(now.date() - timedelta(days=WINDOW_DAYS - 1),
                    first_close_date(plan, active.activated_at))
        if start > now.date():
            result[symbol] = CloseCoverage(
                expected=(), missing=(), incomplete=(), late=(), unknown_calendar=())
            continue
        rows = work.references.list_trading_days(plan.market, start, now.date())
        observations = _observations(session, plan, version, active, start, now)
        result[symbol] = classify_closes(
            start=start, now=now,
            calendar=((r.cal_date, r.is_open, r.previous_trade_date) for r in rows),
            eligible=lambda day, plan=plan, active=active: eligible_close(
                plan, active.activated_at, day),
            observations=observations, final_attempt=DEFAULT_OFFICIAL_CLOSE_ATTEMPTS[-1],
        )
    return result
