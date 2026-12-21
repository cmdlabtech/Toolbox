"""Picker-first resolution for any configurable product. Fake catalogs only."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import catalog  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402
from test_srx import props_of, site_of  # noqa: E402

W = fixtures.wrap
L = fixtures._leafs
P = fixtures._prop
M = fixtures._model

# Fake products:
#   900301 FAKE-GW-1   pickers: Select Model, Pre-Configured Bundles, Select Configuration
#   900302 FAKE-ED-1   picker: Chassis / Bundle
#   900303 FAKE-AMB-A and 900304 FAKE-AMB-B both offer "Select Bundle" option FAKE-SHARED-B
#   900001 (fake switch family) gets an "Optional Transceivers" add-on picker
PARTS = {
    "FAKE-GW-1": ("930001", "Fake gateway appliance", "99"),
    "FAKE-GW-1-CFG2": ("930002", "Fake gateway configuration 2", "99"),
    "B-FAKE-GW-1-BND": ("930003", "Fake gateway bundle", "99"),
    "FAKE-GW-1-PRO": ("930004", "Fake gateway pro model", "99"),
    "FAKE-ED-1": ("930005", "Fake edge device", "99"),
    "FAKE-ED-1-CH2": ("930006", "Fake edge chassis 2", "99"),
    "FAKE-SHARED-B": ("930007", "Fake bundle shared by two products", "99"),
    "FAKE-SFP-10G-LR": ("930008", "Fake 10G LR transceiver", "99"),
    "FAKE-SVC-XYZ": ("930009", "Fake appliance with no product or picker", "99"),
    "FAKE-AMB-A": ("930010", "Fake ambiguous product A", "99"),
    "FAKE-AMB-B": ("930011", "Fake ambiguous product B", "99"),
    "FAKE-MULTI-1": ("930012", "Fake part matching two options", "99"),
}


def add_pickers(cache: Path) -> None:
    cache = Path(cache)
    listing = "".join(
        "<LISTINGITEM>\n" + L(PARTNUMBER=sku, PRODUCTID=pid, MODELVER="1", LABEL=sku,
                              TYPELABEL="Gateway", MANUNAME="Fakevendor Networks") + "</LISTINGITEM>\n"
        for sku, pid in (("FAKE-GW-1", "900301"), ("FAKE-ED-1", "900302"),
                         ("FAKE-AMB-A", "900303"), ("FAKE-AMB-B", "900304"))
    )
    (cache / "misc" / "prodlist_7.mod").write_bytes(W(listing))
    (cache / "part" / "part_3.mod").write_bytes(W("".join(
        "<PART>\n" + L(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=d, MANUFACTURERID=m) + "</PART>\n"
        for sku, (pid, d, m) in PARTS.items())))
    gw = (
        P("951", "Select Model", options=[("1", "FAKE-GW-1", ""), ("2", "FAKE-GW-1-PRO", "")])
        + P("952", "Pre-Configured Bundles", options=[("3", "FAKE-GW-1-BND", "")])
        # FAKE-GW-1-BND is also here: the bundle picker must win.
        + P("953", "Select Configuration", options=[
            ("4", "FAKE-GW-1-CFG2", ""), ("5", "FAKE-GW-1-BND", ""),
            ("6", "FAKE-MULTI-1 base", ""), ("7", "FAKE-MULTI-1 plus", "")])
        + P("954", "Optional Transceivers", options=[("8", "FAKE-SFP-10G-LR", "")])
    )
    (cache / "prod" / "prod900301_1.mod").write_bytes(W(M(gw)))
    ed = (
        P("961", "Select Model", options=[("1", "FAKE-ED-1", "")])
        + P("962", "Chassis / Bundle", options=[("2", "FAKE-ED-1-CH2", "")])
    )
    (cache / "prod" / "prod900302_1.mod").write_bytes(W(M(ed)))
    for pid, sku in (("900303", "FAKE-AMB-A"), ("900304", "FAKE-AMB-B")):
        props = (P("971", "Select Model", options=[("1", sku, "")])
                 + P("972", "Select Bundle", options=[("2", "FAKE-SHARED-B", "")]))
        (cache / "prod" / f"prod{pid}_1.mod").write_bytes(W(M(props)))


class PickerBase(Base):
    def setup_index(self):
        self.setup_pickers()
        return self.index

    def setup_pickers(self):
        args, paths = self.fake()
        fixtures.add_srx(paths["cache"])
        add_pickers(paths["cache"])
        self.cache = paths["cache"]
        self.index = catalog.load_or_build(self.cache, log=lambda m: None)
        return args

    def build_isf(self, lines):
        args = self.setup_pickers()
        template = fixtures.make_template(self.dir / "template.isf")
        out = self.dir / f"out{len(list(self.dir.glob('out*')))}"
        spec = {"project": "P", "sites": [{"name": "S", "lines": lines}]}
        code, stdout, stderr = run_cli(*args, "build", "--spec", str(self.write_spec(spec)), "--out", str(out),
                                       "--template", str(template), "--isf")
        return code, stdout, stderr, out / "P.isf"

    def one_device(self, path):
        ds = site_of(path)
        eqs = ds.find("EQUIPMENTS").findall("EQUIPMENT")
        self.assertEqual(len(eqs), 1)
        misc = ds.find("MISCPARTS")
        return eqs[0], (misc.findall("MISCPART") if misc is not None else [])


class GeneralPickerTests(PickerBase):
    def test_select_configuration_places_device_and_sets_picker(self):
        code, stdout, stderr, isf = self.build_isf([{"sku": "FAKE-GW-1-CFG2", "qty": 3}])
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("warning:", stderr)
        self.assertIn("placed as FAKE-GW-1 device with 'Select Configuration' set to FAKE-GW-1-CFG2", stdout)
        eq, misc = self.one_device(isf)
        self.assertEqual(eq.text_of("PRODUCTID"), "900301")
        self.assertEqual(eq.text_of("PARTID"), "930001")
        p = props_of(eq)
        self.assertEqual(p["Select Model"][0], "FAKE-GW-1")
        self.assertEqual(p["Select Configuration"][0], "FAKE-GW-1-CFG2")
        self.assertEqual(p["Quantity Multiplier"][0], "3")
        self.assertEqual(misc, [])
        self.assertEqual([e.text_of("PRT_NUM") for e in eq.find("EQPARTS").findall("EQPART")], ["FAKE-GW-1-CFG2"])

    def test_chassis_bundle_picker_and_b_prefixed_part(self):
        prod, how = catalog.resolve_product(self.setup_index(), "FAKE-ED-1-CH2")
        self.assertEqual((prod["productid"], prod["selection_picker"]), ("900302", "Chassis / Bundle"))
        code, _, stderr, isf = self.build_isf([{"sku": "FAKE-ED-1-CH2", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        p = props_of(self.one_device(isf)[0])
        self.assertEqual(p["Select Model"][0], "FAKE-ED-1")
        self.assertEqual(p["Chassis / Bundle"][0], "FAKE-ED-1-CH2")


class PrecedenceTests(PickerBase):
    def test_precedence_product_then_model_then_bundle_then_selection(self):
        idx = self.setup_index()
        self.assertEqual(catalog.resolve_product(idx, "FAKE-GW-1")[1], "product list")
        prod, how = catalog.resolve_product(idx, "FAKE-GW-1-PRO")
        self.assertEqual(how, "model option FAKE-GW-1-PRO")
        self.assertNotIn("selection_option", prod)
        # Listed by both the bundle picker and Select Configuration: bundle wins.
        prod, how = catalog.resolve_product(idx, "B-FAKE-GW-1-BND")
        self.assertEqual(how, "pre-configured bundle option FAKE-GW-1-BND")
        self.assertIn("bundle_option", prod)
        prod, how = catalog.resolve_product(idx, "FAKE-GW-1-CFG2")
        self.assertTrue(how.startswith("selection picker 'Select Configuration'"))
        # SRX bundle still resolves through Pre-Configured Bundles.
        self.assertIn("pre-configured bundle", catalog.resolve_product(idx, "B-SRX1600-AC-EPRO3")[1])

    def test_index_version_bumped_for_new_picker_index(self):
        self.assertEqual(catalog.INDEX_VERSION, 3)


class PickerSafetyTests(PickerBase):
    def test_addon_optic_picker_does_not_spawn_device(self):
        idx = self.setup_index()
        self.assertIsNone(catalog.resolve_product(idx, "FAKE-SFP-10G-LR")[0])
        code, _, stderr, isf = self.build_isf([
            {"sku": "FAKE-SW-24A", "qty": 1},
            {"sku": "FAKE-SFP-10G-LR", "qty": 2, "parent": "FAKE-SW-24A"},
            {"sku": "FAKE-SFP-10G-LR", "qty": 1},
        ])
        self.assertEqual(code, 0, stderr)
        ds = site_of(isf)
        self.assertEqual(len(ds.find("EQUIPMENTS").findall("EQUIPMENT")), 1)
        self.assertEqual([m.text_of("PARTID") for m in ds.find("MISCPARTS").findall("MISCPART")], ["930008"])
        self.assertNotIn("warning:", stderr)  # optics are expected loose parts

    def test_shared_selection_option_is_ambiguous_and_warns(self):
        idx = self.setup_index()
        prod, how = catalog.resolve_product(idx, "FAKE-SHARED-B")
        self.assertIsNone(prod)
        self.assertIn("selection picker of 2 products", how)
        code, _, stderr, isf = self.build_isf([{"sku": "FAKE-SHARED-B", "qty": 1}])
        self.assertEqual(code, 0, stderr)
        ds = site_of(isf)
        self.assertEqual(ds.find("EQUIPMENTS").findall("EQUIPMENT"), [])
        self.assertEqual(len(ds.find("MISCPARTS").findall("MISCPART")), 1)
        self.assertIn("warning: S: FAKE-SHARED-B was placed as a loose part", stderr)
        self.assertIn("selection picker of 2 products", stderr)

    def test_two_options_matching_one_part_do_not_guess(self):
        idx = self.setup_index()
        # Exact option text only, so descriptive options never match by token.
        self.assertIsNone(catalog.resolve_product(idx, "FAKE-MULTI-1")[0])

    def test_unexpected_loose_part_warns_but_accessories_do_not(self):
        code, _, stderr, isf = self.build_isf([
            {"sku": "FAKE-SVC-XYZ", "qty": 1}, {"sku": "FAKE-DAC-1M", "qty": 2}])
        self.assertEqual(code, 0, stderr)
        self.assertIn("warning: S: FAKE-SVC-XYZ was placed as a loose part under Miscellaneous Parts", stderr)
        self.assertNotIn("FAKE-DAC-1M was placed", stderr)
        self.assertEqual(len(site_of(isf).find("MISCPARTS").findall("MISCPART")), 2)

    def test_selection_label_rules(self):
        for label in ("Select Configuration", "Select Bundle", "Chassis / Bundle", "Choose Edition"):
            self.assertTrue(catalog.is_selection_picker(label), label)
        for label in ("Select Model", "Select Model_", "Pre-Configured Bundles", "Optional Transceivers",
                      "Select Optics Bundle", "Power Cord Selection", "Select Subscription Features",
                      "Select Model type", "Support Type"):
            self.assertFalse(catalog.is_selection_picker(label), label)


if __name__ == "__main__":
    unittest.main()
