"""Telegram Bot API. Accept only an acknowledgement for this chat."""

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination
from trade_plan_monitor.notifications.transports import (
    ACCEPTED,
    MALFORMED,
    REJECTED,
    TransportResult,
)
from trade_plan_monitor.notifications.transports.webhook import post_json


def _receipt(body: dict, chat_id: int) -> TransportResult:
    if body.get("ok") is False:
        code = body.get("error_code")
        if code == 429:
            return TransportResult("RETRY_WAIT", "RATE_LIMITED")
        if code in (401, 403):
            return TransportResult("FAILED", "AUTH_FAILED")
        return REJECTED
    result = body.get("result")
    if body.get("ok") is not True or "error_code" in body or not isinstance(result, dict):
        return MALFORMED
    chat = result.get("chat")
    if (
        type(result.get("message_id")) is int
        and isinstance(chat, dict)
        and type(chat.get("id")) is int
        and chat["id"] == chat_id
    ):
        return ACCEPTED
    return MALFORMED


async def send(destination: ResolvedDestination, message: str) -> TransportResult:
    chat_id = int(destination.credentials["chat_id"])
    url = f"https://api.telegram.org/bot{destination.credentials['token']}/sendMessage"
    return await post_json(
        url, {"chat_id": chat_id, "text": message}, lambda body: _receipt(body, chat_id)
    )
