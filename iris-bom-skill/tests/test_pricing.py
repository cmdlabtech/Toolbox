"""Pricing and CSV output. Fake catalogs and fake prices only."""

from __future__ import annotations

import builtins
import csv
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import modfile, pricing  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402

SPEC = {
    "project": "Fake Priced",
    "client": "Fake Client",
    "vendor": "fakevendor",
    "sites": [{"name": "Site 1", "lines": [
        {"sku": "FAKE-SW-24B", "qty": 2},
        {"sku": "FAKE-PSU-2", "qty": 2, "parent": "FAKE-SW-24B"},
        {"sku": "FAKEAP7-US", "qty": 4},
        {"sku": "FAKE-SUB-3Y", "qty": 4, "parent": "FAKEAP7-US"},
        {"sku": "FAKE-DAC-1M", "qty": 2},
        {"sku": "NOPE-NOT-A-PART", "qty": 1},
    ]}],
}


class PricingBase(Base):
    def build(self, *extra, spec=SPEC):
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        self.cache = paths["cache"]
        out = self.dir / "out"
        code, stdout, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(spec)),
                                       "--out", str(out), *extra)
        return code, stdout, stderr, out / "Fake Client"

    def rows(self, path: Path) -> dict[str, list[str]]:
        with path.open(newline="", encoding="utf-8") as fh:
            return {r[1]: r for r in csv.reader(fh) if r and r[1]}


class PriceListDiscovery(PricingBase):
    def test_pricelists_names_currency_and_download_state(self):
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        code, stdout, _ = run_cli(*args, "pricelists")
        self.assertEqual(code, 0)
        found = {j["name"]: j for j in map(json.loads, stdout.splitlines())}
        self.assertEqual(set(found), {fixtures.FAKE_PRICE_LIST, fixtures.FAKE_CAD_LIST[:-1],
                                      fixtures.FAKE_UNDOWNLOADED_LIST})
        self.assertEqual((found[fixtures.FAKE_PRICE_LIST]["currency"], found[fixtures.FAKE_PRICE_LIST]["downloaded"]),
                         ("USD", True))
        self.assertEqual(found[fixtures.FAKE_CAD_LIST[:-1]]["currency"], "CAD")  # even with the paren cut off
        self.assertFalse(found[fixtures.FAKE_UNDOWNLOADED_LIST]["downloaded"])
        self.assertEqual(found[fixtures.FAKE_PRICE_LIST]["updated"], "2000-12-01")

    def test_no_price_lists_is_reported(self):
        args, _ = self.fake()
        code, _, stderr = run_cli(*args, "pricelists")
        self.assertEqual(code, 1)
        self.assertIn("no price lists", stderr)


