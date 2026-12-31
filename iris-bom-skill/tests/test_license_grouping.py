
"""Standalone licenses go into the catalog's separate license products.

The catalog shape follows the Lake Station case: a standalone subscription is
accepted both by a switch's sub-model and by a separate license product.
Ids are fake; product names follow the Iris catalog.
"""

from __future__ import annotations

import csv
import sys
import unittest
from collections import Counter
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

HPE = "Hewlett Packard Enterprise"
JUNIPER = "Juniper Networks"

# sku -> (product id, label, type, manufacturer)
PRODUCTS = {
    "FAKE-LC-SW1": ("951001", "Fake switch", "Switch", HPE),
    "FAKE-LC-SW2": ("951002", "Fake switch without subscriptions", "Switch", HPE),
    "FAKE-LC-SW3": ("951003", "Fake switch with a licenses picker", "Switch", HPE),
    "FAKE-LC-CENTRAL": ("951004", "Aruba Central Licenses", "Software", HPE),
    "FAKE-LC-MIST": ("951005", "Juniper Mist Cloud AP Licenses", "Software", JUNIPER),
    "FAKE-LC-AP": ("951006", "Fake wireless access point", "Wireless", JUNIPER),
}
# sku -> (part id, description, manufacturer id)
PARTS = {
    "FAKE-LC-SW1": ("961001", "Fake switch with subscription sub-model", "101"),
    "FAKE-LC-SW2": ("961002", "Fake switch without subscriptions", "101"),
    "FAKE-LC-SW3": ("961003", "Fake switch with a licenses picker", "101"),
    "FAKE-LC-CENTRAL": ("961004", "Fake central gateway subscription", "101"),
    "Q9Y60AAE": ("961005", "Fake cloud management 5-year Subscription E-STU", "101"),
    "FAKE-CLOUD-B": ("961006", "Fake feature pack", "101"),
    "FAKE-CLOUD-C": ("961007", "Fake standalone software license", "101"),
    "FAKE-LIC-LOOKING": ("961008", "Fake standalone hardware", "101"),
    "FAKE-OPTIC-X": ("961009", "Fake optical transceiver", "101"),
    "FAKE-CLOUD-A": ("961010", "Fake cloud switch 5-year Subscription E-STU", "101"),
    "FAKE-LC-MIST": ("961011", "Fake wireless management subscription for one year", "19"),
    "FAKE-LC-AP": ("961012", "Fake wireless access point", "19"),
    "FAKE-MIST-5Y": ("961013", "Fake wireless management subscription for five years", "19"),
    "FAKE-MIST-FEATURE": ("961014", "Fake wireless analytics feature", "19"),
}


def rule(pid: str, partid: str) -> str:
    return (
        "<INTERPROP>" + L(RULEID="1", CONDITION="1",
                          EFFECT=f"($FREEFORM$=$PROP{pid}.PARTID$={partid})") + "</INTERPROP>"
    )


def token_prop(pid: str, label: str, tokens: list[str]) -> str:
    options = "".join(
        "<OPTION>" + L(OPTIONID=str(i), LABEL=f"Option {i}", TOKEN=token, FLAGS="0") + "</OPTION>"
        for i, token in enumerate(tokens, 1)
    )
    return "<PROPERTY>" + L(PROPERTYID=pid, LABEL=label) + "<OPTIONS>" + options + "</OPTIONS></PROPERTY>"


def listing(products) -> bytes:
    return W("".join(
        "<LISTINGITEM>" + L(PARTNUMBER=sku, PRODUCTID=pid, MODELVER="1", LABEL=label,
                            TYPELABEL=kind, MANUNAME=maker) + "</LISTINGITEM>"
        for sku, (pid, label, kind, maker) in products.items()
    ))


