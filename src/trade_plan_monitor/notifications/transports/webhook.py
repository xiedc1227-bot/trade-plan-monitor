"""A generic, allowlisted Webhook and the shared bounded HTTPS exchange."""

import asyncio
import json
from collections.abc import Callable

import httpx

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination, unique_fields
from trade_plan_monitor.notifications.transports import (
    ACCEPTED,
    MALFORMED,
    REJECTED,
    TransportResult,
)

_TIMEOUT = 5
_MAX_RESPONSE_BYTES = 65_536


def _failure(code: int) -> TransportResult:
    if 300 <= code < 400:
        return TransportResult("FAILED", "UNSAFE_REDIRECT")
    if code in (401, 403):
        return TransportResult("FAILED", "AUTH_FAILED")
    if code == 429:
        return TransportResult("RETRY_WAIT", "RATE_LIMITED")
    if code in (408, 503):
        return TransportResult("RETRY_WAIT", "TEMPORARILY_UNAVAILABLE")
    if code >= 500:
        # A proxy failure cannot rule out acceptance by an upstream recipient.
        return TransportResult("UNKNOWN", "TRANSPORT_ERROR")
    return REJECTED


async def _decode(
    response: httpx.Response, check: Callable[[dict], TransportResult]
) -> TransportResult:
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        return MALFORMED
    payload = bytearray()
    async for chunk in response.aiter_bytes():
        if len(payload) + len(chunk) > _MAX_RESPONSE_BYTES:
            return MALFORMED
        payload.extend(chunk)
    try:
        body = json.loads(payload, object_pairs_hook=unique_fields)
    except ValueError, RecursionError:
        return MALFORMED
    return check(body) if isinstance(body, dict) else MALFORMED


async def post_json(
    url: str,
    payload: dict,
    check: Callable[[dict], TransportResult] | None = None,
) -> TransportResult:
    """One verified request, no retries, redirects, environment proxies or client URL logs."""
    try:
        request = httpx.Request(
            "POST",
            url,
            json=payload,
            headers={"Accept-Encoding": "identity"},
            extensions={"timeout": httpx.Timeout(_TIMEOUT).as_dict()},
        )
        # Bypass AsyncClient's request logger, which would print token-bearing URLs.
        async with (
            asyncio.timeout(_TIMEOUT),
            httpx.AsyncHTTPTransport(trust_env=False, retries=0) as transport,
        ):
            response = await transport.handle_async_request(request)
            try:
                if not response.is_success:
                    return _failure(response.status_code)
                if check is None:
                    return ACCEPTED
                return await _decode(response, check)
            finally:
                await response.aclose()
    except httpx.ConnectError, httpx.ConnectTimeout:
        return TransportResult("RETRY_WAIT", "CONNECT_FAILED")
    except TimeoutError, httpx.TimeoutException:
        return TransportResult("UNKNOWN", "TIMEOUT")
    except Exception:
        return TransportResult("UNKNOWN", "TRANSPORT_ERROR")


async def send(destination: ResolvedDestination, message: str) -> TransportResult:
    return await post_json(destination.credentials["url"], {"text": message})