class PricedXlsx(PricingBase):
    def test_prices_fill_in_and_formulas_stay(self):
        code, _, stderr, out = self.build("--price-list", "Fake Price List (USD)")
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        by_sku = {ws.cell(r, 2).value: r for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        r = by_sku["FAKE-SW-24B"]
        self.assertEqual(ws.cell(r, 5).value, 1234.56)
        self.assertEqual(ws.cell(r, 7).value, f"=E{r}*F{r}")
        self.assertEqual(ws.cell(r, 9).value, f"=G{r}-G{r}*H{r}")
        self.assertEqual(ws.cell(r, 10).value, "Fake Price List (USD)")
        self.assertEqual(ws.cell(by_sku["FAKEAP7-US"], 5).value, 321)
        total_row = ws.max_row
        self.assertEqual(ws.cell(total_row, 3).value, "Quote Total (excludes 4 unpriced lines)")
        self.assertEqual(ws.cell(total_row, 9).value, f"=SUM(I2:I{total_row - 1})")

    def test_unpriced_lines_are_flagged_and_never_guessed(self):
        code, stdout, stderr, out = self.build("--price-list", "Fake Price List (USD)", "--json")
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        self.assertEqual(ws["K1"].value, "Price Note")
        by_sku = {ws.cell(r, 2).value: r for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        expect = {
            "FAKE-PSU-2": "lists this part at 0",
            "FAKE-SUB-3Y": "core part",
            "FAKE-DAC-1M": "no entry",
            "NOPE-NOT-A-PART": "not found in your Iris part catalog",
        }
        for sku, why in expect.items():
            r = by_sku[sku]
            self.assertIn(why, ws.cell(r, 11).value, sku)
            self.assertTrue(ws.cell(r, 11).value.startswith("NOT PRICED"), sku)
            self.assertIn(ws.cell(r, 5).value, (None, ""), sku)
            self.assertIsNone(ws.cell(r, 7).value, sku)   # no Sub Total formula
            self.assertIsNone(ws.cell(r, 10).value, sku)  # no Price List stamp
        self.assertIsNone(ws.cell(by_sku["FAKE-SW-24B"], 11).value)
        summary = json.loads(stdout)
        self.assertEqual(summary["pricing"]["priced"], 2)
        self.assertEqual(summary["pricing"]["lines"], 6)
        self.assertEqual({u["sku"] for u in summary["pricing"]["unpriced"]}, set(expect))
        self.assertEqual(summary["pricing"]["list_total_before_discount"], "3753.12")
        self.assertEqual(len(summary["warnings"]), 4)

    def test_human_summary_names_each_unpriced_sku(self):
        code, stdout, stderr, _ = self.build("--price-list", "Fake Price List (USD)")
        self.assertEqual(code, 0)
        self.assertIn("priced 2 of 6 lines from Fake Price List (USD)", stdout)
        for sku in ("FAKE-PSU-2", "FAKE-SUB-3Y", "FAKE-DAC-1M", "NOPE-NOT-A-PART"):
            self.assertRegex(stderr, rf"warning: {sku} NOT PRICED")
        # Unit prices and totals stay out of the default (non-JSON) summary.
        combined = stdout + stderr
        for fragment in ("1234.56", "321", "3753", "3,753", "45.5", "100.00", "95.18"):
            self.assertNotIn(fragment, combined)

    def test_json_opt_in_still_includes_the_list_total(self):
        code, stdout, _, _ = self.build("--price-list", "Fake Price List (USD)", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout)["pricing"]["list_total_before_discount"], "3753.12")

    def test_supplied_price_wins_and_is_not_restamped(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [{"sku": "FAKE-SW-24B", "qty": 1, "unit_price": 10}]}]}
        code, stdout, stderr, out = self.build("--price-list", "920001", spec=spec)
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        self.assertEqual(ws["E2"].value, 10)
        self.assertIn("kept the unit_price from your spec", stdout)

    def test_included_lines_stay_included(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [
                    {"sku": "FAKE-SW-24B", "qty": 1},
                    {"sku": "FAKE-PSU-2", "qty": 1, "parent": "FAKE-SW-24B", "included": True}]}]}
        code, stdout, stderr, out = self.build("--price-list", "920001", spec=spec)
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        self.assertEqual(ws["E3"].value, "incl.")
        self.assertIsNone(ws["J3"].value)
        self.assertNotIn("FAKE-PSU-2", stderr)

    def test_float_noise_in_the_cache_rounds_to_cents(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [{"sku": "FAKE-SW-48Z", "qty": 3}]}]}
        _, stdout, _, out = self.build("--price-list", "920001", "--json", spec=spec)
        self.assertEqual(load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]["E2"].value, 95.18)
        self.assertEqual(json.loads(stdout)["pricing"]["list_total_before_discount"], "285.54")

    def test_full_name_matches_a_list_whose_index_name_was_cut(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [{"sku": "FAKE-SW-24B", "qty": 1}]}]}
        code, _, stderr, out = self.build("--price-list", "Fake Canada List (CAD)", spec=spec)
        self.assertEqual(code, 0, stderr)

    def test_non_usd_list_uses_its_currency_and_unique_name_fragment(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [{"sku": "FAKE-SW-24B", "qty": 1}]}]}
        code, _, stderr, out = self.build("--price-list", "canada", spec=spec)
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        self.assertEqual(ws["E2"].value, 1500.25)
        self.assertEqual(ws["J2"].value, "Fake Canada List (CAD)")  # full name from the plist, not the cut index name
        self.assertIn("CAD", ws["E2"].number_format)
        self.assertNotIn('"$"', ws["E2"].number_format)


