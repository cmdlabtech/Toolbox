"""One US power cord for each power supply. All fixtures are synthetic."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
import test_us_cords  # noqa: E402
from irisbom import cli, modfile  # noqa: E402
from test_iris_bom import Base  # noqa: E402

C13 = test_us_cords.C13
C15 = test_us_cords.C15
LOCALIZED = "FAKE-US - Power Cord - U.S. localization"


def rewrite(path, edit):
    _, body = modfile.read_mod(path)
    path.write_bytes(fixtures.wrap(edit(body)))


class CordPerPowerSupply(Base):
    build = test_us_cords.UsCordBase.build
    equipment = test_us_cords.UsCordBase.equipment
    cord_values = test_us_cords.UsCordBase.cord_values

    def setUp(self):
        super().setUp()
        self.args, self.paths = self.fake()
        self.cache = self.paths["cache"]
        fixtures.add_cord_rules(self.cache)
        self.template = fixtures.make_template(self.dir / "template.isf")
        self.out = self.dir / "out"
        extra = {
            "FAKE-AC-PSU": ("910391", "Fake 1050W 54VDC output 110-240VAC power supply"),
            "FAKE-AC-PSU-B": ("910392", "Fake alternate AC power supply"),
            "FAKE-PSU-COVER": ("910393", "Fake power supply slot blank cover"),
        }
        (self.cache / "part" / "part_4.mod").write_bytes(fixtures.wrap("".join(
            "<PART>\n" + fixtures._leafs(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID="99")
            + "</PART>\n" for sku, (pid, desc) in extra.items())))

    def configure_slots(self, shared=True, label="Power Cord Qty", slots=("1", "3")):
        family = self.cache / "prod" / f"prod{fixtures.CORD_FAMILY_ID}_1.mod"
        if shared:
            rewrite(family, lambda body: re.sub(
                r"<SUBMODEL>\n<SUBMODID>3</SUBMODID>.*?</SUBMODEL>\n", "", body, flags=re.S))
        else:
            subs = "".join("<SUBMODEL>\n" + fixtures._leafs(
                SUBMODID=i, PRODID=fixtures.CORD_SUB_ID, VERSION="0") + "</SUBMODEL>\n" for i in slots)
            rewrite(family, lambda body: re.sub(
                r"<SUBMODELS>.*?</SUBMODELS>", "<SUBMODELS>\n" + subs + "</SUBMODELS>", body, flags=re.S))
        quantity = fixtures._prop_filters("32", label, [], valuedef="1")
        included = fixtures._prop("34", "Make Power Cords INCLUDED",
                                  options=[("1", "TRUE", ""), ("2", "FALSE", "")])
        sub = self.cache / "prod" / f"prod{fixtures.CORD_SUB_ID}_1.mod"
        rewrite(sub, lambda body: body.replace(
            "</PROPERTIES>", quantity + included + "</PROPERTIES>"))

    def quantities(self, eq):
        return {
            int(p.text_of("PROPERTYID")) >> 16: int(p.text_of("VALUE"))
            for p in eq.find("PROPERTYS").findall("PROPERTY")
            if p.text_of("LABEL") in ("Power Cord Qty", "Power Cord Quantity")
        }

    def assert_shared(self, sku, cord, children_lines, devices=1):
        code, _, stderr = self.build([{"sku": sku, "qty": devices}] + children_lines)
        self.assertEqual(code, 0, stderr)
        eqs = self.equipment()
        self.assertEqual(len(eqs), 1)
        eq = eqs[0]
        self.assertEqual(self.cord_values(eq), {test_us_cords.SLOT0: cord})
        return self.quantities(eq)

    def test_dual_psu_switch_gets_two_cords(self):
        self.configure_slots()
        for devices in (1, 3):
            with self.subTest(devices=devices):
                qty = self.assert_shared("FAKE-EX-48MP", C15, [
                    {"sku": "FAKE-AC-PSU", "qty": 2 * devices, "parent": "FAKE-EX-48MP"},
                    {"sku": "FAKE-SFPP-10G-SR", "qty": 2 * devices, "parent": "FAKE-EX-48MP"},
                ], devices)
                self.assertEqual(qty, {1: 2})

    def test_single_psu_switch_gets_one_cord(self):
        self.configure_slots()
        for children in ([], [{"sku": "FAKE-AC-PSU", "qty": 3, "parent": "FAKE-EX-48T"}]):
            with self.subTest(children=children):
                qty = self.assert_shared("FAKE-EX-48T", C13, children, devices=3)
                self.assertEqual(qty, {1: 1})

    def test_shared_slot_also_supports_power_cord_quantity_label(self):
        self.configure_slots(label="Power Cord Quantity")
        qty = self.assert_shared("FAKE-EX-48T", C13, [
            {"sku": "FAKE-AC-PSU", "qty": 1, "parent": "FAKE-EX-48T"},
            {"sku": "FAKE-AC-PSU-B", "qty": 1, "parent": "FAKE-EX-48T"},
        ])
        self.assertEqual(qty, {1: 2})

    def test_dotted_us_localization_is_selected_automatically(self):
        self.configure_slots()
        sub = self.cache / "prod" / f"prod{fixtures.CORD_SUB_ID}_1.mod"
        selector = fixtures._prop_filters("31", "Power Cord Selection", [
            ("1", "No selection at this time (no changes in BOM)", ""),
            ("2", LOCALIZED, ""),
            ("3", "FAKE-EU - Power Cord - Europe localization", ""),
        ])
        quantity = fixtures._prop_filters("32", "Power Cord Qty", [], valuedef="1")
        sub.write_bytes(fixtures.wrap(fixtures._model(selector + quantity)))
        qty = self.assert_shared("FAKE-EX-48T", LOCALIZED, [
            {"sku": "FAKE-AC-PSU", "qty": 2, "parent": "FAKE-EX-48T"},
        ])
        self.assertEqual(qty, {1: 2})

    def test_separate_slots_count_power_supply_quantities(self):
        self.configure_slots(shared=False, label="Power Cord Quantity", slots=("1", "3", "4", "5"))
        code, _, stderr = self.build([
            {"sku": "FAKE-EX-48MP", "qty": 2, "power_cord": C15},
            {"sku": "FAKE-AC-PSU", "qty": 4, "parent": "FAKE-EX-48MP"},
        ])
        self.assertEqual(code, 0, stderr)
        eq = self.equipment()[0]
        self.assertEqual(self.quantities(eq), {1: 1, 3: 1, 4: 1, 5: 0})
        self.assertEqual(set(self.cord_values(eq).values()), {C15})

    def test_blank_covers_and_non_power_accessories_add_no_cords(self):
        self.configure_slots()
        qty = self.assert_shared("FAKE-EX-48T", C13, [
            {"sku": "FAKE-AC-PSU", "qty": 1, "parent": "FAKE-EX-48T"},
            {"sku": "FAKE-PSU-COVER", "qty": 1, "parent": "FAKE-EX-48T"},
            {"sku": "FAKE-SFPP-10G-SR", "qty": 4, "parent": "FAKE-EX-48T"},
        ])
        self.assertEqual(qty, {1: 1})

    def test_dual_dc_switch_still_stops_for_an_unknown_cord(self):
        self.configure_slots()
        code, _, stderr = self.build([
            {"sku": "FAKE-EX-48T-DC", "qty": 1},
            {"sku": "FAKE-AC-PSU", "qty": 2, "parent": "FAKE-EX-48T-DC"},
        ])
        self.assertEqual(code, cli.EXIT_ISF_ERRORS)
        self.assertIn("stop and ask", stderr)


if __name__ == "__main__":
    unittest.main()
