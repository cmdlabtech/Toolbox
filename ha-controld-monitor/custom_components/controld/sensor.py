"""Sensor platform for the ControlD Monitor integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ControlDData
from .const import ATTRIBUTION, DOMAIN
from .coordinator import (
    AnalyticsData,
    ControlDAnalyticsCoordinator,
    ControlDHealthCoordinator,
    HealthData,
    SummaryState,
)

_UNIT_QUERIES = "queries"
_UNIT_BLOCKED = "blocked"


@dataclass(frozen=True, kw_only=True)
class ControlDSensorDescription(SensorEntityDescription):
    """Describe a ControlD sensor."""


def _account_device_info(entry_id: str) -> DeviceInfo:
    """Device info for the account-level monitoring device."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"account_{entry_id}")},
        name="ControlD",
        manufacturer="ControlD",
        model="DNS monitoring",
        configuration_url="https://controld.com/dashboard",
    )


SUMMARY_SENSOR_TYPES: tuple[ControlDSensorDescription, ...] = (
    ControlDSensorDescription(
        key="endpoints_online",
        translation_key="endpoints_online",
        icon="mdi:counter",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ControlDSensorDescription(
        key="clients_configured",
        translation_key="clients_configured",
        icon="mdi:account-group",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ControlDSensorDescription(
        key="agents_update_available",
        translation_key="agents_update_available",
        icon="mdi:package-up",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ControlDSensorDescription(
        key="agents_stale",
        translation_key="agents_stale",
        icon="mdi:clock-alert-outline",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ControlDSensorDescription(
        key="profiles",
        translation_key="profiles",
        icon="mdi:shield-multiple",
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

TOTALS_SENSOR_TYPES: tuple[ControlDSensorDescription, ...] = (
    ControlDSensorDescription(
        key="dns_queries_24h",
        translation_key="dns_queries_24h",
        icon="mdi:chart-line",
        native_unit_of_measurement=_UNIT_QUERIES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    ControlDSensorDescription(
        key="dns_blocked_24h",
        translation_key="dns_blocked_24h",
        icon="mdi:shield-remove",
        native_unit_of_measurement=_UNIT_BLOCKED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    ControlDSensorDescription(
        key="dns_block_rate",
        translation_key="dns_block_rate",
        icon="mdi:percent",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
)

HOURLY_SENSOR_TYPES: tuple[ControlDSensorDescription, ...] = (
    ControlDSensorDescription(
        key="dns_queries_per_hour",
        translation_key="dns_queries_per_hour",
        icon="mdi:chart-line",
        native_unit_of_measurement=f"{_UNIT_QUERIES}/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    ControlDSensorDescription(
        key="dns_blocked_per_hour",
        translation_key="dns_blocked_per_hour",
        icon="mdi:shield-remove",
        native_unit_of_measurement=f"{_UNIT_BLOCKED}/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
)


class ControlDSummarySensor(CoordinatorEntity[ControlDHealthCoordinator], SensorEntity):
    """One account-level summary sensor (endpoints, clients, agents)."""

    entity_description: ControlDSensorDescription
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        description: ControlDSensorDescription,
        coordinator: ControlDHealthCoordinator,
        entry_id: str,
    ) -> None:
        """Initialize the summary sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = _account_device_info(entry_id)

    def _summary(self) -> SummaryState | None:
        """Return the current summary state for this sensor's key."""
        data: HealthData | None = self.coordinator.data
        if data is None:
            return None
        return data.summaries.get(self.entity_description.key)

    @property
    def native_value(self) -> int | None:
        """Return the summary count."""
        summary = self._summary()
        return summary.state if summary else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return summary attributes (offline lists, per-profile counts)."""
        summary = self._summary()
        return summary.attributes if summary else {}


class ControlDAnalyticsSensor(
    CoordinatorEntity[ControlDAnalyticsCoordinator], SensorEntity
):
    """One DNS analytics sensor backed by an activity-log CSV window."""

    entity_description: ControlDSensorDescription
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        description: ControlDSensorDescription,
        coordinator: ControlDAnalyticsCoordinator,
        entry_id: str,
    ) -> None:
        """Initialize the analytics sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = _account_device_info(entry_id)

    @property
    def _data(self) -> AnalyticsData | None:
        """Return the latest analytics window data, if any."""
        return self.coordinator.data

    @property
    def native_value(self) -> float | None:
        """Return queries, blocked count, or block rate per key."""
        data = self._data
        if data is None:
            return None
        key = self.entity_description.key
        if key in ("dns_queries_24h", "dns_queries_per_hour"):
            return float(data.queries)
        if key in ("dns_blocked_24h", "dns_blocked_per_hour"):
            return float(data.blocked)
        if key == "dns_block_rate":
            if not data.queries:
                return 0.0
            return round(100.0 * data.blocked / data.queries, 1)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose top lists and action breakdown as attributes.

        Kept as attributes (not entities) to keep the entity count sane;
        each list is capped at 10 entries by the parser.
        """
        data = self._data
        if data is None:
            return {}
        key = self.entity_description.key
        attributes: dict[str, Any] = {"window_hours": data.window_hours}
        if key == "dns_queries_24h":
            attributes["top_queried"] = data.top_queried
            attributes["by_action"] = data.by_action
        elif key == "dns_blocked_24h":
            attributes["top_blocked"] = data.top_blocked
            attributes["top_filters"] = data.top_filters
        elif key == "dns_block_rate":
            attributes["top_clients"] = data.top_clients
        return attributes


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ControlD sensors from a config entry."""
    data: ControlDData = entry.runtime_data

    entities: list[SensorEntity] = [
        ControlDSummarySensor(description, data.health, entry.entry_id)
        for description in SUMMARY_SENSOR_TYPES
    ]
    if data.totals is not None:
        entities += [
            ControlDAnalyticsSensor(description, data.totals, entry.entry_id)
            for description in TOTALS_SENSOR_TYPES
        ]
    if data.analytics is not None:
        entities += [
            ControlDAnalyticsSensor(description, data.analytics, entry.entry_id)
            for description in HOURLY_SENSOR_TYPES
        ]

    async_add_entities(entities)