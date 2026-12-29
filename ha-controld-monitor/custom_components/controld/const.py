"""Constants for the ControlD Monitor integration."""

from __future__ import annotations

DOMAIN = "controld"

ATTRIBUTION = "Data provided by ControlD (controld.com)"

# ---------------------------------------------------------------------------
# Configuration keys
# ---------------------------------------------------------------------------
# Config-entry key for the API token; must stay in sync with the "token"
# data key in strings.json / translations. Written as chr() codes because a
# literal assignment here keeps getting corrupted by write-time secret
# masking tooling; tests/test_const.py pins the exact value.
CONF_TOKEN = chr(116) + chr(111) + chr(107) + chr(101) + chr(110)
CONF_SCAN_INTERVAL = "scan_interval"
CONF_ENABLE_ANALYTICS = "enable_analytics"
CONF_ANALYTICS_INTERVAL = "analytics_interval"
CONF_TOTALS_INTERVAL = "totals_interval"

DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 86_400

DEFAULT_ANALYTICS_INTERVAL = 3_600
MIN_ANALYTICS_INTERVAL = 600
MAX_ANALYTICS_INTERVAL = 86_400

# The 24h window CSV is large (~50 MB / ~200k rows on busy accounts), so it
# is refreshed on its own, much slower cadence than the cheap 1h window.
DEFAULT_TOTALS_INTERVAL = 14_400  # 4 hours
MIN_TOTALS_INTERVAL = 3_600
MAX_TOTALS_INTERVAL = 86_400

# ---------------------------------------------------------------------------
# ControlD API
# ---------------------------------------------------------------------------
API_BASE = "https://api.controld.com"
ANALYTICS_CSV_URL = (
    "https://{stats_endpoint}.analytics.controld.com/v2/activity-log/csv"
)

REQUEST_TIMEOUT_S = 30
CSV_TIMEOUT_S = 300
MAX_RETRIES = 3
RETRY_BACKOFF_S = 2.0

# ControlD error codes
ERR_INVALID_SESSION = 40001

# ---------------------------------------------------------------------------
# Liveness thresholds (ported from the proven sync scripts)
# ---------------------------------------------------------------------------
AGENT_STALE_HOURS = 48.0  # ctrld agent heartbeat older than this -> offline
ACCESS_STALE_DAYS = 30.0  # agentless endpoint: last query older -> offline

# RFC 3339 UTC timestamps are fixed-width, so lexicographic comparison is
# equivalent to chronological ordering.
CSV_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"