class PricedCsv(PricingBase):
    def test_csv_mirrors_the_xlsx_columns_and_totals(self):
        code, _, stderr, out = self.build("--price-list", "Fake Price List (USD)", "--format", "csv")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["Fake-Priced-bom.csv"])
        with (out / "Fake-Priced-bom.csv").open(newline="", encoding="utf-8") as fh:
            table = list(csv.reader(fh))
        self.assertEqual(table[0], ["Line#", "Part Number", "Description", "Manufacturer", "Unit Price",
                                    "Quantity", "Sub Total", "Discount", "Total", "Price List", "Price Note"])
        rows = {r[1]: r for r in table if r[1]}
        sw = rows["FAKE-SW-24B"]
        self.assertEqual(sw[2], "Fake 24-port PoE switch B")
        self.assertEqual(sw[4:10], ["1234.56", "2", "2469.12", "0", "2469.12", "Fake Price List (USD)"])
        self.assertEqual(rows["FAKEAP7-US"][4:10], ["321.00", "4", "1284.00", "0", "1284.00", "Fake Price List (USD)"])
        dac = rows["FAKE-DAC-1M"]
        self.assertEqual((dac[4], dac[6], dac[8], dac[9]), ("", "", "", ""))
        self.assertTrue(dac[10].startswith("NOT PRICED"))
        self.assertEqual(table[-1][2], "Quote Total (excludes 4 unpriced lines)")
        self.assertEqual(table[-1][8], "3753.12")

    def test_csv_total_applies_the_discount(self):
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [
                    {"sku": "FAKE-SW-24B", "qty": 2, "discount": 0.25},
                    {"sku": "FAKEAP7-US", "qty": 1}]}]}
        code, _, stderr, out = self.build("--price-list", "920001", "--format", "csv", spec=spec)
        self.assertEqual(code, 0, stderr)
        rows = self.rows(out / "Fake-Priced-bom.csv")
        self.assertEqual(rows["FAKE-SW-24B"][6:9], ["2469.12", "0.25", "1851.84"])
        with (out / "Fake-Priced-bom.csv").open(newline="", encoding="utf-8") as fh:
            self.assertEqual(list(csv.reader(fh))[-1][8], "2172.84")  # 1851.84 + 321.00

    def test_csv_and_xlsx_agree(self):
        code, _, stderr, out = self.build("--price-list", "920001", "--format", "both")
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        csv_rows = self.rows(out / "Fake-Priced-bom.csv")
        with (out / "Fake-Priced-bom.csv").open(newline="", encoding="utf-8") as fh:
            table = list(csv.reader(fh))
        for r in range(2, ws.max_row):
            sku = ws.cell(r, 2).value
            xl_unit = ws.cell(r, 5).value
            if xl_unit == "incl.":
                self.assertEqual(table[r - 1][2], ws.cell(r, 3).value)
                self.assertEqual(table[r - 1][4], "incl.")
                continue
            self.assertEqual(float(csv_rows[sku][4]) if csv_rows[sku][4] else None, xl_unit, sku)

    def test_format_choices(self):
        for fmt, expect in (("xlsx", [".xlsx"]), ("csv", [".csv"]), ("both", [".csv", ".xlsx"])):
            with self.subTest(fmt=fmt):
                code, _, stderr, out = self.build("--format", fmt)
                self.assertEqual(code, 0, stderr)
                self.assertEqual(sorted(p.suffix for p in out.iterdir()), expect)
                for p in out.iterdir():
                    p.unlink()

    def test_default_is_still_xlsx_only_with_blank_prices(self):
        code, _, stderr, out = self.build()
        self.assertEqual(code, 0, stderr)
        self.assertEqual([p.name for p in out.iterdir()], ["Fake-Priced-bom.xlsx"])
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        self.assertIsNone(ws["E2"].value)
        self.assertIsNone(ws["K1"].value)

    def test_unpriced_csv_has_no_note_column_and_zero_total(self):
        code, _, _, out = self.build("--format", "csv")
        with (out / "Fake-Priced-bom.csv").open(newline="", encoding="utf-8") as fh:
            table = list(csv.reader(fh))
        self.assertEqual(len(table[0]), 10)
        self.assertEqual(table[-1][2:9:6], ["Quote Total", "0.00"])  # nothing flagged, nothing excluded

    def test_juniper_csv_is_unchanged_next_to_a_priced_csv(self):
        spec = dict(SPEC, vendor="juniper")
        code, _, stderr, out = self.build("--price-list", "920001", "--format", "csv", spec=spec)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["Fake-Priced-bom.csv", "Fake-Priced-juniper-bom.csv"])
        table = list(csv.reader((out / "Fake-Priced-juniper-bom.csv").read_text().splitlines()))
        self.assertEqual(",".join(table[0][:7]),
                         "Sequence Number,Part Number,Qty,Duration,Parent SKU,Dynamic Bundle Child Parts,Standalone SKU")
        self.assertEqual(table[0][7:], ["Description", "Unit Price", "Total"])
        # Catalog pricing does not add prices to the ordered parts here.
        for row in table[1:]:
            if row[8] != "incl.":
                self.assertEqual(row[7:], ["", "", ""])


