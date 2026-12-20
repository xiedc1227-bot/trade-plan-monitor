"""Read the version-local buy lock from an actual completed risk exit."""

from sqlalchemy import func, select

from trade_plan_monitor.domain.unified_plan_models import capped_pullback
from trade_plan_monitor.state.daily_models import DailyRecord

BUY_LOCKED_AFTER_RISK_EXIT = "BUY_LOCKED_AFTER_RISK_EXIT"


def locks_after_risk_exit(plan):
    return getattr(plan, "buy_lifecycle", None) is not None or capped_pullback(plan)


def risk_exit_buy_locked(repo, plan, plan_version_id, now):
    if not locks_after_risk_exit(plan):
        return False
    payload = DailyRecord.payload_json
    return repo.session.scalar(select(DailyRecord.id).where(
        DailyRecord.kind == "SIMULATION",
        DailyRecord.symbol == plan.symbol,
        DailyRecord.lineage == plan.plan_id,
        func.json_extract(payload, "$.plan_version_id") == plan_version_id,
        func.json_type(payload, "$.locks_plan_buy") == "true",
        func.json_extract(payload, "$.side") == "SELL",
        func.json_type(payload, "$.signal_id") == "null",
        func.json_extract(payload, "$.simulated_at") <= now.isoformat(),
    ).limit(1)) is not None
