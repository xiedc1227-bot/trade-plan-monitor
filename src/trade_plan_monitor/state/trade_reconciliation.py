"""Reconcile existing whole signals against saved evidence, never a fresh order."""

import json
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import func, literal_column, select

from trade_plan_monitor.decision.unified_lifecycle import check_execution
from trade_plan_monitor.domain.plan_codec import load_plan_json
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan, carried_second_entry
from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote
from trade_plan_monitor.state.daily_accounting import SIMULATION_VERSION, DailyAccounting
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.daily_repository import canonical, daily_hash
from trade_plan_monitor.state.entry_route_attempts import read_entry_route_attempts
from trade_plan_monitor.state.models import AuditLog, TradingCalendar
from trade_plan_monitor.state.p3_accounting import capital_storage_ready
from trade_plan_monitor.state.p3_capital_repository import CapitalRepository
from trade_plan_monitor.state.simulation import SimulationAuthorityError
from trade_plan_monitor.state.source_action_authority import require_source_action_authority
from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
from trade_plan_monitor.state.source_coverage_store import SourceCoverageIntegrityError

_JOURNAL = "WHOLE_TRADE"
_DEPENDENCY = "RECONCILIATION_DEPENDENCY_CHANGED"
_CONFLICT = "RECONCILIATION_STALE"
_NO_PROOF = "RECONCILIATION_EXECUTION_UNVERIFIED"


def _require(condition, code=_CONFLICT):
    if not condition:
        raise SimulationAuthorityError(code)


def _position(repo, symbol):
    return repo.get("simulation-position-" + symbol)


def _dependencies(repo, symbol, cause_id):
    """Only undo a leaf transaction. Preserve unrelated market observations."""
    return {
        "other_signals": sorted(
            row["id"] for row in repo.current_signals(symbol=symbol) if row["id"] != cause_id
        ),
        "risks": {row["id"]: row["payload"]["status"]
                  for row in repo.list(symbol=symbol, kind="RISK")},
    }


def _supported(plan, signal):
    # These policies maintain additional state that a position-only journal cannot undo.
    return (
        isinstance(plan, UnifiedTradePlan)
        and plan.schema_version in {5, 10, 11}
        and not plan.buy_lifecycle
        and not getattr(plan, "buy_suspension", None)
        and not any(getattr(b, "route_stop", None) for b in plan.risk_branches)
        and not any(signal.get(k) for k in ("market_linkage", "capital_execution", "pretrade"))
        and not any(getattr(rule, "official_close_revocation", None)
                    or getattr(rule, "pressure_no_chase", None) for rule in plan.ordinary_rules)
    )


def _audit(repo, action, identity, data, before, after, now):
    repo.session.add(AuditLog(
        id=repo.id_factory(), action=action, entity_type=_JOURNAL, entity_id=identity,
        before_hash=daily_hash("whole-position-v1", before),
        after_hash=daily_hash("whole-position-v1", after),
        details_json=canonical(data), created_at=now.isoformat(),
    ))


def journal_before(work, cause_id):
    """Save the original lot allocation, including acquisition dates for a sale."""
    cause = work.daily.get(cause_id)
    if not cause or cause["kind"] != "SIGNAL":
        return None
    position = _position(work.daily, cause["symbol"])
    active = work.plans.get_active(cause["symbol"])
    if not position or not active:
        return None
    return {
        "before": position["payload"],
        "dependencies": _dependencies(work.daily, cause["symbol"], cause_id),
        "cause": cause_id,
        "symbol": cause["symbol"],
        "activation": active.revision,
    }


def journal_fill(work, identity, before, now, *, reason=None, evaluation_id=None):
    if before is None:
        return
    position = _position(work.daily, before["symbol"])
    data = {**before, "reason": reason, "evaluation_id": evaluation_id,
            "revision": position["revision"]}
    _audit(work.daily, "REGISTER" if reason else "CONFIRM", identity, data,
           data["before"], position["payload"], now)


def _original(repo, identity, cause, position, activation):
    rows = repo.session.scalars(select(AuditLog).where(
        AuditLog.entity_type == _JOURNAL, AuditLog.entity_id == identity,
    )).all()
    if len(rows) != 1 or rows[0].action not in {"REGISTER", "CONFIRM"}:
        return None
    row = rows[0]
    data = json.loads(row.details_json)
    if (
        data["activation"] != activation or data["revision"] != position["revision"]
        or data["symbol"] != cause["symbol"] or data["cause"] != cause["id"]
        or row.after_hash != daily_hash("whole-position-v1", position["payload"])
        or row.before_hash != daily_hash("whole-position-v1", data["before"])
        or data["dependencies"] != _dependencies(repo, cause["symbol"], cause["id"])
    ):
        return None
    return data["before"]


