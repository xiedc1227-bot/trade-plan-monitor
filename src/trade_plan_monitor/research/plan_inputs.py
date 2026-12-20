"""Bind a proposal to the current simulated ledger and activation in one local transaction."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel
from sqlalchemy.orm import Session

from trade_plan_monitor.domain.daily_plan_models import PositiveWholeQty, WholeQty
from trade_plan_monitor.domain.unified_plan_models import first_tactical_quantity
from trade_plan_monitor.market_data.daily_data import DailySeries
from trade_plan_monitor.research.report_store import ConfirmationRequired
from trade_plan_monitor.state.daily_accounting import DailyAccounting
from trade_plan_monitor.state.daily_repository import DailyRepository
from trade_plan_monitor.state.daily_state_models import DailyInventoryView
from trade_plan_monitor.state.entry_route_attempts import first_tactical_fill, version_entry_history
from trade_plan_monitor.state.events import MonitorEventLog
from trade_plan_monitor.state.repositories import PlanRepository, RepositoryError

_Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]
_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_Nonnegative = Annotated[int, Field(ge=0, le=9_007_199_254_740_991)]


class PlanInputCommand(BaseModel):
    """The symbol comes from the report. No client-supplied activation or sellability."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        hide_input_in_errors=True,
        alias_generator=to_camel,
        serialize_by_alias=True,
    )

    report_id: _Identifier
    report_hash: _Digest
    provider_id: _Identifier
    model_binding_hash: _Digest
    as_of_trade_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    position_source: Literal["REGISTERED", "MANUAL"]
    inventory_revision: _Nonnegative | None
    current_qty: WholeQty
    core_qty: WholeQty | None = None
    tactical_qty: WholeQty | None = None
    max_qty: Annotated[PositiveWholeQty, Field(le=999_999_999)]
    cost_fen: _Nonnegative | None = None
    template_version: Literal["cn-daily-plan-v1"]

    @property
    def resolved_core(self) -> int:
        if self.core_qty is not None:
            return self.core_qty
        # Only an unregistered position can omit its split.
        return min(self.current_qty, max(100, self.max_qty // 300 * 100))

    @model_validator(mode="after")
    def check_position(self) -> Self:
        date.fromisoformat(self.as_of_trade_date)
        if self.position_source == "REGISTERED":
            if self.inventory_revision is None or self.core_qty is None:
                raise ValueError(
                    "Registered holdings require the ledger revision and core quantity"
                )
        elif self.inventory_revision is not None:
            raise ValueError("Manual holdings cannot claim a ledger revision")
        if not self.resolved_core <= self.current_qty <= self.max_qty:
            raise ValueError("Holding quantities do not fit the cap")
        if (
            self.tactical_qty is not None
            and self.resolved_core + self.tactical_qty != self.current_qty
        ):
            raise ValueError("Core plus tactical must equal current holdings")
        return self


def _read_only_id() -> str:
    raise RuntimeError("Proposal inputs cannot create plan records")


def _now() -> datetime:
    return datetime.now(UTC)


def ordinary_state(
    session: Session, position: dict, series: DailySeries, *, clock: Callable[[], datetime] = _now
) -> dict:
    """Bind an A1 fill to its signal, simulation and active version, never quantity alone."""
    bars = series.bars
    # Do not infer exchange limits from a board percentage. Reject any down-close,
    # new intraday low or breakout, even when no provider limit is available.
    eligible = (
        len(bars) >= 21
        and bars[-1].close >= bars[-2].close
        and bars[-1].low >= bars[-2].low
        and bars[-1].high <= max(bar.high for bar in bars[-21:-1])
    )
    signals, fills, exited = version_entry_history(
        DailyRepository(session, clock=clock, id_factory=None),
        series.symbol,
        position["activePlanVersionId"],
    )
    status = "UNKNOWN"
    planned = first_tactical_quantity(position["maxQty"] - position["coreQty"])
    if not signals and not fills and not position["tacticalQty"]:
        status = "NONE"
    elif (
        len(signals) == 1
        and position["positionSource"] == "REGISTERED"
        and position["tacticalQty"] == planned
        and first_tactical_fill(signals, fills, planned)
        and fills[0]["inventory_revision"] == position["inventoryRevision"]
    ):
        status = "COMPLETE"
    return {"firstFill": status, "riskExited": exited, "entryAllowed": eligible}


def freeze_position(
    session: Session,
    symbol: str,
    command: PlanInputCommand,
    *,
    clock: Callable[[], datetime] = _now,
) -> dict:
    """Read the same authorities as simulation-position-inventory and plan-activation-states.

    Call in each fresh transaction and compare all fields to the frozen result. The date
    affects sellability only. Cost is private local rendering data, never a model input.
    """
    plans = PlanRepository(
        session, clock=clock, id_factory=_read_only_id, events=MonitorEventLog(session, clock=clock)
    )
    accounting = DailyAccounting(DailyRepository(session, clock=clock, id_factory=None))
    with session.no_autoflush:
        try:
            active = plans.get_activation_state(symbol)
        except RepositoryError:
            raise ConfirmationRequired("PLAN_ACTIVATION_UNAVAILABLE") from None
        if accounting.legacy_reason(symbol):
            raise ConfirmationRequired("SIMULATION_INVENTORY_UNSUPPORTED")
        raw, reason = accounting.snapshot_with_reason(
            symbol, date.fromisoformat(command.as_of_trade_date)
        )
        snapshot = DailyInventoryView.model_validate(raw)

    core = command.resolved_core
    tactical = command.current_qty - core
    if snapshot.known:
        if (
            command.position_source != "REGISTERED"
            or command.inventory_revision != snapshot.revision
            or command.current_qty != snapshot.total_qty
            or core != snapshot.core_qty
            or tactical != snapshot.tactical_qty
        ):
            raise ConfirmationRequired("SIMULATION_INVENTORY_CHANGED")
    elif command.position_source != "MANUAL":
        raise ConfirmationRequired("SIMULATION_INVENTORY_CHANGED")

    return {
        "positionSource": command.position_source,
        "asOfTradeDate": command.as_of_trade_date,
        "inventoryRevision": snapshot.revision if snapshot.known else None,
        "currentQty": command.current_qty,
        "coreQty": core,
        "tacticalQty": tactical,
        "maxQty": command.max_qty,
        "costFen": command.cost_fen,
        "sellableCore": snapshot.sellable_core,
        "sellableTactical": snapshot.sellable_tactical,
        "inventoryReason": reason,
        "activationRevision": 0 if active is None else active.revision,
        "activePlanVersionId": None if active is None else active.plan_version_id,
    }
