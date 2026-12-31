
"""Included power cords in BOM exports are zero-cost lines under their device."""

from __future__ import annotations

import csv
import re
import json
import sys
import unittest
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import fixtures  # noqa: E402
from irisbom import catalog, export_cords, isf, modfile, pricing, spec as specmod  # noqa: E402
from irisbom.models import ModelStore  # noqa: E402
from test_iris_bom import run_cli  # noqa: E402
from test_us_cords import C13, C15, UsCordBase  # noqa: E402

L = fixtures._leafs
W = fixtures.wrap


class IncludedCordExports(UsCordBase):
    def setUp(self):
        super().setUp()
        self.cache = self.paths["cache"]
        path = self.cache / "prod" / f"prod{fixtures.CORD_SUB_ID}_1.mod"
        _, body = modfile.read_mod(path)
        # C13 names its part on the option; C15 names it through a sub-part rule.
        body = body.replace(
            L(LABEL=C13, TOOLTIP="", FILTERS="", FLAGS="0"),
            L(LABEL=C13, TOOLTIP="", FILTERS="", FLAGS="0", PARTID="910391"),
        )
        body += (
            "<SUBPARTS><SUBPART>" + L(PARTID="910392")
            + "<SUBPARTRULES><SUBPARTRULE>"
            + L(RULEID="1", PARTID="910392", CONDITION="($PROP31$=$OPT146$)")
            + "</SUBPARTRULE></SUBPARTRULES></SUBPART></SUBPARTS>"
        )
        path.write_bytes(W(body))
        parts = {
            "FAKE-CORD-C13": ("910391", "Fake included C13 cord"),
            "FAKE-CORD-C15": ("910392", "Fake included C15 cord"),
            "FAKE-OPTIC-PRODUCT": ("910393", "Fake 25G optical transceiver"),
            "FAKE-CORD-PSU": ("910394", "Fake AC power supply"),
        }
        (self.cache / "part" / "part_7.mod").write_bytes(W("".join(
            "<PART>" + L(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID="99") + "</PART>"
            for sku, (pid, desc) in parts.items()
        )))

    def export(self, lines, *extra):
        fixtures.add_full_price_list(self.dir / "fake" / "Intangi" / "cache")
        self.out = self.dir / f"export-{len(list(self.dir.glob('export-*')))}"
        data = {"project": "P", "vendor": "juniper", "sites": [{"name": "S", "lines": lines}]}
        if "--price-list" not in extra:
            extra = ("--price-list", fixtures.FULL_PRICE_LIST, *extra)
        result = run_cli(*self.args, "build", "--spec", str(self.write_spec(data)),
                         "--out", str(self.out), "--template", str(self.template), "--format", "both", *extra)
        return result

    def csv_rows(self, name="P-bom.csv"):
        with (self.out / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.reader(fh))

    def test_c13_and_c15_in_csv_xlsx_and_juniper_csv(self):
        code, _, stderr = self.export([
            {"sku": "FAKE-EX-48T", "qty": 3},
            {"sku": "FAKE-EX-48MP", "qty": 2},
        ])
        self.assertEqual(code, 0, stderr)
        rows = {r[1]: r for r in self.csv_rows()[1:] if r[1]}
        c13, c15 = rows["FAKE-CORD-C13"], rows["FAKE-CORD-C15"]
        self.assertEqual(
            [c13[0], c13[2], c13[4], c13[5], c13[6], c13[8], c13[9]],
            ["1.0.1", f"  INCLUDED: {C13}", "incl.", "3", "0.00", "0.00", ""],
        )
        self.assertEqual(
            [c15[0], c15[2], c15[4], c15[5], c15[6], c15[8]],
            ["2.0.1", f"  INCLUDED: {C15}", "incl.", "2", "0.00", "0.00"],
        )

        wb = load_workbook(self.out / "P-bom.xlsx")
        for sheet in ("Composite", "S"):
            xl = {r[1]: r for r in wb[sheet].iter_rows(min_row=2, values_only=True) if r[1]}
            for sku, qty, desc in (("FAKE-CORD-C13", 3, C13), ("FAKE-CORD-C15", 2, C15)):
                r = xl[sku]
                self.assertEqual((r[2], r[4], r[5], r[6], r[8]), (f"  INCLUDED: {desc}", "incl.", qty, 0, 0))

        header, *jn = self.csv_rows("P-juniper-bom.csv")
        cords = [dict(zip(header, r)) for r in jn if r[1].startswith("FAKE-CORD-")]
        self.assertEqual(
            [(r["Part Number"], r["Qty"], r["Parent SKU"], r["Unit Price"], r["Total"], r["Description"])
             for r in cords],
            [("FAKE-CORD-C13", "3", "FAKE-EX-48T", "incl.", "0.00", C13),
             ("FAKE-CORD-C15", "2", "FAKE-EX-48MP", "incl.", "0.00", C15)],
        )

    def test_optics_never_get_a_cord_line_in_any_export(self):
        # Even if a configurable optical product exposed a cord picker, it
        # must not receive an included cord.
        switch_model = self.cache / "prod" / f"prod{fixtures.CORD_FAMILY_ID}_1.mod"
        _, body = modfile.read_mod(switch_model)
        (self.cache / "prod" / "prod900395_1.mod").write_bytes(
            W(body.replace("FAKE-EX-48T", "FAKE-OPTIC-PRODUCT")))
        (self.cache / "misc" / "prodlist_7.mod").write_bytes(W(
            "<LISTINGITEM>" + L(PARTNUMBER="FAKE-OPTIC-PRODUCT", PRODUCTID="900395", MODELVER="1",
                                LABEL="Fake optical transceiver", TYPELABEL="Transceiver",
                                MANUNAME="Fakevendor Networks") + "</LISTINGITEM>"))
        optics = ["FAKE-SFPP-10G-SR", "FAKE-QSFP-100G-SR4", "FAKE-100G-DAC-1M", "FAKE-OPTIC-PRODUCT"]
        lines = [{"sku": o, "qty": 2} for o in optics]
        code, _, stderr = self.export(lines)
        self.assertEqual(code, 0, stderr)
        self.assertEqual([r[1] for r in self.csv_rows()[1:-1]], optics)
        self.assertFalse(any("INCLUDED" in r[2] or r[4] == "incl." for r in self.csv_rows()[1:]))
        wb = load_workbook(self.out / "P-bom.xlsx")
        for sheet in ("Composite", "S"):
            self.assertEqual([r[1] for r in wb[sheet].iter_rows(min_row=2, max_row=5, values_only=True)
                              if r[1]], optics)
            self.assertFalse(any("INCLUDED" in str(r[2] or "") for r in wb[sheet].iter_rows(values_only=True)))
        self.assertEqual([r[1] for r in self.csv_rows("P-juniper-bom.csv")[1:]], optics)

        # Under a switch, only the switch itself gets one cord per device.
        lines = [{"sku": "FAKE-EX-48MP", "qty": 1}]
        lines += [{"sku": o, "qty": 16, "parent": "FAKE-EX-48MP"} for o in optics]
        code, _, stderr = self.export(lines)
        self.assertEqual(code, 0, stderr)
        cords = [r for r in self.csv_rows() if r[4] == "incl."]
        self.assertEqual([(r[1], r[5]) for r in cords], [("FAKE-CORD-C15", "1")])
        jn_cords = [r for r in self.csv_rows("P-juniper-bom.csv")[1:] if r[1].startswith("FAKE-CORD-")]
        self.assertEqual([(r[1], r[2], r[4]) for r in jn_cords],
                         [("FAKE-CORD-C15", "1", "FAKE-EX-48MP")])

    def test_second_power_supply_adds_its_cord_and_override_is_respected(self):
        code, _, stderr = self.export([
            {"sku": "FAKE-EX-48MP", "qty": 2, "power_cord": C13},
            {"sku": "FAKE-CORD-PSU", "qty": 4, "parent": "FAKE-EX-48MP"},
        ])
        self.assertEqual(code, 0, stderr)
        cords = [r for r in self.csv_rows() if r[4] == "incl."]
        self.assertEqual([(r[1], r[5]) for r in cords], [("FAKE-CORD-C13", "4")])

    def test_unresolved_cord_is_not_guessed_and_cord_already_listed_is_not_duplicated(self):
        code, _, stderr = self.export([
            {"sku": "FAKE-EX-48XP", "qty": 1},
            {"sku": "FAKE-EX-48T", "qty": 1},
            {"sku": "FAKE-CORD-C13", "qty": 1, "parent": "FAKE-EX-48T", "included": True},
        ])
        # An unresolved cord stops the .isf, and exports are built only from the .isf.
        self.assertEqual(code, 3, stderr)
        self.assertIn("FAKE-EX-48XP: stop and ask", stderr)
        self.assertIn("export refused: exports are built from the .isf, and no .isf was written", stderr)
        self.assertEqual([p.name for p in self.out.iterdir()] if self.out.exists() else [], [])

        # With the cord chosen, the listed included cord is kept once and not guessed again.
        code, _, stderr = self.export([
            {"sku": "FAKE-EX-48XP", "qty": 1, "power_cord": "Pwr Cord, US, C13"},
            {"sku": "FAKE-EX-48T", "qty": 1},
            {"sku": "FAKE-CORD-C13", "qty": 1, "parent": "FAKE-EX-48T", "included": True},
        ])
        self.assertEqual(code, 0, stderr)
        rows = self.csv_rows()[1:-1]
        self.assertEqual([r[1] for r in rows].count("FAKE-CORD-C13"), 2, rows)
        self.assertEqual([r[1] for r in rows if not r[1].startswith("FAKE-CORD-")], ["FAKE-EX-48XP", "FAKE-EX-48T"])

    def test_included_cords_do_not_change_pricing_or_totals(self):
        fixtures.add_price_lists(self.cache)
        price_path = self.cache / "deploy" / "plist920001.mod"

        def add_prices(body):
            rows = "".join(
                "<DETAIL>" + L(LISTID="920001", PARTID=pid, DETAILID=str(n), UPRICE=price)
                + "</DETAIL>"
                for n, (pid, price) in enumerate(
                    [("910301", "100"), ("910391", "25")], start=100)
            )
            if "<DETAILS>" in body:
                return body.replace("</DETAILS>", rows + "</DETAILS>")
            return body.replace("</PRICELIST>", rows + "</PRICELIST>")

        fixtures._rewrite_body(price_path, add_prices)
        lines = [{"sku": "FAKE-EX-48T", "qty": 2}]
        code, stdout, stderr = self.export(lines, "--price-list", fixtures.FAKE_PRICE_LIST, "--json")
        self.assertEqual(code, 0, stderr)
        summary = json.loads(stdout)
        report = summary["pricing"]
        self.assertEqual((report["lines"], report["priced"], report["unpriced"]), (1, 1, []))
        table = self.csv_rows()
        self.assertEqual(table[-1][2], "Quote Total")
        self.assertEqual(table[-1][8], "200.00")
        cord = next(r for r in table if r[1] == "FAKE-CORD-C13")
        self.assertEqual((cord[4], cord[8], cord[9]), ("incl.", "0.00", ""))
        self.assertNotIn("Price Note", table[0])

        # Applying catalog pricing again leaves the included cord at zero cost.
        index = catalog.build_index(self.cache)
        spec = specmod.normalize({"sites": [{"name": "S", "lines": lines}]})
        exported = export_cords.with_included_cords(
            spec, index=index, store=ModelStore(self.cache), region="US",
            country_numb=catalog.country_number(index, "United States"), warnings=[], notes=[])
        book = pricing.load(pricing.choose(pricing.list_price_lists(self.cache), fixtures.FAKE_PRICE_LIST))
        exported_lines = specmod.all_lines(exported)
        again = pricing.apply(exported_lines, index, book)
        self.assertEqual(again.total_lines, 1)
        self.assertEqual(again.unpriced, [])
        self.assertEqual(exported_lines[1]["unit_price"], "incl.")
        self.assertEqual(len(specmod.all_lines(spec)), 1)

    def test_cord_without_a_catalog_part_keeps_the_selected_cord_name(self):
        code, stdout, stderr = self.export([{"sku": "FAKE-SW-24A", "qty": 2}])
        self.assertEqual(code, 0, stderr)
        cords = [r for r in self.csv_rows() if r[4] == "incl."]
        self.assertEqual(len(cords), 1)
        self.assertEqual((cords[0][1], cords[0][2], cords[0][5]),
                         ("", "  INCLUDED: Cord, US, C13", "2"))
        self.assertNotIn("warning:", stderr)


    def test_dual_psu_switch_exports_the_same_cord_quantity_as_the_isf(self):
        # One shared cord selector, as on the switches that store several cords
        # in a single "Power Cord Qty" property.
        family = self.cache / "prod" / f"prod{fixtures.CORD_FAMILY_ID}_1.mod"
        _, body = modfile.read_mod(family)
        body = re.sub(r"<SUBMODEL>\n<SUBMODID>3</SUBMODID>.*?</SUBMODEL>\n", "", body, flags=re.S)
        family.write_bytes(W(body))
        sub = self.cache / "prod" / f"prod{fixtures.CORD_SUB_ID}_1.mod"
        _, body = modfile.read_mod(sub)
        quantity = fixtures._prop_filters("32", "Power Cord Qty", [], valuedef="1")
        sub.write_bytes(W(body.replace("</PROPERTIES>", quantity + "</PROPERTIES>")))

        code, _, stderr = self.export([
            {"sku": "FAKE-EX-48MP", "qty": 3},
            {"sku": "FAKE-CORD-PSU", "qty": 6, "parent": "FAKE-EX-48MP"},
            {"sku": "FAKE-EX-48T", "qty": 1},
            {"sku": "FAKE-CORD-PSU", "qty": 1, "parent": "FAKE-EX-48T"},
        ], "--template", str(self.template), "--isf")
        self.assertEqual(code, 0, stderr)
        header, *rows = self.csv_rows("P-juniper-bom.csv")
        cords = [dict(zip(header, r)) for r in rows if r[1] in ("FAKE-CORD-C13", "FAKE-CORD-C15")]
        self.assertEqual(
            [(r["Part Number"], r["Qty"], r["Parent SKU"], r["Unit Price"], r["Total"]) for r in cords],
            [("FAKE-CORD-C15", "6", "FAKE-EX-48MP", "incl.", "0.00"),
             ("FAKE-CORD-C13", "1", "FAKE-EX-48T", "incl.", "0.00")],
        )
        self.assertEqual(
            sorted((r[1], r[4], r[5]) for r in self.csv_rows() if r[4] == "incl."),
            [("FAKE-CORD-C13", "incl.", "1"), ("FAKE-CORD-C15", "incl.", "6")],
        )

        root = isf.decode_isf(self.out / "P.isf").root
        written = []
        for eq in root.iter_descendants():
            if eq.tag != "EQUIPMENT":
                continue
            props = {p.text_of("LABEL"): p.text_of("VALUE")
                     for p in eq.find("PROPERTYS").findall("PROPERTY")}
            written.append((props["Power Cord Selection"],
                            int(props["Power Cord Qty"]) * int(props["Quantity Multiplier"])))
        self.assertEqual(sorted(written), sorted((r["Description"], int(r["Qty"])) for r in cords))

if __name__ == "__main__":
    unittest.main()
