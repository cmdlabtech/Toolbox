"""The ControlD Monitor integration.

Monitoring and analytics for ControlD DNS: endpoint connectivity, agent
health, and DNS query/block statistics computed client-side from the
activity-log CSV (ControlD exposes no aggregate statistics API).

This integration never mutates the account; all API calls are GET.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import UpdateFailed

from .api import ControlDApi
from .const import (
    CONF_ANALYTICS_INTERVAL,
    CONF_ENABLE_ANALYTICS,
    CONF_TOKEN,
    CONF_TOTALS_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL,
    DEFAULT_TOTALS_INTERVAL,
    DOMAIN,
)
from .coordinator import (
    ControlDAnalyticsCoordinator,
    ControlDHealthCoordinator,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class ControlDData:
    """Runtime data shared across platforms for one config entry."""

    api: ControlDApi
    health: ControlDHealthCoordinator
    analytics: ControlDAnalyticsCoordinator | None
    totals: ControlDAnalyticsCoordinator | None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up ControlD Monitor from a config entry.

    The health coordinator must succeed for setup to continue; analytics
    failures are logged and retried on the normal cadence so that a
    transient CSV problem never takes endpoint monitoring down with it.

    :param hass: Home Assistant instance.
    :param entry: config entry holding the ControlD API token.
    :returns: True when setup succeeded.
    """
    api = ControlDApi(async_get_clientsession(hass), entry.data[CONF_TOKEN])

    health = ControlDHealthCoordinator(hass, entry, api)
    await health.async_config_entry_first_refresh()

    analytics: ControlDAnalyticsCoordinator | None = None
    totals: ControlDAnalyticsCoordinator | None = None
    if entry.options.get(CONF_ENABLE_ANALYTICS, True):
        analytics = ControlDAnalyticsCoordinator(
            hass,
            entry,
            api,
            window_hours=1.0,
            interval_option=CONF_ANALYTICS_INTERVAL,
            default_interval=DEFAULT_ANALYTICS_INTERVAL,
            name=f"{DOMAIN}_hourly",
        )
        totals = ControlDAnalyticsCoordinator(
            hass,
            entry,
            api,
            window_hours=24.0,
            interval_option=CONF_TOTALS_INTERVAL,
            default_interval=DEFAULT_TOTALS_INTERVAL,
            name=f"{DOMAIN}_totals",
        )
        for coordinator in (analytics, totals):
            try:
                await coordinator.async_config_entry_first_refresh()
            except UpdateFailed as err:
                # Non-fatal: entities stay unavailable until the next
                # successful refresh. Auth failures still propagate.
                _LOGGER.warning(
                    "ControlD analytics first refresh failed (will retry): %s", err
                )

    entry.runtime_data = ControlDData(
        api=api, health=health, analytics=analytics, totals=totals
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when options change (intervals, analytics toggle)."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a ControlD config entry.

    :param hass: Home Assistant instance.
    :param entry: config entry to unload.
    :returns: True when all platforms unloaded.
    """
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up stored data when a config entry is removed."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)