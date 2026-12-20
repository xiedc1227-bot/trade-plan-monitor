"""Translate stale or mismatched research evidence at the existing plan boundary."""

from sqlalchemy.exc import SQLAlchemyError

from trade_plan_monitor.cache import StaleReadError
from trade_plan_monitor.market_data.verified_history import ResearchMarketError
from trade_plan_monitor.research.import_extractions import KIND
from trade_plan_monitor.state.research_models import ResearchJob

from .errors import ApiError, ApiErrorCode


def checked_import(operation, *args):
    try:
        return operation(*args)
    except ValueError, KeyError, TypeError, StaleReadError, ResearchMarketError:
        raise ApiError(ApiErrorCode.CONFLICT) from None
    except SQLAlchemyError:
        raise ApiError(ApiErrorCode.SERVICE_UNAVAILABLE) from None


def draft_import(service, session, command, source, draft):
    if command.research_import_id is None:
        if command.extraction_id:
            job = session.get(ResearchJob, str(command.extraction_id))
            if job and job.kind == KIND:
                raise ApiError(ApiErrorCode.CONFLICT)
        return None
    if service is None or not command.extraction_id:
        raise ApiError(ApiErrorCode.CONFLICT)
    return checked_import(service.for_draft, session, command, source, draft)
