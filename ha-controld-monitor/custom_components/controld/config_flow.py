"""Config flow for the ControlD Monitor integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import ControlDApi, ControlDApiError, ControlDAuthError
from .const import (
    CONF_ANALYTICS_INTERVAL,
    CONF_ENABLE_ANALYTICS,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    CONF_TOTALS_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TOTALS_INTERVAL,
    DOMAIN,
    MAX_ANALYTICS_INTERVAL,
    MAX_SCAN_INTERVAL,
    MAX_TOTALS_INTERVAL,
    MIN_ANALYTICS_INTERVAL,
    MIN_SCAN_INTERVAL,
    MIN_TOTALS_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_TOKEN): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


def _interval_selector(min_s: int, max_s: int) -> NumberSelector:
    """Build a seconds-interval number selector."""
    return NumberSelector(
        NumberSelectorConfig(
            min=min_s,
            max=max_s,
            step=60,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="s",
        )
    )


class ControlDConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup, reauth, and options flows."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the ControlD API token and validate it against /users."""
        errors: dict[str, str] = {}
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            api = ControlDApi(
                async_get_clientsession(self.hass), user_input[CONF_TOKEN].strip()
            )
            try:
                user = await api.async_get_user()
            except ControlDAuthError:
                errors["base"] = "invalid_auth"
            except ControlDApiError:
                errors["base"] = "cannot_connect"
            else:
                account_pk = user.get("PK") or user.get("pk")
                if account_pk is not None:
                    await self.async_set_unique_id(str(account_pk))
                    self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=str(user.get("email") or "ControlD"),
                    data={CONF_TOKEN: str(user_input[CONF_TOKEN]).strip()},
                )
        return self.async_show_form(
            step_id="user", data_schema=USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication when ControlD invalidates the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate a replacement token and swap it into the entry."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api = ControlDApi(
                async_get_clientsession(self.hass), user_input[CONF_TOKEN].strip()
            )
            try:
                await api.async_get_user()
            except ControlDAuthError:
                errors["base"] = "invalid_auth"
            except ControlDApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data={**entry.data, CONF_TOKEN: str(user_input[CONF_TOKEN]).strip()}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=USER_SCHEMA,
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ControlDOptionsFlow:
        """Return the options flow handler."""
        return ControlDOptionsFlow()


class ControlDOptionsFlow(OptionsFlow):
    """Allow tuning scan intervals and toggling analytics."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and persist the options form."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): _interval_selector(MIN_SCAN_INTERVAL, MAX_SCAN_INTERVAL),
                vol.Optional(
                    CONF_ENABLE_ANALYTICS,
                    default=options.get(CONF_ENABLE_ANALYTICS, True),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_ANALYTICS_INTERVAL,
                    default=options.get(
                        CONF_ANALYTICS_INTERVAL, DEFAULT_ANALYTICS_INTERVAL
                    ),
                ): _interval_selector(MIN_ANALYTICS_INTERVAL, MAX_ANALYTICS_INTERVAL),
                vol.Optional(
                    CONF_TOTALS_INTERVAL,
                    default=options.get(CONF_TOTALS_INTERVAL, DEFAULT_TOTALS_INTERVAL),
                ): _interval_selector(MIN_TOTALS_INTERVAL, MAX_TOTALS_INTERVAL),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)