def reconciliation_choices(work, version_id):
    """Show only current, review-bound candidates. Always revalidate inside the writer."""
    details = work.plans.get_version_details(version_id)
    if details is None:
        return
    symbol = details.symbol
    if DailyAccounting(work.daily).legacy_reason(symbol):
        return
    active = work.plans.get_active(symbol)
    position = _position(work.daily, symbol)
    if not active or active.plan_version_id != version_id or not position:
        return
    plan = load_plan_json(details.payload_json)
    session = work.daily.session
    has_book = capital_storage_ready(session) and CapitalRepository(session).get(symbol) is not None
    receipts = {r["payload"]["signal_id"]: r["payload"]
                for r in work.daily.iter_records(symbol=symbol, kind="SIMULATION",
                                                 lineage=details.plan_id)}
    for cause in work.daily.current_signals(symbol=symbol):
        s = cause["payload"]
        if (s["plan_version_id"] != version_id or not s["execution_date"]
                or s["state"] == "INVALIDATED" or s.get("risk_invalidated")):
            continue
        receipt = receipts.get(cause["id"])
        reverse = s["state"] == "SIMULATED"
        blocker = None
        if has_book or not _supported(plan, s):
            blocker = "RECONCILIATION_POLICY_REVIEW_REQUIRED"
        elif reverse:
            if (not receipt or receipt["quantity"] != s["planned_qty"]
                    or not _original(work.daily, receipt["simulation_id"], cause, position,
                                     active.revision)):
                blocker = _DEPENDENCY
        elif receipt is not None:
            blocker = _CONFLICT
        yield {
            "action": "REVERSE" if reverse else "REGISTER",
            "cause_id": cause["id"], "cause_revision": cause["revision"],
            "inventory_revision": position["revision"], "quantity": s["planned_qty"],
            "side": s["side"], "execution_date": date.fromisoformat(s["execution_date"]),
            "simulation_id": receipt["simulation_id"] if receipt else None,
            "price_fen": receipt["price_fen"] if receipt else None,
            "rule_id": s["rule_id"], "blocker": blocker,
        }


def _evidence(repo, details, executed_at):
    """Use the last immutable evaluation at or before the fill, never a later quote."""
    evaluated = func.json_extract(DailyRecord.payload_json, "$.evaluated_at")
    identity = repo.session.scalar(
        select(DailyRecord.id).where(
            DailyRecord.kind == "EVALUATION", DailyRecord.symbol == details.symbol,
            DailyRecord.lineage == details.plan_id,
            evaluated <= executed_at.isoformat(),
        ).order_by(evaluated.desc(), literal_column("rowid").desc()).limit(1)
    )
    _require(identity, _NO_PROOF)
    record = repo.get(identity)
    _require(record["revision"] == 1, _NO_PROOF)
    return identity, record["payload"]


def _register(work, command, details, plan, cause, active, now):
    repo = work.daily
    signal = cause["payload"]
    when = command.executed_at
    _require(when <= now and str(when.date()) == signal["execution_date"], _NO_PROOF)
    day = repo.session.get(TradingCalendar, (plan.market, when.date()))
    _require(day and day.is_open, _NO_PROOF)
    identity, snapshot = _evidence(repo, details, when)
    inventory = DailyAccounting(repo).snapshot(details.symbol, when.date())
    _require(
        DailyAccounting(repo).evaluation_current(
            snapshot, plan_version_id=details.id, content_hash=details.content_hash,
            inventory=inventory, now=when, require_daily_data=True,
            ordinary_rule_id=signal["rule_id"],
        )
        and snapshot["inventory"] == inventory and snapshot["review_id"] == details.review_id
        and snapshot["activation_revision"] == active.revision
        and snapshot["plan_version_id"] == details.id
        and snapshot["content_hash"] == details.content_hash
        and snapshot["symbol"] == details.symbol, _DEPENDENCY,
    )
    historical = next((s for s in snapshot["signals"] if s["signal_id"] == cause["id"]), None)
    _require(historical and historical["state"] == "READY"
             and historical["executable_qty"] == command.quantity
             and not historical["blockers"] and not historical["simulated_qty"]
             and all(historical[k] == signal[k] for k in (
                 "plan_version_id", "side", "rule_id", "execution_date", "review_id",
                 "planned_qty", "evidence_fingerprint", "basis_id",
             )), _NO_PROOF)
    deps = _dependencies(repo, details.symbol, cause["id"])
    _require(not set(deps["other_signals"]) - {s["signal_id"] for s in snapshot["signals"]}
             and not any(status in {"CONFIRMED", "PENDING", "OBSERVATION"}
                         for status in deps["risks"].values()), _DEPENDENCY)
    try:
        quote = DailyExecutionQuote.model_validate(
            {**(snapshot["quote"] or {}), "evaluated_at": when}
        )
    except ValueError:
        raise SimulationAuthorityError(_NO_PROOF) from None
    _require(quote.symbol == details.symbol and quote.quote_at.date() == when.date()
             and 7 * quote.price_fen <= 10 * command.actual_price_fen <= 13 * quote.price_fen,
             _NO_PROOF)
    carried = {}
    if carried_second_entry(plan) is not None:
        # Recheck the earlier version's A1 receipt before a manual half-position A2 entry.
        carried = {"entry_attempts": read_entry_route_attempts(repo, plan, details.id)}
    checked = check_execution(
        plan, historical, inventory=inventory, quote_fen=quote.price_fen, evaluated_at=when,
        tradable=quote.tradable and quote.special_state_verified and quote.liquidity_available,
        risk_blocked=False, risk_known=snapshot["risk_input_known"],
        session_open=snapshot.get("session_open"), **carried,
    )
    _require(checked["executable_qty"] == command.quantity, _NO_PROOF)
    before = journal_before(work, cause["id"])
    simulation_id = str(uuid4())
    accounting = DailyAccounting(repo)
    position = accounting.simulate(
        symbol=details.symbol, identity=simulation_id, side=signal["side"],
        quantities={"TACTICAL": command.quantity}, now=when,
        expected_revision=command.expected_inventory_revision, plan_version_id=details.id,
    )
    repo.save(cause["id"], kind="SIGNAL", symbol=details.symbol, lineage=cause["lineage"],
              expected_revision=cause["revision"],
              payload={**signal, "state": "SIMULATED", "simulated_qty": command.quantity,
                       "executable_qty": 0, "blockers": []})
    fill = {
        "simulation_version": SIMULATION_VERSION, "simulation_id": simulation_id,
        "plan_version_id": details.id, "cause_id": cause["id"],
        "cause_revision": cause["revision"], "side": signal["side"],
        "quantity": command.quantity, "price_fen": command.actual_price_fen,
        "simulated_at": when.isoformat(), "inventory_revision": position["revision"],
        "inventory": accounting.snapshot(details.symbol, when.date()), "signal_id": cause["id"],
    }
    repo.save(simulation_id, kind="SIMULATION", symbol=details.symbol, lineage=details.plan_id,
              expected_revision=0, payload=fill)
    journal_fill(work, simulation_id, before, now, reason=command.reason, evaluation_id=identity)
    return fill


