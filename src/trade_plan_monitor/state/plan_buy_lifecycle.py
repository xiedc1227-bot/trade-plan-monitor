"""Read the version-local buy lock from an actual completed risk exit."""

from sqlalchemy import func, select

from trade_plan_monitor.state.daily_models import DailyRecord

BUY_LOCKED_AFTER_RISK_EXIT = "BUY_LOCKED_AFTER_RISK_EXIT"


def risk_exit_buy_locked(repo, plan, plan_version_id, now):
    if getattr(plan, "buy_lifecycle", None) is None:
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
