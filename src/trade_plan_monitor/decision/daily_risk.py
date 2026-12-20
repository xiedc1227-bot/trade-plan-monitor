"""Daily risk obligations latch independently from ordinary windows and indicators."""

from collections.abc import Callable, Mapping
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from trade_plan_monitor.decision.daily_conditions import compare
from trade_plan_monitor.decision.daily_lifecycle import next_session
from trade_plan_monitor.domain.daily_plan_models import (
    DailyValue,
    Fen,
    Identifier,
    Number,
    RiskKind,
)
from trade_plan_monitor.domain.risk_scope import risk_identity, scope_contains, scoped_inventory

EntryRouteIndex = Annotated[int, Field(strict=True, ge=0, le=1)]
SEVERE_RISK_WINDOW_EXPIRED = "SEVERE_RISK_WINDOW_EXPIRED"
ORDINARY_RISK_WINDOW_EXPIRED = "ORDINARY_RISK_WINDOW_EXPIRED"
_SHANGHAI = ZoneInfo("Asia/Shanghai")


class OrdinaryRiskCloseObservation(DailyValue):
    """One actual comparison; a first or early close is not a completed pair."""

    risk_identity: Identifier
    kind: Literal["ORDINARY_TECHNICAL"]
    status_before: Literal["CLEAR", "PENDING", "OBSERVATION"]
    status_after: Literal["CLEAR", "PENDING", "OBSERVATION", "CONFIRMED"]
    close_date: date
    close_fen: Number = Field(gt=0)
    risk_line_fen: Fen
    risk_comparison: Literal["LT", "LTE"]
    current_basis_id: str | None
    latched_basis_id: str | None
    below: bool = Field(strict=True)
    expected_second_close_date: date | None
    breach_trade_date_before: date | None
    second_close_date_before: date | None
    breach_trade_date_after: date | None
    second_close_date_after: date | None
    confirmation_close_used: bool = Field(strict=True)
    blockers: tuple[str, ...]
    entry_route_index: EntryRouteIndex | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def actual_confirmation_close(self):
        if self.entry_route_index is not None:
            if (self.status_before != "CLEAR"
                    or self.status_after != ("CONFIRMED" if self.below else "CLEAR")
                    or self.confirmation_close_used != self.below
                    or self.risk_comparison != "LT"
                    or self.below != (self.close_fen < self.risk_line_fen)
                    or not self.current_basis_id or self.latched_basis_id is not None
                    or any(value is not None for value in (
                        self.expected_second_close_date, self.second_close_date_before,
                        self.second_close_date_after, self.breach_trade_date_before,
                    ))
                    or self.breach_trade_date_after != (self.close_date if self.below else None)):
                raise ValueError("filled-route observation requires its single actual close")
            return self
        if self.confirmation_close_used and (
                self.status_before != "PENDING" or self.expected_second_close_date is None
                or self.close_date < self.expected_second_close_date
                or self.latched_basis_id != self.current_basis_id):
            raise ValueError("confirmation close requires the pending compatible-basis branch")
        return self


class DailyRiskBirth(DailyValue):
    """The real start of one cause, independent of later current observations."""

    risk_identity: Identifier
    kind: RiskKind
    status_before: Literal["CLEAR"]
    status_after: Literal["PENDING", "CONFIRMED"]
    close_date: date
    entry_route_index: EntryRouteIndex | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def actual_start(self):
        if self.entry_route_index is not None:
            if self.kind != "ORDINARY_TECHNICAL" or self.status_after != "CONFIRMED":
                raise ValueError("filled-route birth requires immediate ordinary confirmation")
            return self
        expected = "PENDING" if self.kind == "ORDINARY_TECHNICAL" else "CONFIRMED"
        if self.status_after != expected:
            raise ValueError("birth must use the native new-cause branch")
        return self


def _condition_evidence_ids(evidence):
    """Retain every leaf consumed by a nested severe-condition confirmation."""
    return list(dict.fromkeys((
        *evidence.bar_ids,
        *evidence.fact_ids,
        *(identity for child in evidence.children for identity in _condition_evidence_ids(child)),
    )))


def _session_ended(day, now):
    return day is not None and now is not None and (
        now.date() > day or now.date() == day and now.time() >= time(15)
    )


