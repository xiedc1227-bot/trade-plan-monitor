"""Register a fill against an executable signal or risk exit in the caller-owned transaction."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from trade_plan_monitor.decision.nominal_price_basis import data_blockers_for_rule
from trade_plan_monitor.decision.unified_lifecycle import check_execution
from trade_plan_monitor.domain.daily_plan_models import PositiveWholeQty, Qty
from trade_plan_monitor.domain.risk_scope import blocks_new_entry, risk_fulfilled
from trade_plan_monitor.domain.unified_plan_models import UnifiedTradePlan
from trade_plan_monitor.market_data.models import ShanghaiDatetime
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_state_models import DailyInventoryView, RiskLotAllocation
from trade_plan_monitor.state.entry_route_attempts import read_entry_route_attempts
from trade_plan_monitor.state.plan_buy_lifecycle import (
    BUY_LOCKED_AFTER_RISK_EXIT,
    locks_after_risk_exit,
    risk_exit_buy_locked,
)
from trade_plan_monitor.state.repositories import PlanVersionNotFoundError, RevisionConflictError


class _SimulationValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def model_copy(self, *, update=None, deep=False):
        if not update:
            return super().model_copy(deep=deep)
        return type(self).model_validate({**self.model_dump(mode="python"), **update})


class SignalExecutionCommand(_SimulationValue):
    plan_version_id: UUID
    cause_id: str = Field(min_length=1, max_length=128)
    expected_cause_revision: Qty
    expected_inventory_revision: Qty
    quantity: PositiveWholeQty


class SimulationCommand(SignalExecutionCommand):
    actual_price_fen: int | None = Field(default=None, gt=0, exclude_if=lambda value: value is None)


class SimulationReceipt(_SimulationValue):
    simulation_id: str
    side: Literal["BUY", "SELL"]
    quantity: PositiveWholeQty
    price_fen: int = Field(gt=0)
    simulated_at: ShanghaiDatetime
    inventory_revision: Qty
    inventory: DailyInventoryView
    signal_id: str | None
    lot_allocations: tuple[RiskLotAllocation, ...] = Field(
        default=(), max_length=500, exclude_if=lambda v: not v)


class SimulationAuthorityError(ValueError):
    """Closed business rejection which adapters map to their existing transport."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _reject(reason: str) -> None:
    raise SimulationAuthorityError(reason)


def _require_buy_suspension(work, plan, state, now, current):
    from trade_plan_monitor.runtime.daily_service import _buy_suspension_status

    allowed, latched, facts = _buy_suspension_status(work, plan, now, current,
        expected_revision=state.get("buy_suspension_revision"))
    if not allowed or facts and facts["buy_suspension_revision"] != state.get(
            "buy_suspension_revision"):
        _reject("BUY_SUSPENSION_LATCHED" if latched else "BUY_SUSPENSION_UNVERIFIED")


