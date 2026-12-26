"""Fresh, fail-closed authority for each independent external delivery."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from trade_plan_monitor.config import NotificationConfiguration
from trade_plan_monitor.notifications.daily_models import DailyAlertEvent
from trade_plan_monitor.notifications.external_models import Delivery, Target
from trade_plan_monitor.notifications.external_render import external_category
from trade_plan_monitor.notifications.target_secrets import ResolvedDestination, resolve_destination
from trade_plan_monitor.state.daily_models import DailyRecord
from trade_plan_monitor.state.external_delivery_repository import (
    ExternalConflict,
    ExternalNotFound,
    ExternalStore,
)
from trade_plan_monitor.state.models import (
    ActivePlan,
    AlertDeliveryEligibility,
    OfficialCloseRuleWithdrawal,
    PlanActivationState,
)
from trade_plan_monitor.state.official_close_revocation import revocation_record_id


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
        # The configuration read above may have overlapped a local UI edit.
        if self.store.target(target.target_id).revision != target.revision:
            raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
        return resolved

    def _invalidated(
        self, event: DailyAlertEvent, now: datetime, session: Session | None = None
    ) -> str | None:
        # These facts can only deny a send. Only the production callback can allow it.
        if event.acknowledged_at is not None:
            return "ACKNOWLEDGED"
        if now >= event.evaluated_at + timedelta(minutes=5):
            return "EXPIRED"
        if session is not None:
            return self._durable_invalidation(session, event)
        with self.store.sessions() as fresh:
            return self._durable_invalidation(fresh, event)

    def _source(self, delivery: Delivery) -> DailyAlertEvent:
        event = self.store.event(delivery.event_id)
        if type(event) is not DailyAlertEvent or str(event.event_id) != delivery.event_id:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
        return event

    @staticmethod
    def _subscribed(target: Target, event: DailyAlertEvent) -> None:
        if external_category(event) not in target.categories or (
            target.symbols and event.symbol not in target.symbols
        ):
            raise AdmissionBlocked("SUBSCRIPTION_CHANGED", terminal=True)

    def _permit(self, event: DailyAlertEvent, now: datetime) -> None:
        approved = self._native(event, now)
        if approved is not True:
            raise AdmissionBlocked("ADMISSION_DENIED")

    def standing(
        self, delivery: Delivery
    ) -> tuple[DailyAlertEvent | None, datetime | None, str | None]:
        """Read-only source event, the instant it was judged and any terminal invalidation.

        The same facts that make ``check`` deny a send: acknowledgement, the five
        minute window and durable revocation or replacement. The event is read
        once, so a view can hand it to ``permission``. This never grants a send.
        Missing or unreadable proof is reported as unavailable.
        """
        try:
            event = self._source(delivery)
            now = self.clock()
            return event, now, self._invalidated(event, now)
        except AdmissionBlocked as error:
            return None, None, error.reason
        except Exception:
            return None, None, "ADMISSION_UNAVAILABLE"

    def permission(
        self, target: Target, event: DailyAlertEvent, now: datetime, generation: UUID
    ) -> str | None:
        """Read-only remainder of ``check`` for views: subscription, owner and native.

        ``event`` and ``now`` come from ``standing`` and ``target`` from the caller,
        so nothing already read is fetched again. The native authority is the same
        pre-send callback ``check`` calls. It only reads committed sources and sends
        nothing. Writes nothing here either. ``None`` is never a send permit: every
        retry command still runs ``check`` itself inside its writer.
        """
        try:
            self.owner(generation)
            self._subscribed(target, event)
            self._permit(event, now)
            self.owner(generation)
            return None
        except AdmissionBlocked as error:
            return error.reason
        except Exception:
            return "ADMISSION_UNAVAILABLE"

    @staticmethod
    def _durable_invalidation(session: Session, event: DailyAlertEvent) -> str | None:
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
        if receipt and receipt.status != "ELIGIBLE":
            raise AdmissionBlocked("ADMISSION_DENIED")
        record = session.get(DailyRecord, event.cause_id)
        rule_id = event.rule_id
        if record and record.symbol == event.symbol:
            payload = json.loads(record.payload_json)
            rule_id = rule_id or payload.get("rule_id")
            status = payload.get("state", payload.get("status"))
            if status in {"EXPIRED", "REVOKED", "INVALIDATED", "SIMULATED", "CANCELLED"}:
                return "EXPIRED" if status == "EXPIRED" else "REVOKED"
        if (
            event.signal_type == "BUY"
            and rule_id
            and session.get(
                OfficialCloseRuleWithdrawal,
                revocation_record_id(event.plan_version_id, rule_id),
            )
        ):
            return "REVOKED"
        return None

    def _check_lease(self, delivery: Delivery, event: DailyAlertEvent) -> None:
        # The native read may have waited for another writer. Cursor movement is
        # harmless, but edits, acknowledgement or ownership changes invalidate it.
        if self.store.delivery(delivery.delivery_id) != delivery:
            raise AdmissionBlocked("LEASE_EXPIRED")
        current = self.store.event(delivery.event_id)
        if current is None:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
        now = self.clock()
        invalid = self._invalidated(current, now)
        if invalid:
            raise AdmissionBlocked(invalid, terminal=True)
        if event != current or not delivery.lease_until or now >= delivery.lease_until:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE")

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
            event = self._source(delivery)
            self._subscribed(target, event)
            now = self.clock()
            invalid = self._invalidated(event, now)
            if invalid:
                raise AdmissionBlocked(invalid, terminal=True)
            destination = self.recipient(target, generation)
            if delivery.started_at is not None:
                self._check_lease(delivery, event)
            # The native authority is read last. A source evaluation committed while
            # the configuration or lease was read is therefore still observed here.
            # Durable changes during this call are caught by ``confirm``.
            self._permit(event, now)
            return destination, event
        except AdmissionBlocked:
            raise
        except Exception:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE") from None

    def confirm(
        self,
        session: Session,
        delivery: Delivery,
        generation: UUID,
        event: DailyAlertEvent,
    ) -> None:
        """Final joint admission inside the send-start writer transaction.

        ``session`` holds the SQLite writer, so revocations, acknowledgements, target
        edits and lease recovery either committed before this snapshot and deny the
        send, or are ordered after the durable start boundary. The native authority's
        optional ``in_session`` entry rereads the full source through this session.
        It opens no other writer. The plain native and configuration callbacks already
        ran outside the writer, so a re-entrant writer in them cannot deadlock here.
        """
        try:
            self.owner(generation)
            if not self.store.bound(session, delivery):
                raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
            current = self.store.read_event(session, delivery.event_id)
            if type(current) is not DailyAlertEvent:
                raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
            now = self.clock()
            invalid = self._invalidated(current, now, session)
            if invalid:
                raise AdmissionBlocked(invalid, terminal=True)
            if current != event or not delivery.lease_until or now >= delivery.lease_until:
                raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
            # A source evaluation committed after the last native read but before this
            # writer is otherwise invisible. A native authority that can decide from
            # this very snapshot does so here, ordered with every other writer.
            in_session = getattr(self._native, "in_session", None)
            if in_session is not None and in_session(session, current, now) is not True:
                raise AdmissionBlocked("ADMISSION_DENIED")
            self.owner(generation)
        except AdmissionBlocked:
            raise
        except Exception:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE") from None

    def deliverable(
        self,
        delivery: Delivery,
        generation: UUID,
        event: DailyAlertEvent,
        destination: ResolvedDestination,
    ) -> None:
        """Last admission once a transport session is set up, before any content leaves.

        A slow handshake or login can outlive an acknowledgement, a target edit,
        disabling external delivery or an owner change. ``delivery`` is the snapshot
        committed by ``commence`` and ``destination`` the recipient it was bound to.
        A denial here means the message was definitely never submitted.

        The same boundary as the send start: first the full ordinary admission,
        including the plain native callback and configuration, outside any writer.
        Then one short writer transaction confirms this very lease and revision and
        runs ``confirm`` on that snapshot. No network I/O happens while it is held.
        """
        try:
            resolved, current = self.check(delivery, generation)
            if (
                not matches(delivery, resolved)
                or not matches(delivery, destination)
                or resolved.credential_ref != destination.credential_ref
            ):
                raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
            if current != event:
                raise AdmissionBlocked("ADMISSION_UNAVAILABLE")
            self.store.admit(
                delivery,
                guard=lambda session: self.confirm(session, delivery, generation, event),
            )
        except AdmissionBlocked:
            raise
        except (ExternalConflict, ExternalNotFound):
            # Recovered, edited or otherwise no longer this lease's revision.
            raise AdmissionBlocked("LEASE_EXPIRED") from None
        except Exception:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE") from None
