"""Explicit first-batch bot endpoints and business outcomes."""

import base64
import hmac
import time
from urllib.parse import urlencode

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination
from trade_plan_monitor.notifications.transports import (
    ACCEPTED,
    MALFORMED,
    REJECTED,
    TransportResult,
)
from trade_plan_monitor.notifications.transports.webhook import post_json


def _signature(key: str, data: str) -> str:
    digest = hmac.digest(key.encode(), data.encode(), "sha256")
    return base64.b64encode(digest).decode("ascii")


def _business_result(body: dict, *keys: str) -> TransportResult:
    codes = [body[k] for k in keys if k in body]
    if not codes or any(type(code) not in (int, str) for code in codes):
        return MALFORMED
    return ACCEPTED if all(code in (0, "0") for code in codes) else REJECTED


async def send(destination: ResolvedDestination, message: str) -> TransportResult:
    token = destination.credentials["token"]
    secret = destination.credentials.get("secret")
    if destination.channel == "FEISHU":
        url = "https://open.feishu.cn/open-apis/bot/v2/hook/" + token
        payload = {"msg_type": "text", "content": {"text": message}}
        if secret:
            timestamp = str(int(time.time()))
            payload.update(timestamp=timestamp, sign=_signature(f"{timestamp}\n{secret}", ""))
        return await post_json(url, payload, lambda b: _business_result(b, "code", "StatusCode"))

    if destination.channel == "DINGTALK":
        params = {"access_token": token}
        if secret:
            timestamp = str(int(time.time() * 1000))
            params.update(timestamp=timestamp, sign=_signature(secret, f"{timestamp}\n{secret}"))
        url = "https://oapi.dingtalk.com/robot/send?" + urlencode(params)
    elif destination.channel == "WECOM":
        url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?" + urlencode({"key": token})
    else:
        return TransportResult("FAILED", "CHANNEL_UNAVAILABLE")
    payload = {"msgtype": "text", "text": {"content": message}}
    return await post_json(url, payload, lambda b: _business_result(b, "errcode"))
