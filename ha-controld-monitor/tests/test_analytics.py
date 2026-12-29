"""Unit tests for the ControlD activity-log CSV aggregator.

analytics.py is deliberately free of Home Assistant imports, so these
tests run with plain Python: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

_ANALYTICS_PATH = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "controld"
    / "analytics.py"
)


def _load_analytics():
    """Load analytics.py directly, without the package __init__."""
    spec = importlib.util.spec_from_file_location("controld_analytics", _ANALYTICS_PATH)
    module = importlib.util.module_from_spec(spec)
    # Register before exec: dataclasses introspection needs the module
    # to be resolvable via sys.modules.
    sys.modules["controld_analytics"] = module
    spec.loader.exec_module(module)
    return module


analytics = _load_analytics()

HEADER = "ts,clientId,sourceIp,question,action,triggerValue"


def _write_csv(rows: list[str]) -> str:
    """Write a synthetic activity-log CSV and return its path."""
    fd, path = tempfile.mkstemp(suffix=".csv", prefix="controld_test_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(HEADER + "\n")
        for row in rows:
            fh.write(row + "\n")
    return path


class ParseActivityCsvTests(unittest.TestCase):
    """Aggregation correctness for parse_activity_csv."""

    def test_counts_and_action_breakdown(self) -> None:
        path = _write_csv(
            [
                "2026-12-29T00:00:00Z,c1,10.0.0.1,example.com,1,",
                "2026-12-29T00:00:01Z,c1,10.0.0.1,ads.example.net,0,filter-1",
                "2026-12-29T00:00:02Z,c2,10.0.0.2,example.com,1,",
                "2026-12-29T00:00:03Z,c2,10.0.0.2,tracker.io,0,filter-2",
                "2026-12-29T00:00:04Z,,10.0.0.3,example.com,-1,",
            ]
        )
        try:
            data = analytics.parse_activity_csv(path, window_hours=24.0)
        finally:
            os.unlink(path)

        self.assertEqual(data.queries, 5)
        self.assertEqual(data.blocked, 2)
        self.assertEqual(data.by_action.get("blocked"), 2)
        self.assertEqual(data.by_action.get("bypassed"), 2)
        self.assertEqual(data.by_action.get("failed"), 1)
        self.assertEqual(data.window_hours, 24.0)

    def test_top_lists_and_ranking(self) -> None:
        path = _write_csv(
            [
                "2026-12-29T00:00:00Z,c1,10.0.0.1,ads.example.net,0,filter-ads",
                "2026-12-29T00:00:01Z,c1,10.0.0.1,ADS.example.NET,0,filter-ads",
                "2026-12-29T00:00:02Z,c1,10.0.0.1,example.com,1,",
                "2026-12-29T00:00:03Z,c2,10.0.0.2,tracker.io,0,filter-ads",
            ]
        )
        try:
            data = analytics.parse_activity_csv(path, window_hours=1.0)
        finally:
            os.unlink(path)

        # Questions are lowercased before counting, so the two casings merge.
        self.assertEqual(data.top_queried[0], ["ads.example.net", 2])
        self.assertEqual(data.top_blocked[0], ["ads.example.net", 2])
        self.assertEqual(data.top_filters[0], ["filter-ads", 3])
        # clientId present -> used; sourceIp only used as fallback.
        self.assertEqual(data.top_clients[0], ["c1", 3])

    def test_client_ip_fallback(self) -> None:
        path = _write_csv(
            [
                "2026-12-29T00:00:00Z,,10.0.0.9,example.com,1,",
            ]
        )
        try:
            data = analytics.parse_activity_csv(path, window_hours=1.0)
        finally:
            os.unlink(path)
        self.assertEqual(data.top_clients[0], ["10.0.0.9", 1])

    def test_empty_csv_header_only(self) -> None:
        path = _write_csv([])
        try:
            data = analytics.parse_activity_csv(path, window_hours=24.0)
        finally:
            os.unlink(path)
        self.assertEqual(data.queries, 0)
        self.assertEqual(data.blocked, 0)
        self.assertEqual(data.by_action, {})
        self.assertEqual(data.top_queried, [])

    def test_top_n_capped_at_ten(self) -> None:
        rows = [
            f"2026-12-29T00:00:{i:02d}Z,c{i},10.0.0.{i},domain{i}.example,1,"
            for i in range(15)
        ]
        path = _write_csv(rows)
        try:
            data = analytics.parse_activity_csv(path, window_hours=1.0)
        finally:
            os.unlink(path)
        self.assertEqual(data.queries, 15)
        self.assertEqual(len(data.top_queried), 10)

    def test_unknown_action_bucketed(self) -> None:
        path = _write_csv(
            [
                "2026-12-29T00:00:00Z,c1,10.0.0.1,example.com,9,",
            ]
        )
        try:
            data = analytics.parse_activity_csv(path, window_hours=1.0)
        finally:
            os.unlink(path)
        self.assertEqual(data.by_action.get("action_9"), 1)


if __name__ == "__main__":
    unittest.main()