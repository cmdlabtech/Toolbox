"""Verify a built .isf against the Form 470 requirements in the spec.

All fixtures are synthetic.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402
from irisbom import cli  # noqa: E402
from test_iris_bom import Base, run_cli  # noqa: E402
from test_license_grouping import add_license_catalog  # noqa: E402

SWITCHES = [
    {"sku": "FAKE-SW-24B", "qty": 2, "power_cord": "Cord, US, C13"},
    {"sku": "FAKE-PSU-2", "qty": 4, "parent": "FAKE-SW-24B"},
    {"sku": "FAKEAP7-US", "qty": 4},
]


def req(category, qty, make_model, **extra):
    return {"category": category, "qty": qty, "make_model": make_model, **extra}


def form(*requirements, number="270000001"):
    return {"number": number, "requirements": list(requirements)}


class Verify470(Base):
    def setUp(self):
        super().setUp()
        self.args, paths = self.fake()
        add_license_catalog(paths["cache"])
        self.template = fixtures.make_template(self.dir / "template.isf")
        fixtures.add_full_price_list(self.dir / "fake" / "Intangi" / "cache")
        self.n = 0

    def run_build(self, lines, form_470=None, *extra):
        self.n += 1
        self.out = self.dir / f"out{self.n}"
        data = {"project": "P", "sites": [{"name": "S", "lines": lines}]}
        if form_470 is not None:
            data["form_470"] = form_470
        spec = self.write_spec(data)
        code, stdout, stderr = run_cli(*self.args, "build", "--spec", str(spec), "--out", str(self.out),
                                      "--template", str(self.template), "--isf", "--price-list", fixtures.FULL_PRICE_LIST, "--format", "both", *extra)
        return code, stdout, stderr, spec

    def verify(self, spec, *extra):
        return run_cli(*self.args, "verify", "--spec", str(spec), "--isf", str(self.out / "P.isf"), *extra)

    def exports(self):
        return sorted(p.name for p in self.out.iterdir() if p.suffix in (".xlsx", ".csv"))

    def test_clean_pass(self):
        code, stdout, stderr, spec = self.run_build(SWITCHES, form(
            req("Switch", 2, "FAKE-SW-24B"), req("Wireless", 4, "FAKEAP7-US")))
        self.assertEqual(code, 0, stderr)
        self.assertTrue(self.exports())
        code, report, stderr = self.verify(spec)
        self.assertEqual(code, 0, report)
        self.assertIn("verify: clean. Form 470 270000001: 2 requirement(s) match the .isf", report)

    def test_quantity_mismatch(self):
        code, _, _, spec = self.run_build(SWITCHES)
        self.assertEqual(code, 0)
        spec_data = {"project": "P", "sites": [{"name": "S", "lines": SWITCHES}],
                     "form_470": form(req("Switch", 3, "FAKE-SW-24B"), req("Wireless", 4, "FAKEAP7-US"))}
        code, report, stderr = self.verify(self.write_spec(spec_data))
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertIn("requirement 1 (Switch, FAKE-SW-24B, qty 3): the .isf has 2 (FAKE-SW-24B)", report)

    def test_wrong_model(self):
        code, _, _, spec = self.run_build(SWITCHES)
        spec_data = {"project": "P", "sites": [{"name": "S", "lines": SWITCHES}],
                     "form_470": form(req("Switch", 2, "FAKE-SW-24A"), req("Wireless", 4, "FAKEAP7-US"))}
        code, report, stderr = self.verify(self.write_spec(spec_data))
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertIn("requirement 1 (Switch, FAKE-SW-24A, qty 2): FAKE-SW-24A is not in the .isf", report)
        self.assertIn("extra FAKE-SW-24B qty 2", report)

    def test_allowed_equivalent(self):
        lines = [{"sku": "FAKE-SW-24B", "qty": 2, "power_cord": "Cord, US, C13"}]
        code, _, stderr, spec = self.run_build(lines, form(
            req("Switch", 2, "FAKE-SW-24A or equivalent", equivalents=["FAKE-SW-24B"])))
        self.assertEqual(code, 0, stderr)
        code, report, stderr = self.verify(spec)
        self.assertEqual(code, 0, report)
        self.assertIn("matched equivalent FAKE-SW-24B", report)

        # Without "or equivalent", the other model is a mismatch.
        spec_data = {"project": "P", "sites": [{"name": "S", "lines": lines}],
                     "form_470": form(req("Switch", 2, "FAKE-SW-24A", equivalents=["FAKE-SW-24B"]))}
        code, report, _ = self.verify(self.write_spec(spec_data))
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertIn("FAKE-SW-24A is not in the .isf", report)

    def test_extra_spare_optic(self):
        lines = SWITCHES + [{"sku": "FAKE-DAC-1M", "qty": 2}]
        code, _, stderr, spec = self.run_build(lines, form(
            req("Switch", 2, "FAKE-SW-24B"), req("Wireless", 4, "FAKEAP7-US")))
        self.assertEqual(code, cli.EXIT_VERIFY, stderr)
        self.assertIn("extra FAKE-DAC-1M qty 2: in the .isf but not in the Form 470 requirements", stderr)
        self.assertTrue((self.out / "P.isf").exists())

    def test_included_parts_are_not_extras(self):
        lines = [
            {"sku": "FAKE-LC-SW1", "qty": 3},
            {"sku": "FAKE-PSU-2", "qty": 3, "parent": "FAKE-LC-SW1"},
            {"sku": "Q9Y60AAE", "qty": 3},
        ]
        code, _, stderr, spec = self.run_build(lines, form(
            req("Switch", 3, "FAKE-LC-SW1"), req("Software", 3, "Q9Y60AAE")))
        self.assertEqual(code, 0, stderr)
        code, report, stderr = self.verify(spec)
        self.assertEqual(code, 0, stderr + report)
        self.assertNotIn("extra", report + stderr)

    def test_labor_is_ignored(self):
        code, _, stderr, spec = self.run_build(SWITCHES, form(
            req("Switch", 2, "FAKE-SW-24B"), req("Wireless", 4, "FAKEAP7-US"),
            req("Labor", 1, "Installation and configuration")))
        self.assertEqual(code, 0, stderr)
        code, report, stderr = self.verify(spec)
        self.assertEqual(code, 0, report)
        self.assertIn("labor is not placed in Iris and is not checked", report)

    def test_export_refused_until_verify_is_clean(self):
        code, _, stderr, spec = self.run_build(SWITCHES, form(
            req("Switch", 5, "FAKE-SW-24B"), req("Wireless", 4, "FAKEAP7-US")))
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertEqual(self.exports(), [])
        self.assertTrue((self.out / "P.isf").exists())
        self.assertIn("export refused until verify is clean", stderr)

        # Without --template no .isf can be built, so nothing is verified or exported.
        self.n += 1
        out = self.dir / "no-isf"
        code, _, stderr = run_cli(*self.args, "build", "--spec", str(spec), "--out", str(out),
                                  "--price-list", fixtures.FULL_PRICE_LIST)
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--template is required", stderr)
        self.assertIn("export refused: exports are built from the .isf, and no .isf was written", stderr)
        self.assertEqual(list(out.iterdir()) if out.exists() else [], [])

    def test_spec_without_requirements_fails_verify(self):
        code, _, _, spec = self.run_build(SWITCHES)
        self.assertEqual(code, 0)
        code, report, _ = self.verify(spec)
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertIn("the spec has no Form 470 requirements", report)

        spec_data = {"project": "P", "sites": [{"name": "S", "lines": SWITCHES}],
                     "form_470": {"number": "270000001", "requirements": []}}
        code, report, _ = self.verify(self.write_spec(spec_data))
        self.assertEqual(code, cli.EXIT_VERIFY)
        self.assertIn("the spec has no Form 470 requirements", report)


if __name__ == "__main__":
    unittest.main()
