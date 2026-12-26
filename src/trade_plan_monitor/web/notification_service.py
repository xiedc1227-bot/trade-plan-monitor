"""Explicitly confirmed target operations. Public views never return secret material."""

import asyncio
import json
from functools import partial
from uuid import UUID

from trade_plan_monitor.notifications.external_admission import (
    AdmissionBlocked,
    ExternalAdmission,
    matches,
)
from trade_plan_monitor.notifications.external_models import Delivery, Target
from trade_plan_monitor.notifications.external_render import NOTICE
from trade_plan_monitor.notifications.external_worker import ExternalWorker
from trade_plan_monitor.notifications.target_secrets import resolve_destination
from trade_plan_monitor.state.external_delivery_repository import ExternalConflict, ExternalNotFound
from trade_plan_monitor.state.repositories import (
    IdempotencyInProgressError,
    IdempotencyKeyReuseError,
    IdempotencyRepository,
)
from trade_plan_monitor.state.research_repository import content_hash

_RETRYABLE = frozenset({"UNKNOWN", "FAILED"})


def _identity(item) -> dict:
    return {
        "channel": item.channel,
        "alias": item.alias,
        "destinationId": item.destination_id,
        "destinationRevision": item.destination_revision,
    }


def _target_view(target: Target, destination) -> dict:
    return {
        **_identity(target),
        "targetId": target.target_id,
        "revision": target.revision,
        "enabled": target.enabled,
        "categories": list(target.categories),
        "symbols": list(target.symbols),
        "available": destination is not None and matches(target, destination),
    }


def _confirm(item, command: dict) -> None:
    if (
        command["confirmed"] is not True
        or item.revision != command["expectedRevision"]
        or item.destination_id != command["destinationId"]
        or item.destination_revision != command["destinationRevision"]
    ):
        raise ExternalConflict


def _digest(action: str, identifier: str | None, command: dict) -> str:
    return content_hash({"notification": action, "id": identifier, "command": command})


