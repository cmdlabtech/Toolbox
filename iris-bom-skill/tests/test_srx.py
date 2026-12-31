"""Juniper SRX firewalls and B-SRX* pre-configured bundles. Fake catalogs only."""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import catalog, cli, isf  # noqa: E402
from irisbom.models import ModelStore  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402

SRX_BUNDLE_SPEC = {
    "project": "Example Firewall",
    "client": "Example Client",
    "vendor": "juniper",
    "region": "US",
    "sites": [{"name": "Firewall", "lines": [
        {"sku": "B-SRX1600-AC-EPRO3", "qty": 1, "duration": "36"},
    ]}],
}


def site_of(path: Path):
    return isf.decode_isf(path).root.find("SITES").findall("SITE")[0].find("DESIGNSET")


def props_of(eq) -> dict[str, tuple[str, str]]:
    return {p.text_of("LABEL"): (p.text_of("VALUE"), p.text_of("CODE"))
            for p in eq.find("PROPERTYS").findall("PROPERTY")}


class SrxBase(Base):
    def fake_srx(self, prices=False):
        args, paths = self.fake()
        fixtures.add_srx(paths["cache"])
        if prices:
            fixtures.add_srx_prices(paths["cache"])
        self.cache = paths["cache"]
        return args

    def build(self, spec, *extra, prices=False):
        args = self.fake_srx(prices=prices)
        template = fixtures.make_template(self.dir / "template.isf")
        out = self.dir / f"out{len(list(self.dir.glob('out*')))}"
        code, stdout, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(spec)), "--out", str(out),
                                       "--template", str(template), *extra)
        return code, stdout, stderr, out / spec.get("client", "") if spec.get("client") else out


class BundleResolutionTests(SrxBase):
    def test_b_prefixed_part_and_unprefixed_option_resolve_to_hardware_product(self):
        self.fake_srx()
        idx = catalog.load_or_build(self.cache, log=lambda m: None)
        for sku in ("B-SRX1600-AC-EPRO3", "SRX1600-AC-EPRO3", "b-srx1600-ac-epro3"):
            prod, how = catalog.resolve_product(idx, sku)
            self.assertIsNotNone(prod, sku)
            self.assertEqual(prod["productid"], "900201")
            self.assertEqual(prod["bundle_option"], "SRX1600-AC-EPRO3")
            self.assertEqual(prod["hardware_sku"], "SRX1600-AC")
            self.assertIn("pre-configured bundle", how)
        prod, _ = catalog.resolve_product(idx, "B-SRX4300-AC-DCTP5")
        self.assertEqual((prod["productid"], prod["hardware_sku"]), ("900202", "SRX4300-AC"))

    def test_hardware_still_resolves_as_product_and_unknown_bundle_does_not(self):
        self.fake_srx()
        idx = catalog.load_or_build(self.cache, log=lambda m: None)
        prod, how = catalog.resolve_product(idx, "SRX1600-AC")
        self.assertEqual(prod["productid"], "900201")
        self.assertNotIn("bundle_option", prod)
        self.assertEqual(how, "product list")
        self.assertIsNone(catalog.resolve_product(idx, "B-SRX1600-AC-NOPE9")[0])
        self.assertTrue(catalog.is_srx_sku("B-SRX1600-AC-NOPE9"))
        self.assertTrue(catalog.is_srx_sku("SRX1500-SYS-JB-AC"))
        self.assertFalse(catalog.is_srx_sku("FAKE-DAC-1M"))

    def test_lookup_reports_bundle(self):
        args = self.fake_srx()
        code, out, err = run_cli(*args, "lookup", "B-SRX1600-AC-EPRO3")
        self.assertEqual(code, 0, err)
        self.assertIn('"configurable": true', out)
        self.assertIn("pre-configured bundle option SRX1600-AC-EPRO3", out)


