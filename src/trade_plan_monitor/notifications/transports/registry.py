"""Explicit one-shot channel selection for a verified destination."""

from collections.abc import Callable

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination
from trade_plan_monitor.notifications.transports import (
    TransportResult,
    bots,
    discord,
    email,
    telegram,
    webhook,
)

_SENDERS = {
    "WEBHOOK": webhook.send,
    "FEISHU": bots.send,
    "DINGTALK": bots.send,
    "WECOM": bots.send,
    "EMAIL": email.send,
    "TELEGRAM": telegram.send,
    "DISCORD": discord.send,
}
# Real senders that can run a final admission after setup and before content leaves.
_ADMITTING = frozenset({email.send})


async def send(
    destination: ResolvedDestination,
    message: str,
    *,
    admit: Callable[[], None] | None = None,
) -> TransportResult:
    """``admit`` is the post-login final admission. Only SMTP has such a pre-DATA point."""
    sender = _SENDERS.get(destination.channel)
    if sender is None:
        return TransportResult("FAILED", "CHANNEL_UNAVAILABLE")
    if admit is not None and sender in _ADMITTING:
        return await sender(destination, message, admit=admit)
    return await sender(destination, message)
