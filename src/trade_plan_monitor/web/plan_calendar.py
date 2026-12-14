"""Prepare exchange sessions for one saved draft without changing its review or holdings."""

from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date
from functools import partial

from trade_plan_monitor.domain.daily_plan_validation import load_daily_draft_json
from trade_plan_monitor.runtime.plan_calendar import (
    LOOKAROUND,
    CalendarBatch,
    CalendarBusy,
    session_window,
)
from trade_plan_monitor.state.repositories import PlanVersionNotFoundError
from trade_plan_monitor.web.errors import ApiError
from trade_plan_monitor.web.idempotency import claim_replay, complete_replay
from trade_plan_monitor.web.routers.daily_plans import PlanCalendarReceipt
from trade_plan_monitor.web.schemas import ApiErrorCode, ErrorDetail

_MESSAGES = {
    "PLAN_CALENDAR_STALE": "The saved draft or registration date changed.",
    "PLAN_CALENDAR_CONFLICT": "Exchange dates conflict with the stored calendar.",
    "PLAN_CALENDAR_UNAVAILABLE": "Exchange sessions could not be verified.",
    "TRADING_CALENDAR_MISSING": "Prepare the exchange calendar before registering holdings.",
}


def calendar_error(code, *, field="planVersionId"):
    category = {
        "PLAN_CALENDAR_UNAVAILABLE": ApiErrorCode.SERVICE_UNAVAILABLE,
        "TRADING_CALENDAR_MISSING": ApiErrorCode.VALIDATION_ERROR,
    }.get(code, ApiErrorCode.CONFLICT)
    detail = ErrorDetail(location=("body", field), code=code, message=_MESSAGES[code])
    return ApiError(category, details=(detail,))


@dataclass(frozen=True)
class _Missing:
    exchange: str
    as_of: date


async def prepare_calendar(service, *, command, context, load):
    """Release the database before provider I/O, then check ownership again on commit."""
    step = partial(
        service._run_mutation,
        partial(_prepare, service),
        operation="PLAN_CALENDAR_PREPARATION",
        command=command,
        context=context,
    )
    result = await step()
    if isinstance(result, PlanCalendarReceipt):
        return result
    if not callable(load):
        raise calendar_error("PLAN_CALENDAR_UNAVAILABLE")
    try:
        batch = await load(result.exchange, result.as_of - LOOKAROUND, result.as_of + LOOKAROUND)
    except Exception:
        # Provider errors may include raw request parameters. Return a fixed public reason.
        raise calendar_error("PLAN_CALENDAR_UNAVAILABLE") from None
    if not isinstance(batch, CalendarBatch):
        raise calendar_error("PLAN_CALENDAR_UNAVAILABLE")
    try:
        return await step(requested=result, batch=batch)
    except CalendarBusy:
        raise calendar_error("PLAN_CALENDAR_UNAVAILABLE") from None


def _prepare(service, *, command, context, request_hash, requested=None, batch=None):
    with service._unit_of_work() as work:
        replay = claim_replay(
            work, context=context, request_hash=request_hash, model_type=PlanCalendarReceipt
        )
        if replay is not None:
            return replay
        version = work.plans.get_version_details(str(command.plan_version_id))
        if version is None:
            raise PlanVersionNotFoundError("Draft not found")
        if (
            version.status != "DRAFT"
            or version.content_hash != command.content_hash
            or version.daily_mapping is None
        ):
            raise calendar_error("PLAN_CALENDAR_STALE")
        draft = load_daily_draft_json(version.payload_json)
        exchange = {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}.get(version.symbol[-2:])
        if not exchange or draft.symbol != version.symbol or draft.market != exchange:
            raise calendar_error("PLAN_CALENDAR_STALE")
        today = service._clock().date()
        need = _Missing(exchange, today)
        if requested is not None and requested != need:
            raise calendar_error("PLAN_CALENDAR_STALE")
        stored = work.references.list_trading_days(exchange, today - LOOKAROUND, today + LOOKAROUND)
        window = session_window(stored, exchange, today)
        source = "CACHE"
        missing = ()
        if not window:
            if batch is None:
                # Returning without commit rolls back the provisional idempotency claim.
                return need
            window = session_window(batch.rows, exchange, today)
            if not window or not batch.current():
                raise calendar_error("PLAN_CALENDAR_UNAVAILABLE")
            existing = {row.cal_date: row for row in stored}
            if any(row.cal_date in existing and existing[row.cal_date] != row for row in window):
                raise calendar_error("PLAN_CALENDAR_CONFLICT")
            # Leave calendar corrections to the normal reference refresh process.
            missing = tuple(row for row in window if row.cal_date not in existing)
            source = "PROVIDER"
        previous, first, following = (row.cal_date for row in window if row.is_open)
        receipt = PlanCalendarReceipt(
            plan_version_id=command.plan_version_id,
            symbol=version.symbol,
            exchange=exchange,
            as_of=today,
            previous_open=previous,
            first_open=first,
            next_open=following,
            source=source,
        )
        with batch.publish(window) if missing else nullcontext():
            if missing:
                work.references.upsert_trading_days(missing)
            complete_replay(work, context=context, request_hash=request_hash, response=receipt)
            if service._clock().date() != today:
                raise calendar_error("PLAN_CALENDAR_STALE")
            if missing and not batch.current():
                raise calendar_error("PLAN_CALENDAR_UNAVAILABLE")
            work.commit()
        return receipt