def _window_expiry(risk):
    return (ORDINARY_RISK_WINDOW_EXPIRED if risk["kind"] == "ORDINARY_TECHNICAL"
            else SEVERE_RISK_WINDOW_EXPIRED)


def _risk_session(confirmed, sessions, predecessors, now, *, scheduled=None):
    """A later known session proves expiry, but only an adjacent one can grant execution."""
    if scheduled is not None:
        day = date.fromisoformat(scheduled)
        return day, _session_ended(day, now)
    day = next_session(confirmed, sessions)
    if _session_ended(day, now):
        return None, True
    if day is None or confirmed not in sessions:
        return None, False
    if predecessors is not None and (previous := predecessors.get(day)) != confirmed:
        expired = previous is not None and previous > confirmed and _session_ended(previous, now)
        return None, expired
    return day, False


def _advance_risk_window(old, sessions, predecessors, evaluated_at):
    """Release an unfilled one-session cause without consuming the next close."""
    if not old or old.get("execution_window") is None or old["status"] != "CONFIRMED":
        return old
    confirmed = date.fromisoformat(old["confirmed_trade_date"])
    day = old["earliest_execution_date"]
    execution, expired = _risk_session(
        confirmed, sessions, predecessors, evaluated_at, scheduled=day)
    if expired:
        # Fence the previous confirmation against historical prefixes and restarts.
        # The close of the execution session may itself produce a new cause.
        cutoff = datetime.combine(confirmed, time(15), _SHANGHAI)
        return {**old, "status": "CLEAR", "cause_cutover_date": str(confirmed),
                "cause_cutover_at": cutoff.isoformat(), "blockers": [_window_expiry(old)]}
    if day is None and execution is not None:
        return {**old, "earliest_execution_date": str(execution), "blockers": []}
    return old


