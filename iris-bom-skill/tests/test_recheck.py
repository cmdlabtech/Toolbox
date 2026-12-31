"""Recheck an .isf after Iris opens and saves it. Synthetic fixtures only."""

from __future__ import annotations

import copy
import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli, isf  # noqa: E402
from irisbom.xmlfmt import Node  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402
from test_license_grouping import add_license_catalog  # noqa: E402

LINES = [
    {"sku": "FAKE-SW-24B", "qty": 2, "power_cord": "Cord, US, C13"},
    {"sku": "FAKE-PSU-2", "qty": 4, "parent": "FAKE-SW-24B"},
    {"sku": "FAKEAP7-US", "qty": 4},
    {"sku": "FAKE-DAC-1M", "qty": 2},
    {"sku": "Q9Y60AAE", "qty": 3},
]


def prop(label, value, pid="880001"):
    return Node("PROPERTY", children=[
        Node("PROPERTYID", text=pid), Node("LABEL", text=label),
        Node("VALUE", text=value), Node("CODE", text=""), Node("PROPFLAGSCUR", text="0")])


class RecheckTests(Base):
    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        add_license_catalog(paths["cache"])
        fixtures.add_full_price_list(paths["cache"])
        self.template = fixtures.make_template(self.dir / "template.isf")
        self.n = 0
        self.spec = {"project": "P", "sites": [{"name": "S", "lines": copy.deepcopy(LINES)}]}

    def build(self, *extra):
        self.n += 1
        out = self.dir / f"out{self.n}"
        result = run_cli(*self.args, "build", "--spec", str(self.write_spec(self.spec)), "--out", str(out), *extra)
        return result, out

    def original(self):
        (code, stdout, stderr), out = self.build("--template", str(self.template), "--no-exports")
        self.assertEqual(code, 0, stdout + stderr)
        return out / "P.isf"

    def resave(self, change=None):
        iris = isf.decode_isf(self.original())
        if change:
            change(iris.root)
        path = self.dir / "resaved.isf"
        path.write_bytes(isf.encode_tree(iris))
        return path

    def recheck(self, path, *extra):
        return run_cli(*self.args, "recheck", "--spec", str(self.write_spec(self.spec)), "--isf", str(path), *extra)

    @staticmethod
    def design(root):
        return root.find("SITES").findall("SITE")[0].find("DESIGNSET")

    def equipment(self, root, sku):
        for eq in self.design(root).find("EQUIPMENTS").findall("EQUIPMENT"):
            if any(p.text_of("PRT_NUM") == sku for p in eq.find("EQPARTS").findall("EQPART")):
                return eq
        self.fail(f"{sku} not found")

    def export(self, path):
        return self.build("--resaved-isf", str(path), "--price-list", fixtures.FULL_PRICE_LIST, "--format", "both")

    def test_unchanged_file_passes_and_exports(self):
        path = self.resave()
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, 0, stdout + stderr)
        self.assertIn("recheck: clean", stdout)
        code, stdout, stderr = self.recheck(path, "--template", str(self.template))
        self.assertEqual(code, 0, stdout + stderr)
        (code, stdout, stderr), out = self.export(path)
        self.assertEqual(code, 0, stdout + stderr)
        self.assertEqual((out / "P.isf").read_bytes(), path.read_bytes())
        with (out / "P-bom.csv").open(newline="") as fh:
            rows = {r[1]: r for r in csv.reader(fh) if len(r) > 5 and r[1]}
        self.assertEqual(rows["FAKE-SW-24B"][5], "2")

    def test_metadata_reordering_and_added_iris_properties_are_not_differences(self):
        def change(root):
            block = self.design(root).find("EQUIPMENTS")
            block.children.reverse()
            eq = self.equipment(root, "FAKE-SW-24B")
            eq.set_text("BV_POSITIONX", "999")
            eq.set_text("INSTALLDATE", "2026-12-31:10:00:00")
            eq.find("PROPERTYS").children.append(prop("Default rack position", "1"))
        path = self.resave(change)
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, 0, stdout + stderr)

    def test_every_changed_quantity_part_cord_license_and_option_is_reported(self):
        def change(root):
            sw = self.equipment(root, "FAKE-SW-24B")
            for p in sw.find("PROPERTYS").findall("PROPERTY"):
                if p.text_of("LABEL") == "Power Cord Selection":
                    p.set_text("VALUE", "Cord, Europe, C13")
                if p.text_of("LABEL") == "Select Model_" and p.text_of("VALUE"):
                    p.set_text("VALUE", "Another model")
            parts = sw.find("EQPARTS")
            parts.children = [p for p in parts.children if p.text_of("PRT_NUM") != "FAKE-PSU-2"]
            ap = self.equipment(root, "FAKEAP7-US")
            for p in ap.find("PROPERTYS").findall("PROPERTY"):
                if p.text_of("LABEL") == "Quantity Multiplier":
                    p.set_text("VALUE", "5")
            lic = self.equipment(root, "Q9Y60AAE")
            for p in lic.find("EQPARTS").findall("EQPART"):
                if p.text_of("PRT_NUM") == "Q9Y60AAE":
                    p.set_text("PRT_QTY", "9")
            self.design(root).find("MISCPARTS").children = []
        path = self.resave(change)
        code, stdout, stderr = self.recheck(path, "--json")
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        report = json.loads(stdout)
        self.assertFalse(report["ok"])
        text = "\n".join(report["differences"])
        self.assertIn("S: FAKE-SW-24B: power cord 'Power Cord Selection'", text)
        self.assertIn("found 'Cord, Europe, C13'", text)
        self.assertIn("option 'Select Model", text)
        self.assertIn("S: FAKE-SW-24B: child part FAKE-PSU-2: missing; expected total qty 4", text)
        self.assertIn("S: FAKEAP7-US: quantity changed; expected 4, found 5", text)
        self.assertIn("license Q9Y60AAE: quantity changed; expected total 3 (3 per device), found total 9", text)
        self.assertIn("S: loose part FAKE-DAC-1M: missing; expected qty 2", text)

        (code, stdout, stderr), out = self.export(path)
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertIn("export refused until the re-saved .isf matches the build", stderr)
        self.assertIn("FAKE-PSU-2: missing", stderr)
        self.assertEqual(list(out.iterdir()), [])

    def test_dropped_and_added_devices_and_sites_are_reported(self):
        def change(root):
            block = self.design(root).find("EQUIPMENTS")
            ap = self.equipment(root, "FAKEAP7-US")
            block.children.remove(ap)
            extra = copy.deepcopy(self.equipment(root, "FAKE-SW-24B"))
            for p in extra.find("EQPARTS").findall("EQPART"):
                if p.text_of("SOURCE") == "1":
                    p.set_text("PRT_NUM", "FAKE-SW-24A")
            block.children.append(extra)
            site = copy.deepcopy(root.find("SITES").findall("SITE")[0])
            site.set_text("SITENAME", "Other")
            root.find("SITES").children.append(site)
        path = self.resave(change)
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertIn("S: FAKEAP7-US: missing; expected qty 4", stdout)
        self.assertIn("S: FAKE-SW-24A: extra; not in the build, found qty 2", stdout)
        self.assertIn("Other: extra site", stdout)

    def test_stored_cord_quantity_change_is_reported(self):
        def change(root):
            sw = self.equipment(root, "FAKE-SW-24B")
            changed = False
            for p in sw.find("PROPERTYS").findall("PROPERTY"):
                label = (p.text_of("LABEL") or "").lower()
                if label in ("power cord quantity", "power cord qty"):
                    p.set_text("VALUE", "7")
                    changed = True
                    break
            if not changed:
                for p in sw.find("PROPERTYS").findall("PROPERTY"):
                    if (p.text_of("LABEL") or "").lower() == "make power cords included":
                        p.set_text("VALUE", "FALSE")
                        changed = True
                        break
            self.assertTrue(changed)
        path = self.resave(change)
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertIn("power cord", stdout)

    def test_form_470_is_verified_when_present(self):
        path = self.resave()
        self.spec["form_470"] = {"number": "270000001", "requirements": [
            {"category": "", "qty": 3, "make_model": "FAKE-SW-24B"}]}
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertIn("Form 470: requirement 1", stdout)
        (code, stdout, stderr), out = self.export(path)
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertEqual(list(out.iterdir()), [])

        self.spec["form_470"] = {"number": "270000001", "requirements": [
            {"category": "", "qty": 2, "make_model": "FAKE-SW-24B"},
            {"category": "", "qty": 4, "make_model": "FAKEAP7-US"},
            {"category": "", "qty": 2, "make_model": "FAKE-DAC-1M"},
            {"category": "", "qty": 3, "make_model": "Q9Y60AAE"}]}
        code, stdout, stderr = self.recheck(path)
        self.assertEqual(code, 0, stdout + stderr)
        self.assertIn("verify: clean. Form 470 270000001", stdout)

    def test_unreadable_resaved_file_writes_no_exports(self):
        path = self.dir / "bad.isf"
        path.write_bytes(b"not an isf")
        code, _, stderr = self.recheck(path)
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("cannot read", stderr)
        (code, _, stderr), out = self.export(path)
        self.assertEqual(code, cli.EXIT_USAGE, stderr)
        self.assertEqual(list(out.iterdir()), [])


