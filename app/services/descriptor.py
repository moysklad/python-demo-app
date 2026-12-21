from __future__ import annotations

from app.config import AppConfig
# [feature:scenario] действия в сценариях: список действий общий с обработчиком.
from app.scenario.events import SCENARIO_ACTIONS


def build_descriptor_xml(config: AppConfig, *, endpoint_base: str | None = None) -> str:
    # [feature:global-buttons] объявления глобальных кнопок ниже.
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ServerApplication xmlns="https://apps-api.moysklad.ru/xml/ns/appstore/app/v2"
                   xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                   xsi:schemaLocation="https://apps-api.moysklad.ru/xml/ns/appstore/app/v2 https://apps-api.moysklad.ru/xml/ns/appstore/app/v2/application-v2.xsd">
    <iframes>
        <iframe type="main" sourceUrl="{config.app_base_url}/entry/iframe-main" useContextKey="false">
            <uses>
                <user-context/>
            </uses>
        </iframe>
        <iframe type="chat" sourceUrl="{config.app_base_url}/entry/iframe-chat" useContextKey="false">
            <uses>
                <user-context/>
            </uses>
        </iframe>
        <iframe type="mobile" sourceUrl="{config.app_base_url}/entry/iframe-mobile"/>
    </iframes>
    <vendorApi>
        <endpointBase>{endpoint_base or config.app_base_url}</endpointBase>
    </vendorApi>
    <loyaltyApi/>
    <access>
        <resource>https://api.moysklad.ru/api/remap/1.2</resource>
        <scope>admin</scope>
    </access>
    <widgets>
        <document.customerorder.edit useContextKey="false">
            <sourceUrl>{config.app_base_url}/entry/widget-customerorder</sourceUrl>
            <height>
                <fixed>525px</fixed>
            </height>
            <supports>
                <open-feedback/>
                <dirty-state/>
                <save-handler/>
                <update-provider/>
                <change-handler>
                    <validation-feedback/>
                </change-handler>
            </supports>
            <uses>
                <good-folder-selector/>
                <standard-dialogs/>
                <navigation-service/>
                <user-context/>
            </uses>
        </document.customerorder.edit>
        <document.invoiceout.edit useContextKey="false">
            <sourceUrl>{config.app_base_url}/entry/widget-invoiceout</sourceUrl>
            <height>
                <fixed>525px</fixed>
            </height>
            <supports>
                <open-feedback/>
                <dirty-state/>
                <save-handler/>
                <update-provider/>
                <change-handler>
                    <validation-feedback/>
                </change-handler>
            </supports>
            <uses>
                <good-folder-selector/>
                <standard-dialogs/>
                <navigation-service/>
                <user-context/>
            </uses>
        </document.invoiceout.edit>
    </widgets>
    <popups>
        <popup>
            <name>some-popup</name>
            <sourceUrl>{config.app_base_url}/entry/popup</sourceUrl>
            <uses>
                <good-folder-selector/>
                <standard-dialogs/>
                <navigation-service/>
            </uses>
        </popup>
    </popups>
    <buttons>
        <button name="show-notification" title="Отобразить уведомление">
            <locations>
                <document.customerorder.edit/>
                <document.customerorder.list/>
                <global.application.menu/>
            </locations>
        </button>
        <button name="navigate-to" title="Открыть ссылку">
            <locations>
                <document.customerorder.edit/>
                <global.application.menu/>
            </locations>
        </button>
        <button name="show-popup" title="Открыть popup">
            <locations>
                <document.customerorder.edit/>
                <global.application.menu/>
            </locations>
        </button>
        <button name="global-async" title="Запустить фоновую операцию">
            <locations>
                <global.application.menu/>
            </locations>
        </button>
    </buttons>
    <scenario>
{_scenario_actions_xml()}
    </scenario>
</ServerApplication>"""


def _scenario_actions_xml() -> str:
    return "\n".join(f'        <action name="{name}" title="{title}"/>' for name, title in SCENARIO_ACTIONS.items())
