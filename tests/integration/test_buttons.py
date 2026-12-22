"""Интеграционные тесты: глобальные кнопки через Vendor endpoint с проверкой JWT."""

from __future__ import annotations

from threading import Event
from uuid import UUID

import pytest

from app.services import buttons
from tests.conftest import FakeVendorApi, create_client, vendor_auth_header

BUTTON_URL = "/api/moysklad/vendor/1.0/apps/app-1/account-1/button"


@pytest.mark.parametrize(
    ("button_name", "expected"),
    [
        (
            "show-notification",
            {"action": "showNotification", "params": {"text": "Кнопка нажата в глобальном меню решений"}},
        ),
        (
            "navigate-to",
            {"action": "navigateTo", "params": {"url": "https://www.moysklad.ru/"}},
        ),
        (
            "show-popup",
            {
                "action": "showPopup",
                "params": {
                    "popupName": "some-popup",
                    "popupParameters": {"paramStr": "Hello", "paramInt": 777},
                },
            },
        ),
    ],
)
def test_global_button_without_document_or_selection(app_config, button_name, expected):
    client = create_client(app_config)

    response = client.post(
        BUTTON_URL,
        headers=vendor_auth_header(app_config.secret_key),
        json={"buttonName": button_name, "extensionPoint": "global.application.menu"},
    )

    assert response.status_code == 200
    assert response.get_json() == expected


def test_global_button_requires_fresh_valid_jwt(app_config):
    client = create_client(app_config)
    body = {"buttonName": "show-notification", "extensionPoint": "global.application.menu"}

    assert client.post(BUTTON_URL, json=body).status_code == 401
    assert client.post(
        BUTTON_URL,
        headers=vendor_auth_header("invalid-test-secret-key-32-characters"),
        json=body,
    ).status_code == 401

    headers = vendor_auth_header(app_config.secret_key)
    assert client.post(BUTTON_URL, headers=headers, json=body).status_code == 200
    assert client.post(BUTTON_URL, headers=headers, json=body).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"buttonName": "global-async", "extensionPoint": "customerorder", "objectId": "object-1"},
        {"buttonName": "show-popup", "extensionPoint": "customerorder"},
    ],
)
def test_document_button_requires_document_and_does_not_start_global_job(app_config, body):
    client = create_client(app_config)

    response = client.post(BUTTON_URL, headers=vendor_auth_header(app_config.secret_key), json=body)

    assert response.status_code == 200
    assert response.get_json() == {}


def test_async_button_responds_before_work_finishes_and_notifies_vendor_api(app_config, monkeypatch):
    vendor_api = FakeVendorApi()
    client = create_client(app_config, vendor_api=vendor_api)
    started, release_work, completed = Event(), Event(), Event()
    delays = []

    def simulate_work(seconds):
        delays.append(seconds)
        started.set()
        if not release_work.wait(timeout=5):
            raise TimeoutError("Test did not release background work")

    def complete_process(app_id, process_id, text):
        result = FakeVendorApi.complete_button_process(vendor_api, app_id, process_id, text)
        completed.set()
        return result

    monkeypatch.setattr(buttons, "sleep", simulate_work)
    monkeypatch.setattr(vendor_api, "complete_button_process", complete_process)
    body = {"buttonName": "global-async", "extensionPoint": "global.application.menu"}
    headers = vendor_auth_header(app_config.secret_key)

    try:
        assert client.post(BUTTON_URL, json=body).status_code == 401
        assert client.post(
            BUTTON_URL,
            headers=vendor_auth_header("invalid-test-secret-key-32-characters"),
            json=body,
        ).status_code == 401
        assert not started.is_set()

        response = client.post(BUTTON_URL, headers=headers, json=body)
        assert response.status_code == 200
        data = response.get_json()
        process_id = data["params"]["asyncProcessId"]
        assert UUID(process_id).version == 4
        assert data["async"] is True
        assert data["action"] == "showNotification"
        assert started.wait(timeout=2)
        assert delays == [15]
        assert vendor_api.button_completions == []
        assert client.post(BUTTON_URL, headers=headers, json=body).status_code == 401
    finally:
        release_work.set()

    assert completed.wait(timeout=2)
    assert vendor_api.button_completions == [
        ("app-1", process_id, "Фоновая операция из глобального меню решений завершена")
    ]
