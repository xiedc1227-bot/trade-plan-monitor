"""Resolve native route-stop entries from the fill, its consumed signal and the owned rule."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy import func, select

from trade_plan_monitor.decision.confirmation_index_gate import confirmation_index_proof_matches
from trade_plan_monitor.decision.entry_route_lifecycle import (
    completed_lifecycle_entry,
    entry_lifecycle_rule,
    frozen_entry_route,
    lifecycle_scopes_buy,
    lifecycle_signal_id,
)
from trade_plan_monitor.decision.unified_conditions import entry_route_index, frozen_signal_root
from trade_plan_monitor.decision.unified_lifecycle import (
    _signal_occurrence_id,
    entry_quantity_matches,
)
from trade_plan_monitor.domain.risk_scope import risk_identity
from trade_plan_monitor.market_data.sessions import SHANGHAI
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.daily_state_models import permits_partial_signal_fill
from trade_plan_monitor.state.entry_route_attempts import read_entry_route_attempts
from trade_plan_monitor.state.models import TradingCalendar


@dataclass(frozen=True)
class EntryRouteFill:
    rule_id: str
    signal_id: str
    child_index: int | None
    at: datetime
    sold_at: datetime | None = None


@dataclass(frozen=True)
class UnverifiedRouteHistory:
    since: date
    known_absent_on: date | None


def sold_lot_allocations(before, after):
    """Actual per-lot debits from the transaction's own position before and after the sale."""
    remaining = {(lot["id"], lot["bucket"]): lot["quantity"] for lot in after}
    return [{"id": lot["id"], "bucket": lot["bucket"], "quantity": debit} for lot in before
            if (debit := lot["quantity"] - remaining.get((lot["id"], lot["bucket"]), 0)) > 0]


def _entry_fill(repo, plan, version_id, stop, receipt):
    if (receipt is None or receipt["kind"] != "SIMULATION" or receipt["revision"] != 1
            or (receipt["symbol"], receipt["lineage"]) != (plan.symbol, plan.plan_id)):
        return None
    fill = receipt["payload"]
    if not (fill["side"] == "BUY" and fill["plan_version_id"] == version_id
            and fill["simulation_id"] == receipt["id"] and fill["signal_id"]
            and fill["signal_id"] == fill["cause_id"]):
        return None
    row = repo.get(fill["signal_id"])
    if (row is None or row["kind"] != "SIGNAL" or row["revision"] <= fill["cause_revision"]
            or (row["symbol"], row["lineage"]) != (plan.symbol, plan.plan_id)):
        return None
    signal = row["payload"]
    rule = next((rule for rule in plan.ordinary_rules if rule.rule_id == signal["rule_id"]), None)
    if (rule is None or rule.side != "BUY" or rule.rule_id not in (
            stop.entry_rule_id, stop.either_after_rule_id)):
        return None
    at = datetime.fromisoformat(fill["simulated_at"])
    if not (row["id"] == signal["signal_id"]
            and signal["plan_version_id"] == version_id and signal["lineage"] == plan.plan_id
            and signal["state"] == "SIMULATED" and signal["side"] == "BUY"
            and signal["bucket"] == "TACTICAL" and entry_quantity_matches(plan, rule, signal)
            and 0 < signal["simulated_qty"] == fill["quantity"] <= signal["planned_qty"]
            and (fill["quantity"] == signal["planned_qty"]
                 or permits_partial_signal_fill(plan.schema_version, signal))
            and signal["execution_date"] == str(at.date())
            and confirmation_index_proof_matches(plan, rule, signal, at)
            and (signal["confirmation_kind"], signal["execution_window"]) == (
                rule.confirmation.kind, rule.execution_window)):
        return None
    root = frozen_signal_root(rule, signal)
    if root is None:
        return None
    index = None
    if lifecycle_scopes_buy(plan, rule):
        attempts = read_entry_route_attempts(repo, plan, version_id)
        if rule == entry_lifecycle_rule(plan):
            index = frozen_entry_route(plan, rule, signal, attempts, root)
            if index is None:
                return None
        else:
            prior = completed_lifecycle_entry(plan, version_id, attempts, at)
            if (row["id"] != lifecycle_signal_id(plan, rule, version_id)
                    or prior is None or prior["review_id"] != signal["review_id"]
                    or prior["execution_date"] > signal["confirmed_trade_date"]):
                return None
    else:
        if row["id"] != _signal_occurrence_id(plan, rule):
            return None
        if rule.rule_id == stop.entry_rule_id:
            index = entry_route_index(rule, root)
            if index is None:
                return None
    return EntryRouteFill(rule.rule_id, row["id"], index, at)


