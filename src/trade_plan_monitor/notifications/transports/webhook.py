"""A generic, allowlisted Webhook and the shared bounded HTTPS exchange."""

import asyncio
import contextvars
import json
import logging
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

# Low-level HTTP loggers whose DEBUG traces can carry request or echoed response data,
# for example a ``Location`` header that repeats a token-bearing notification address.
_TRANSPORT_LOGGERS = (
    "httpx",
    "httpcore.connection",
    "httpcore.connection_pool",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
    "hpack.hpack",
    "hpack.table",
)
# True only inside one notification exchange. Tasks copy the context, so concurrent
# non-notification HTTP traffic on the same loggers keeps its own diagnostics.
_NOTIFICATION_EXCHANGE = contextvars.ContextVar("notification_exchange", default=False)


class _NotificationExchangeLogFilter(logging.Filter):
    """Drop transport records only while a notification exchange is in progress."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not _NOTIFICATION_EXCHANGE.get()


def _install_log_filter() -> None:
    for name in _TRANSPORT_LOGGERS:
        logger = logging.getLogger(name)
        if not any(isinstance(f, _NotificationExchangeLogFilter) for f in logger.filters):
            logger.addFilter(_NotificationExchangeLogFilter())


_install_log_filter()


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
    # Low-level DEBUG traces (e.g. echoed ``Location`` headers) stay out of the logs
    # for this call only; global levels and other modules' records are untouched.
    scope = _NOTIFICATION_EXCHANGE.set(True)
    try:
        return await _exchange(url, payload, check)
    finally:
        _NOTIFICATION_EXCHANGE.reset(scope)


async def _exchange(
    url: str,
    payload: dict,
    check: Callable[[dict], TransportResult] | None,
) -> TransportResult:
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
