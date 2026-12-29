"""Binary sensor platform for the ControlD Monitor integration.

One connectivity binary sensor per ControlD endpoint, each on its own
HA device. Endpoints appearing or disappearing between refreshes are
handled dynamically: new endpoints get entities added, and entities
whose endpoint vanished go unavailable.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ControlDData
from .const import ATTRIBUTION, DOMAIN
from .coordinator import ControlDHealthCoordinator, EndpointState


class ControlDEndpointConnectivity(
    CoordinatorEntity[ControlDHealthCoordinator], BinarySensorEntity
):
    """Connectivity state of one ControlD endpoint."""

    entity_description = BinarySensorEntityDescription(
        key="endpoint_connectivity",
        translation_key="endpoint_connectivity",
    )
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_icon = "mdi:router-network"
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: ControlDHealthCoordinator,
        endpoint: EndpointState,
        entry_id: str,
    ) -> None:
        """Initialize the connectivity sensor for one endpoint."""
        super().__init__(coordinator)
        self._endpoint_pk = endpoint.pk
        self._entry_id = entry_id
        self._attr_unique_id = f"{entry_id}_endpoint_{endpoint.pk}_connectivity"

    def _state(self) -> EndpointState | None:
        """Return the latest state for this endpoint, if still present."""
        data = self.coordinator.data
        if data is None:
            return None
        for endpoint in data.endpoints:
            if endpoint.pk == self._endpoint_pk:
                return endpoint
        return None

    @property
    def available(self) -> bool:
        """Unavailable only when the endpoint disappeared from the account."""
        if not self.coordinator.last_update_success:
            return True
        return self._state() is not None

    @property
    def is_on(self) -> bool | None:
        """Return True when the endpoint is considered online."""
        state = self._state()
        return state.online if state else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return endpoint details (profile, clients, resolvers, agent)."""
        state = self._state()
        return state.attributes if state else {}

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for this endpoint (one HA device per endpoint)."""
        state = self._state()
        return DeviceInfo(
            identifiers={(DOMAIN, f"endpoint_{self._endpoint_pk}")},
            name=state.name if state else f"Endpoint {self._endpoint_pk}",
            manufacturer="ControlD",
            model="DNS endpoint",
            sw_version=state.attributes.get("agent_version") if state else None,
            configuration_url="https://controld.com/dashboard",
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ControlD endpoint connectivity sensors.

    Entities are added/removed as endpoints appear or disappear between
    coordinator refreshes.
    """
    data: ControlDData = entry.runtime_data
    coordinator = data.health

    entities_by_pk: dict[Any, ControlDEndpointConnectivity] = {}

    @callback
    def _async_sync_endpoints() -> None:
        """Add entities for new endpoints.

        Endpoints that disappear are not removed from the registry; their
        entity goes unavailable via :meth:`available`, which is honest and
        avoids registry race conditions.
        """
        if coordinator.data is None:
            return
        current = {endpoint.pk: endpoint for endpoint in coordinator.data.endpoints}

        new = set(current) - set(entities_by_pk)
        if new:
            batch = [
                ControlDEndpointConnectivity(coordinator, current[pk], entry.entry_id)
                for pk in new
            ]
            entities_by_pk.update({pk: ent for pk, ent in zip(new, batch, strict=True)})
            async_add_entities(batch)

    _async_sync_endpoints()
    entry.async_on_unload(coordinator.async_add_listener(_async_sync_endpoints))