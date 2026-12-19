"""Explicit one-shot channel selection for a verified destination."""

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


async def send(destination: ResolvedDestination, message: str) -> TransportResult:
    sender = _SENDERS.get(destination.channel)
    if sender is None:
        return TransportResult("FAILED", "CHANNEL_UNAVAILABLE")
    return await sender(destination, message)
