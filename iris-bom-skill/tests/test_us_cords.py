"""Tests for US regulatory domain and per-model US power cord choice.

Fixtures are synthetic and shaped like the real catalog's structure
(tests/fixtures.py, add_cord_rules). Every id and part number is invented.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli, isf  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402

C13 = "Pwr Cord, US, C13"
C15 = "Pwr Cord, 10A/250V, 2.5m, US/Canada C15 HighTemp"
SLOT0, SLOT1 = str((1 << 16) | 31), str((3 << 16) | 31)


class UsCordBase(Base):
    def setUp(self):
        super().setUp()
        self.args, self.paths = self.fake()
        fixtures.add_cord_rules(self.paths["cache"])
        self.template = fixtures.make_template(self.dir / "template.isf")
        self.out = self.dir / "out"

    def build(self, lines, *extra, **spec_kw):
        spec = {"project": "P", "sites": [{"name": "S", "lines": lines}], **spec_kw}
        code, stdout, stderr = run_cli(*self.args, "build", "--spec", str(self.write_spec(spec)),
                                       "--out", str(self.out), "--template", str(self.template),
                                       "--isf", "--no-exports", *extra)
        return code, stdout, stderr

    def equipment(self):
        root = isf.decode_isf(self.out / "P.isf").root
        eqs = []
        for site in root.find("SITES").findall("SITE"):
            eqs += site.find("DESIGNSET").find("EQUIPMENTS").findall("EQUIPMENT")
        return eqs

    def cord_values(self, eq):
        return {p.text_of("PROPERTYID"): p.text_of("VALUE")
                for p in eq.find("PROPERTYS").findall("PROPERTY")
                if p.text_of("LABEL") == "Power Cord Selection"}

    def child_parts(self, eq):
        return [e.text_of("PRT_NUM") for e in eq.find("EQPARTS").findall("EQPART")]


class PerModelCordChoice(UsCordBase):
    def test_c13_model_gets_the_us_c13_cord(self):
        code, stdout, stderr = self.build([{"sku": "FAKE-EX-48T", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        cords = self.cord_values(self.equipment()[0])
        self.assertEqual(cords, {SLOT0: C13, SLOT1: C13})
        self.assertIn(f"note: S: FAKE-EX-48T: regulatory domain no regulatory domain picker; "
                      f"power cord slot 1: {C13}; slot 3: {C13}", stdout)

    def test_c15_model_gets_the_us_c15_hightemp_cord(self):
        code, stdout, stderr = self.build([{"sku": "FAKE-EX-48MP", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.cord_values(self.equipment()[0]), {SLOT0: C15, SLOT1: C15})

    def test_two_power_supply_rules_stop_and_list_candidates(self):
        code, _, stderr = self.build([{"sku": "FAKE-EX-48XP", "qty": 1}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS)
        self.assertIn("FAKE-EX-48XP: stop and ask", stderr)
        self.assertIn(C13, stderr)
        self.assertIn(C15, stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_dc_model_stops_and_lists_candidates(self):
        code, _, stderr = self.build([{"sku": "FAKE-EX-48T-DC", "qty": 1}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS)
        self.assertIn("FAKE-EX-48T-DC: stop and ask", stderr)
        self.assertIn(C13, stderr)
        self.assertIn(C15, stderr)

    def test_explicit_power_cord_overrides_the_model_rules(self):
        code, _, stderr = self.build([{"sku": "FAKE-EX-48MP", "qty": 1, "power_cord": C13}])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.cord_values(self.equipment()[0]), {SLOT0: C13, SLOT1: C13})

    def test_explicit_power_cord_resolves_an_ambiguous_model(self):
        code, _, stderr = self.build([{"sku": "FAKE-EX-48XP", "qty": 1, "power_cord": C15}])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.cord_values(self.equipment()[0]), {SLOT0: C15, SLOT1: C15})

    def test_no_selection_override_is_rejected(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-EX-48T", "qty": 1, "power_cord": "No selection at this time (no changes in BOM)"}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS)
        self.assertIn('leaves \'Power Cord Selection\' on "No selection"', stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_no_cord_slot_is_left_on_no_selection(self):
        code, _, stderr = self.build([{"sku": "FAKE-EX-48T", "qty": 1}, {"sku": "FAKE-EX-48MP", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        for eq in self.equipment():
            for value in self.cord_values(eq).values():
                self.assertNotRegex(value, r"(?i)^\s*no selection")


class OpticsNeverGetACord(UsCordBase):
    OPTICS = ["FAKE-SFPP-10G-SR", "FAKE-QSFP-100G-SR4", "FAKE-100G-DAC-1M"]

    def test_optics_under_a_switch_get_no_cord(self):
        lines = [{"sku": "FAKE-EX-48MP", "qty": 1}]
        lines += [{"sku": o, "qty": 2, "parent": "FAKE-EX-48MP"} for o in self.OPTICS]
        lines += [{"sku": o, "qty": 1} for o in self.OPTICS]
        code, _, stderr = self.build(lines)
        self.assertEqual(code, 0, stderr)
        root = isf.decode_isf(self.out / "P.isf").root
        parts = [e.text_of("PRT_NUM") for e in root.iter_descendants() if e.tag == "EQPART"]
        self.assertFalse([p for p in parts if "PWR" in p.upper() or "CORD" in p.upper()], parts)
        for eq in self.equipment():
            if eq.text_of("PRODUCTID") != fixtures.CORD_FAMILY_ID:
                self.assertEqual(self.cord_values(eq), {})
        # Each optic appears only as itself, never with a cord attached.
        self.assertEqual(sorted(set(parts) - {"FAKE-EX-48MP"}), sorted(self.OPTICS))


class UsRegionRules(UsCordBase):
    def test_cli_region_default_is_us(self):
        build = cli._parser()._subparsers._group_actions[0].choices["build"]
        region = next(a for a in build._actions if "--region" in a.option_strings)
        self.assertIsNone(region.default)  # omitted: the spec's region, else US
        self.assertIn("default US", region.help)
        code, stdout, stderr = self.build([{"sku": "FAKE-EX-48T", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("was requested", stderr)
        self.assertEqual(self.cord_values(self.equipment()[0])[SLOT0], C13)

    def test_non_us_region_warns_and_uses_us(self):
        code, _, stderr = self.build([{"sku": "FAKEAP7-US", "qty": 1}], "--region", "EU")
        self.assertEqual(code, 0, stderr)
        self.assertIn("warning: region EU was requested; US regulatory domain and US power cords are always used",
                      stderr)
        values = [(p.text_of("LABEL"), p.text_of("VALUE"))
                  for eq in self.equipment() for p in eq.find("PROPERTYS").findall("PROPERTY")]
        self.assertIn(("Fake Regulatory Domain / Region:", "US"), values)

    def test_us_domain_that_cannot_be_set_fails(self):
        code, _, stderr = self.build([{"sku": "FAKEAP9-WW", "qty": 1}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS)
        self.assertIn("FAKEAP9-WW: 'Fake Regulatory Domain / Region:' has no option labeled 'US'; "
                      "the US regulatory domain could not be set", stderr)
        self.assertFalse((self.out / "P.isf").exists())


if __name__ == "__main__":
    unittest.main()
