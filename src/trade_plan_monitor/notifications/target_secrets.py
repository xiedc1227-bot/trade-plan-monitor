"""Resolve a single immutable delivery address without storing it in SQLite."""

import hashlib
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from trade_plan_monitor.config import NotificationConfiguration, NotificationDestination
from trade_plan_monitor.notifications.channels import WebhookConfig

_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
_MAILBOX = re.compile(r"[A-Za-z0-9_+.-]{1,64}@[A-Za-z0-9.-]{1,253}")


@dataclass(frozen=True, slots=True)
class ResolvedDestination:
    """Private, single-dispatch snapshot. Never serialize this object to the API."""

    alias: str
    channel: str
    destination_id: str
    destination_revision: int
    credential_ref: str = field(repr=False)
    credentials: Mapping[str, str] = field(repr=False, compare=False)


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    """Reject ambiguous credentials or provider acknowledgements."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("ambiguous JSON object")
    return values


def _address_scope(settings: NotificationDestination, fields: dict) -> tuple[str, ...] | None:
    """Validate the channel-specific keys and bind the effective recipient, not the alias."""
    channel = settings.channel
    for key in ("chat_id", "webhook_id"):
        if type(fields.get(key)) is int:
            fields[key] = str(fields[key])
    if channel == "EMAIL":
        port = fields.pop("port", 465)
        if type(port) is not int or port not in (465, 587):
            return None
        fields["port"] = str(port)
    if not all(
        isinstance(value, str) and value.strip() and value.isprintable()
        for value in fields.values()
    ):
        return None

    if channel == "WEBHOOK" and fields.keys() == {"url"}:
        webhook = WebhookConfig(
            enabled=True,
            endpoint=fields["url"],
            allowlisted_hosts=settings.allowlisted_hosts,
        )
        fields["url"] = str(webhook.endpoint)
        return (fields["url"],)

    if channel in ("FEISHU", "DINGTALK", "WECOM"):
        allowed = {"token"} if channel == "WECOM" else {"token", "secret"}
        if fields.keys() <= allowed and re.fullmatch(
            r"[A-Za-z0-9_-]{1,512}", fields.get("token", "")
        ):
            # The vendor-issued hook token routes the message. A signing key alone does not.
            return (fields["token"],)
        return None

    if channel == "TELEGRAM" and fields.keys() == {"token", "chat_id"}:
        # Bind the numeric bot and chat IDs. A public username may be reassigned.
        if re.fullmatch(r"[1-9][0-9]{0,19}:[A-Za-z0-9_-]{1,256}", fields["token"]) and (
            re.fullmatch(r"-?[1-9][0-9]{0,18}", fields["chat_id"])
        ):
            return (fields["token"].split(":", 1)[0], fields["chat_id"])
        return None

    if channel == "DISCORD" and fields.keys() == {"webhook_id", "token"}:
        if re.fullmatch(r"[1-9][0-9]{0,19}", fields["webhook_id"]) and (
            re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,511}", fields["token"])
        ):
            return (fields["webhook_id"],)
        return None

    if channel == "EMAIL" and fields.keys() == {
        "host",
        "port",
        "sender",
        "recipient",
        "username",
        "password",
    }:
        if _HOST.fullmatch(fields["host"]) and all(
            _MAILBOX.fullmatch(fields[key]) for key in ("sender", "recipient")
        ):
            return (fields["host"].lower(), fields["port"], fields["sender"], fields["recipient"])
    return None


def resolve_destination(
    config: NotificationConfiguration, alias: str
) -> ResolvedDestination | None:
    """Resolve an authorized alias for management or delivery. The caller gates sending."""
    settings = config.destinations.get(alias)
    if not settings or not settings.channel:
        return None
    suffix = settings.credential_ref.removeprefix("notifications/").upper()
    raw = os.environ.get("TPM_NOTIFICATION_" + suffix)
    if not raw or len(raw) > 16_384:
        return None
    try:
        fields = json.loads(raw, object_pairs_hook=unique_fields)
        if type(fields) is not dict:
            return None
        scope = _address_scope(settings, fields)
        if not scope:
            return None
        # A change in routing must invalidate old work even if the configured ID
        # and revision were accidentally left unchanged. Never persist the address.
        identity = json.dumps([settings.channel, settings.destination_id, *scope])
        return ResolvedDestination(
            alias,
            settings.channel,
            hashlib.sha256(identity.encode()).hexdigest(),
            settings.destination_revision,
            settings.credential_ref,
            MappingProxyType(fields),
        )
    except ValueError, RecursionError:
        return None
