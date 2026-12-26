"""Independent per-target delivery with durable send boundaries and bounded fan-out."""

import asyncio
import logging
from collections.abc import Callable
from functools import partial
from uuid import UUID

from trade_plan_monitor.notifications.external_admission import (
    AdmissionBlocked,
    ExternalAdmission,
    matches,
)
from trade_plan_monitor.notifications.external_models import Delivery, Target
from trade_plan_monitor.notifications.external_render import render_external
from trade_plan_monitor.notifications.target_secrets import ResolvedDestination, resolve_destination
from trade_plan_monitor.notifications.transports import registry
from trade_plan_monitor.state.external_delivery_repository import ExternalConflict, ExternalNotFound

_LOG = logging.getLogger(__name__)


class ExternalWorker:
    """One owner per monitor. A slow network call only occupies its own target."""

    def __init__(self, gate: ExternalAdmission, *, transport=None, timeout: float = 15):
        self.gate = gate
        self.store = gate.store
        self._send = transport or registry.send
        self._timeout = timeout
        self._runner: asyncio.Task | None = None
        self._active: dict[str, asyncio.Task] = {}
        self._sending: set[asyncio.Task] = set()
        self._closing_interval = False
        # Targets whose individual close did not commit, keyed to the revision that
        # must be closed. Until it does, the old cursor and pending work must never be
        # scanned or reopened. Mirrored durably by ``store.request_close`` so that a
        # crash before ``stop`` cannot forget it. A later revision is a new epoch.
        self._closing: dict[str, int] = {}
        self._intents_loaded = False
        # SQLite has one writer. A guard also needs a separate native reader.
        # Queue only local transitions here, never the independent network calls.
        self._writes = asyncio.Lock()
        self._recovered = False
        self._wake = asyncio.Event()

    def wake(self) -> None:
        self._wake.set()

    async def transmit(
        self,
        destination: ResolvedDestination,
        message: str,
        admit: Callable[[], None] | None = None,
    ) -> registry.TransportResult:
        """``admit`` reaches only the built-in transports. Custom senders keep two arguments.

        ``AdmissionBlocked`` from ``admit`` means nothing was submitted and is re-raised.
        """
        try:
            async with asyncio.timeout(self._timeout):
                if admit is not None and self._send is registry.send:
                    return await registry.send(destination, message, admit=admit)
                return await self._send(destination, message)
        except AdmissionBlocked:
            raise
        except TimeoutError:
            return registry.TransportResult("UNKNOWN", "TIMEOUT")
        except Exception:
            # Exception text can contain addresses, credentials or provider bodies.
            return registry.TransportResult("UNKNOWN", "TRANSPORT_ERROR")

    def _sync(self, target: Target, config, now) -> None:
        destination = resolve_destination(config, target.alias) if config.external_enabled else None
        if (
            not config.external_enabled
            or not target.enabled
            or target.alias not in config.destinations
            or (destination and target.channel != destination.channel)
        ):
            if target.active:
                self._closing[target.target_id] = target.revision
                try:
                    # Its own commit, before the close. Survives a failed close and a crash.
                    self.store.request_close(target, now)
                except Exception:
                    # The in-memory record still blocks this process. Close anyway.
                    _LOG.warning("External target close intent not recorded")
                self.store.reconcile(target, now, active=False)
            self._closing.pop(target.target_id, None)
            return
        if destination is None:
            # No identity proof. Leave the cursor and pending attempts intact.
            return
        if (
            not target.active
            or not matches(target, destination)
            or (target.credential_ref != destination.credential_ref)
        ):
            target = self.store.reconcile(
                target,
                now,
                active=True,
                destination_id=destination.destination_id,
                destination_revision=destination.destination_revision,
                credential_ref=destination.credential_ref,
            )
        self.store.scan(target, now)

    def _close_interval(self) -> None:
        # No dispatch, lease recovery or cursor scan during this cleanup.
        for target in self.store.targets():
            if target.active:
                self.store.reconcile(target, self.gate.clock(), active=False)
        self._closing_interval = False

    def _restore_closing(self) -> None:
        """Take back durable unfinished closes once per worker, before any scan."""
        if self._intents_loaded:
            return
        for target_id, revision in self.store.pending_closes().items():
            self._closing.setdefault(target_id, revision)
        self._intents_loaded = True

    def _close_pending(self) -> None:
        """Finish closes that failed earlier, one target at a time.

        Only the recorded revision is closed, and only while it is still active. A
        completed close or a later edit has already advanced the revision, and that
        newer target must not be closed by a stale intent. A later reactivation goes
        through ``save``, which suppresses unsent work and rebuilds the cursor at the
        highest event sequence, so nothing queued before or during the close interval
        can be delivered.
        """
        for target_id, revision in tuple(self._closing.items()):
            try:
                target = self.store.target(target_id)
                if target.active and target.revision == revision:
                    self.store.reconcile(target, self.gate.clock(), active=False)
                self._closing.pop(target_id, None)
            except ExternalNotFound:
                self._closing.pop(target_id, None)
            except Exception:
                # Keep it pending. Other targets proceed independently.
                _LOG.warning("External target close deferred")

    def prepare(self) -> list[Delivery]:
        config = self.gate.configuration()
        if not config.external_enabled:
            self._closing_interval = True
        self.gate.owner()
        now = self.gate.clock()
        self.store.recover(now, startup=not self._recovered)
        self._recovered = True
        # A close that failed in an earlier process is unfinished here too. If it
        # cannot be read, fail closed: nothing below may scan or dispatch.
        self._restore_closing()
        if self._closing_interval:
            # A transient writer failure cannot silently reopen the old cursor.
            # Retry the unfinished close before considering any later re-enable.
            self._close_interval()
            if not config.external_enabled:
                return []
        # Unfinished per-target closes come before any scan or re-enable.
        self._close_pending()
        for target in self.store.targets():
            if target.target_id in self._closing:
                continue
            try:
                self.gate.owner()
                self._sync(target, config, now)
            except ExternalConflict, ExternalNotFound:
                continue
            except AdmissionBlocked:
                break
            except Exception:
                _LOG.warning("External target scan deferred")
        # Work bound to a target whose close is unfinished must not be dispatched.
        return [d for d in self.store.due(now) if d.target_id not in self._closing]

    def _claim(self, delivery: Delivery, generation: UUID) -> Delivery:
        return self.store.claim(
            delivery, self.gate.clock(), guard=lambda: self.gate.check(delivery, generation)
        )

    def _mark(self, delivery: Delivery, generation: UUID) -> Delivery:
        return self.store.start(
            delivery, self.gate.clock(), guard=lambda: self.gate.check(delivery, generation)
        )

    def _commence(self, delivery: Delivery, generation: UUID, event) -> Delivery:
        return self.store.commence(
            delivery,
            self.gate.clock(),
            guard=lambda session: self.gate.confirm(session, delivery, generation, event),
        )

    async def dispatch(self, delivery: Delivery) -> None:
        """Recheck after lease acquisition, again last, then commit the send start."""
        marked = False
        try:
            try:
                generation = self.gate.owner()
                async with self._writes:
                    delivery = await asyncio.to_thread(self._claim, delivery, generation)
                    delivery = await asyncio.to_thread(self._mark, delivery, generation)
                marked = True
                destination, event = await asyncio.to_thread(self.gate.check, delivery, generation)
                message = render_external(event)
                self.gate.owner(generation)
                # The final joint admission and the send-start commit are one short
                # writer transaction. Nothing below it awaits anything but transport.
                async with self._writes:
                    delivery = await asyncio.to_thread(
                        self._commence, delivery, generation, event
                    )
            except AdmissionBlocked as blocked:
                release = self.store.abort_unsent if marked else self.store.defer
                async with self._writes:
                    await asyncio.to_thread(
                        release, delivery, self.gate.clock(), blocked.status, blocked.reason
                    )
                return
            task = asyncio.current_task()
            self._sending.add(task)
            # Bound to the committed send-start snapshot and its original recipient.
            admit = partial(self.gate.deliverable, delivery, generation, event, destination)
            try:
                result = await self.transmit(destination, message, admit)
            except AdmissionBlocked as blocked:
                # Denied after connection setup, before any content was submitted.
                async with self._writes:
                    await asyncio.to_thread(
                        self.store.abort_unsent,
                        delivery,
                        self.gate.clock(),
                        blocked.status,
                        blocked.reason,
                    )
                return
            finally:
                self._sending.discard(task)
            async with self._writes:
                await asyncio.to_thread(
                    self.store.finish,
                    delivery,
                    self.gate.clock(),
                    result.status,
                    result.reason_code,
                )
        except ExternalConflict, ExternalNotFound:
            # A concurrent edit, recovery or another claimant won the revision.
            return
        except Exception as error:
            # Keep the marker on persistence failure. Recovery must assume uncertainty.
            _LOG.warning("External delivery deferred pending recovery (%s)", type(error).__name__)

    async def schedule(self) -> None:
        async with self._writes:
            due = await asyncio.to_thread(self.prepare)
        for delivery in due:
            if self.gate.stopping or len(self._active) >= 16:
                break
            if delivery.target_id not in self._active:
                task = asyncio.create_task(self.dispatch(delivery), name="external-delivery")
                self._active[delivery.target_id] = task
                task.add_done_callback(
                    lambda _, key=delivery.target_id: self._active.pop(key, None)
                )

    async def _run(self) -> None:
        while not self.gate.stopping:
            self._wake.clear()
            try:
                await self.schedule()
            except AdmissionBlocked:
                pass
            except Exception:
                _LOG.warning("External delivery scan unavailable")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=2)
            except TimeoutError:
                pass

    async def start(self) -> None:
        # Even a disabled restart closes the previous subscription interval.
        try:
            if not (await asyncio.to_thread(self.gate.configuration)).external_enabled:
                await asyncio.to_thread(self.prepare)
                return
        except AdmissionBlocked:
            pass
        except Exception:
            _LOG.warning("External delivery startup deferred")
        self._runner = asyncio.create_task(self._run(), name="external-notifications")

    async def stop(self) -> None:
        owned = self.gate.generation() is not None
        self.gate.stopping = True
        self.wake()
        if self._runner:
            await self._runner
        if self._active:
            # Drain local transitions so definitely unsent claims can be released.
            # Only interrupted network calls need UNKNOWN on recovery.
            tasks = tuple(self._active.values())
            for task in self._sending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        if owned:
            # A target close that failed during a scan must commit before exit,
            # even though the global switch stays on. Durable intents from an earlier
            # process are included, even if this worker never scanned.
            try:
                await asyncio.to_thread(self._restore_closing)
            except Exception:
                _LOG.warning("External target close intents unavailable at shutdown")
            if self._closing:
                await asyncio.to_thread(self._close_pending)
                if self._closing:
                    _LOG.warning(
                        "External target shutdown close incomplete. Check before enabling."
                    )
            try:
                if (
                    self._closing_interval
                    or not (await asyncio.to_thread(self.gate.configuration)).external_enabled
                ):
                    await asyncio.to_thread(self._close_interval)
            except Exception:
                _LOG.warning("External subscription shutdown incomplete. Check before enabling.")
