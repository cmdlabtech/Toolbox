"""DataUpdateCoordinators for the ControlD Monitor integration.

Two update cadences, by design:

* **Health** (fast, JSON): ``GET /users``, ``GET /devices``,
  ``GET /profiles``, plus best-effort ``GET /access`` for agentless
  endpoints. Cheap enough for the default 60s scan interval.
* **Analytics** (slow, CSV): ControlD exposes no aggregate statistics
  API, so DNS query/block stats are computed client-side from the
  activity-log CSV. The 24h window is ~50 MB / ~200k rows on busy
  accounts, so it is fetched on a long interval (default 4h), streamed
  to a temp file, and parsed row-by-row with the stdlib ``csv`` module
  in an executor thread. The cheap 1h window (~2 MB) feeds the
  per-hour rate sensors and can poll frequently.
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .analytics import AnalyticsData, parse_activity_csv
from .api import ControlDApi, ControlDApiError, ControlDAuthError
from .const import (
    ACCESS_STALE_DAYS,
    AGENT_STALE_HOURS,
    CONF_ANALYTICS_INTERVAL,
    CONF_SCAN_INTERVAL,
    CONF_TOTALS_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data containers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EndpointState:
    """Connectivity state for one ControlD endpoint."""

    pk: int | str
    name: str
    online: bool
    attributes: dict[str, Any]


@dataclass(frozen=True)
class SummaryState:
    """One summary sensor value with attributes."""

    state: int
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HealthData:
    """Snapshot of endpoint health and account summaries."""

    endpoints: list[EndpointState]
    summaries: dict[str, SummaryState]


# ---------------------------------------------------------------------------
# Health coordinator
# ---------------------------------------------------------------------------


class ControlDHealthCoordinator(DataUpdateCoordinator[HealthData]):
    """Poll ControlD endpoint health and account summaries."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: ControlDApi) -> None:
        """Initialize the coordinator.

        :param hass: Home Assistant instance.
        :param entry: config entry (for the scan interval option).
        :param api: ControlD API client.
        """
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, 60)
            ),
        )
        self._api = api

    async def _async_update_data(self) -> HealthData:
        """Fetch devices, profiles, and agentless liveness.

        :raises ConfigEntryAuthFailed: the token is no longer valid.
        :raises UpdateFailed: any other fetch failure.
        """
        try:
            devices = await self._api.async_get_devices()
            profiles = await self._api.async_get_profiles()
        except ControlDAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ControlDApiError as err:
            raise UpdateFailed(f"Error fetching ControlD data: {err}") from err

        now = time.time()
        endpoints: list[EndpointState] = []
        for dev in devices:
            endpoints.append(await self._async_endpoint_state(dev, now))

        summaries = _build_summaries(endpoints, profiles)
        return HealthData(endpoints=endpoints, summaries=summaries)

    async def _async_endpoint_state(
        self, dev: dict[str, Any], now: float
    ) -> EndpointState:
        """Compute one endpoint's online state and attributes.

        Liveness mirrors the proven sync scripts: a ctrld agent counts as
        online while its heartbeat is younger than 48h; an agentless
        endpoint counts as online while its most recent query (from
        ``GET /access``) is younger than 30 days.

        :raises ConfigEntryAuthFailed: the token is no longer valid.
        """
        pk = dev.get("PK")
        ctrld = dev.get("ctrld") or {}
        has_agent = bool(ctrld.get("version") or ctrld.get("last_fetch"))
        last_fetch = ctrld.get("last_fetch")
        profile = (dev.get("profile") or {}).get("name")

        attributes: dict[str, Any] = {
            "endpoint_id": pk,
            "profile": profile,
            "client_count": dev.get("client_count"),
            "resolvers": _resolver_summary(dev),
            "agent_installed": has_agent,
            "agent_version": ctrld.get("version"),
            "update_status": ctrld.get("update_status"),
            "last_heartbeat_hours": (
                round((now - last_fetch) / 3600.0, 1) if last_fetch else None
            ),
            "os": (dev.get("host_metadata") or {}).get("os"),
        }

        if has_agent:
            online = bool(last_fetch) and (now - last_fetch) / 3600.0 < AGENT_STALE_HOURS
        else:
            last_access_days = await self._async_last_access_days(pk)
            attributes["last_access_days"] = last_access_days
            online = last_access_days is not None and last_access_days < ACCESS_STALE_DAYS

        return EndpointState(
            pk=pk,
            name=str(dev.get("name") or pk),
            online=online,
            attributes=attributes,
        )

    async def _async_last_access_days(self, device_pk: int | str) -> float | None:
        """Return days since the endpoint last saw a query, or None.

        A failed lookup is logged and treated as unknown (None), never
        fatal: one endpoint's access error must not take down the whole
        health refresh.

        :param device_pk: ControlD endpoint primary key.
        """
        try:
            ips = await self._api.async_get_access_ips(device_pk)
        except ControlDAuthError:
            raise
        except ControlDApiError as err:
            _LOGGER.debug("Access lookup failed for endpoint %s: %s", device_pk, err)
            return None
        stamps = [ip.get("ts") for ip in ips if isinstance(ip, dict) and ip.get("ts")]
        if not stamps:
            return None
        return round((time.time() - max(stamps)) / 86400.0, 1)


