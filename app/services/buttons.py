from __future__ import annotations

import logging
from threading import Thread
from time import sleep
from typing import Any
from uuid import uuid4

from app.integrations.vendor_api import VendorApi

logger = logging.getLogger(__name__)


def process_button_click(
    button_name: str, extension_point: str, object_id: str | None = None, user: dict[str, Any] | None = None
) -> dict[str, Any]:
    # [feature:global-buttons] Обе точки встраивания используют одни и те же кнопки.
    is_global = extension_point == "global.application.menu"
    if button_name == "show-notification":
        if is_global:
            text = "Кнопка нажата в глобальном меню решений"
        else:
            role = user.get("role", "") if isinstance(user, dict) else ""
            text = f"Кнопка нажата в '{extension_point}' для объекта с ИД '{object_id}' пользователем с ролью {role}"
        return {"action": "showNotification", "params": {"text": text}}

    if button_name == "navigate-to":
        url = "https://www.moysklad.ru/" if is_global else "https://api.whatsapp.com/send/?phone=%2B79127775533"
        return {"action": "navigateTo", "params": {"url": url}}

    if button_name == "show-popup":
        return {
            "action": "showPopup",
            "params": {
                "popupName": "some-popup",
                "popupParameters": {"paramStr": "Hello", "paramInt": 777},
            },
        }

    return {}


def process_list_button_click(button_name: str, extension_point: str, objects: list[dict[str, Any]]) -> dict[str, Any]:
    if button_name != "show-notification":
        return {}

    items = ", ".join(f"'{item.get('id', '')}'" for item in objects)
    return {
        "action": "showNotification",
        "params": {
            "text": f"Кнопка нажата в '{extension_point}' для объектов {items}",
        },
    }


# [feature:global-buttons] Фоновая операция из глобального меню решений.
def start_async_button(app_id: str, vendor_api: VendorApi) -> dict[str, Any]:
    process_id = str(uuid4())
    Thread(target=_run_async_button, args=(app_id, process_id, vendor_api), daemon=True).start()
    return {
        "action": "showNotification",
        "params": {"text": "Фоновая операция запущена", "asyncProcessId": process_id},
        "async": True,
    }


def _run_async_button(app_id: str, process_id: str, vendor_api: VendorApi) -> None:
    try:
        sleep(15)  # Имитация работы, пока пользователь переходит на другую страницу.
        response = vendor_api.complete_button_process(
            app_id, process_id, "Фоновая операция из глобального меню решений завершена"
        )
        if not response.successful:
            logger.error("Global button completion failed processId=%s status=%s", process_id, response.status_code)
    except Exception as error:
        logger.error("Global button job failed processId=%s errorType=%s", process_id, type(error).__name__)