def advance_daily_risks(
    plan,
    *,
    previous,
    close_date,
    close_fen,
    basis_id,
    session_dates,
    suspended_dates,
    facts,
    effective_start_date=None,
    allow_new_causes=True,
    severe_evidence=None,
    evaluated_at: datetime | None = None,
    session_predecessors: Mapping[date, date] | None = None,
    entry_route_fills: Mapping[str, tuple[str, int | None]] | None = None,
    allow_route_stop_close=True,
    nominal_route_close: tuple[int, str] | None = None,
    _evaluation_observer: Callable[[OrdinaryRiskCloseObservation], None] | None = None,
    _birth_observer: Callable[[DailyRiskBirth], None] | None = None,
):
    results = []
    if evaluated_at is None and close_date is not None:
        evaluated_at = datetime.combine(close_date, time(15), _SHANGHAI)
    by_kind = {risk_identity(r): r for r in previous}
    for branch in sorted(plan.risk_branches, key=lambda b: b.priority):
        old = _advance_risk_window(
            by_kind.get(risk_identity(branch)), session_dates, session_predecessors, evaluated_at)
        route_stop = getattr(branch, "route_stop", None)
        last_route_close = (None if route_stop is None or old is None
                            else old.get("last_evaluated_route_close"))
        new_route_close = (
            allow_route_stop_close
            and close_date is not None
            and close_fen is not None
            and close_date not in suspended_dates
            and (last_route_close is None or str(close_date) > last_route_close)
        )
        cutover_at = (
            None
            if old is None or old.get("cause_cutover_at") is None
            else datetime.fromisoformat(old["cause_cutover_at"])
        )
        close_after_cutover = close_date is not None and (
            cutover_at is None
            or datetime.combine(close_date, time(15), cutover_at.tzinfo) > cutover_at
        )
        new_cause = (
            allow_new_causes
            and old is not None
            and old["status"] == "FULFILLED"
            and close_date is not None
            and close_after_cutover
            and (route_stop is None or new_route_close)
        )
        state = (
            dict(old)
            if old is not None and old["status"] != "CLEAR" and not new_cause
            else {
                "kind": branch.kind,
                "status": "CLEAR",
                "priority": branch.priority,
                "target_core_qty": branch.target_core_qty,
                "target_tactical_qty": branch.target_tactical_qty,
                "involves_core": branch.involves_core,
                "scope_evidence": branch.scope_evidence,
                "evidence_ids": [],
                "earliest_execution_date": None,
                "blockers": [],
            }
        )
        if getattr(branch, "rule_id", None) is not None:
            state["rule_id"] = branch.rule_id
        if state["status"] == "CLEAR" and getattr(branch, "execution_window", None):
            state["execution_window"] = branch.execution_window
            if old and _window_expiry(old) in old["blockers"]:
                state["blockers"] = [_window_expiry(old)]
        if getattr(branch, "holding_scope", None) is not None:
            state["holding_scope"] = branch.holding_scope.model_dump(mode="json")
        if last_route_close is not None:
            state["last_evaluated_route_close"] = last_route_close
        if old is not None:
            for field in (
                "reassessment_id",
                "cause_cutover_date",
                "consumed_evidence_ids",
                "fulfilled_at",
                "cause_cutover_at",
            ):
                if field in old:
                    state[field] = old[field]
        if not allow_new_causes and state["status"] not in {"PENDING", "CONFIRMED"}:
            results.append(state)
            continue
        if (
            state["status"] == "CLEAR"
            and effective_start_date is not None
            and close_date is not None
            and close_date < effective_start_date
        ):
            results.append(state)
            continue
        if close_date is not None and cutover_at is not None and not close_after_cutover:
            results.append(state)
            continue
        if state["status"] in {"CONFIRMED", "FULFILLED"}:
            if (state["earliest_execution_date"] is None and state.get("confirmed_trade_date")
                    and state.get("execution_window") is None):
                execution = next_session(
                    date.fromisoformat(state["confirmed_trade_date"]), session_dates
                )
                if execution is not None:
                    state["earliest_execution_date"] = str(execution)
                    state["blockers"] = []
            results.append(state)
            continue
        status_before = state["status"]
        if route_stop is not None and status_before == "CLEAR":
            if new_route_close:
                price, basis = nominal_route_close or (close_fen, basis_id)
                _compare_route_stop(branch, state, entry_route_fills, close_date, price,
                                    basis, session_dates, _evaluation_observer, _birth_observer)
            elif old is not None:
                state["blockers"] = old["blockers"]
        elif branch.kind == "SEVERE_TECHNICAL" and close_date is not None:
            found = [
                next(
                    (
                        f
                        for f in facts
                        if f.get("kind") == kind
                        and f.get("verified") is True
                        and f.get("trade_date") == str(close_date)
                        and f.get("id") not in state.get("consumed_evidence_ids", ())
                    ),
                    None,
                )
                for kind in ("SEVERE_STRUCTURE", "SEVERE_DETERIORATION")
            ]
            quantitative = hasattr(branch, "condition")
            evidence = (severe_evidence.get(risk_identity(branch))
                if isinstance(severe_evidence, dict) else severe_evidence)
            confirmed = (evidence is not None and evidence.outcome == "SATISFIED"
                if quantitative else all(found))
            if confirmed:
                if state.get("execution_window"):
                    execution, expired = _risk_session(
                        close_date, session_dates, session_predecessors, evaluated_at)
                    if expired:
                        # Replaying old bars must never create an actionable expired birth.
                        results.append(state)
                        continue
                    state["blockers"] = []
                else:
                    execution = next_session(close_date, session_dates)
                state.update(
                    status="CONFIRMED",
                    confirmed_trade_date=str(close_date),
                    evidence_ids=(_condition_evidence_ids(evidence)
                        if quantitative else [f["id"] for f in found]),
                    **({"technical_evidence": [evidence.model_dump(mode="json")]}
                        if quantitative else {}),
                    earliest_execution_date=None if execution is None else str(execution),
                )
                if execution is None:
                    state["blockers"] = ["TRADING_CALENDAR_MISSING"]
                if status_before == "CLEAR" and _birth_observer is not None:
                    _birth_observer(DailyRiskBirth(risk_identity=risk_identity(branch),
                        kind=branch.kind, status_before=status_before,
                        status_after=state["status"], close_date=close_date))
        elif (
            branch.kind == "ORDINARY_TECHNICAL" and close_date is not None and close_fen is not None
        ):
            line = (state.get("risk_line_fen") or getattr(branch, "risk_line_fen", None)
                    or plan.levels.risk_line_fen)
            op = (state.get("risk_comparison") or getattr(branch, "risk_comparison", None)
                  or plan.levels.risk_comparison)
            latched_basis = state.get("basis_id")
            breach_before = state.get("breach_trade_date")
            second_before = expected_second = state.get("second_close_date")
            confirmation_close_used = False
            below = compare(Decimal(close_fen), op, Decimal(line))
            if state.get("basis_id", basis_id) != basis_id:
                state["blockers"] = ["PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED"]
            elif state["status"] == "PENDING":
                expected = state.get("second_close_date")
                if expected is None:
                    day = next_session(
                        date.fromisoformat(state["breach_trade_date"]), session_dates
                    )
                    expected = None if day is None else str(day)
                    state["second_close_date"] = expected
                expected_second = expected
                suspended_between = tuple(
                    d
                    for d in suspended_dates
                    if expected is not None and expected <= str(d) < str(close_date)
                )
                adjacent = expected == str(close_date)
                resumed = (
                    expected is not None
                    and expected < str(close_date)
                    and suspended_between
                    and all(
                        d in suspended_dates
                        for d in session_dates
                        if expected <= str(d) < str(close_date)
                    )
                )
                if adjacent or resumed:
                    confirmation_close_used = True
                    if not below:
                        state["status"] = "OBSERVATION"
                    elif (
                        resumed
                        and state["suspension_confirmation_policy"] == "RESTART_ADJACENT_PAIR"
                    ):
                        second = next_session(close_date, session_dates)
                        state.update(
                            breach_trade_date=str(close_date),
                            second_close_date=None if second is None else str(second),
                        )
                    else:
                        execution = next_session(close_date, session_dates)
                        if state.get("execution_window"):
                            execution, expired = _risk_session(
                                close_date, session_dates, session_predecessors, evaluated_at)
                            if expired:
                                cutoff = datetime.combine(close_date, time(15), _SHANGHAI)
                                state.update(status="CLEAR", cause_cutover_date=str(close_date),
                                             cause_cutover_at=cutoff.isoformat(),
                                             blockers=[ORDINARY_RISK_WINDOW_EXPIRED])
                                results.append(state)
                                continue
                            state["blockers"] = (["TRADING_CALENDAR_MISSING"]
                                                 if execution is None else [])
                        state.update(
                            status="CONFIRMED",
                            confirmed_trade_date=str(close_date),
                            earliest_execution_date=None if execution is None else str(execution),
                        )
                elif expected is not None and str(close_date) > expected:
                    state["blockers"] = ["NEXT_OFFICIAL_CLOSE_UNVERIFIED"]
            elif state["status"] in {"CLEAR", "OBSERVATION"} and below:
                second = next_session(close_date, session_dates)
                if state.get("execution_window"):
                    state["blockers"] = [] if second else ["TRADING_CALENDAR_MISSING"]
                state.update(
                    status="PENDING",
                    breach_trade_date=str(close_date),
                    second_close_date=None if second is None else str(second),
                    risk_line_fen=line,
                    risk_comparison=op,
                    basis_id=basis_id,
                    suspension_confirmation_policy=(branch.suspension_confirmation_policy
                        or state["suspension_confirmation_policy"]),
                )
                if status_before == "CLEAR" and _birth_observer is not None:
                    _birth_observer(DailyRiskBirth(risk_identity=risk_identity(branch),
                        kind=branch.kind, status_before=status_before,
                        status_after=state["status"], close_date=close_date))
            if _evaluation_observer is not None:
                _evaluation_observer(OrdinaryRiskCloseObservation(
                    risk_identity=risk_identity(branch), kind=branch.kind,
                    status_before=status_before, status_after=state["status"],
                    close_date=close_date, close_fen=close_fen,
                    risk_line_fen=line, risk_comparison=op, current_basis_id=basis_id,
                    latched_basis_id=latched_basis, below=below,
                    expected_second_close_date=expected_second,
                    breach_trade_date_before=breach_before, second_close_date_before=second_before,
                    breach_trade_date_after=state.get("breach_trade_date"),
                    second_close_date_after=state.get("second_close_date"),
                    confirmation_close_used=confirmation_close_used,
                    blockers=tuple(state["blockers"])))
        results.append(state)
    return tuple(results)


