"""Fresh, fail-closed authority for each independent external delivery."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.daily_models import DailyAlertEvent
from trade_plan_monitor.notifications.external_models import Delivery, Target
from trade_plan_monitor.notifications.external_render import external_category
from trade_plan_monitor.notifications.target_secrets import ResolvedDestination, resolve_destination
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.external_delivery_repository import ExternalStore
from trade_plan_monitor.state.models import (
    ActivePlan,
    AlertDeliveryEligibility,
    PlanActivationState,
)


class AdmissionBlocked(Exception):
    """A known invalidation is terminal. Missing proof can be rechecked later."""

    def __init__(self, reason: str, *, terminal: bool = False):
        self.reason = reason
        self.status = "SUPPRESSED" if terminal else "HOLD"
        super().__init__(reason)


def matches(target: Target | Delivery, destination: ResolvedDestination) -> bool:
    return (
        target.channel == destination.channel
        and target.alias == destination.alias
        and target.destination_id == destination.destination_id
        and target.destination_revision == destination.destination_revision
    )


class ExternalAdmission:
    def __init__(
        self,
        store: ExternalStore,
        *,
        configuration: Callable[[], NotificationConfiguration],
        generation: Callable[[], UUID | None],
        admission: Callable[[DailyAlertEvent, datetime], bool],
        clock: Callable[[], datetime],
    ):
        self.store = store
        self.configuration = configuration
        self.generation = generation
        self._native = admission
        self.clock = clock
        self.stopping = False

    def owner(self, expected: UUID | None = None) -> UUID:
        if self.stopping:
            raise AdmissionBlocked("STOPPING")
        current = self.generation()
        if not isinstance(current, UUID) or (expected is not None and current != expected):
            raise AdmissionBlocked("GENERATION_CHANGED")
        return current

    def recipient(self, target: Target, generation: UUID) -> ResolvedDestination:
        self.owner(generation)
        config = self.configuration()
        if not config.external_enabled:
            raise AdmissionBlocked("EXTERNAL_DISABLED", terminal=True)
        if not target.enabled or not target.active:
            raise AdmissionBlocked("TARGET_DISABLED", terminal=True)
        resolved = resolve_destination(config, target.alias)
        if resolved is None:
            raise AdmissionBlocked("DESTINATION_UNAVAILABLE")
        if not matches(target, resolved):
            raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
        return resolved

    def _invalidated(self, event: DailyAlertEvent, now: datetime) -> str | None:
        # These facts can only deny a send. Only the production callback can allow it.
        if event.acknowledged_at is not None:
            return "ACKNOWLEDGED"
        if now >= event.evaluated_at + timedelta(minutes=5):
            return "EXPIRED"
        with self.store.sessions() as session:
            active = session.get(ActivePlan, event.symbol)
            if active and (
                active.plan_version_id != event.plan_version_id
                or active.revision != event.activation_revision
            ):
                return "REPLACED"
            state = session.get(PlanActivationState, event.symbol)
            if state and state.revision >= event.activation_revision and not state.plan_version_id:
                return "REVOKED"
            receipt = session.get(AlertDeliveryEligibility, str(event.event_id))
            if receipt and receipt.status == "SUPPRESS":
                return "REVOKED"
            record = session.get(DailyRecord, event.cause_id)
            if record and record.symbol == event.symbol:
                payload = json.loads(record.payload_json)
                status = payload.get("state", payload.get("status"))
                if status in {"EXPIRED", "REVOKED", "INVALIDATED", "SIMULATED", "CANCELLED"}:
                    return "EXPIRED" if status == "EXPIRED" else "REVOKED"
        return None

    def check(
        self, delivery: Delivery, generation: UUID
    ) -> tuple[ResolvedDestination, DailyAlertEvent]:
        try:
            self.owner(generation)
            target = self.store.target(delivery.target_id)
            if (
                target.revision != delivery.target_revision
                or target.destination_id != delivery.destination_id
                or target.destination_revision != delivery.destination_revision
                or target.alias != delivery.alias
                or target.channel != delivery.channel
            ):
                raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
            event = self.store.event(delivery.event_id)
            if type(event) is not DailyAlertEvent or str(event.event_id) != delivery.event_id:
                raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
            if external_category(event) not in target.categories or (
                target.symbols and event.symbol not in target.symbols
            ):
                raise AdmissionBlocked("SUBSCRIPTION_CHANGED", terminal=True)
            now = self.clock()
            invalid = self._invalidated(event, now)
            if invalid:
                raise AdmissionBlocked(invalid, terminal=True)
            if self._native(event, now) is not True:
                raise AdmissionBlocked("ADMISSION_DENIED")
            # Resolve again after native checks and use this immutable snapshot for I/O.
            return self.recipient(target, generation), event
        except AdmissionBlocked:
            raise
        except Exception:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE") from None
