"""Execute one Discord webhook and require a matching message receipt."""

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination
from trade_plan_monitor.notifications.transports import (
    ACCEPTED,
    MALFORMED,
    REJECTED,
    TransportResult,
)
from trade_plan_monitor.notifications.transports.webhook import post_json


def _receipt(body: dict, webhook_id: str) -> TransportResult:
    if "code" in body:
        return REJECTED
    message_id = body.get("id")
    if (
        isinstance(message_id, str)
        and message_id.isascii()
        and message_id.isdigit()
        and body.get("webhook_id") == webhook_id
    ):
        return ACCEPTED
    return MALFORMED


async def send(destination: ResolvedDestination, message: str) -> TransportResult:
    hook = destination.credentials["webhook_id"]
    token = destination.credentials["token"]
    return await post_json(
        f"https://discord.com/api/webhooks/{hook}/{token}?wait=true",
        {"content": message, "allowed_mentions": {"parse": []}},
        lambda body: _receipt(body, hook),
    )