class BadPriceList(PricingBase):
    def check_refused(self, wanted, *needles):
        code, _, stderr, out = self.build("--price-list", wanted)
        self.assertEqual(code, 5, stderr)
        for needle in needles:
            self.assertIn(needle, stderr)
        self.assertFalse(out.exists(), "nothing may be written when the price list is refused")

    def test_unknown_list_names_the_available_ones(self):
        self.check_refused("Nonexistent List", "Fake Price List (USD)", "Fake Canada List (CAD")

    def test_ambiguous_fragment_is_refused(self):
        self.check_refused("Fake", "more than one")

    def test_listed_but_not_downloaded_is_refused(self):
        self.check_refused("Offshore", "not downloaded")


class PriceFileSafety(PricingBase):
    def test_pricing_opens_only_price_files_in_deploy(self):
        opened = []
        real = Path.read_bytes

        def spy(self_path):
            opened.append((self_path.parent.name, self_path.name))
            return real(self_path)

        with mock.patch.object(Path, "read_bytes", spy):
            code, _, stderr, _ = self.build("--price-list", "920001")
        self.assertEqual(code, 0, stderr)
        deploy_reads = sorted(n for d, n in opened if d == "deploy")
        self.assertEqual(deploy_reads, ["plist920001.mod", "price_9_20001231120000.idx"])
        for _, name in opened:
            self.assertNotIn(name, ("user.mod", "deploy.mod", "plist900123.mod", "plist900124.mod"))

    def test_without_a_price_list_no_price_file_is_opened(self):
        opened = []
        real = Path.read_bytes

        def spy(self_path):
            opened.append(self_path.name)
            return real(self_path)

        with mock.patch.object(Path, "read_bytes", spy):
            code, _, stderr, _ = self.build()
        self.assertEqual(code, 0, stderr)
        self.assertEqual([n for n in opened if n.startswith(("plist", "price_"))], [])

    def test_price_reader_refuses_everything_else(self):
        _, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        deploy = paths["cache"] / "deploy"
        for name in ("user.mod", "deploy.mod"):
            with self.assertRaises(modfile.ForbiddenFile, msg=name):
                modfile.read_price_file(deploy / name)
        with self.assertRaises(modfile.ForbiddenFile):          # right name, wrong folder
            modfile.read_price_file(paths["cache"] / "misc" / "plist900124.mod")
        with self.assertRaises(modfile.ForbiddenFile):          # saved projects stay closed
            modfile.read_price_file(paths["cache"] / "systems" / "fake-project.bak")
        link = deploy / "plist920009.mod"
        link.symlink_to(deploy / "user.mod")
        with self.assertRaises(modfile.ForbiddenFile):          # a symlink to user.mod
            modfile.read_price_file(link)

    def test_general_reader_still_refuses_price_lists(self):
        _, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        with self.assertRaises(modfile.ForbiddenFile):
            modfile.read_mod(paths["cache"] / "deploy" / "plist920001.mod")