def _buy_receipt_ids(repo, plan, version_id, signal_id):
    return repo.session.scalars(select(DailyRecord.id).where(
        DailyRecord.kind == "SIMULATION", DailyRecord.symbol == plan.symbol,
        DailyRecord.lineage == plan.plan_id,
        func.json_extract(DailyRecord.payload_json, "$.plan_version_id") == version_id,
        func.json_extract(DailyRecord.payload_json, "$.signal_id") == signal_id,
    ).limit(2)).all()


def _sold_second_entry(repo, plan, version_id, stop, observed_date):
    """Recover one no-longer-held dependent lot from this version's exact sale debits."""
    rule = next(rule for rule in plan.ordinary_rules if rule.rule_id == stop.either_after_rule_id)
    signal_id = (lifecycle_signal_id(plan, rule, version_id) if lifecycle_scopes_buy(plan, rule)
                 else _signal_occurrence_id(plan, rule))
    signal = repo.get(signal_id)
    if (signal is None or signal["kind"] != "SIGNAL"
            or signal["payload"]["plan_version_id"] != version_id
            or signal["payload"]["state"] != "SIMULATED"):
        return None
    earliest = signal["payload"]["execution_date"] or signal["payload"]["confirmed_trade_date"]
    unknown = UnverifiedRouteHistory(date.fromisoformat(earliest), observed_date)
    ids = _buy_receipt_ids(repo, plan, version_id, signal_id)
    if len(ids) != 1:
        return unknown
    receipt = repo.get(ids[0])
    entry = _entry_fill(repo, plan, version_id, stop, receipt)
    if entry is None or entry.signal_id != signal_id:
        return unknown
    sale_ids = repo.session.scalars(select(DailyRecord.id).where(
        DailyRecord.kind == "SIMULATION", DailyRecord.symbol == plan.symbol,
        DailyRecord.lineage == plan.plan_id,
        func.json_extract(DailyRecord.payload_json, "$.plan_version_id") == version_id,
        func.json_extract(DailyRecord.payload_json, "$.side") == "SELL",
    )).all()
    debited = 0
    latest = None
    for sale_id in sale_ids:
        sale = repo.get(sale_id)
        sold = sale["payload"]
        when = datetime.fromisoformat(sold["simulated_at"])
        if when <= entry.at:
            continue
        if sale["revision"] != 1 or sold["simulation_id"] != sale_id:
            return unknown
        allocations = sold.get("lot_allocations", ())
        if not allocations or sum(a["quantity"] for a in allocations) != sold["quantity"]:
            return unknown
        for allocation in allocations:
            if (allocation["id"], allocation["bucket"]) == (ids[0], "TACTICAL"):
                debited += allocation["quantity"]
                latest = when if latest is None else max(when, latest)
    if latest is None or debited != receipt["payload"]["quantity"]:
        return unknown
    return EntryRouteFill(entry.rule_id, entry.signal_id, entry.child_index, entry.at, latest)


def held_entry_route_fills(repo, plan, version_id, stop, lots, *, observed_date=None):
    """Only surviving native tactical lots with matching, actually registered buys participate."""
    found = []
    for lot in lots:
        if (lot.get("baseline") is not False or lot["bucket"] != "TACTICAL"
                or lot["quantity"] <= 0 or lot.get("plan_version_id") != version_id):
            continue
        receipt = repo.get(lot["id"])
        fill = _entry_fill(repo, plan, version_id, stop, receipt)
        if (fill is not None and lot["quantity"] <= receipt["payload"]["quantity"]
                and lot["acquired_trade_date"] == str(fill.at.date())):
            found.append(fill)
    if (stop.either_after_rule_id is not None
            and {f.rule_id for f in found} == {stop.entry_rule_id}):
        former_second = _sold_second_entry(repo, plan, version_id, stop, observed_date)
        if former_second is not None:
            found.append(former_second)
    return tuple(found)