def _compare_route_stop(branch, state, fills, close_date, close_fen, basis_id, session_dates,
                        observe, record_birth):
    """Only a held, uniquely attributed entry supplies a price to compare."""
    policy = branch.route_stop
    fills = fills or {}
    first = fills.get(policy.entry_rule_id)
    if first is None or not first[0] or type(first[1]) is not int or first[1] not in (0, 1):
        state["blockers"] = ["ENTRY_ROUTE_FILL_UNVERIFIED"]
        return
    if not basis_id:
        state["blockers"] = ["OFFICIAL_CLOSE_BASIS_REQUIRED"]
        return
    signal_id, index = first
    second = fills.get(policy.either_after_rule_id) if policy.either_after_rule_id else None
    second_id = second[0] if second and second[1] is None and second[0] != signal_id else None
    line = policy.line_for(index, second_held=bool(second_id))
    below = compare(Decimal(close_fen), "LT", Decimal(line))
    state["last_evaluated_route_close"] = str(close_date)
    if below:
        execution = next_session(close_date, session_dates)
        state.update(
            status="CONFIRMED", entry_route_index=index, entry_signal_id=signal_id,
            breach_trade_date=str(close_date), confirmed_trade_date=str(close_date),
            risk_line_fen=line, risk_comparison="LT", basis_id=basis_id,
            earliest_execution_date=None if execution is None else str(execution),
            blockers=["TRADING_CALENDAR_MISSING"] if execution is None else [],
        )
        if second_id:
            state["second_entry_signal_id"] = second_id
        if record_birth is not None:
            record_birth(DailyRiskBirth(
                risk_identity=risk_identity(branch), kind=branch.kind, status_before="CLEAR",
                status_after="CONFIRMED", close_date=close_date, entry_route_index=index,
            ))
    if observe is not None:
        observe(OrdinaryRiskCloseObservation(
            risk_identity=risk_identity(branch), kind=branch.kind, entry_route_index=index,
            status_before="CLEAR", status_after=state["status"], close_date=close_date,
            close_fen=close_fen, risk_line_fen=line, risk_comparison="LT", below=below,
            current_basis_id=basis_id, latched_basis_id=None, expected_second_close_date=None,
            breach_trade_date_before=None, second_close_date_before=None,
            second_close_date_after=None,
            breach_trade_date_after=state.get("breach_trade_date"), confirmation_close_used=below,
            blockers=tuple(state["blockers"]),
        ))