class NoGuessing(PricingBase):
    def test_missing_entry_is_not_zero_and_does_not_use_a_nearby_sku(self):
        # FAKE-SW-24A is in the list at 100; FAKE-DAC-1M has no entry.
        spec = {"project": "Fake Priced", "client": "Fake Client", "vendor": "fakevendor",
                "sites": [{"name": "Site 1", "lines": [
                    {"sku": "FAKE-DAC-1M", "qty": 2},
                    {"sku": "FAKE-SW-24A", "qty": 1}]}]}
        code, _, stderr, out = self.build("--price-list", "920001", spec=spec)
        self.assertEqual(code, 0, stderr)
        ws = load_workbook(out / "Fake-Priced-bom.xlsx")["Composite"]
        rows = {ws.cell(r, 2).value: r for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        dac, sw = rows["FAKE-DAC-1M"], rows["FAKE-SW-24A"]
        self.assertIn(ws.cell(dac, 5).value, (None, ""))
        self.assertNotEqual(ws.cell(dac, 5).value, 0)
        self.assertNotEqual(ws.cell(dac, 5).value, ws.cell(sw, 5).value)
        self.assertTrue(ws.cell(dac, 11).value.startswith("NOT PRICED"))
        self.assertEqual(ws.cell(sw, 5).value, 100)

    def _refuse_list(self, mutate, needle):
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        mutate(paths["cache"] / "deploy" / "plist920001.mod")
        out = self.dir / "out"
        code, _, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(SPEC)),
                                  "--out", str(out), "--price-list", "920001")
        self.assertEqual(code, 5, stderr)
        self.assertIn(needle, stderr)
        self.assertFalse((out / "Fake Client").exists())

    def test_corrupt_mod_is_refused(self):
        self._refuse_list(lambda p: p.write_bytes(b"not-an-intangi-wrapper"), "could not be read")

    def test_truncated_mod_is_refused(self):
        def chop(p):
            data = p.read_bytes()
            p.write_bytes(data[: max(40, len(data) // 4)])
        self._refuse_list(chop, "could not be read")

    def test_partially_parsed_mod_is_refused_not_partially_priced(self):
        def break_last_detail(p):
            from irisbom.modfile import read_price_mod, split_wrapper
            import zlib
            header, body = read_price_mod(p)
            # Leave the first DETAIL intact, cut the last one open so a naive
            # parser could still price the complete rows.
            cut = body.rfind("</DETAIL>")
            body = body[:cut] + body[cut + len("</DETAIL>"):]
            raw = p.read_bytes()
            start = next(i for i in range(len(raw) - 1) if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA, 0x9D))
            end = raw.rfind(b"</INTANGI_FILE_EX>")
            p.write_bytes(raw[:start] + zlib.compress(body.encode(), 6) + raw[end:])
        self._refuse_list(break_last_detail, "incomplete")

    def test_currency_mismatch_is_refused(self):
        def relabel(p):
            from irisbom.modfile import read_price_mod
            import zlib
            header, body = read_price_mod(p)
            body = body.replace("<CURCODE>840</CURCODE>", "<CURCODE>124</CURCODE>", 1)
            raw = p.read_bytes()
            start = next(i for i in range(len(raw) - 1) if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA, 0x9D))
            end = raw.rfind(b"</INTANGI_FILE_EX>")
            p.write_bytes(raw[:start] + zlib.compress(body.encode(), 6) + raw[end:])
        self._refuse_list(relabel, "currency mismatch")

    def test_unit_mismatch_on_a_requested_sku_leaves_that_sku_unpriced(self):
        # Was test_unit_mismatch_is_refused: a bad unit now costs only that part its price.
        def add_units(p):
            from irisbom.modfile import read_price_mod
            import zlib
            header, body = read_price_mod(p)
            body = body.replace("</PRICELIST>", "<UOFM>4</UOFM>\n</PRICELIST>", 1)
            body = body.replace("<UPRICE>1234.56</UPRICE>", "<UPRICE>1234.56</UPRICE>\n<UOFM>99</UOFM>", 1)
            raw = p.read_bytes()
            start = next(i for i in range(len(raw) - 1) if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA, 0x9D))
            end = raw.rfind(b"</INTANGI_FILE_EX>")
            p.write_bytes(raw[:start] + zlib.compress(body.encode(), 6) + raw[end:])
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        add_units(paths["cache"] / "deploy" / "plist920001.mod")
        out = self.dir / "out"
        code, _, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(SPEC)),
                                  "--out", str(out), "--price-list", "920001", "--format", "both")
        self.assertEqual(code, 0, stderr)
        self.assertRegex(stderr, r"warning: FAKE-SW-24B NOT PRICED: .*unit-of-measure mismatch for this part")
        self.assertNotIn("was not used", stderr)
        self.assertNotIn("FAKE-SW-24B skipped", stderr)
        folder = out / "Fake Client"
        ws = load_workbook(folder / "Fake-Priced-bom.xlsx")["Composite"]
        xl = {ws.cell(r, 2).value: r for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        row = xl["FAKE-SW-24B"]
        self.assertIn(ws.cell(row, 5).value, (None, ""))
        self.assertTrue(ws.cell(row, 11).value.startswith("NOT PRICED"))
        self.assertIn("unit-of-measure mismatch", ws.cell(row, 11).value)
        self.assertEqual(ws.cell(xl["FAKEAP7-US"], 5).value, 321)
        csv_rows = self.rows(folder / "Fake-Priced-bom.csv")
        self.assertEqual(csv_rows["FAKE-SW-24B"][4], "")
        self.assertIn("unit-of-measure mismatch", csv_rows["FAKE-SW-24B"][10])
        self.assertEqual(csv_rows["FAKEAP7-US"][4], "321.00")


class UnitMismatchOnUnrelatedRow(PricingBase):
    """A bad unit on a row the BOM does not ask for must not cost the BOM its prices."""

    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        self.out = self.dir / "out"
        fixtures.add_unrelated_unit_mismatch_row(paths["cache"])

    def build_both(self):
        return run_cli(*self.args, "build", "--spec", str(self.write_spec(SPEC)),
                       "--out", str(self.out), "--price-list", "920001", "--format", "both")

    def test_valid_bom_skus_are_priced_in_xlsx_and_csv(self):
        code, _, stderr = self.build_both()
        self.assertEqual(code, 0, stderr)
        folder = self.out / "Fake Client"
        ws = load_workbook(folder / "Fake-Priced-bom.xlsx")["Composite"]
        xl = {ws.cell(r, 2).value: r for r in range(2, ws.max_row) if ws.cell(r, 2).value}
        self.assertEqual(ws.cell(xl["FAKE-SW-24B"], 5).value, 1234.56)
        self.assertEqual(ws.cell(xl["FAKE-SW-24B"], 10).value, "Fake Price List (USD)")
        self.assertEqual(ws.cell(xl["FAKEAP7-US"], 5).value, 321)
        csv_rows = self.rows(folder / "Fake-Priced-bom.csv")
        self.assertEqual(csv_rows["FAKE-SW-24B"][4], "1234.56")
        self.assertEqual(csv_rows["FAKE-SW-24B"][9], "Fake Price List (USD)")
        self.assertEqual(csv_rows["FAKEAP7-US"][4], "321.00")

    def test_skipped_unrelated_row_is_named_in_a_warning(self):
        code, _, stderr = self.build_both()
        self.assertEqual(code, 0, stderr)
        self.assertRegex(stderr, r"warning: FAKE-MISC-9 skipped: .*unit-of-measure mismatch")
        self.assertNotIn("was not used", stderr)
        self.assertNotIn("FAKE-MISC-9 NOT PRICED", stderr)


class PriceListIsNotAPath(PricingBase):
    def test_path_like_names_do_not_open_files_outside_deploy(self):
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        outside = self.dir / "outside"
        outside.mkdir()
        bait = outside / "plist920001.mod"
        bait.write_bytes(b"BAIT-DO-NOT-READ")
        opened = []
        real = Path.read_bytes

        def spy(self_path):
            opened.append(str(self_path.resolve()) if self_path.exists() else str(self_path))
            return real(self_path)

        wanted = [
            str(bait),
            str(paths["cache"] / "deploy" / "user.mod"),
            "../user.mod",
            "../deploy/user.mod",
            str(outside),
            "*",
            "plist920001.mod",
            "../../etc/passwd",
        ]
        with mock.patch.object(Path, "read_bytes", spy):
            for name in wanted:
                with self.subTest(name=name):
                    out = self.dir / "out-path"
                    if out.exists():
                        for child in out.rglob("*"):
                            if child.is_file():
                                child.unlink()
                    code, _, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(SPEC)),
                                              "--out", str(out), "--price-list", name)
                    self.assertEqual(code, 5, stderr)
                    self.assertFalse((out / "Fake Client").exists())
        joined = "\n".join(opened)
        self.assertNotIn(str(bait.resolve()), joined)
        self.assertNotIn("/etc/passwd", joined)
        for path in opened:
            self.assertFalse(path.endswith("user.mod"), path)
            self.assertFalse(path.endswith("BAIT-DO-NOT-READ"))
            self.assertNotIn("/outside/", path)