def simulate_inventory(
    work,
    command: SimulationCommand,
    now: datetime,
    *,
    identity_factory=None,
    _source_authority_reader=None,
    buy_suspension_current=None,
) -> SimulationReceipt:
    """Recheck and write effects in the caller-owned UOW, without committing it."""
    from datetime import time
    from uuid import uuid4

    from trade_plan_monitor.decision.daily_lifecycle import check_daily_execution
    from trade_plan_monitor.decision.daily_risk import risk_execution
    from trade_plan_monitor.domain.plan_codec import load_plan_json
    from trade_plan_monitor.market_data.daily_data import DailyExecutionQuote
    from trade_plan_monitor.state.daily_accounting import SIMULATION_VERSION
    from trade_plan_monitor.state.market_exception_service import (
        ExceptionAuthorityError,
        lock_authority,
    )
    from trade_plan_monitor.state.models import TradingCalendar

    try:
        lock_authority(work.daily, command.cause_id)
    except ExceptionAuthorityError as error:
        _reject(error.reason)
    details = work.plans.get_version_details(str(command.plan_version_id))
    if details is None:
        raise PlanVersionNotFoundError("daily version was not found")
    symbol = details.symbol
    work.daily.lock_symbol(symbol)
    accounting = DailyAccounting(work.daily)
    if accounting.legacy_reason(symbol):
        _reject("DAILY_SIMULATION_LEGACY_DATA_UNSUPPORTED")
    active = work.plans.get_active(symbol)
    review = work.daily.get("review-" + details.id)
    head = work.daily.get("evaluation-head-" + symbol)
    if (
        active is None
        or active.plan_version_id != details.id
        or review is None
        or not review["payload"]["confirmed"]
        or details.daily_issues
        or head is None
    ):
        _reject("DAILY_SIMULATION_CURRENT_REVIEW_REQUIRED")
    plan = load_plan_json(details.payload_json)
    if not isinstance(plan, UnifiedTradePlan):
        _reject("PLAN_REVIEW_REQUIRED")
    state = head["payload"]
    if (
        state["plan_version_id"] != details.id
        or state["activation_revision"] != active.revision
        or state["review_id"] != review["payload"]["review_id"]
    ):
        _reject("DAILY_SIMULATION_CURRENT_EVALUATION_REQUIRED")
    inventory = accounting.snapshot(symbol, now.date())
    if inventory["revision"] != command.expected_inventory_revision:
        raise RevisionConflictError(inventory["revision"])
    if not inventory["known"]:
        _reject("DAILY_SIMULATION_POSITION_REQUIRED")
    cause = work.daily.get(command.cause_id)
    if cause is None or cause["symbol"] != symbol or cause["kind"] not in {"SIGNAL", "RISK"}:
        raise PlanVersionNotFoundError("simulation cause was not found")
    if cause["revision"] != command.expected_cause_revision:
        raise RevisionConflictError(cause["revision"])
    from trade_plan_monitor.state.source_action_authority import require_source_action_authority
    from trade_plan_monitor.state.source_coverage_authority import SourceCoverageAuthorityError
    from trade_plan_monitor.state.source_coverage_store import SourceCoverageIntegrityError

    try:
        source_basis = (require_source_action_authority(work, details.id, cause_id=cause["id"])
            if _source_authority_reader is None else _source_authority_reader(
                work, details.id, cause_id=cause["id"]))
        if _source_authority_reader is not None:
            if (source_basis is None or getattr(source_basis, "basis", None) != "REPLAY_OBSERVATION"
                    or hasattr(source_basis, "coverage_complete") or hasattr(source_basis, "status")
                    or getattr(source_basis, "coverage_evidence_hash", None) is not None
                    or type(getattr(source_basis, "risk_rows", None)) is not tuple):
                raise SourceCoverageAuthorityError()
        if (getattr(source_basis, "plan_version_id", None) != details.id
                or type(getattr(source_basis, "activation_revision", None)) is not int
                or source_basis.activation_revision != active.revision):
            raise SourceCoverageAuthorityError("SOURCE_COVERAGE_STALE")
    except SourceCoverageAuthorityError as error:
        if error.reason == "SOURCE_COVERAGE_INTEGRITY":
            raise SourceCoverageIntegrityError() from None
        _reject(error.reason)
    if cause["kind"] == "SIGNAL":
        from trade_plan_monitor.state.inventory_review import REVIEW_PENDING, inventory_paused

        if inventory_paused(work.daily, symbol):
            _reject(REVIEW_PENDING)
    if cause["kind"] == "SIGNAL" and cause["payload"]["side"] == "BUY":
        from trade_plan_monitor.state.official_close_revocation import rule_revocation_blockers

        if risk_exit_buy_locked(work.daily, plan, details.id, now):
            _reject(BUY_LOCKED_AFTER_RISK_EXIT)
        blocker = rule_revocation_blockers(work.daily.session, plan, details.id, now).get(
            cause["payload"]["rule_id"]
        )
        if blocker is not None:
            _reject(blocker)
        _require_buy_suspension(work, plan, state, now, buy_suspension_current)
    if not accounting.evaluation_current(
        state,
        plan_version_id=details.id,
        content_hash=details.content_hash,
        inventory=inventory,
        now=now,
        require_daily_data=cause["kind"] == "SIGNAL",
        ordinary_rule_id=cause["payload"].get("rule_id"),
    ):
        _reject("DAILY_SIMULATION_CURRENT_FACTS_REQUIRED")
    try:
        quote = DailyExecutionQuote.model_validate(
            {**(state.get("quote") or {}), "evaluated_at": now}
        )
    except ValueError:
        _reject("DAILY_SIMULATION_CURRENT_QUOTE_REQUIRED")
    price_fen = quote.price_fen if command.actual_price_fen is None else command.actual_price_fen
    if not 7 * quote.price_fen <= 10 * price_fen <= 13 * quote.price_fen:
        _reject("DAILY_SIMULATION_ACTUAL_PRICE_IMPLAUSIBLE")
    current_day = work.daily.session.get(TradingCalendar, (plan.market, now.date()))
    clock = now.time().replace(tzinfo=None)
    tradable = (
        current_day is not None
        and current_day.is_open
        and (time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15))
        and quote.tradable
        and quote.special_state_verified
        and quote.liquidity_available
    )
    risks = tuple(
        {**r["payload"], "revision": r["revision"]}
        for r in work.daily.list(symbol=symbol, kind="RISK")
    )
    signal_id = None
    lot_allocations = None
    lots = accounting.lots(symbol, now.date())
    if cause["kind"] == "SIGNAL":
        signal = cause["payload"]
        from trade_plan_monitor.runtime.market_exceptions import (
            current_exception_authority,
            exception_signal_current,
        )
        from trade_plan_monitor.state.market_exception_models import ExceptionCandidate
        from trade_plan_monitor.state.market_exception_repository import ExceptionRepository

        approval = (signal.get("market_linkage") or {}).get("calculation", {}).get("approval")
        exception_candidate = None
        if not exception_signal_current(work.daily, signal, now):
            _reject("EXCEPTION_AUTHORITY_ENDED")
        if approval is not None:
            exception_row = ExceptionRepository(work.daily).get(approval["candidate_id"])
            exception_candidate = ExceptionCandidate.model_validate(exception_row["payload"])
            try:
                context = current_exception_authority(work, exception_candidate, now,
                    _source_authority_reader=_source_authority_reader)
            except ExceptionAuthorityError as error:
                _reject(error.reason)
            if context.blockers:
                _reject(context.blockers[0])
        from trade_plan_monitor.state.market_linkage_authority import linked_index_current
        if signal.get("market_linkage") and not linked_index_current(
            work.daily.session, state, now
        ):
            _reject("MARKET_LINKAGE_SOURCE_CHANGED")
        if any(code != BUY_LOCKED_AFTER_RISK_EXIT or signal["side"] == "BUY"
               for code in data_blockers_for_rule(state, signal["rule_id"])):
            _reject("DAILY_SIMULATION_CURRENT_EVALUATION_REQUIRED")
        if signal["plan_version_id"] != details.id or signal["state"] == "SIMULATED":
            _reject("DAILY_SIMULATION_SIGNAL_CONSUMED_OR_REPLACED")
        capital_arguments = {}
        if plan.schema_version == 9:
            from trade_plan_monitor.state.p3_current import current_capital_inputs
            capital_arguments = {"capital_inputs": current_capital_inputs(accounting, symbol, now)}
        checked = (
            check_execution if isinstance(plan, UnifiedTradePlan) else check_daily_execution
        )(
            plan,
            signal,
            inventory=inventory,
            quote_fen=quote.price_fen,
            evaluated_at=now,
            tradable=tradable,
            risk_blocked=any(blocks_new_entry(r, now.date()) for r in risks),
            risk_known=state.get(
                "risk_input_known",
                state.get("daily_evidence") is not None or not plan.risk_branches,
            ),
            **capital_arguments,
            **({"buy_suspension_allowed": True} if signal["side"] == "BUY" else {}),
            **({"session_open": state.get("session_open"),
                "entry_attempts": read_entry_route_attempts(work.daily, plan, details.id)}
               if isinstance(plan, UnifiedTradePlan) else {}),
        )
        if checked["executable_qty"] == 0 or any(
            "ORDINARY_CONFLICT_BLOCK_BOTH" in s["blockers"] for s in state["signals"]
        ):
            _reject("DAILY_SIMULATION_SIGNAL_NOT_EXECUTABLE")
        quantity, side = checked["executable_qty"], checked["side"]
        quantities = {"TACTICAL": quantity}
        signal_id = cause["id"]
    else:
        risks = tuple({**row["payload"], "revision": row["revision"]}
                      for row in source_basis.risk_rows)
        action = risk_execution(
            risks, plan=plan, inventory=inventory, evaluated_at=now, tradable=tradable, lots=lots
        )
        if action.get("cause_id") != cause["id"] or action["status"] != "RISK_EXIT":
            _reject("DAILY_SIMULATION_RISK_NOT_EXECUTABLE")
        quantities = {"CORE": action["core_qty"], "TACTICAL": action["tactical_qty"]}
        lot_allocations = action.get("lot_allocations")
        if action != state["risk_action"]:
            _reject("DAILY_SIMULATION_RISK_NOT_EXECUTABLE")
        if any(q is None for q in quantities.values()) or not sum(quantities.values()):
            _reject("DAILY_SIMULATION_RISK_NOT_EXECUTABLE")
        quantity, side = sum(quantities.values()), "SELL"
    if quantity != command.quantity:
        raise ValueError("simulation must consume the complete offered quantity")
    identity = str(uuid4()) if identity_factory is None else identity_factory()
    capital_debit, capital_details = None, None
    if plan.schema_version == 9 and side == "BUY":
        capital = checked["capital_execution"]
        if capital["outcome"] != "PASS" or capital["quantity"] != quantity:
            _reject("CAPITAL_EXECUTION_REQUIRED")
        if capital["mode"] == "OPEN_COST_CAP" and command.actual_price_fen is not None:
            from trade_plan_monitor.decision.p3_capital import assess_capital

            settlement = assess_capital(
                plan.position, quantity=quantity, price_fen=price_fen,
                total_qty=inventory["total_qty"],
                symbol=symbol, session=now.date(), inventory_revision=inventory["revision"],
                phase="EXECUTION", filled=True, **capital_arguments["capital_inputs"],
            )
            if settlement.outcome != "PASS":
                _reject(settlement.blockers[0])
            capital = settlement.model_dump(mode="json")
        capital_details = capital
        if capital["mode"] == "OPEN_COST_CAP":
            capital_debit = capital["buy_debit"]["debit_fen"]
    if side == "BUY":
        # Keep the final check beside effects: source, target or revision changes
        # inside the caller's writer cannot reuse the earlier admission.
        _require_buy_suspension(work, plan, state, now, buy_suspension_current)
    # Only real ledger writes need a reversal journal. Snapshot after the authority
    # and legacy checks, while the original lots are still locked and intact.
    before = None
    if signal_id is not None and _source_authority_reader is None:
        from trade_plan_monitor.state.trade_reconciliation import journal_before, journal_fill

        before = journal_before(work, cause["id"])
    position = accounting.simulate(
        symbol=symbol,
        identity=identity,
        side=side,
        quantities=quantities,
        expected_revision=command.expected_inventory_revision,
        now=now,
        lot_allocations=lot_allocations,
        plan_version_id=details.id,
        capital_debit_fen=capital_debit,
        capital_details=capital_details,
    )
    if signal_id is not None:
        if exception_candidate is not None:
            from trade_plan_monitor.state.market_exception_models import transition_candidate
            consumed, event = transition_candidate(
                exception_candidate, to_state="CONSUMED", command_id="simulation-" + identity,
                expected_revision=exception_row["revision"], now=now,
                reason="Whole simulated trade " + identity)
            ExceptionRepository(work.daily).transition(
                consumed, event, expected_revision=exception_row["revision"])
        work.daily.save(
            cause["id"],
            kind="SIGNAL",
            symbol=symbol,
            lineage=cause["lineage"],
            expected_revision=cause["revision"],
            payload={
                **checked,
                "state": "SIMULATED",
                "simulated_qty": quantity,
                "executable_qty": 0,
                "blockers": [],
            },
        )
    inventory = accounting.snapshot(symbol, now.date())
    remaining_lots = accounting.lots(symbol, now.date()) if risks else ()
    locks_plan_buy = False
    for risk in risks:
        if (
            risk["status"] == "CONFIRMED"
            and risk_fulfilled(risk, inventory, remaining_lots)
        ):
            if (locks_after_risk_exit(plan) and cause["kind"] == "RISK"
                    and risk["risk_id"] == cause["id"]):
                locks_plan_buy = True
            current = work.daily.get(risk["risk_id"])
            work.daily.save(
                current["id"],
                kind="RISK",
                symbol=symbol,
                lineage=current["lineage"],
                expected_revision=current["revision"],
                payload={
                    **current["payload"],
                    "status": "FULFILLED",
                    "fulfilled_at": now.isoformat(),
                    "cause_cutover_date": str(now.date()),
                    "cause_cutover_at": now.isoformat(),
                    "consumed_evidence_ids": sorted(
                        set(risk.get("consumed_evidence_ids", ())) | set(risk["evidence_ids"])
                    ),
                },
            )
    result = SimulationReceipt(
        simulation_id=identity,
        side=side,
        quantity=quantity,
        price_fen=price_fen,
        simulated_at=now,
        inventory_revision=position["revision"],
        inventory=DailyInventoryView.model_validate(inventory),
        signal_id=signal_id,
        lot_allocations=tuple(RiskLotAllocation.model_validate(a) for a in lot_allocations or ()),
    )
    recorded_allocations = lot_allocations
    if side == "SELL" and recorded_allocations is None and any(
            getattr(branch, "route_stop", None) is not None for branch in plan.risk_branches):
        from trade_plan_monitor.state.entry_route_fills import sold_lot_allocations

        recorded_allocations = sold_lot_allocations(lots, position["payload"]["batches"])
        if sum(item["quantity"] for item in recorded_allocations) != quantity:
            raise ValueError("RISK_LOT_ALLOCATION_CHANGED")
    work.daily.save(
        identity,
        kind="SIMULATION",
        symbol=symbol,
        lineage=details.plan_id,
        expected_revision=0,
        payload={
            "simulation_version": SIMULATION_VERSION,
            "simulation_id": identity,
            "plan_version_id": details.id,
            "cause_id": cause["id"],
            "cause_revision": cause["revision"],
            "side": side,
            "quantity": quantity,
            "price_fen": price_fen,
            "simulated_at": now.isoformat(),
            "inventory_revision": position["revision"],
            "inventory": inventory,
            "signal_id": signal_id,
            **({"locks_plan_buy": True} if locks_plan_buy else {}),
            **({"lot_allocations": recorded_allocations} if recorded_allocations else {}),
        },
    )
    if before is not None:
        journal_fill(work, identity, before, now)
    return result