def add_license_catalog(cache: Path) -> None:
    (cache / "misc" / "prodlist_8.mod").write_bytes(listing(PRODUCTS))
    (cache / "misc" / "manu_8.mod").write_bytes(W(
        "<ORGANIZATION>" + L(ORGID="101", NAME=HPE) + "</ORGANIZATION>"
        + "<ORGANIZATION>" + L(ORGID="19", NAME=JUNIPER) + "</ORGANIZATION>"
    ))
    (cache / "part" / "part_4.mod").write_bytes(W("".join(
        "<PART>" + L(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID=mid) + "</PART>"
        for sku, (pid, desc, mid) in PARTS.items()
    )))

    def write(pid: str, sku: str, props: str = "", subs: str = "", effects: str = "", label: str = "Fake switch"):
        model = "<BVLABEL>" + label + "</BVLABEL>" + fixtures._model(
            P("1", "Select Model", options=[("1", sku, "")]) + props, subs
        )
        model += "<INTERPROPRULES>" + effects + "</INTERPROPRULES>"
        (cache / "prod" / f"prod{pid}_1.mod").write_bytes(W(model))

    sub = "\n".join(["<SUBMODEL>", L(SUBMODID="1", PRODID="951010", VERSION="0") + "</SUBMODEL>", ""])
    write("951001", "FAKE-LC-SW1", subs=sub)
    write("951002", "FAKE-LC-SW2",
          props=P("2", "Optional Transceivers", options=[("1", "FAKE-OPTIC-X", "")])
          + P("3", "Accessory", options=[("1", "FAKE-LIC-LOOKING", "")]))
    write("951003", "FAKE-LC-SW3",
          props=P("4", "Subscriptions", options=[("1", "Feature package", "")]).replace(
              "<TOOLTIP></TOOLTIP>", "<TOOLTIP></TOOLTIP>" + L(PARTID="961006")))
    write("951004", "FAKE-LC-CENTRAL",
          props=P("5", "Subscription Licenses") + P("6", "Additional Subscriptions") + P("7", "Feature"),
          effects=rule("5", "961005") + rule("6", "961010") + rule("7", "961006"),
          label="Aruba Central Licenses")

    dynamic = (
        "<INTERPROP>" + L(
            RULEID="1", CONDITION="1",
            EFFECT='($FREEFORM$=$PROP9.PARTID$=$PARTID($PROP7.TOK$+$PROP8.TOK$)$)',
        ) + "</INTERPROP>"
    )
    feature = P("10", "Analytics feature").replace(
        "</PROPERTY>", L(PARTID="961014") + "</PROPERTY>")
    write("951005", "FAKE-LC-MIST",
          props=token_prop("7", "Cloud Subscriptions", ["FAKE-MIST-"])
          + token_prop("8", "Term", ["1Y", "5Y"]) + P("9", "Subscription count") + feature,
          effects=dynamic, label="Juniper Mist Cloud AP Licenses")
    write("951006", "FAKE-LC-AP",
          props=P("4", "Subscriptions", options=[("1", "FAKE-MIST-5Y", ""), ("2", "FAKE-MIST-FEATURE", "")]),
          label="Fake wireless access point")
    (cache / "prod" / "prod951010_2.mod").write_bytes(W(
        "<BVLABEL>Fake service pack submodel</BVLABEL>"
        + fixtures._model(P("5", "Cloud SKU") + P("6", "Power Options", options=[("1", "FAKE-PSU-2", "")]))
        + "<INTERPROPRULES>" + rule("5", "961005") + rule("5", "961010") + rule("6", "910004")
        + "</INTERPROPRULES>"
    ))