class RecheckStoredCords(unittest.TestCase):
    def test_included_cord_stored_as_child_part_remains_included(self):
        import test_export_cords
        t = test_export_cords.IncludedCordExports("test_c13_and_c15_in_csv_xlsx_and_juniper_csv")
        t.setUp()
        self.addCleanup(t.tearDown)
        code, _, stderr = t.build([{"sku": "FAKE-EX-48T", "qty": 3}])
        self.assertEqual(code, 0, stderr)
        iris = isf.decode_isf(t.out / "P.isf")
        eq = next(n for n in iris.root.iter_descendants() if n.tag == "EQUIPMENT")
        cord = None
        for part in eq.find("EQPARTS").findall("EQPART"):
            if part.text_of("PRT_NUM") == "FAKE-CORD-C13":
                self.fail("the build already stored the cord as a child part")
        cord = Node("EQPART", children=[
            Node("PRT_ID", text="910391"), Node("PRT_NUM", text="FAKE-CORD-C13"),
            Node("UOM_QTY", text="0"), Node("PRT_QTY", text="1"),
            Node("INCLUDE", text="1"), Node("SOURCE", text="3"), Node("FLAGS", text="5")])
        eq.find("EQPARTS").children.append(cord)
        saved = t.dir / "resaved.isf"
        spec = t.dir / "spec.json"
        saved.write_bytes(isf.encode_tree(iris))
        code, stdout, stderr = run_cli(*t.args, "recheck", "--spec", str(spec), "--isf", str(saved))
        self.assertEqual(code, 0, stdout + stderr)

        fixtures.add_full_price_list(t.cache)
        out = t.dir / "exported"
        code, stdout, stderr = run_cli(
            *t.args, "build", "--spec", str(spec), "--out", str(out), "--resaved-isf", str(saved),
            "--price-list", fixtures.FULL_PRICE_LIST, "--format", "csv")
        self.assertEqual(code, 0, stdout + stderr)
        with (out / "P-bom.csv").open(newline="") as fh:
            rows = [r for r in csv.reader(fh) if len(r) > 5 and r[1] == "FAKE-CORD-C13"]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual((rows[0][4], rows[0][5]), ("incl.", "3"))

        cord.set_text("PRT_QTY", "2")
        saved.write_bytes(isf.encode_tree(iris))
        code, stdout, stderr = run_cli(*t.args, "recheck", "--spec", str(spec), "--isf", str(saved))
        self.assertEqual(code, cli.EXIT_VERIFY, stdout + stderr)
        self.assertIn("power cord FAKE-CORD-C13", stdout)
        self.assertIn("expected total 3, found total 6", stdout)


if __name__ == "__main__":
    unittest.main()
