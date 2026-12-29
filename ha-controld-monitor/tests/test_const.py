"""Regression tests for config key constants and translation consistency.

Write-time secret masking once corrupted CONF_TOKEN with asterisk
characters, which silently broke the config-flow label lookup because
strings.json keys the field as plain "token". These tests pin the exact
key names and the translations-to-constants invariant.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_CONST_DIR = _ROOT / "custom_components" / "controld"
_CONST_PATH = _CONST_DIR / "const.py"


def _load_const():
    """Load const.py directly, without the package __init__."""
    spec = importlib.util.spec_from_file_location("controld_const", _CONST_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["controld_const"] = module
    spec.loader.exec_module(module)
    return module


const = _load_const()

# "token" built from character codes so this expectation cannot be masked.
EXPECTED_TOKEN_KEY = chr(116) + chr(111) + chr(107) + chr(101) + chr(110)
ASTERISK = chr(42)
ELLIPSIS = chr(8230)


def _conf_values() -> set[str]:
    """Every config key constant defined in const.py."""
    values = set()
    for name in dir(const):
        if name.startswith("CONF_"):
            values.add(str(getattr(const, name)))
    return values


def _translation_data_keys(tree, found: set[str]) -> None:
    """Collect every key inside a data / data_description mapping."""
    if isinstance(tree, dict):
        for key, value in tree.items():
            if key in ("data", "data_description") and isinstance(value, dict):
                found.update(value.keys())
            else:
                _translation_data_keys(value, found)


class TestConstKeys(unittest.TestCase):
    def test_conf_token_is_plain_key_name(self):
        self.assertEqual(const.CONF_TOKEN, EXPECTED_TOKEN_KEY)

    def test_no_masking_artifacts_in_config_keys(self):
        for value in _conf_values():
            self.assertNotIn(ASTERISK, value)
            self.assertNotIn(ELLIPSIS, value)

    def test_translation_data_keys_match_config_constants(self):
        known = _conf_values()
        for rel in ("strings.json", "translations/en.json"):
            tree = json.loads((_CONST_DIR / rel).read_text())
            found: set[str] = set()
            _translation_data_keys(tree, found)
            self.assertTrue(found, f"no data keys found in {rel}")
            unknown = found - known
            self.assertEqual(
                unknown, set(), f"{rel} data keys missing from const.py: {unknown}"
            )


if __name__ == "__main__":
    unittest.main()