class NotificationService:
    def __init__(self, gate: ExternalAdmission, *, transport=None):
        self.gate = gate
        self.store = gate.store
        self.worker = ExternalWorker(gate, transport=transport)

    def targets(self) -> dict:
        config = self.gate.configuration()
        destinations = {
            alias: resolved
            for alias in sorted(config.destinations)
            if (resolved := resolve_destination(config, alias)) is not None
        }
        return {
            "externalEnabled": config.external_enabled,
            "destinations": [_identity(item) for item in destinations.values()],
            "items": [_target_view(t, destinations.get(t.alias)) for t in self.store.targets()],
        }

    def save(self, target_id: str | None, command: dict, key: str) -> dict:
        digest = _digest("save", target_id, command)
        replay = self.store.replay(key, digest)
        config = self.gate.configuration()
        destination = resolve_destination(config, command["alias"])
        if replay is not None:
            return _target_view(replay, destination)
        generation = self.gate.owner()
        # Disabling a saved target must remain possible after credential removal.
        old = self.store.target(target_id) if target_id else None
        disable = old and not command["enabled"] and _identity(old).items() <= command.items()
        binding = old if disable else destination
        if binding is None or not _identity(binding).items() <= command.items():
            raise ExternalConflict

        def guard():
            self.gate.owner(generation)
            current = self.gate.configuration()
            if not disable and (
                resolve_destination(current, command["alias"]) != destination
                or current.external_enabled != config.external_enabled
            ):
                raise ExternalConflict

        saved = self.store.save(
            target_id=target_id,
            expected_revision=command.get("expectedRevision"),
            channel=binding.channel,
            alias=binding.alias,
            enabled=command["enabled"],
            categories=tuple(command["categories"]),
            symbols=tuple(command["symbols"]),
            destination_id=binding.destination_id,
            destination_revision=binding.destination_revision,
            credential_ref=binding.credential_ref,
            active=config.external_enabled and command["enabled"],
            key=key,
            request_hash=digest,
            now=self.gate.clock(),
            guard=guard,
        )
        return _target_view(saved, destination)

    def _generation(self) -> UUID | str:
        """The current owner for a read model, or the reason there is none."""
        try:
            return self.gate.owner()
        except AdmissionBlocked as error:
            # Without an expected value, only an absent generation is reported here.
            return error.reason if error.reason == "STOPPING" else "GENERATION_UNAVAILABLE"

    def _retry_block(
        self, item: Delivery, target: Target, dest, config, generation: UUID | str | None
    ) -> str | None:
        """Why a retryable receipt cannot be retried now. ``None`` if it can.

        The delivery's own status and reason stay the receipt. This is reported
        separately, and the POST still rechecks every condition independently.
        Terminal event facts come first, then configuration, then the process
        owner and native permission. Nothing here writes or sends.
        """
        if item.status not in _RETRYABLE:
            return None
        event, now, invalid = self.gate.standing(item)
        if invalid:
            return invalid
        if not config.external_enabled:
            return "EXTERNAL_DISABLED"
        if not target.enabled or not target.active:
            return "TARGET_DISABLED"
        if target.revision != item.target_revision:
            return "TARGET_CHANGED"
        if dest is None:
            return "DESTINATION_UNAVAILABLE"
        if not matches(target, dest) or not matches(item, dest):
            return "DESTINATION_CHANGED"
        if generation is None:
            generation = self._generation()
        if isinstance(generation, str):
            return generation
        return self.gate.permission(target, event, now, generation)

    def _view(self, item: Delivery, config, generation: UUID | str | None = None) -> dict:
        target = self.store.target(item.target_id)
        dest = resolve_destination(config, target.alias)
        blocked = self._retry_block(item, target, dest, config, generation)
        retry = item.status in _RETRYABLE and blocked is None
        return {
            **_identity(item),
            "deliveryId": item.delivery_id,
            "eventId": item.event_id,
            "targetId": item.target_id,
            "revision": item.revision,
            "targetRevision": item.target_revision,
            "status": item.status,
            "reasonCode": item.reason,
            "canRetry": retry,
            "retryBlockReason": blocked,
            "attempts": [
                {
                    "number": a.number,
                    "startedAt": a.started_at.isoformat(),
                    "status": a.status,
                    "reasonCode": a.reason,
                }
                for a in self.store.attempts(item.delivery_id)
                if a.number <= item.attempts
            ],
        }

    def deliveries(self, event_id: str) -> dict:
        config = self.gate.configuration()
        rows = self.store.deliveries(event_id)
        # One owner read per page. It is not a query, but must be one consistent view.
        generation = self._generation() if any(r.status in _RETRYABLE for r in rows) else None
        return {
            "externalEnabled": config.external_enabled,
            "items": [self._view(row, config, generation) for row in rows],
        }

    def retry(self, delivery_id: str, command: dict, key: str) -> dict:
        digest = _digest("retry", delivery_id, command)
        replay = self.store.replay(key, digest)
        config = self.gate.configuration()
        if replay is not None:
            return self._view(replay, config)
        delivery = self.store.delivery(delivery_id)
        _confirm(delivery, command)
        generation = self.gate.owner()
        queued = self.store.retry(
            delivery,
            self.gate.clock(),
            key=key,
            request_hash=digest,
            guard=lambda: self.gate.check(delivery, generation),
        )
        return self._view(queued, config)

    def _test_claim(self, key, digest, target_id, command, generation):
        try:
            with self.store.sessions.begin() as session:
                repo = IdempotencyRepository(session, clock=self.gate.clock)
                record = repo.claim(key, digest)
                if record.status == "COMPLETED":
                    result = json.loads(record.response_json)
                    if result["status"] == "SUPPRESSED":
                        raise ExternalConflict
                    return result
                self._test_recipient(target_id, command, generation)
        except IdempotencyKeyReuseError:
            raise ExternalConflict from None
        except IdempotencyInProgressError:
            # A concurrent or interrupted test has no safe automatic resend.
            return {"status": "UNKNOWN", "reasonCode": "INTERRUPTED"}
        return None

    def _test_recipient(self, target_id, command, generation):
        target = self.store.target(target_id)
        _confirm(target, command)
        return self.gate.recipient(target, generation)

    def _test_admit(self, target_id, command, generation, destination) -> None:
        """Last admission after login, before DATA. Holds no writer, only denies."""
        try:
            if self._test_recipient(target_id, command, generation) != destination:
                raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True)
            self.gate.owner(generation)
        except AdmissionBlocked:
            raise
        except ExternalConflict, ExternalNotFound:
            raise AdmissionBlocked("DESTINATION_CHANGED", terminal=True) from None
        except Exception:
            raise AdmissionBlocked("ADMISSION_UNAVAILABLE") from None

    def _test_finish(self, key, digest, result):
        with self.store.sessions.begin() as session:
            repo = IdempotencyRepository(session, clock=self.gate.clock)
            repo.complete(key, digest, response_code=200, response=result)

    async def test_target(self, target_id: str, command: dict, key: str) -> dict:
        digest = _digest("test", target_id, command)
        generation = self.gate.owner()
        replay = await asyncio.to_thread(
            self._test_claim, key, digest, target_id, command, generation
        )
        if replay is not None:
            return replay
        try:
            dest = await asyncio.to_thread(self._test_recipient, target_id, command, generation)
            self.gate.owner(generation)
            admit = partial(self._test_admit, target_id, command, generation, dest)
            message = f"外部通知测试 · 合成消息\n{NOTICE}"
            response = await self.worker.transmit(dest, message, admit)
        except AdmissionBlocked, ExternalConflict:
            # Both denial points precede any submission, so this is never UNKNOWN.
            await asyncio.to_thread(
                self._test_finish,
                key,
                digest,
                {"status": "SUPPRESSED", "reasonCode": "DESTINATION_CHANGED"},
            )
            raise
        result = {
            "status": "FAILED" if response.status == "RETRY_WAIT" else response.status,
            "reasonCode": response.reason_code,
        }
        await asyncio.to_thread(self._test_finish, key, digest, result)
        return result
