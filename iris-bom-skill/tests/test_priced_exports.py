"""Exports built from the .isf, with 100% catalog pricing. Fake catalogs and prices only."""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402

SPEC = {
    "project": "Priced",
    "vendor": "juniper",
    "sites": [{"name": "Site 1", "lines": [
        {"sku": "FAKE-SW-24B", "qty": 2},
        {"sku": "FAKE-PSU-2", "qty": 2, "parent": "FAKE-SW-24B"},
        {"sku": "FAKEAP7-US", "qty": 4},
    ]}],
}


class PricedExports(Base):
    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        self.cache = paths["cache"]
        fixtures.add_full_price_list(self.cache)
        self.template = fixtures.make_template(self.dir / "template.isf")
        self.n = 0

    def build(self, spec=SPEC, *extra, template=True):
        self.n += 1
        self.out = self.dir / f"out{self.n}"
        args = ["build", "--spec", str(self.write_spec(spec)), "--out", str(self.out), "--format", "both"]
        if template:
            args += ["--template", str(self.template)]
        return run_cli(*self.args, *args, *extra)

    def files(self):
        return sorted(p.name for p in self.out.iterdir()) if self.out.exists() else []

    def exports(self):
        return [n for n in self.files() if n.endswith((".xlsx", ".csv"))]

    def table(self, name):
        with (self.out / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.reader(fh))

    def test_exports_refused_without_a_price_list(self):
        code, _, stderr = self.build(SPEC, "--price-list", "")
        self.assertEqual(code, cli.EXIT_PRICING, stderr)
        self.assertIn("exports need 100% catalog pricing", stderr)
        self.assertEqual(self.files(), ["Priced.isf"])

    def test_exports_refused_on_an_unpriced_line(self):
        fixtures.add_price_lists(self.cache)  # FAKE-PSU-2 is listed at 0
        code, _, stderr = self.build(SPEC, "--price-list", fixtures.FAKE_PRICE_LIST)
        self.assertEqual(code, cli.EXIT_PRICING, stderr)
        self.assertIn("unpriced line: FAKE-PSU-2 qty 2", stderr)
        self.assertIn("export refused: 1 line(s) have no catalog price", stderr)
        self.assertEqual(self.exports(), [])
        self.assertEqual(self.files(), ["Priced.isf"])

    def test_fully_priced_pass_across_all_formats_including_juniper(self):
        code, _, stderr = self.build(SPEC, "--price-list", fixtures.FULL_PRICE_LIST)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.files(), ["Priced-bom.csv", "Priced-bom.xlsx", "Priced-juniper-bom.csv", "Priced.isf"])
        rows = {r[1]: r for r in self.table("Priced-bom.csv")[1:] if r[1]}
        for sku in ("FAKE-SW-24B", "FAKE-PSU-2", "FAKEAP7-US"):
            self.assertEqual(rows[sku][4], "10.00", sku)
        ws = load_workbook(self.out / "Priced-bom.xlsx")["Composite"]
        xl = {ws.cell(r, 2).value: ws.cell(r, 5).value for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        for sku in ("FAKE-SW-24B", "FAKE-PSU-2", "FAKEAP7-US"):
            self.assertEqual(xl[sku], 10, sku)
        jn = self.table("Priced-juniper-bom.csv")
        self.assertEqual(jn[0][-3:], ["Description", "Unit Price", "Total"])
        priced = {r[1]: r[-2:] for r in jn[1:] if r[1]}
        self.assertEqual(priced["FAKE-SW-24B"], ["10.00", "20.00"])
        self.assertEqual(priced["FAKE-PSU-2"], ["10.00", "20.00"])
        self.assertEqual(priced["FAKEAP7-US"], ["10.00", "40.00"])
        for r in jn[1:]:
            self.assertTrue(r[-2] and r[-1], r)

    def test_exports_refused_without_an_isf(self):
        code, _, stderr = self.build(SPEC, "--price-list", fixtures.FULL_PRICE_LIST, template=False)
        self.assertEqual(code, cli.EXIT_USAGE, stderr)
        self.assertIn("--template is required", stderr)
        self.assertIn("export refused: exports are built from the .isf, and no .isf was written", stderr)
        self.assertEqual(self.files(), [])

        broken = {"project": "Priced", "sites": [{"name": "S", "lines": [
            {"sku": "FAKE-SW-48Z", "qty": 1}, {"sku": "FAKE-SW-24B", "qty": 1}]}]}
        code, _, stderr = self.build(broken, "--price-list", fixtures.FULL_PRICE_LIST)
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("export refused: exports are built from the .isf, and no .isf was written", stderr)
        self.assertEqual(self.files(), [])

    def test_no_exports_writes_only_the_isf(self):
        code, _, stderr = self.build(SPEC, "--no-exports")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.files(), ["Priced.isf"])

    def test_incl_lines_are_exempt_from_pricing(self):
        fixtures.add_price_lists(self.cache)
        spec = {"project": "Priced", "vendor": "juniper", "sites": [{"name": "Site 1", "lines": [
            {"sku": "FAKE-SW-24B", "qty": 1},
            {"sku": "FAKE-DAC-1M", "qty": 1, "parent": "FAKE-SW-24B", "included": True},
        ]}]}
        code, _, stderr = self.build(spec, "--price-list", fixtures.FAKE_PRICE_LIST)
        self.assertEqual(code, 0, stderr)
        rows = {r[1]: r for r in self.table("Priced-bom.csv")[1:] if r[1]}
        self.assertEqual(rows["FAKE-SW-24B"][4], "1234.56")
        self.assertEqual(rows["FAKE-DAC-1M"][4], "incl.")
        jn = self.table("Priced-juniper-bom.csv")[1:]
        by_sku = {r[1]: r[-2:] for r in jn if r[1]}
        self.assertEqual(by_sku["FAKE-SW-24B"], ["1234.56", "1234.56"])
        # The Juniper CSV leaves out included hardware, as its ordering format does.
        self.assertNotIn("FAKE-DAC-1M", by_sku)
        cords = [r[-2:] for r in jn if r[-2] == "incl."]
        self.assertEqual(cords, [["incl.", "0.00"]])
        for r in jn:
            self.assertTrue(r[-2] and r[-1], r)

    def test_spec_order_is_kept_with_children_under_their_parent(self):
        spec = {"project": "Priced", "sites": [{"name": "Site 1", "lines": [
            {"sku": "FAKEAP7-US", "qty": 1},
            {"sku": "FAKE-SW-24B", "qty": 2},
            {"sku": "FAKE-PSU-2", "qty": 2, "parent": "FAKE-SW-24B"},
        ]}]}
        code, _, stderr = self.build(spec, "--price-list", fixtures.FULL_PRICE_LIST)
        self.assertEqual(code, 0, stderr)
        order = [r[1] for r in self.table("Priced-bom.csv")[1:] if r[1] and r[4] != "incl."]
        self.assertEqual(order, ["FAKEAP7-US", "FAKE-SW-24B", "FAKE-PSU-2"])


if __name__ == "__main__":
    unittest.main()
