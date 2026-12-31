"""Standalone licenses are grouped using Iris model and picker data.

The catalog shape follows the Lake Station case: a standalone subscription is
assigned by a rule in a switch's sub-model. All ids and part numbers are fake.
"""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402
from test_srx import site_of  # noqa: E402

L = fixtures._leafs
P = fixtures._prop
W = fixtures.wrap

PRODUCTS = {
    "FAKE-LC-SW1": "951001",
    "FAKE-LC-SW2": "951002",
    "FAKE-LC-SW3": "951003",
    "FAKE-LC-CENTRAL": "951004",
}
PARTS = {
    "FAKE-LC-SW1": ("961001", "Fake switch with subscription sub-model"),
    "FAKE-LC-SW2": ("961002", "Fake switch without subscriptions"),
    "FAKE-LC-SW3": ("961003", "Fake switch with a licenses picker"),
    "FAKE-LC-CENTRAL": ("961004", "Fake central management product"),
    "FAKE-CLOUD-A": ("961005", "Fake cloud management 5-year Subscription E-STU"),
    "FAKE-CLOUD-B": ("961006", "Fake feature pack"),
    "FAKE-CLOUD-C": ("961007", "Fake standalone software license"),
    "FAKE-LIC-LOOKING": ("961008", "Fake standalone hardware"),
    "FAKE-OPTIC-X": ("961009", "Fake optical transceiver"),
}


def rule(pid: str, partid: str) -> str:
    return (
        "<INTERPROP>" + L(RULEID="1", CONDITION="1",
                          EFFECT=f"($FREEFORM$=$PROP{pid}.PARTID$={partid})") + "</INTERPROP>"
    )


def add_license_catalog(cache: Path) -> None:
    listing = "".join(
        "<LISTINGITEM>" + L(PARTNUMBER=sku, PRODUCTID=pid, MODELVER="1", LABEL=sku,
                            TYPELABEL="Switch", MANUNAME="Fakevendor Networks") + "</LISTINGITEM>"
        for sku, pid in PRODUCTS.items()
    )
    (cache / "misc" / "prodlist_8.mod").write_bytes(W(listing))
    (cache / "part" / "part_4.mod").write_bytes(W("".join(
        "<PART>" + L(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID="99") + "</PART>"
        for sku, (pid, desc) in PARTS.items()
    )))

    def write(pid: str, sku: str, props: str = "", subs: str = "", effects: str = "", label: str = "Fake switch"):
        model = "<BVLABEL>" + label + "</BVLABEL>" + fixtures._model(
            P("1", "Select Model", options=[("1", sku, "")]) + props, subs
        )
        model += "<INTERPROPRULES>" + effects + "</INTERPROPRULES>"
        (cache / "prod" / f"prod{pid}_1.mod").write_bytes(W(model))

    sub = '\n'.join(['<SUBMODEL>', L(SUBMODID="1", PRODID="951010", VERSION="0") + '</SUBMODEL>', ''])
    write("951001", "FAKE-LC-SW1", subs=sub)
    write("951002", "FAKE-LC-SW2",
          props=P("2", "Optional Transceivers", options=[("1", "FAKE-OPTIC-X", "")])
          + P("3", "Accessory", options=[("1", "FAKE-LIC-LOOKING", "")]))
    write("951003", "FAKE-LC-SW3",
          props=P("4", "Subscriptions", options=[("1", "Feature package", "")]).replace(
              "<TOOLTIP></TOOLTIP>", "<TOOLTIP></TOOLTIP>" + L(PARTID="961006")))
    write("951004", "FAKE-LC-CENTRAL", props=P("5", "FAKE-CLOUD-A AP"),
          effects=rule("5", "961005"), label="Fake Central Licenses")
    (cache / "prod" / "prod951010_2.mod").write_bytes(W(
        "<BVLABEL>Fake service pack submodel</BVLABEL>"
        + fixtures._model(P("5", "Cloud SKU") + P("6", "Power Options", options=[("1", "FAKE-PSU-2", "")]))
        + "<INTERPROPRULES>" + rule("5", "961005") + rule("6", "910004") + "</INTERPROPRULES>"
    ))


