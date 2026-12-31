"""Unresolved picker placement stops the build unless the line opts in. Fake catalogs only."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli, placement  # noqa: E402
from test_iris_bom import run_cli  # noqa: E402
from test_picker_resolution import PickerBase  # noqa: E402
from test_srx import props_of, site_of  # noqa: E402


class PickerStopTests(PickerBase):
    def setUp(self):
        super().setUp()
        self.args = self.setup_pickers()
        self.template = fixtures.make_template(self.dir / "template.isf")
        fixtures.add_full_price_list(self.dir / "fake" / "Intangi" / "cache")
        self.count = 0

    def run_build(self, data, *extra, csv_text=None):
        self.count += 1
        self.out = self.dir / f"result{self.count}"
        if csv_text is None:
            spec = self.write_spec(data)
        else:
            spec = self.dir / "P.csv"
            spec.write_text(csv_text)
        return run_cli(*self.args, "build", "--spec", str(spec), "--out", str(self.out),
                       "--template", str(self.template), "--isf", "--price-list", fixtures.FULL_PRICE_LIST, "--format", "csv", *extra)

    def build(self, lines, *extra):
        return self.run_build({"project": "P", "sites": [{"name": "S", "lines": lines}]}, *extra)

    def contents(self):
        ds = site_of(self.out / "P.isf")
        eqs = ds.find("EQUIPMENTS").findall("EQUIPMENT")
        misc = ds.find("MISCPARTS")
        return eqs, [(m.text_of("PARTID"), m.text_of("MISCPARTQTY"))
                     for m in (misc.findall("MISCPART") if misc is not None else [])]


class StopAndAsk(PickerStopTests):
    def test_lists_every_unresolved_part_across_sites_and_writes_no_isf(self):
        code, _, stderr = self.run_build({"project": "P", "sites": [
            {"name": "North", "lines": [
                {"sku": "FAKE-GW-1", "qty": 1},
                {"sku": "FAKE-MULTI-1", "qty": 1},
            ]},
            {"name": "South", "lines": [
                {"sku": "FAKE-SVC-XYZ", "qty": 2},
                {"sku": "FAKE-GW-1-PRO", "qty": 1},
            ]},
        ]}, "--allow-partial")
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertFalse((self.out / "P.isf").exists())
        self.assertIn("2 unresolved part(s)", stderr)
        self.assertIn("Stop and ask the user", stderr)
        north = next(l for l in stderr.splitlines() if "North: FAKE-MULTI-1:" in l)
        south = next(l for l in stderr.splitlines() if "South: FAKE-SVC-XYZ:" in l)
        for line in (north, south):
            for picker in ("product list", "Select Model", "Pre-Configured Bundles",
                           "Select Configuration", "Chassis / Bundle", "Select Bundle"):
                self.assertIn(picker, line)
            self.assertNotIn("Optional Transceivers", line)
        self.assertIn("Closest candidates:", north)
        self.assertIn("FAKE-MULTI-1 base (Select Configuration on FAKE-GW-1)", north)
        self.assertNotIn("Optional Transceivers", south)
        self.assertNotIn("North: FAKE-GW-1:", stderr)

    def test_no_candidates_when_nothing_is_similar(self):
        msg = placement.unresolved_message(self.index, [{
            "prefix": "S: ", "sku": "ZZZZ9999", "iris_sku": "ZZZZ9999", "reason": "unresolved",
        }], "US")
        self.assertIn("S: ZZZZ9999", msg)
        self.assertNotIn("Closest candidates", msg)

    def test_misc_opt_in_applies_only_to_that_line(self):
        code, stdout, stderr = self.build([
            {"sku": "FAKE-SVC-XYZ", "qty": 2, "placement": "misc"},
            {"sku": "FAKE-GW-1", "qty": 1},
        ])
        self.assertEqual(code, 0, stderr)
        eqs, misc = self.contents()
        self.assertEqual([e.text_of("PRODUCTID") for e in eqs], ["900301"])
        self.assertEqual(misc, [("930009", "2")])
        self.assertIn("FAKE-SVC-XYZ placed under Miscellaneous Parts", stdout)
        self.assertNotIn("warning:", stderr)

        code, _, stderr = self.build([
            {"sku": "FAKE-SVC-XYZ", "qty": 2, "placement": "misc"},
            {"sku": "FAKE-SVC-XYZ", "qty": 1},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("1 unresolved part(s)", stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_project_or_site_setting_is_not_an_opt_in(self):
        code, _, stderr = self.run_build({"project": "P", "placement": "misc", "sites": [
            {"name": "S", "placement": "misc", "lines": [{"sku": "FAKE-SVC-XYZ", "qty": 1}]}]})
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_csv_line_can_opt_in(self):
        code, _, stderr = self.run_build(None, csv_text="\n".join([
            "site,sku,qty,placement",
            "S,FAKE-GW-1,1,",
            "S,FAKE-SVC-XYZ,3,misc",
            ""]))
        self.assertEqual(code, 0, stderr)
        eqs, misc = self.contents()
        self.assertEqual(len(eqs), 1)
        self.assertEqual(misc, [("930009", "3")])

    def test_unknown_placement_and_missing_catalog_part_fail(self):
        code, _, stderr = self.build([{"sku": "FAKE-SVC-XYZ", "qty": 1, "placement": "loose"}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("unknown placement 'loose'", stderr)
        self.assertFalse((self.out / "P.isf").exists())

        code, _, stderr = self.build([{"sku": "FAKE-NOT-IN-CATALOG", "qty": 1, "placement": "misc"}])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("FAKE-NOT-IN-CATALOG is not in your Iris part catalog", stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_resolved_parts_children_and_normal_accessories_are_unchanged(self):
        code, stdout, stderr = self.build([
            {"sku": "FAKE-GW-1", "qty": 1},
            {"sku": "FAKE-SVC-XYZ", "qty": 1, "parent": "FAKE-GW-1"},
            {"sku": "FAKE-GW-1-PRO", "qty": 1},
            {"sku": "B-FAKE-GW-1-BND", "qty": 1},
            {"sku": "FAKE-GW-1-CFG2", "qty": 1},
            {"sku": "B-SRX1600-AC-EPRO3", "qty": 1},
            {"sku": "FAKE-DAC-1M", "qty": 2},
        ])
        self.assertEqual(code, 0, stderr)
        eqs, misc = self.contents()
        self.assertEqual([e.text_of("PRODUCTID") for e in eqs], ["900301"] * 4 + ["900201"])
        self.assertEqual(props_of(eqs[3])["Select Configuration"][0], "FAKE-GW-1-CFG2")
        self.assertEqual(
            [e.text_of("PRT_NUM") for e in eqs[0].find("EQPARTS").findall("EQPART")],
            ["FAKE-GW-1", "FAKE-SVC-XYZ"])
        self.assertEqual(misc, [("910006", "2")])
        self.assertNotIn("unresolved", stderr)
        self.assertNotIn("warning:", stderr)

    def test_catalog_support_services_remain_loose_parts(self):
        # The spec has no labor marker; labor is tracked outside the spec.
        # Existing catalog support services keep their previous placement.
        code, _, stderr = self.build([
            {"sku": "FAKE-GW-1", "qty": 1},
            {"sku": "FAKE-SVC-XYZ", "qty": 1, "description": "Professional services installation"},
        ], "--json")
        self.assertEqual(code, 0, stderr)
        _, misc = self.contents()
        self.assertEqual(misc, [("930009", "1")])


if __name__ == "__main__":
    unittest.main()
