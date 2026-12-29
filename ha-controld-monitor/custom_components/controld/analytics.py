"""Pure aggregation for ControlD activity-log CSVs.

Deliberately free of Home Assistant and relative imports so this module
can be unit-tested with plain Python and reused by external scripts.

The activity-log CSV is the ONLY analytics source ControlD exposes (there
is no aggregate statistics API), so all DNS query/block statistics in
this integration are computed here, client-side.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

# Activity-log `action` enum: -1 failed, 0 blocked, 1 bypassed,
# 2 redirected (IP), 3 redirected (location)
ACTION_NAMES = {
    "-1": "failed",
    "0": "blocked",
    "1": "bypassed",
    "2": "redirect_ip",
    "3": "redirect_loc",
}

ACTION_BLOCKED = "0"

TOP_N = 10

CSV_HEADER_HINT = "clientId"  # first column of a ControlD activity-log CSV


@dataclass(frozen=True)
class AnalyticsData:
    """Aggregated DNS analytics for one CSV time window."""

    queries: int
    blocked: int
    by_action: dict[str, int] = field(default_factory=dict)
    top_queried: list[list[Any]] = field(default_factory=list)
    top_blocked: list[list[Any]] = field(default_factory=list)
    top_filters: list[list[Any]] = field(default_factory=list)
    top_clients: list[list[Any]] = field(default_factory=list)
    window_hours: float = 0.0


def parse_activity_csv(path: str, window_hours: float = 0.0) -> AnalyticsData:
    """Aggregate an activity-log CSV without holding rows in memory.

    Only counters and small top-N lists are kept, so peak memory stays
    flat regardless of row count (the 24h window runs ~200k rows).

    :param path: local path to the downloaded CSV.
    :param window_hours: window length, recorded on the result.
    :returns: aggregated :class:`AnalyticsData`.
    """
    total = 0
    blocked = 0
    by_action: Counter[str] = Counter()
    top_queried: Counter[str] = Counter()
    top_blocked: Counter[str] = Counter()
    top_filters: Counter[str] = Counter()
    top_clients: Counter[str] = Counter()

    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            total += 1
            action = (row.get("action") or "").strip()
            by_action[ACTION_NAMES.get(action, f"action_{action}")] += 1

            question = (row.get("question") or "").strip().lower()
            if question:
                top_queried[question] += 1

            if action == ACTION_BLOCKED:
                blocked += 1
                if question:
                    top_blocked[question] += 1
                trigger = (row.get("triggerValue") or "").strip()
                if trigger:
                    top_filters[trigger] += 1

            client = (
                (row.get("clientId") or "").strip()
                or (row.get("sourceIp") or "").strip()
                or "?"
            )
            top_clients[client] += 1

    return AnalyticsData(
        queries=total,
        blocked=blocked,
        by_action=dict(by_action),
        top_queried=[list(item) for item in top_queried.most_common(TOP_N)],
        top_blocked=[list(item) for item in top_blocked.most_common(TOP_N)],
        top_filters=[list(item) for item in top_filters.most_common(TOP_N)],
        top_clients=[list(item) for item in top_clients.most_common(TOP_N)],
        window_hours=window_hours,
    )