class LicenseGroupingTests(Base):
    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        add_license_catalog(paths["cache"])
        self.template = fixtures.make_template(self.dir / "template.isf")
        self.n = 0

    def build(self, lines, *extra):
        self.n += 1
        self.out = self.dir / f"out{self.n}"
        spec = self.write_spec({"project": "P", "sites": [{"name": "S", "lines": lines}]})
        return run_cli(*self.args, "build", "--spec", str(spec), "--out", str(self.out),
                       "--template", str(self.template), "--isf", "--format", "csv", *extra)

    def contents(self):
        ds = site_of(self.out / "P.isf")
        devices = {}
        for eq in ds.find("EQUIPMENTS").findall("EQUIPMENT"):
            parts = eq.find("EQPARTS").findall("EQPART")
            devices[parts[0].text_of("PRT_NUM")] = [
                (e.text_of("PRT_NUM"), int(e.text_of("PRT_QTY")), e.text_of("SOURCE")) for e in parts[1:]
            ]
        misc = ds.find("MISCPARTS")
        loose = [(m.text_of("PARTID"), int(m.text_of("MISCPARTQTY")))
                 for m in (misc.findall("MISCPART") if misc is not None else [])]
        return devices, loose

    def test_single_owner_gets_license_from_submodel_even_when_license_is_first(self):
        code, stdout, stderr = self.build([
            {"sku": "FAKE-CLOUD-A", "qty": 157},
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "FAKE-LC-SW2", "qty": 1},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices, {
            "FAKE-LC-SW1": [("FAKE-CLOUD-A", 157, "3")],
            "FAKE-LC-SW2": [],
        })
        self.assertEqual(loose, [])
        self.assertIn("license FAKE-CLOUD-A grouped under FAKE-LC-SW1", stdout)
        with (self.out / "P-bom.csv").open() as fh:
            rows = list(csv.reader(fh))
        self.assertTrue(any("FAKE-CLOUD-A" in row and "157" in row for row in rows), rows)

    def test_picker_option_part_id_identifies_license_and_divides_quantity(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW3", "qty": 3},
            {"sku": "FAKE-CLOUD-B", "qty": 6},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.contents()[0], {"FAKE-LC-SW3": [("FAKE-CLOUD-B", 2, "3")]})

    def test_ambiguous_owners_stop_and_list_candidates(self):
        for extra in ((), ("--allow-partial",)):
            with self.subTest(extra=extra):
                code, _, stderr = self.build([
                    {"sku": "FAKE-LC-SW1", "qty": 1},
                    {"sku": "FAKE-LC-CENTRAL", "qty": 1},
                    {"sku": "FAKE-CLOUD-A", "qty": 157},
                ], *extra)
                self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
                self.assertIn("license FAKE-CLOUD-A has no parent and 2 devices", stderr)
                self.assertIn("FAKE-LC-SW1", stderr)
                self.assertIn("FAKE-LC-CENTRAL", stderr)
                self.assertIn("Stop and ask the user", stderr)
                self.assertFalse((self.out / "P.isf").exists())

    def test_no_owner_stops_and_lists_catalog_candidates(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-CLOUD-A", "qty": 157},
            {"sku": "FAKE-CLOUD-B", "qty": 1},
            {"sku": "FAKE-CLOUD-C", "qty": 1},
        ], "--allow-partial")
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertFalse((self.out / "P.isf").exists())
        for sku in ("FAKE-CLOUD-A", "FAKE-CLOUD-B", "FAKE-CLOUD-C"):
            self.assertIn(f"license {sku} has no parent and no device on this site accepts it", stderr)
        self.assertIn("FAKE-LC-SW1 (Cloud SKU (sub-model))", stderr)
        self.assertIn("FAKE-LC-SW3 (Subscriptions)", stderr)
        self.assertIn("none found in your Iris catalog", stderr)

    def test_indivisible_total_errors(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 3},
            {"sku": "FAKE-CLOUD-A", "qty": 157},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("child FAKE-CLOUD-A of FAKE-LC-SW1: total quantity 157 cannot be split evenly across 3", stderr)
        self.assertFalse((self.out / "P.isf").exists())

    def test_non_license_standalone_lines_are_unaffected(self):
        code, stdout, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-OPTIC-X", "qty": 2},
            {"sku": "FAKE-PSU-2", "qty": 1, "placement": "misc"},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices, {"FAKE-LC-SW1": [], "FAKE-LC-SW2": []})
        self.assertEqual(loose, [("961009", 2), ("910004", 1)])
        self.assertNotIn("grouped under", stdout)

        # A SKU that looks like a license is not treated as one; it follows
        # the normal stop-and-ask placement.
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-LIC-LOOKING", "qty": 1},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("unresolved part(s)", stderr)
        self.assertNotIn("license FAKE-LIC-LOOKING", stderr)

    def test_explicit_parent_and_misc_placement_take_precedence(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "FAKE-LC-CENTRAL", "qty": 1},
            {"sku": "FAKE-CLOUD-A", "qty": 157, "parent": "FAKE-LC-CENTRAL"},
            {"sku": "FAKE-CLOUD-C", "qty": 2, "placement": "misc"},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices["FAKE-LC-SW1"], [])
        self.assertEqual(devices["FAKE-LC-CENTRAL"], [("FAKE-CLOUD-A", 157, "3")])
        self.assertEqual(loose, [("961007", 2)])


if __name__ == "__main__":
    unittest.main()