class BundlePlacementTests(SrxBase):
    def test_bundle_is_placed_as_firewall_device(self):
        code, stdout, stderr, out = self.build(SRX_BUNDLE_SPEC, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr + stdout)
        self.assertNotIn("warning:", stderr)
        self.assertIn("placed as SRX1600-AC device", stdout)
        ds = site_of(out / "Example-Firewall.isf")
        eqs = ds.find("EQUIPMENTS").findall("EQUIPMENT")
        self.assertEqual(len(eqs), 1)
        eq = eqs[0]
        self.assertEqual(eq.text_of("PRODUCTID"), "900201")
        self.assertEqual(eq.text_of("PARTID"), "920001")  # the SRX1600-AC hardware part
        p = props_of(eq)
        self.assertEqual(p["Select Model"], ("SRX1600-AC", "981"))
        self.assertEqual(p["Pre-Configured Bundles"], ("SRX1600-AC-EPRO3", "986"))
        self.assertEqual(p["Quantity Multiplier"][0], "1")
        # The ordered part on the device is the bundle SKU, not a bare chassis.
        eqparts = [(e.text_of("PRT_ID"), e.text_of("PRT_NUM")) for e in eq.find("EQPARTS").findall("EQPART")]
        self.assertEqual(eqparts, [("920002", "B-SRX1600-AC-EPRO3")])
        misc = ds.find("MISCPARTS")
        self.assertEqual(misc.findall("MISCPART") if misc is not None else [], [])

    def test_unprefixed_bundle_option_in_spec_also_places_device(self):
        spec = {"project": "P", "sites": [{"name": "S", "lines": [{"sku": "SRX4300-AC", "qty": 1}]}]}
        code, _, stderr, out = self.build(spec, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr)
        eq = site_of(out / "P.isf").find("EQUIPMENTS").findall("EQUIPMENT")[0]
        self.assertNotIn("Pre-Configured Bundles", props_of(eq))  # bare hardware leaves the picker alone
        self.assertEqual(props_of(eq)["Select Model"][0], "SRX4300-AC")

        spec = {"project": "Q", "sites": [{"name": "S", "lines": [{"sku": "B-SRX4300-AC-DCTP5", "qty": 2}]}]}
        code, _, stderr, out = self.build(spec, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr)
        eq = site_of(out / "Q.isf").find("EQUIPMENTS").findall("EQUIPMENT")[0]
        p = props_of(eq)
        self.assertEqual(p["Select Model"][0], "SRX4300-AC")
        self.assertEqual(p["Pre-Configured Bundles"][0], "SRX4300-AC-DCTP5")
        self.assertEqual(p["Quantity Multiplier"][0], "2")

    def test_model_option_override_on_bundle_line(self):
        spec = {"project": "P", "sites": [{"name": "S", "lines": [
            {"sku": "B-SRX1600-AC-EPRO3", "qty": 1, "model_option": "SRX1600-AC"}]}]}
        code, _, stderr, out = self.build(spec, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr)
        eq = site_of(out / "P.isf").find("EQUIPMENTS").findall("EQUIPMENT")[0]
        self.assertEqual(props_of(eq)["Select Model"][0], "SRX1600-AC")


class PowerCordSubmodelTests(SrxBase):
    def test_prodid_submodel_sets_us_c13_cords(self):
        self.fake_srx()
        model = ModelStore(self.cache).load("900201", "1")
        self.assertEqual(model.submodel_problems, [])
        self.assertEqual([(s.instance, s.productid) for s in model.submodels], [(2, "900209")])
        cords = [p for p in model.props if p.label == "Power Cord Selection"]
        self.assertEqual([int(p.id) for p in cords], [(2 << 16) | 31])

        code, stdout, stderr, out = self.build(SRX_BUNDLE_SPEC, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr + stdout)
        self.assertNotIn("sub-model", stdout)
        eq = site_of(out / "Example-Firewall.isf").find("EQUIPMENTS").findall("EQUIPMENT")[0]
        ids = {p.text_of("PROPERTYID"): (p.text_of("LABEL"), p.text_of("VALUE"))
               for p in eq.find("PROPERTYS").findall("PROPERTY")}
        self.assertEqual(ids[str((2 << 16) | 31)], ("Power Cord Selection", "Cord, US, C13"))
        self.assertEqual(ids[str((2 << 16) | 32)], ("Power Cord Quantity", "1"))


