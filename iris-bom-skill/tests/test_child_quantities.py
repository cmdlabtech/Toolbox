"""Tests for child quantities in the .isf.

A spec line gives the total quantity. Iris stores an EQPART's PRT_QTY as the
quantity per parent device. All ids and part numbers are synthetic.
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


class ChildQuantities(Base):
    def setUp(self):
        super().setUp()
        self.args, self.paths = self.fake()
        self.template = fixtures.make_template(self.dir / "template.isf")
        fixtures.add_full_price_list(self.dir / "fake" / "Intangi" / "cache")
        self.out = self.dir / "out"
        self.path = self.out / "P.isf"

    def build(self, lines, *extra):
        spec = {"project": "P", "sites": [{"name": "S", "lines": lines}]}
        return run_cli(*self.args, "build", "--spec", str(self.write_spec(spec)), "--out", str(self.out),
                       "--template", str(self.template), "--isf", "--price-list", fixtures.FULL_PRICE_LIST, *extra)

    def parts(self):
        """[(device quantity multiplier, [(part number, PRT_QTY, SOURCE)])] per equipment."""
        root = isf.decode_isf(self.path).root
        result = []
        for eq in root.iter_descendants():
            if eq.tag != "EQUIPMENT":
                continue
            multiplier = [p.text_of("VALUE") for p in eq.find("PROPERTYS").findall("PROPERTY")
                          if p.text_of("LABEL") == "Quantity Multiplier"]
            parts = [(e.text_of("PRT_NUM"), int(e.text_of("PRT_QTY")), e.text_of("SOURCE"))
                     for e in eq.find("EQPARTS").findall("EQPART")]
            result.append((int(multiplier[0]), parts))
        return result

    def test_two_psus_per_switch(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-SW-24B", "qty": 20},
            {"sku": "FAKE-PSU-2", "qty": 40, "parent": "FAKE-SW-24B"},
            {"sku": "FAKE-SW-24A", "qty": 2, "power_cord": "Cord, US, C13"},
            {"sku": "FAKE-PSU-2", "qty": 4, "parent": "FAKE-SW-24A"},
        ], "--format", "csv")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(sorted(self.parts()), [
            (2, [("FAKE-SW-24A", 1, "1"), ("FAKE-PSU-2", 2, "3")]),
            (20, [("FAKE-SW-24B", 1, "1"), ("FAKE-PSU-2", 2, "3")]),
        ])
        # Exports keep the spec's totals.
        csv_text = (self.out / "P-bom.csv").read_text()
        psu_rows = [r for r in csv_text.splitlines() if "FAKE-PSU-2" in r]
        self.assertEqual(len(psu_rows), 2, csv_text)
        self.assertTrue(any(",40," in r for r in psu_rows), psu_rows)
        self.assertTrue(any(",4," in r for r in psu_rows), psu_rows)

    def test_large_quantity_per_parent(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-SW-24B", "qty": 1},
            {"sku": "FAKE-SUB-3Y", "qty": 157, "parent": "FAKE-SW-24B"},
            {"sku": "FAKEAP7-US", "qty": 3},
            {"sku": "FAKE-SUB-3Y", "qty": 471, "parent": "FAKEAP7-US"},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(sorted(self.parts()), [
            (1, [("FAKE-SW-24B", 1, "1"), ("FAKE-SUB-3Y", 157, "3")]),
            (3, [("FAKEAP7-US", 1, "1"), ("FAKE-SUB-3Y", 157, "3")]),
        ])

    def test_csv_spec_also_gives_totals(self):
        spec = self.dir / "csv-spec.csv"
        spec.write_text("sku,qty,parent\nFAKE-SW-24B,5,\nFAKE-PSU-2,10,FAKE-SW-24B\n")
        self.assertEqual(
            run_cli(*self.args, "build", "--spec", str(spec), "--out", str(self.out),
                    "--template", str(self.template), "--isf", "--no-exports")[0],
            0,
        )
        root = isf.decode_isf(self.out / "csv-spec.isf").root
        qty = {e.text_of("PRT_NUM"): e.text_of("PRT_QTY") for e in root.iter_descendants() if e.tag == "EQPART"}
        self.assertEqual(qty, {"FAKE-SW-24B": "1", "FAKE-PSU-2": "2"})

    def test_indivisible_total_fails_without_rounding(self):
        # Includes a child with fewer units than parents: 2 PSUs for 3 switches.
        for parent_qty, child_qty in ((3, 7), (3, 2)):
            with self.subTest(parent_qty=parent_qty, child_qty=child_qty):
                code, _, stderr = self.build([
                    {"sku": "FAKE-SW-24B", "qty": parent_qty},
                    {"sku": "FAKE-PSU-2", "qty": child_qty, "parent": "FAKE-SW-24B"},
                ])
                self.assertEqual(code, cli.EXIT_ISF_ERRORS)
                self.assertIn(
                    f"child FAKE-PSU-2 of FAKE-SW-24B: total quantity {child_qty} cannot be split evenly "
                    f"across {parent_qty} parent device(s)", stderr)
                self.assertFalse(self.path.exists())

    def test_decode_and_roundtrip_show_the_quantities(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-SW-24B", "qty": 4},
            {"sku": "FAKE-PSU-2", "qty": 8, "parent": "FAKE-SW-24B"},
            {"sku": "FAKE-SUB-3Y", "qty": 628, "parent": "FAKE-SW-24B"},
        ])
        self.assertEqual(code, 0, stderr)
        xml = self.dir / "P.xml"
        code, _, stderr = run_cli(*self.args, "decode", str(self.path), "-o", str(xml))
        self.assertEqual(code, 0, stderr)
        text = xml.read_text()
        self.assertIn("<PRT_NUM>FAKE-PSU-2</PRT_NUM>\n<UOM_QTY>0</UOM_QTY>\n<PRT_QTY>2</PRT_QTY>", text)
        self.assertIn("<PRT_NUM>FAKE-SUB-3Y</PRT_NUM>\n<UOM_QTY>0</UOM_QTY>\n<PRT_QTY>157</PRT_QTY>", text)
        code, stdout, stderr = run_cli(*self.args, "roundtrip", str(self.path))
        self.assertEqual(code, 0, stderr)
        self.assertIn("parse+serialize identical: True", stdout)
        again = self.dir / "again.isf"
        code, _, stderr = run_cli(*self.args, "encode", str(xml), "--like", str(self.path), "-o", str(again))
        self.assertEqual(code, 0, stderr)
        self.assertEqual(again.read_bytes(), self.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
