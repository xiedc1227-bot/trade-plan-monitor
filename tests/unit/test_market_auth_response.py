"""Expired-authorization business code handling on both Tushare HTTP routes."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import requests

from trade_plan_monitor.market_data import tushare_client
from trade_plan_monitor.market_data.tushare import (
    TushareErrorCode,
    TushareFailureKind,
    TushareMarketDataProvider,
    TushareProviderError,
)

TOKEN = "SYNTHETIC-TOKEN"
PRIVATE = "SYNTHETIC-PRIVATE"
RATE_LIMIT_MESSAGE = "抱歉，您每分钟最多访问该接口200次"


@pytest.fixture(params=["default", "direct"])
def call(request, monkeypatch):
    """Run one query against a synthetic response and return the raised error."""
    configuration = SimpleNamespace(
        api_url="https://example.invalid/dataapi", connect_ip="192.0.2.1", timeout_seconds=1,
    )

    def run(payload, status=200):
        body = json.dumps(payload)
        if request.param == "default":
            response = MagicMock(status_code=status, text=body)
            transport = MagicMock(return_value=response)
            monkeypatch.setattr(tushare_client.requests, "post", transport)
            query = tushare_client._DefaultTushareQuery(configuration, TOKEN)
        else:
            pool = MagicMock()
            pool.request.return_value = SimpleNamespace(status=status, data=body.encode())
            transport = MagicMock()
            transport.return_value.__enter__.return_value = pool
            transport.return_value.__exit__.return_value = False
            monkeypatch.setattr(tushare_client.urllib3, "HTTPSConnectionPool", transport)
            query = tushare_client._DirectTushareQuery(configuration, TOKEN)
        with pytest.raises((TushareProviderError, requests.HTTPError)) as caught:
            query("daily")
        transport.assert_called_once()
        return caught.value

    return run


def assert_private(error):
    rendered = f"{error!s} {error!r} {error.args!r} {vars(error)!r}"
    assert TOKEN not in rendered
    assert PRIVATE not in rendered
    assert error.__context__ is None
    assert error.__cause__ is None


def message_classification(message):
    return TushareMarketDataProvider._safe_provider_error("daily", RuntimeError(message)).code


@pytest.mark.parametrize("code", [40101, "40101"])
@pytest.mark.parametrize(
    "message", ["", None, f"error {PRIVATE} {TOKEN}", f"autorisation expirée {PRIVATE}"],
)
@pytest.mark.parametrize("status", [200, 201])
def test_expired_authorization_is_blocked_permission(call, code, message, status):
    error = call({"code": code, "msg": message, "data": None}, status)

    assert isinstance(error, TushareProviderError)
    assert error.code is TushareErrorCode.BLOCKED_PERMISSION
    assert error.failure_kind is TushareFailureKind.PROVIDER_STATUS
    assert_private(error)


@pytest.mark.parametrize(
    "code", [40101.0, "40101.0", " 40101", "x40101", 401010, 40100, -1, True, None, [40101]],
)
def test_other_codes_keep_message_classification(call, code):
    error = call({"code": code, "msg": PRIVATE})

    assert error.code is message_classification(PRIVATE)
    assert error.code is not TushareErrorCode.BLOCKED_PERMISSION
    assert error.failure_kind is TushareFailureKind.PROVIDER_STATUS
    assert_private(error)


def test_rate_limit_keeps_its_own_classification(call):
    error = call({"code": 40203, "msg": f"{RATE_LIMIT_MESSAGE} {PRIVATE}"})

    assert error.code is message_classification(RATE_LIMIT_MESSAGE)
    assert error.code not in {message_classification(""), TushareErrorCode.BLOCKED_PERMISSION}
    assert error.failure_kind is TushareFailureKind.PROVIDER_STATUS
    assert_private(error)


def test_http_error_ignores_business_code(call):
    error = call({"code": 40101, "msg": PRIVATE}, 500)

    assert isinstance(error, requests.HTTPError)
    assert error.response.status_code == 500
    assert_private(error)


def test_missing_code_stays_malformed(call):
    error = call({"msg": f"40101 {PRIVATE}"})

    assert error.code is TushareErrorCode.INVALID_RESPONSE
    assert error.failure_kind is TushareFailureKind.RESPONSE_SCHEMA
    assert_private(error)