class LooseFallbackTests(SrxBase):
    def test_unknown_srx_bundle_stops_without_opt_in(self):
        spec = {"project": "P", "sites": [{"name": "Firewall", "lines": [
            {"sku": "B-SRX1600-AC-NOPE9", "qty": 1}, {"sku": "FAKE-DAC-1M", "qty": 2}]}]}
        code, stdout, stderr, out = self.build(spec, "--isf")
        self.assertEqual(code, 3, stderr)
        self.assertIn("Firewall: B-SRX1600-AC-NOPE9: SRX SKU", stderr)
        self.assertIn("SRX1600-AC", stderr)
        self.assertFalse((out / "P.isf").exists())

    def test_unknown_srx_bundle_with_opt_in_is_placed_loose(self):
        spec = {"project": "P", "sites": [{"name": "Firewall", "lines": [
            {"sku": "B-SRX1600-AC-NOPE9", "qty": 1, "placement": "misc"},
            {"sku": "FAKE-DAC-1M", "qty": 2}]}]}
        code, _, stderr, out = self.build(spec, "--isf", "--no-exports")
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("warning:", stderr)
        misc = site_of(out / "P.isf").find("MISCPARTS").findall("MISCPART")
        self.assertEqual(sorted(m.text_of("PARTID") for m in misc), ["910006", "920005"])

    def test_srx_hardware_without_product_stops(self):
        spec = {"project": "P", "sites": [{"name": "S", "lines": [{"sku": "SRX1500-SYS-JB-AC", "qty": 1}]}]}
        code, _, stderr, out = self.build(spec, "--isf")
        self.assertEqual(code, 3, stderr)
        self.assertIn("S: SRX1500-SYS-JB-AC: SRX SKU", stderr)
        self.assertFalse((out / "P.isf").exists())

    def test_error_appears_in_json_summary(self):
        spec = {"project": "P", "sites": [{"name": "S", "lines": [{"sku": "B-SRX1600-AC-NOPE9", "qty": 1}]}]}
        code, stdout, _, _ = self.build(spec, "--isf", "--json")
        self.assertEqual(code, 3)
        import json
        self.assertTrue(any("SRX SKU" in e for e in json.loads(stdout)["errors"]))

    def test_no_warning_without_isf(self):
        # The .isf is always built now, so an unresolved SRX SKU stops the build,
        # and without an .isf nothing can be exported.
        spec = {"project": "P", "sites": [{"name": "S", "lines": [{"sku": "B-SRX1600-AC-NOPE9", "qty": 1}]}]}
        code, _, stderr, out = self.build(spec)
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("SRX SKU", stderr)
        self.assertIn("export refused: exports are built from the .isf, and no .isf was written", stderr)
        self.assertEqual([p.name for p in out.iterdir()] if out.exists() else [], [])


class BundleExportTests(SrxBase):
    def test_exports_keep_bundle_sku_and_price_without_chassis_line(self):
        code, stdout, stderr, out = self.build(
            SRX_BUNDLE_SPEC, "--isf", "--format", "both", "--price-list", "Fake SRX List (USD)", prices=True)
        self.assertEqual(code, 0, stderr + stdout)
        wb = load_workbook(out / "Example-Firewall-bom.xlsx")
        for sheet in ("Composite", "Firewall"):
            rows = [[c.value for c in r] for r in wb[sheet].iter_rows(min_row=2)]
            parts = [r[1] for r in rows if r[1]]
            self.assertEqual(parts, ["B-SRX1600-AC-EPRO3"], sheet)
            self.assertEqual(rows[0][4], 12345)
            self.assertNotIn("SRX1600-AC", parts)
        with (out / "Example-Firewall-bom.csv").open(newline="") as fh:
            rows = [r for r in csv.reader(fh) if r and r[1] and r[1] != "Part Number"]
        self.assertEqual([r[1] for r in rows], ["B-SRX1600-AC-EPRO3"])
        self.assertEqual(rows[0][4], "12345.00")
        jn = (out / "Example-Firewall-juniper-bom.csv").read_text().splitlines()
        self.assertEqual(jn[1].split(",")[:4], ["1.0", "B-SRX1600-AC-EPRO3", "1", "36"])
        lines = [l for l in jn[1:] if l.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(list(csv.reader([lines[1]]))[0][4], "B-SRX1600-AC-EPRO3")
        self.assertEqual(list(csv.reader([lines[1]]))[0][-2:], ["incl.", "0.00"])
        self.assertNotIn(",SRX1600-AC,", "\n".join(jn))


if __name__ == "__main__":
    unittest.main()