def risk_execution(risks, *, plan, inventory, evaluated_at, tradable, lots=None):
    """Combine targets by minimum retained amount; never weaken a latched obligation."""
    confirmed = [r for r in risks if r["status"] == "CONFIRMED"]
    eligible = []
    blockers = []
    day = str(evaluated_at.date())
    clock = evaluated_at.time().replace(tzinfo=None)
    for risk in confirmed:
        start = risk["earliest_execution_date"]
        if start is None or start > day:
            continue
        if risk.get("entry_route_index") is not None or risk.get("execution_window"):
            if start < day or clock >= time(15):
                blockers.append(_window_expiry(risk) if risk.get("execution_window")
                                else "ROUTE_STOP_WINDOW_EXPIRED")
                continue
            if not (time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15)):
                blockers.append("OUTSIDE_EXECUTION_SESSION")
                continue
        eligible.append(risk)
    if not eligible:
        return {
            "status": "WAITING" if confirmed else "NONE",
            "core_qty": 0,
            "tactical_qty": 0,
            "unavailable_core_qty": 0,
            "unavailable_tactical_qty": 0,
            "blockers": list(dict.fromkeys(blockers)),
        }
    if any(r.get("holding_scope") is not None for r in eligible):
        return _cohort_execution(eligible, inventory, lots, tradable)
    result = {
        "status": "RISK_EXIT",
        "branch": min(eligible, key=lambda r: r["priority"])["kind"],
        "blockers": [],
    }
    cause = min(eligible, key=lambda r: r["priority"])
    result["cause_id"] = cause.get("risk_id")
    result["cause_revision"] = cause.get("revision")
    for bucket in ("tactical", "core"):
        affected = [r for r in eligible if bucket != "core" or r["involves_core"]]
        actual = inventory.get(bucket + "_qty")
        target = min((r["target_" + bucket + "_qty"] for r in affected), default=actual)
        sellable = inventory.get("sellable_" + bucket)
        needed = None if actual is None else max(0, actual - target) if affected else 0
        executable = (
            None if needed is None or sellable is None
            else (min(needed, sellable) // 100) * 100 if tradable else 0
        )
        result[bucket + "_qty"] = executable
        result["unavailable_" + bucket + "_qty"] = (
            None if needed is None or executable is None else needed - executable
        )
        result["target_" + bucket + "_qty"] = target
    if not inventory["known"]:
        result["blockers"].append("POSITION_UNKNOWN_RISK_REMAINS_CONFIRMED")
    if not tradable:
        result["blockers"].append("WAIT_FOR_CERTIFIED_TRADABILITY")
    if any(inventory.get("sellable_" + b) is None for b in ("core", "tactical")):
        result["blockers"].append("SELLABLE_QUANTITY_UNKNOWN")
    return result


def _cohort_execution(eligible, inventory, lots, tradable):
    """Allocate obligations to exact lots; excluded shares cannot substitute."""
    cause = min(eligible, key=lambda r: r["priority"])
    result = dict(status="RISK_EXIT", branch=cause["kind"],
        cause_id=cause.get("risk_id"), cause_revision=cause.get("revision"),
        blockers=[], lot_allocations=[])
    lots = () if lots is None else lots
    if not inventory["known"]:
        result["blockers"].append("POSITION_UNKNOWN_RISK_REMAINS_CONFIRMED")
    if not tradable:
        result["blockers"].append("WAIT_FOR_CERTIFIED_TRADABILITY")
    for bucket in ("core", "tactical"):
        own = [lot for lot in lots if lot["bucket"] == bucket.upper()]
        affected = [r for r in eligible if bucket != "core" or r["involves_core"]]
        views = [(r, scoped_inventory(r, inventory, lots)) for r in affected]
        valid = (inventory["known"]
            and sum(lot["quantity"] for lot in own) == inventory[bucket + "_qty"]
            and all(view[bucket + "_qty"] is not None for _, view in views))
        if not valid:
            result[bucket + "_qty"] = result["unavailable_" + bucket + "_qty"] = None
            result["blockers"].append("RISK_COHORT_UNVERIFIED")
            continue
        required = {lot["id"]: 0 for lot in own}
        # Narrow scopes reserve their necessary exits before wider obligations;
        # already allocated shares satisfy every overlapping obligation.
        views.sort(key=lambda pair: (pair[1][bucket + "_qty"], pair[0]["priority"]))
        ordered = sorted(own, key=lambda lot: (bool(lot.get("sellable_quantity")),
            lot.get("acquired_trade_date") or "", lot["id"]), reverse=True)
        for risk, view in views:
            selected = [lot for lot in ordered if scope_contains(risk.get("holding_scope"), lot)]
            needed = max(0, view[bucket + "_qty"] - risk["target_" + bucket + "_qty"]
                - sum(required[lot["id"]] for lot in selected))
            for lot in selected:
                take = min(needed, lot["quantity"] - required[lot["id"]])
                required[lot["id"]] += take
                needed -= take
        unknown = any(required[lot["id"]] and lot.get("sellable_quantity") is None
                      for lot in own)
        executable = 0
        for lot in own:
            available = lot.get("sellable_quantity")
            debit = (min(required[lot["id"]], available or 0) // 100) * 100 if tradable else 0
            if debit and not unknown:
                result["lot_allocations"].append(dict(id=lot["id"], bucket=lot["bucket"],
                    quantity=debit))
                executable += debit
        result[bucket + "_qty"] = None if unknown else executable
        result["unavailable_" + bucket + "_qty"] = (
            None if unknown else sum(required.values()) - executable)
        result["target_" + bucket + "_qty"] = inventory[bucket + "_qty"] - sum(required.values())
        if unknown:
            result["blockers"].append("SELLABLE_QUANTITY_UNKNOWN")
    result["blockers"] = list(dict.fromkeys(result["blockers"]))
    return result