class CacheIsReadOnly(PricingBase):
    def test_symlink_with_an_allowed_name_cannot_leave_deploy(self):
        _, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        outside = self.dir / "outside"
        outside.mkdir()
        target = outside / "plist920007.mod"
        target.write_bytes((paths["cache"] / "deploy" / "plist920001.mod").read_bytes())
        link = paths["cache"] / "deploy" / "plist920007.mod"
        link.symlink_to(target)
        with self.assertRaises(modfile.ForbiddenFile):
            modfile.read_price_file(link)

    def test_cache_files_are_opened_read_only_and_left_unchanged(self):
        args, paths = self.fake()
        fixtures.add_price_lists(paths["cache"])
        cache = paths["cache"]
        before = {p.resolve(): (p.stat().st_mtime_ns, p.stat().st_size, p.read_bytes())
                  for p in cache.rglob("*") if p.is_file() and not p.is_symlink()}
        for p in before:
            os.chmod(p, 0o444)
        modes = []
        real_open = io.open

        def spy(file, mode="r", *a, **kw):
            path = Path(file)
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            if cache.resolve() in resolved.parents or resolved == cache.resolve():
                modes.append((str(resolved), mode))
                if any(c in str(mode) for c in "wxa+"):
                    raise AssertionError(f"cache opened for write: {resolved} mode={mode}")
            return real_open(file, mode, *a, **kw)

        out = self.dir / "out"
        with mock.patch("io.open", spy):
            code, _, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(SPEC)),
                                      "--out", str(out), "--price-list", "920001")
        self.assertEqual(code, 0, stderr)
        after = {p.resolve(): (p.stat().st_mtime_ns, p.stat().st_size, p.read_bytes())
                 for p in cache.rglob("*") if p.is_file() and not p.is_symlink()}
        self.assertEqual(before, after)
        self.assertTrue(modes, "expected the cache to be opened for read")
        for _, mode in modes:
            self.assertIn("r", mode)
            self.assertFalse(any(c in mode for c in "wxa+"), mode)
        src = "".join(q.read_text() for q in (Path(__file__).resolve().parents[1] / "scripts" / "irisbom").glob("*.py"))
        self.assertNotIn("import fcntl", src)
        self.assertNotIn("flock", src)
        self.assertNotIn("lockf", src)



if __name__ == "__main__":
    unittest.main()