class LicenseGroupingTests(Base):
    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        self.cache = paths["cache"]
        add_license_catalog(self.cache)
        self.template = fixtures.make_template(self.dir / "template.isf")
        fixtures.add_full_price_list(self.dir / "fake" / "Intangi" / "cache")
        self.n = 0

    def build(self, lines, *extra):
        self.n += 1
        self.out = self.dir / f"out{self.n}"
        spec = self.write_spec({"project": "P", "sites": [{"name": "S", "lines": lines}]})
        return run_cli(*self.args, "build", "--spec", str(spec), "--out", str(self.out),
                       "--template", str(self.template), "--isf", "--price-list", fixtures.FULL_PRICE_LIST, "--format", "csv", *extra)

    def equipment(self):
        ds = site_of(self.out / "P.isf")
        result = []
        for eq in ds.find("EQUIPMENTS").findall("EQUIPMENT"):
            multiplier = 1
            for prop in eq.find("PROPERTYS").findall("PROPERTY"):
                if prop.text_of("LABEL") == "Quantity Multiplier":
                    multiplier = int(prop.text_of("VALUE"))
            parts = [
                (e.text_of("PRT_NUM"), int(e.text_of("PRT_QTY")), e.text_of("SOURCE"))
                for e in eq.find("EQPARTS").findall("EQPART")
            ]
            result.append({"product": eq.text_of("PRODUCTID"), "qty": multiplier, "parts": parts})
        return result

    def contents(self):
        devices = {}
        by_id = {pid: sku for sku, (pid, *_rest) in PRODUCTS.items()}
        by_id["951007"] = "FAKE-LC-OTHER"
        for eq in self.equipment():
            name = by_id[eq["product"]]
            self.assertNotIn(name, devices)
            devices[name] = eq["parts"]
        misc = site_of(self.out / "P.isf").find("MISCPARTS")
        loose = [(m.text_of("PARTID"), int(m.text_of("MISCPARTQTY")))
                 for m in (misc.findall("MISCPART") if misc is not None else [])]
        return devices, loose

    def totals(self):
        totals = Counter()
        for eq in self.equipment():
            for sku, qty, _source in eq["parts"]:
                totals[sku] += qty * eq["qty"]
        misc = site_of(self.out / "P.isf").find("MISCPARTS")
        by_id = {pid: sku for sku, (pid, _desc, _mid) in PARTS.items()}
        for m in (misc.findall("MISCPART") if misc is not None else []):
            totals[by_id.get(m.text_of("PARTID"), m.text_of("PARTID"))] += int(m.text_of("MISCPARTQTY"))
        return totals

    def assert_stops(self, lines, *messages):
        for extra in ((), ("--allow-partial",)):
            with self.subTest(extra=extra):
                code, _, stderr = self.build(lines, *extra)
                self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
                self.assertIn("Stop and ask the user", stderr)
                for message in messages:
                    self.assertIn(message, stderr)
                self.assertFalse((self.out / "P.isf").exists())

    def test_lake_station_aruba_licenses_go_to_central_licenses(self):
        code, stdout, stderr = self.build([
            {"sku": "Q9Y60AAE", "qty": 157},
            {"sku": "FAKE-LC-SW1", "qty": 3},
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-CLOUD-A", "qty": 10},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices, {
            "FAKE-LC-CENTRAL": [("Q9Y60AAE", 157, "3"), ("FAKE-CLOUD-A", 10, "3")],
            "FAKE-LC-SW1": [("FAKE-LC-SW1", 1, "1")],
            "FAKE-LC-SW2": [("FAKE-LC-SW2", 1, "1")],
        })
        central = next(e for e in self.equipment() if e["product"] == "951004")
        self.assertEqual(central["qty"], 1)
        self.assertEqual(loose, [])
        self.assertIn("license Q9Y60AAE placed in separate license product Aruba Central Licenses", stdout)
        with (self.out / "P-bom.csv").open() as fh:
            rows = list(csv.reader(fh))
        self.assertTrue(any("Q9Y60AAE" in row and "157" in row for row in rows), rows)
        self.assertFalse(any("FAKE-LC-CENTRAL" in row for row in rows), rows)

    def test_juniper_mist_subscription_goes_to_mist_licenses(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-AP", "qty": 4},
            {"sku": "FAKE-MIST-5Y", "qty": 7},
            {"sku": "FAKE-MIST-FEATURE", "qty": 2},
            {"sku": "Q9Y60AAE", "qty": 3},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices, {
            "FAKE-LC-AP": [("FAKE-LC-AP", 1, "1")],
            "FAKE-LC-MIST": [("FAKE-MIST-5Y", 7, "3"), ("FAKE-MIST-FEATURE", 2, "3")],
            "FAKE-LC-CENTRAL": [("Q9Y60AAE", 3, "3")],
        })
        self.assertEqual(loose, [])

    def test_license_identified_only_by_device_picker_goes_to_license_product(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-CLOUD-B", "qty": 6},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.contents()[0], {"FAKE-LC-CENTRAL": [("FAKE-CLOUD-B", 6, "3")]})

    def test_existing_license_products_are_reused(self):
        for lines in (
            [
                {"sku": "FAKE-LC-CENTRAL", "qty": 1},
                {"sku": "FAKE-LC-SW2", "qty": 1},
                {"sku": "Q9Y60AAE", "qty": 157},
            ],
            [
                {"sku": "Q9Y60AAE", "qty": 157},
                {"sku": "FAKE-LC-SW2", "qty": 1},
                {"sku": "FAKE-LC-CENTRAL", "qty": 1},
                {"sku": "FAKE-CLOUD-A", "qty": 2, "parent": "FAKE-LC-CENTRAL"},
            ],
        ):
            with self.subTest(lines=lines):
                code, _, stderr = self.build(lines)
                self.assertEqual(code, 0, stderr)
                central = [e for e in self.equipment() if e["product"] == "951004"]
                self.assertEqual(len(central), 1)
                expected = [("FAKE-LC-CENTRAL", 1, "1")]
                if len(lines) == 4:
                    expected.append(("FAKE-CLOUD-A", 2, "3"))
                expected.append(("Q9Y60AAE", 157, "3"))
                self.assertEqual(central[0]["parts"], expected)

    def test_total_license_count_equals_spec_for_added_and_existing_products(self):
        cases = [
            [{"sku": "Q9Y60AAE", "qty": 157}, {"sku": "FAKE-CLOUD-A", "qty": 10},
             {"sku": "FAKE-MIST-5Y", "qty": 7}],
            [{"sku": "FAKE-LC-CENTRAL", "qty": 2}, {"sku": "Q9Y60AAE", "qty": 10},
             {"sku": "FAKE-LC-MIST", "qty": 3}, {"sku": "FAKE-MIST-5Y", "qty": 9}],
        ]
        licensed = {"Q9Y60AAE", "FAKE-CLOUD-A", "FAKE-MIST-5Y", "FAKE-LC-CENTRAL", "FAKE-LC-MIST"}
        for lines in cases:
            with self.subTest(lines=lines):
                code, _, stderr = self.build(lines)
                self.assertEqual(code, 0, stderr)
                actual = self.totals()
                expected = Counter()
                for line in lines:
                    expected[line["sku"]] += line["qty"]
                self.assertEqual(actual, expected)
                self.assertEqual(sum(actual[s] for s in licensed), sum(line["qty"] for line in lines))

    def test_no_license_product_stops_even_when_a_device_accepts_it(self):
        self.assert_stops([
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-CLOUD-C", "qty": 1},
        ], "license FAKE-CLOUD-C has no parent and no separate license product")

        products = {k: v for k, v in PRODUCTS.items() if k != "FAKE-LC-CENTRAL"}
        (self.cache / "misc" / "prodlist_8.mod").write_bytes(listing(products))
        self.assert_stops([
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "FAKE-LC-SW3", "qty": 1},
            {"sku": "Q9Y60AAE", "qty": 157},
            {"sku": "FAKE-CLOUD-B", "qty": 1},
        ], "license Q9Y60AAE has no parent and no separate license product",
            "license FAKE-CLOUD-B has no parent and no separate license product")

    def test_multiple_license_products_stop_and_list_candidates(self):
        products = dict(PRODUCTS)
        products["FAKE-LC-OTHER"] = ("951007", "Fake Other Licenses", "Software", HPE)
        (self.cache / "misc" / "prodlist_8.mod").write_bytes(listing(products))
        (self.cache / "prod" / "prod951007_1.mod").write_bytes(
            (self.cache / "prod" / "prod951004_1.mod").read_bytes())
        parts = dict(PARTS)
        parts["FAKE-LC-OTHER"] = ("961099", "Fake other license product", "101")
        (self.cache / "part" / "part_4.mod").write_bytes(W("".join(
            "<PART>" + L(PARTID=p, PARTNUMBER=s, DESCRIPTION=d, MANUFACTURERID=m) + "</PART>"
            for s, (p, d, m) in parts.items()
        )))
        # Having one candidate in the spec does not silently choose it.
        self.assert_stops([
            {"sku": "FAKE-LC-CENTRAL", "qty": 1},
            {"sku": "Q9Y60AAE", "qty": 157},
        ], "license Q9Y60AAE has no parent and 2 separate license products",
            "Aruba Central Licenses (FAKE-LC-CENTRAL)", "Fake Other Licenses (FAKE-LC-OTHER)")

    def test_duplicate_existing_license_products_stop(self):
        self.assert_stops([
            {"sku": "FAKE-LC-CENTRAL", "qty": 1},
            {"sku": "FAKE-LC-CENTRAL", "qty": 1},
            {"sku": "Q9Y60AAE", "qty": 5},
        ], "this site lists Aruba Central Licenses (FAKE-LC-CENTRAL) 2 times")

    def test_explicit_parent_and_misc_placement_take_precedence(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 2},
            {"sku": "Q9Y60AAE", "qty": 6, "parent": "FAKE-LC-SW1"},
            {"sku": "FAKE-CLOUD-A", "qty": 3, "placement": "misc"},
            {"sku": "FAKE-CLOUD-C", "qty": 2, "placement": "misc"},
        ])
        self.assertEqual(code, 0, stderr)
        devices, loose = self.contents()
        self.assertEqual(devices, {
            "FAKE-LC-SW1": [("FAKE-LC-SW1", 1, "1"), ("Q9Y60AAE", 3, "3")],
        })
        self.assertEqual(loose, [("961010", 3), ("961007", 2)])

    def test_explicit_children_of_a_license_product_stay_under_it(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-MIST", "qty": 1},
            {"sku": "FAKE-MIST-5Y", "qty": 4, "parent": "FAKE-LC-MIST"},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.contents()[0], {
            "FAKE-LC-MIST": [("FAKE-LC-MIST", 1, "1"), ("FAKE-MIST-5Y", 4, "3")],
        })

    def test_included_and_attached_licenses_are_not_moved(self):
        code, stdout, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "Q9Y60AAE", "qty": 1, "parent": "FAKE-LC-SW1", "included": True},
        ])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(self.contents()[0], {
            "FAKE-LC-SW1": [("FAKE-LC-SW1", 1, "1"), ("Q9Y60AAE", 1, "3")],
        })
        self.assertNotIn("separate license product", stdout)

        code, stdout, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 1},
            {"sku": "FAKE-CLOUD-A", "qty": 1, "included": True},
        ])
        self.assertNotIn("separate license product", stdout + stderr)
        self.assertNotIn("license FAKE-CLOUD-A has no parent", stderr)

    def test_indivisible_total_under_explicit_parent_errors(self):
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW1", "qty": 3},
            {"sku": "Q9Y60AAE", "qty": 157, "parent": "FAKE-LC-SW1"},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("child Q9Y60AAE of FAKE-LC-SW1: total quantity 157 cannot be split evenly across 3", stderr)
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
        self.assertEqual(devices, {
            "FAKE-LC-SW1": [("FAKE-LC-SW1", 1, "1")],
            "FAKE-LC-SW2": [("FAKE-LC-SW2", 1, "1")],
        })
        self.assertEqual(loose, [("961009", 2), ("910004", 1)])
        self.assertNotIn("separate license product", stdout)

        # A SKU that looks like a license is not treated as one; it follows
        # the normal stop-and-ask placement.
        code, _, stderr = self.build([
            {"sku": "FAKE-LC-SW2", "qty": 1},
            {"sku": "FAKE-LIC-LOOKING", "qty": 1},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS, stderr)
        self.assertIn("unresolved part(s)", stderr)
        self.assertNotIn("license FAKE-LIC-LOOKING", stderr)


if __name__ == "__main__":
    unittest.main()