def _resolver_summary(dev: dict[str, Any]) -> dict[str, Any]:
    """Return a compact view of an endpoint's resolvers."""
    resolvers = dev.get("resolvers") or {}
    return {
        key: resolvers.get(key)
        for key in ("doh", "dot", "v4", "v6", "uid")
        if resolvers.get(key)
    }


def _build_summaries(
    endpoints: list[EndpointState], profiles: list[dict[str, Any]]
) -> dict[str, SummaryState]:
    """Compute the account-level summary sensors.

    :param endpoints: computed endpoint states.
    :param profiles: raw profile list from ``GET /profiles``.
    """
    online = [e for e in endpoints if e.online]
    offline = [e.name for e in endpoints if not e.online]
    updates = [
        e.name for e in endpoints if e.attributes.get("update_status") == "available"
    ]
    stale = [
        f"{e.name} ({e.attributes.get('last_heartbeat_hours')}h)"
        for e in endpoints
        if e.attributes.get("agent_installed")
        and (e.attributes.get("last_heartbeat_hours") or 0) > AGENT_STALE_HOURS
    ]
    clients = sum(e.attributes.get("client_count") or 0 for e in endpoints)

    profile_attrs: dict[str, Any] = {}
    for prof in profiles:
        profile = prof.get("profile") or {}
        profile_attrs[prof.get("name")] = {
            "filters": (profile.get("flt") or {}).get("count"),
            "custom_filters": (profile.get("cflt") or {}).get("count"),
            "rules": (profile.get("rule") or {}).get("count"),
            "services": (profile.get("svc") or {}).get("count"),
        }

    return {
        "endpoints_online": SummaryState(len(online), {"total": len(endpoints), "offline": offline}),
        "clients_configured": SummaryState(clients),
        "agents_update_available": SummaryState(len(updates), {"devices": updates}),
        "agents_stale": SummaryState(len(stale), {"devices": stale, "threshold_hours": AGENT_STALE_HOURS}),
        "profiles": SummaryState(len(profiles), profile_attrs),
    }


# ---------------------------------------------------------------------------
# Analytics coordinators
# ---------------------------------------------------------------------------


class ControlDAnalyticsCoordinator(DataUpdateCoordinator[AnalyticsData]):
    """Fetch and aggregate the ControlD activity-log CSV for one window.

    Two instances are created with different windows and intervals:

    * 1h window (cheap, ~2 MB) for the per-hour rate sensors.
    * 24h window (~50 MB) for totals, block rate, and top lists.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: ControlDApi,
        *,
        window_hours: float,
        interval_option: str,
        default_interval: int,
        name: str,
    ) -> None:
        """Initialize the coordinator.

        :param hass: Home Assistant instance.
        :param entry: config entry (for interval options).
        :param api: ControlD API client.
        :param window_hours: CSV time window length in hours.
        :param interval_option: config option key for the poll interval.
        :param default_interval: fallback poll interval in seconds.
        :param name: coordinator name (for logs).
        """
        super().__init__(
            hass,
            _LOGGER,
            name=name,
            update_interval=timedelta(
                seconds=entry.options.get(interval_option, default_interval)
            ),
        )
        self._api = api
        self._window_hours = window_hours
        self._stats_endpoint: str | None = None

    async def _async_update_data(self) -> AnalyticsData:
        """Download the CSV window and aggregate it.

        The download streams to a temp file and the parse runs in an
        executor thread, so the event loop is never blocked and peak
        memory stays flat regardless of window size.

        :raises ConfigEntryAuthFailed: the token is no longer valid.
        :raises UpdateFailed: the fetch or parse failed.
        """
        if self._stats_endpoint is None:
            try:
                user = await self._api.async_get_user()
            except ControlDAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except ControlDApiError as err:
                raise UpdateFailed(f"Error resolving analytics endpoint: {err}") from err
            stats_endpoint = user.get("stats_endpoint")
            if not stats_endpoint:
                raise UpdateFailed(
                    "This ControlD account exposes no analytics stats_endpoint"
                )
            self._stats_endpoint = stats_endpoint

        end = dt_util.now()
        start = end - timedelta(hours=self._window_hours)
        fd, path = tempfile.mkstemp(suffix=".csv", prefix="controld_activity_")
        os.close(fd)
        try:
            try:
                await self._api.async_download_activity_csv(
                    self._stats_endpoint, start, end, path
                )
            except ControlDAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except ControlDApiError as err:
                raise UpdateFailed(f"Error downloading analytics CSV: {err}") from err
            return await self.hass.async_add_executor_job(
                parse_activity_csv, path, self._window_hours
            )
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass