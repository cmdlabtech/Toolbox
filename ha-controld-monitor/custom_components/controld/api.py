"""Async client for the ControlD public API.

Ported from the proven ControlD sync scripts. Read-only operations only:
the integration monitors; it never mutates the account.

Response envelope: ControlD answers with ``{"body": ..., "success": true}``
and reports API-level failures as ``{"success": false, "error": {...}}``
with HTTP 200, so both layers are checked.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any

import aiohttp

from .const import (
    API_BASE,
    ANALYTICS_CSV_URL,
    CSV_TIME_FORMAT,
    CSV_TIMEOUT_S,
    ERR_INVALID_SESSION,
    MAX_RETRIES,
    REQUEST_TIMEOUT_S,
    RETRY_BACKOFF_S,
)

_LOGGER = logging.getLogger(__name__)


class ControlDApiError(Exception):
    """Base error for ControlD API failures."""


class ControlDAuthError(ControlDApiError):
    """The API token is invalid, revoked, or the session was invalidated."""


class ControlDConnectionError(ControlDApiError):
    """Network-level failure talking to ControlD."""


class ControlDApi:
    """Minimal async client for the ControlD public API.

    All calls are GET requests; the integration is monitoring-only.
    """

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        """Initialize the client.

        :param session: shared aiohttp session (HA's clientsession).
        :param token: ControlD API token (read-only is sufficient).
        """
        self._session = session
        self._token = str(token)

    def _headers(self) -> dict[str, str]:
        """Return request headers with the auth scheme attached."""
        return {"Authorization": "Bearer " + self._token}

    async def _request(
        self, method: str, url: str, *, timeout_s: int = REQUEST_TIMEOUT_S
    ) -> Any:
        """Perform a request against the ControlD API with bounded retries.

        ControlD's edge intermittently rejects valid tokens with
        HTTP 400 / code 40001 ("Invalid session") during bad windows, so
        those are retried with backoff; a persistent 40001 (or 401/403)
        is surfaced as :class:`ControlDAuthError` after the final attempt.

        :return: the unwrapped ``body`` of the response envelope.
        :raises ControlDAuthError: the token is not accepted.
        :raises ControlDConnectionError: the network request failed.
        :raises ControlDApiError: any other API-level failure.
        """
        last_exc: ControlDApiError | None = None
        for attempt in range(MAX_RETRIES):
            try:
                async with self._session.request(
                    method,
                    url,
                    headers=self._headers(),
                    timeout=aiohttp.ClientTimeout(total=timeout_s),
                ) as resp:
                    if resp.status in (401, 403):
                        raise ControlDAuthError(
                            f"ControlD rejected the token (HTTP {resp.status})"
                        )
                    text = await resp.text()
                    if resp.status >= 500:
                        # Server-side blip: retryable.
                        last_exc = ControlDApiError(
                            f"ControlD API HTTP {resp.status}"
                        )
                    else:
                        try:
                            data = json.loads(text)
                        except ValueError:
                            data = None
                        if isinstance(data, dict) and data.get("success") is False:
                            error = data.get("error") or {}
                            message = str(error.get("message", "unknown error"))
                            if error.get("code") == ERR_INVALID_SESSION:
                                # Retryable: ControlD's edge intermittently
                                # rejects valid tokens with 40001. A token
                                # that stays invalid across all attempts is
                                # surfaced as an auth failure.
                                last_exc = ControlDAuthError(
                                    f"ControlD session invalid: {message}"
                                )
                            else:
                                raise ControlDApiError(f"ControlD error: {message}")
                        elif resp.status >= 400:
                            raise ControlDApiError(
                                f"ControlD API HTTP {resp.status}: {text[:120]}"
                            )
                        else:
                            body = data.get("body") if isinstance(data, dict) else None
                            return body if body is not None else data
            except ControlDAuthError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                last_exc = ControlDConnectionError(f"ControlD connection failed: {exc}")

            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(RETRY_BACKOFF_S * (attempt + 1))
        raise last_exc or ControlDApiError("ControlD request failed")

    async def async_get_user(self) -> dict[str, Any]:
        """Return account info, including ``stats_endpoint`` for analytics.

        :raises ControlDAuthError: the token is not accepted.
        """
        body = await self._request("get", f"{API_BASE}/users")
        if not isinstance(body, dict):
            raise ControlDApiError("Unexpected /users response shape")
        return body

    async def async_get_devices(self) -> list[dict[str, Any]]:
        """Return all endpoints (devices).

        ``?last_activity=1`` is passed because the ``last_activity`` and
        ``clients`` fields are being removed from the default response.

        :raises ControlDApiError: the API call failed.
        """
        body = await self._request("get", f"{API_BASE}/devices?last_activity=1")
        devices = body.get("devices") if isinstance(body, dict) else None
        if not isinstance(devices, list):
            raise ControlDApiError("Unexpected /devices response shape")
        return devices

    async def async_get_profiles(self) -> list[dict[str, Any]]:
        """Return all profiles.

        :raises ControlDApiError: the API call failed.
        """
        body = await self._request("get", f"{API_BASE}/profiles")
        profiles = body.get("profiles") if isinstance(body, dict) else None
        if not isinstance(profiles, list):
            raise ControlDApiError("Unexpected /profiles response shape")
        return profiles

    async def async_get_access_ips(self, device_pk: int | str) -> list[dict[str, Any]]:
        """Return the latest queried/authorized IPs for one endpoint.

        Used for agentless-endpoint liveness. The response schema is
        undocumented; treat entries as dicts with an optional ``ts``.

        :raises ControlDApiError: the API call failed.
        """
        body = await self._request(
            "get", f"{API_BASE}/access?device_id={device_pk}"
        )
        ips = body.get("ips") if isinstance(body, dict) else None
        return ips if isinstance(ips, list) else []

    async def async_download_activity_csv(
        self,
        stats_endpoint: str,
        start: datetime,
        end: datetime,
        dest_path: str,
    ) -> None:
        """Stream the activity-log CSV for a time window to a local file.

        The 24h window can be ~50 MB, so the response is streamed to disk
        instead of buffered in memory. Callers must parse the file and
        delete it.

        :param stats_endpoint: account analytics host (e.g. ``america``).
        :param start: window start (UTC).
        :param end: window end (UTC).
        :param dest_path: local file path to write the CSV to.
        :raises ControlDAuthError: the token is not accepted.
        :raises ControlDConnectionError: the download failed.
        :raises ControlDApiError: the API returned an error status.
        """
        url = (
            ANALYTICS_CSV_URL.format(stats_endpoint=stats_endpoint)
            + f"?startTime={start.strftime(CSV_TIME_FORMAT)}"
            + f"&endTime={end.strftime(CSV_TIME_FORMAT)}"
        )
        try:
            async with self._session.get(
                url,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=CSV_TIMEOUT_S),
            ) as resp:
                if resp.status in (401, 403):
                    raise ControlDAuthError(
                        f"Analytics CSV rejected the token (HTTP {resp.status})"
                    )
                if resp.status >= 400:
                    raise ControlDApiError(
                        f"Analytics CSV HTTP {resp.status}"
                    )
                with open(dest_path, "wb") as fh:
                    async for chunk in resp.content.iter_chunked(65536):
                        fh.write(chunk)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise ControlDConnectionError(f"Analytics CSV download failed: {exc}") from exc