def _reverse(work, command, details, cause, active, now):
    repo = work.daily
    position = _position(repo, details.symbol)
    original = _original(repo, command.simulation_id, cause, position, active.revision)
    _require(original is not None, _DEPENDENCY)
    fill = repo.get(command.simulation_id)["payload"]
    _require(fill["signal_id"] == cause["id"] and fill["plan_version_id"] == details.id
             and fill["inventory_revision"] == position["revision"]
             and fill["side"] == cause["payload"]["side"]
             and fill["quantity"] == command.quantity)
    repo.save(position["id"], kind="POSITION", symbol=details.symbol, lineage=details.symbol,
              expected_revision=position["revision"], payload=original)
    # Voiding a mistaken confirmation must never reopen its original permission.
    repo.save(cause["id"], kind="SIGNAL", symbol=details.symbol, lineage=cause["lineage"],
              expected_revision=cause["revision"],
              payload={**cause["payload"], "state": "INVALIDATED", "simulated_qty": 0,
                       "executable_qty": 0, "blockers": ["INVALIDATED"]})
    _audit(repo, "REVERSE", command.simulation_id,
           {"reason": command.reason, "cause": cause["id"], "revision": position["revision"]},
           position["payload"], original, now)
    return fill


def reconcile(work, command, now):
    version_id = str(command.plan_version_id)
    details = work.plans.get_version_details(version_id)
    _require(details)
    repo = work.daily
    repo.lock_symbol(details.symbol)
    _require(not DailyAccounting(repo).legacy_reason(details.symbol),
             "DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED")
    active = work.plans.get_active(details.symbol)
    _require(active and active.plan_version_id == version_id)
    option = next((o for o in reconciliation_choices(work, version_id)
                   if o["cause_id"] == command.cause_id), None)
    _require(option)
    _require(not option["blocker"], option["blocker"] or _CONFLICT)
    _require(option["cause_revision"] == command.expected_cause_revision
             and option["inventory_revision"] == command.expected_inventory_revision
             and option["quantity"] == command.quantity and option["action"] == command.action
             and option["simulation_id"] == command.simulation_id)
    try:
        basis = require_source_action_authority(work, version_id, cause_id=command.cause_id)
    except SourceCoverageAuthorityError as error:
        if error.reason == "SOURCE_COVERAGE_INTEGRITY":
            raise SourceCoverageIntegrityError() from None
        raise SimulationAuthorityError(error.reason) from None
    _require(basis.activation_revision == active.revision)
    cause = repo.get(command.cause_id)
    if command.action == "REGISTER":
        plan = load_plan_json(details.payload_json)
        fill = _register(work, command, details, plan, cause, active, now)
    else:
        fill = _reverse(work, command, details, cause, active, now)
    return {
        "action": command.action, "simulation_id": fill["simulation_id"],
        "side": fill["side"], "quantity": fill["quantity"], "price_fen": fill["price_fen"],
        "executed_at": datetime.fromisoformat(fill["simulated_at"]), "recorded_at": now,
        "inventory": DailyAccounting(repo).snapshot(details.symbol, now.date()),
    }
