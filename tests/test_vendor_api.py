from __future__ import annotations

from typing import Any
from unittest.mock import Mock

import pytest
from requests import Response

from app.integrations.http_client import HttpJsonResponse
from app.integrations.vendor_api import VendorApi


class FakeHttpClient:
    def __init__(self, response: HttpJsonResponse) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def request_json_detailed(self, method: str, url: str, bearer_token: str, data: Any = None, **options: Any) -> HttpJsonResponse:
        self.calls.append({"method": method, "url": url, "data": data, **options})
        return self.response


@pytest.mark.parametrize(
    "response",
    [
        HttpJsonResponse(status_code=200, json_body=None, successful=True),
        HttpJsonResponse(status_code=404, json_body={"errors": [{"code": 2009}]}, successful=False),
    ],
)
def test_complete_button_process_posts_notification_and_preserves_response(app_config, response):
    http_client = FakeHttpClient(response)

    result = VendorApi(app_config, http_client).complete_button_process("app-1", "process-1", "Готово")

    assert result == response
    assert http_client.calls == [{
        "method": "POST",
        "url": f"{app_config.moysklad_vendor_api_endpoint_url}/apps/app-1/button/complete",
        "data": {"asyncProcessId": "process-1", "notification": {"text": "Готово"}},
        "service_name": "vendor-api",
        "retryable": False,
        "log_body": False,
    }]


def test_complete_button_process_returns_rate_limit_without_retry(app_config, monkeypatch):
    response = Response()
    response.status_code = 429
    response.headers["X-Lognex-Retry-After"] = "5000"
    response._content = b"{}"
    send = Mock(return_value=response)
    monkeypatch.setattr("app.integrations.http_client.HTTPAdapter.send", send)
    result = VendorApi(app_config).complete_button_process("app-1", "process-1", "Готово")

    assert result.status_code == 429
    assert not result.successful
    send.assert_called_once()


def test_exchange_user_context_posts_token_without_logging_body(app_config):
    http_client = FakeHttpClient(
        HttpJsonResponse(
            status_code=200,
            json_body={"accountId": "account-1", "userId": "user-id-1", "userUid": "user-1", "role": "cashier"},
            successful=True,
        )
    )

    result = VendorApi(app_config, http_client).exchange_user_context("opaque-token-1")

    assert result.ok is True
    assert result.data is not None
    assert result.data.account_id == "account-1"
    assert result.data.user_uid == "user-1"
    assert result.data.role == "cashier"
    call = http_client.calls[0]
    assert call["method"] == "POST"
    assert call["url"].endswith("/context/user")
    assert call["data"] == {"token": "opaque-token-1"}
    assert call["log_body"] is False
    assert call["retryable"] is False


def test_exchange_user_context_normalizes_unknown_role(app_config):
    http_client = FakeHttpClient(
        HttpJsonResponse(
            status_code=200,
            json_body={"accountId": "account-1", "userId": "user-id-1", "userUid": "user-1", "role": "owner"},
            successful=True,
        )
    )

    result = VendorApi(app_config, http_client).exchange_user_context("opaque-token-1")

    assert result.ok is True
    assert result.data is not None
    assert result.data.role == "individual"


def test_exchange_user_context_returns_zeus_status_and_code(app_config):
    http_client = FakeHttpClient(
        HttpJsonResponse(status_code=404, json_body={"errors": [{"code": 3007, "error": "not found"}]}, successful=False)
    )

    result = VendorApi(app_config, http_client).exchange_user_context("opaque-token-1")

    assert result.ok is False
    assert result.status_code == 404
    assert result.error_code == "3007"


def test_exchange_user_context_treats_transport_error_and_bad_body_as_502(app_config):
    transport_error = FakeHttpClient(HttpJsonResponse(status_code=None, json_body=None, successful=False))
    bad_body = FakeHttpClient(HttpJsonResponse(status_code=200, json_body={"accountId": "account-1"}, successful=True))

    assert VendorApi(app_config, transport_error).exchange_user_context("t").status_code == 502
    assert VendorApi(app_config, bad_body).exchange_user_context("t").status_code == 502