def route_fills_at_close(fills, close_date):
    """A catch-up evaluation may only use entries registered by that bar's official close."""
    cutoff = datetime.combine(close_date, time(15), SHANGHAI)
    result = {}
    duplicate = set()
    for fill in fills:
        if isinstance(fill, UnverifiedRouteHistory):
            if fill.since <= close_date and (
                    fill.known_absent_on is None or close_date < fill.known_absent_on):
                return None
            continue
        if fill.at > cutoff or fill.sold_at is not None and fill.sold_at <= cutoff:
            continue
        if fill.rule_id in result:
            duplicate.add(fill.rule_id)
        result[fill.rule_id] = (fill.signal_id, fill.child_index)
    return {key: value for key, value in result.items() if key not in duplicate}


_LATCH_FIELDS = ("risk_id", "rule_id", "confirmed_trade_date", "breach_trade_date",
                 "entry_route_index", "entry_signal_id", "second_entry_signal_id",
                 "risk_line_fen", "risk_comparison", "basis_id", "origin_evaluation_id",
                 "kind", "priority", "target_core_qty", "target_tactical_qty", "involves_core")


def _latch_fields(risk):
    return tuple(risk.get(k) for k in _LATCH_FIELDS)


@contextmanager
def recording_route_births(repo, version_id, evaluation_id, newly_decided):
    """Expose only this writer's just-computed evidence while its EVALUATION is being assembled."""
    births = {(version_id, _latch_fields(risk)) for risk in newly_decided
              if risk.get("entry_route_index") is not None
              and risk.get("origin_evaluation_id") == evaluation_id}
    if not births:
        yield
        return
    repo._new_route_births = births
    try:
        yield
    finally:
        del repo._new_route_births


def _original_latch_matches(repo, plan, version_id, risk):
    identity = risk.get("origin_evaluation_id")
    if not identity or identity.startswith("evaluation-head-"):
        return False
    fields = _latch_fields(risk)
    if (version_id, fields) in getattr(repo, "_new_route_births", ()):
        return True
    row = repo.get(identity)
    if (row is None or row["kind"] != "EVALUATION" or row["revision"] != 1
            or row["created_at"] != row["updated_at"]
            or (row["symbol"], row["lineage"]) != (plan.symbol, plan.plan_id)):
        return False
    origin = row["payload"]
    if origin["plan_version_id"] != version_id or origin["symbol"] != plan.symbol:
        return False
    return sum(_latch_fields(initial) == fields for initial in origin["risks"]) == 1


def confirmed_route_fills_match(repo, plan, plan_version_id, route_stop, risk):
    """Recheck the original signal and receipt identities even after the position is sold."""
    date_text = risk.get("confirmed_trade_date")
    if (not date_text or type(risk.get("entry_route_index")) is not int
            or not _original_latch_matches(repo, plan, plan_version_id, risk)):
        return False
    confirmed = date.fromisoformat(date_text)
    if (execution := risk.get("earliest_execution_date")) is not None:
        session = repo.session.get(TradingCalendar, (plan.market, date.fromisoformat(execution)))
        if session is None or not session.is_open or session.previous_trade_date != confirmed:
            return False
    refs = [(route_stop.entry_rule_id, risk.get("entry_signal_id"), risk["entry_route_index"])]
    if risk.get("second_entry_signal_id") is not None:
        refs.append((route_stop.either_after_rule_id, risk["second_entry_signal_id"], None))
    cutoff = datetime.combine(confirmed, time(15), SHANGHAI)
    prior_at = None
    for rule_id, signal_id, index in refs:
        if not rule_id or not signal_id:
            return False
        ids = _buy_receipt_ids(repo, plan, plan_version_id, signal_id)
        if len(ids) != 1:
            return False
        fill = _entry_fill(repo, plan, plan_version_id, route_stop, repo.get(ids[0]))
        if fill is None or fill.at > cutoff or prior_at is not None and fill.at < prior_at:
            return False
        if (fill.rule_id, fill.signal_id, fill.child_index) != (rule_id, signal_id, index):
            return False
        prior_at = fill.at
    return True


def replay_route_risk_rows(repo, plan, version_id, rows):
    """Use the same immutable entry evidence inside the replay's private source boundary."""
    stops = {risk_identity(branch): branch.route_stop for branch in plan.risk_branches
             if getattr(branch, "route_stop", None) is not None}
    valid = []
    for row in rows:
        risk = row["payload"]
        stop = stops.get(risk_identity(risk))
        if risk["status"] == "CONFIRMED" and (
                stop is not None or risk.get("entry_route_index") is not None):
            if stop is None or not confirmed_route_fills_match(repo, plan, version_id, stop, risk):
                continue
        valid.append(row)
    return tuple(valid)
