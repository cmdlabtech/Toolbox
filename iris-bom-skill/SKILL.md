---
name: iris-bom
description: Build Intangi Iris style BOM exports (normal xlsx or csv, optionally priced from the Iris price lists already downloaded on this computer, plus Juniper CSV) and, only when asked, an Iris project file (.isf) from a part list, using the Intangi Iris app and catalog installed on the user's own computer. Use when someone wants a BOM or Iris project generated for Iris. Requires a local Iris install; stops if Iris is not installed.
---

# iris-bom

Generates Iris-style BOM files from a part list by reading the Intangi Iris
catalog that is already installed on the user's own computer. The skill ships
no catalog data. Every part id, product id, configurator property, option
code, and country number is looked up at run time from the user's local Iris
cache.

Unofficial. Not affiliated with, endorsed by, or supported by Intangi or HPE.

## When to use

- The user asks for a BOM in Iris format, an Iris export, or a Juniper BOM CSV.
- The user asks for an Iris project file (`.isf`) built from a part list.
- The user wants list prices on the BOM. Every export needs `--price-list`
  (Step 4), and every line other than an `incl.` line must have a catalog
  price. Output is budgetary.

## Requirements

- Intangi Iris installed on this computer (macOS `/Applications/Iris.app`,
  bundle id `com.intangi.iris`, or a Windows install under an `Intangi`
  folder) and signed in at least once so its catalogs are downloaded.
- Python 3.9 or newer with `openpyxl` (`python3 -m pip install --user openpyxl`).
- No network access is used or needed.

## Step 1: preflight (always first)

```bash
python3 scripts/iris_bom.py preflight
```

If it exits non-zero, **stop**. Tell the user: "This needs Intangi Iris
installed and signed in on this computer, and it isn't. Install Iris, open it
once so it downloads the catalogs, then ask again." Do not try to work around
it, do not look for catalog data elsewhere, and do not fabricate part
numbers or ids. Every other command runs the same preflight and exits with
code 2 if it fails.

If Iris lives somewhere non-standard, pass `--iris-app PATH` and/or
`--iris-cache PATH` (before the command name). They are checked the same way.

## Step 2: write the spec

Make a JSON (or CSV) spec from what the user gave you. Use their part numbers
exactly; never invent SKUs.

```json
{
  "project": "Project name",
  "client": "Client name",
  "vendor": "juniper",
  "region": "US",
  "sites": [
    {"name": "Site 1", "lines": [
      {"sku": "<SWITCH-SKU>", "qty": 2},
      {"sku": "<PSU-SKU>", "qty": 2, "parent": "<SWITCH-SKU>"},
      {"sku": "<AP-SKU>", "qty": 4},
      {"sku": "<SUBSCRIPTION-SKU>", "qty": 4, "parent": "<AP-SKU>"},
      {"sku": "<OPTIC-SKU>", "qty": 2}
    ]}
  ]
}
```

Line fields: `sku`, `qty` (required); `description`, `parent` (SKU of the
line it belongs under), `included`, `standalone`, `duration`
(months) are optional. For `.isf` troubleshooting only: `model_option` (exact
option text of the model picker in Iris), `family_sku` (a SKU from the same
product family that Iris lists), `iris_sku` (the number Iris uses if the
user's differs), `power_cord` (exact power cord option text).

A `unit_price` in the spec is still accepted but ignored: exports use catalog
prices only.

Every line's `qty`, including a child line with `parent`, is the total for
that line across the site. The `.isf` stores a child as the quantity per
parent device: 20 switches with 40 power supplies under them become 2 power
supplies under each switch. If the child's total is not evenly divisible by
the parent's quantity, the `.isf` is not written and the error names the line.

CSV specs need a header row: `site, sku (or Part Number), qty, description,
parent (or Parent SKU), unit_price, ...`.

## Step 3: check the parts resolve (optional but recommended)

```bash
python3 scripts/iris_bom.py lookup SKU1 SKU2 ...
```

The first run builds a private index of the user's own catalog in
`~/.iris-bom/` (override with `IRIS_BOM_HOME`). That index stays on the
computer: never commit, upload, paste, or share it or its contents.

## Step 3b: pricing (required for exports)

```bash
python3 scripts/iris_bom.py pricelists
```

Shows each price list Iris names (id, name, currency, `downloaded`, date
cached). Ask the user which one if it is not obvious from the request. Only a
`downloaded: true` list can be used. If the one they need is not downloaded,
tell them to open a quote that uses it in Iris, then retry. Do not look for
prices anywhere else.

## Step 4: build

```bash
# Default: the .isf, plus the priced xlsx, plus the Juniper CSV when vendor is juniper
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --template ~/iris-template.isf --price-list "USA Price List (USD)"

# Put files in an existing per-client folder layout (matches existing names)
python3 scripts/iris_bom.py build --spec spec.json --template ~/iris-template.isf \
    --price-list "USA Price List (USD)" --client "Client" --client-root "~/Clients"

# Priced BOM as csv or both (csv has the same columns as the xlsx)
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --template ~/iris-template.isf --price-list "USA Price List (USD)" --format both

# Only the .isf, with no exports and no price list
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --template ~/iris-template.isf --no-exports
```

- The `.isf` is the default output. `build` always writes it first, and the
  exports are built only from that `.isf`, never straight from the spec. When
  the spec carries `form_470`, the exports use the verified `.isf`. Lines keep
  the spec's order, with each child under its parent and included lines under
  their device. Lines that exist only in the `.isf`, such as included power
  cords, go under their parent.
- `--template` is required for every build. Without it the build exits 4 and
  writes no files. If the `.isf` cannot be written, the exports are refused.
- `--no-exports` writes only the `.isf` and does not need a price list.
- `--isf` is still accepted, but it is no longer needed because the `.isf` is
  always written.
- `--format` is `xlsx` (default), `csv`, or `both`. The Juniper CSV is a
  separate file, written for every priced Juniper BOM.
- `--price-list` is required for exports. It takes a list id, its name, or a
  piece of the name that matches exactly one downloaded list. An unknown,
  ambiguous, or not-downloaded list exits 5 and writes nothing. Without
  `--price-list`, the `.isf` is still written, the exports are refused, and the
  build exits 5.
- Exports need 100% catalog pricing. Pricing fills Unit Price and Price List
  and keeps the formulas and Quote Total. If any line other than an `incl.`
  line has no catalog price (no entry in the list, listed at 0, or a price
  that depends on a core part or configuration), the exports are refused
  (exit 5) and each unpriced line is printed as
  `error: unpriced line: <SKU> qty <N>: <reason>`. The `.isf` is still written.
  No export is written with a blank price. Never type in a price for those
  lines. A `unit_price` in the spec is ignored; exports use catalog prices
  only. Lines marked `included` and included power cords are `incl.` and do not
  need a price.
- `--template` is a project the user saved in their own Iris: a new project
  with one site, one configurable device placed, and (if the BOM has loose
  parts such as optics) one loose part. No customer details. The generated
  file copies that template's settings and record layout and zeroes account
  ids.
- `--region` (default `US`) sets the AP regulatory domain option and the
  power cord option by text, and the project country from Iris's own
  localization table. Use `--country "Name"` if the region code isn't known.
- If a line can't be resolved exactly (missing part, no matching model
  option, ambiguous power cord), that line is reported as an error and the
  `.isf` is not written (exit code 3). Fix the spec (for example set
  `model_option` or `power_cord`) or pass `--allow-partial` only if the user
  accepts a partial file. Use `inspect SKU --filter "select|cord|domain"` to
  see the option texts from the user's own model.
- Existing files are never overwritten; a numbered copy is written instead.

## Picker-first placement

When an `.isf` is built, every spec line is resolved through Iris products
and their product selection pickers before it can become a loose part under
Miscellaneous Parts. The checks run in this order, and the first match wins:

1. The SKU is a configurable product in the Iris product list.
2. The SKU is an option of a `Select Model` picker.
3. The SKU is an option of a `Pre-Configured Bundles` picker (including the
   `B-` prefixed orderable part of an unprefixed option).
4. The SKU is an option of another picker that chooses which unit the
   product is, such as `Select Configuration`, `Select Bundle`,
   `Select Edition`, or `Chassis / Bundle`. The line is placed as that
   product's device, `Select Model` is set to the product's hardware, and
   that picker is set to the matching option.

A line that matches at step 3 or 4 keeps its own SKU on the device and in
the `.xlsx`, `.csv`, and Juniper CSV exports. No separate hardware line is
added.

Step 4 has these safety rules:

- Only the exact option text matches (or `B-` plus the option text). Part
  numbers mentioned inside option descriptions are not used.
- Add-on pickers are never used to place a device. That includes pickers for
  optics and transceivers, cables, power, rack kits, mounting, licenses,
  subscriptions, support, and accessories, and child lines of a device are
  never resolved on their own.
- If the option appears in such a picker on more than one product, or
  matches more than one option on its product, nothing is guessed. The build
  stops with an error that explains why. Set `family_sku` (and
  `model_option`) on the line to place it as a device.

Unresolved parts: if a part does not resolve through these checks, the build
fails before writing the `.isf` (exit code 3), including for SRX SKUs.
`--allow-partial` does not override this. The error lists every unresolved
part, the checks and pickers tried, and the closest candidates from the
user's catalog, if any. Stop and ask the user how to resolve each part. Do
not choose a candidate or set a loose-part placement without the user's
answer. BOM exports follow the existing behavior and are still written.

Only when the user explicitly wants a specific part as a loose part, set
`"placement": "misc"` on that line (in CSV, set the `placement` column to
`misc`). This applies to that top-level line only and places it under
Miscellaneous Parts. There is no global setting for this.

**Standalone licenses**

Before normal placement, every standalone license or subscription line goes
into the separate license product in the user's Iris catalog on the same site.
For HPE Aruba this is **Aruba Central Licenses**; for Juniper Mist access
points this is **Juniper Mist Cloud AP Licenses**. Other dedicated license
products, such as those for ClearPass or Juniper switch licenses, are used
when they accept the license. A license is never automatically placed under a
device, even when that device's picker accepts it.

The Iris model identifies licenses through a license or subscription picker
(by option text or part id) or through a model rule that assigns the license
part to a property, including rules that combine picker option tokens. The
Iris catalog description of the part also identifies licenses and
subscriptions. The SKU itself is not used to decide whether a part is a
license.

A dedicated license product is a catalog product of type Software or Services
whose catalog name describes a collection of licenses or subscriptions. The
build chooses the one from the same manufacturer whose model accepts the
license. If the spec already lists that product on the site, it is reused.
Otherwise, the build adds one with a quantity of 1 and writes only the
standalone licenses inside it. If the spec lists the license product itself,
its own part is written at the quantity the spec gives for that line. The
result never adds license quantities beyond those in the spec.

If no separate license product accepts the license, or several do, or the
spec lists the same license product more than once, the build stops before
writing the `.isf` and lists the candidates. Stop and ask the user. There is
no automatic fallback to Miscellaneous Parts.

An explicit `parent` is always respected. An explicit `"placement": "misc"`
on the license line keeps that line under Miscellaneous Parts.

Licenses attached to or included with a device are unchanged. A standalone
license is a separate top-level spec line with no `parent`. An attached
license has a `parent`, and an included line is marked `"included": true` (or
has a unit price of `incl.`). A pre-configured bundle, another license that is
itself a configurable product, and licenses built into a device's own Iris
model keep their normal placement.

Optics, cables, power cords, mounts, and support SKUs are normally loose
parts and are still placed under Miscellaneous Parts without a warning.

Labor, installation, and other professional services cannot be placed in
Iris. Keep them out of the spec and track them separately. The spec has no
labor marker.

## Included power cords in exports

The `.xlsx`, `.csv`, and Juniper CSV exports list the included power cords
under each device. The cord is the same one selected for that device in the
`.isf`: an explicit `power_cord` on the device line, or the cord chosen by the
device's Iris model and its cord rules. The part number is the one the Iris
model assigns to that cord option. If the model assigns none, the part number
is left blank and the description still names the selected cord.

The quantity is the number of cords written in the `.isf` for the device,
multiplied by the number of devices. Each power supply gets its own cord; a
device with no listed power supplies gets one cord. Unit Price is `incl.`, and Sub Total and Total are zero. These lines
are not looked up in a price list, are not reported as unpriced, and do not
count toward or against catalog pricing coverage. A line that actually needs
a price is still reported as unpriced.

Only configurable devices whose Iris model has a Power Cord Selection picker
get these lines. Optics, transceivers, DAC cables, and other loose accessories
never get a cord line. If the spec already lists the same cord under the
device, no duplicate is added. If no cord can be chosen, the build stops and
writes neither the `.isf` nor the exports; set `power_cord` on the device.
These generated lines change only the exports, not the spec or the `.isf`.

The Juniper CSV keeps its seven standard ordering columns and always adds
`Description`, `Unit Price`, and `Total` after them. Every priced line shows its
catalog unit price and total (unit price times quantity, list price before
discount), and included power cords show `incl.` and `0.00`. Whether Juniper's
import accepts these extra columns is unverified.

## Juniper SRX firewalls and pre-configured bundles

Juniper SRX firewalls are configurable products in Iris (for example
`SRX1600-AC` or `SRX4300-AC`). Their `B-SRX*` orderable bundles, such as
`B-SRX1600-AC-EPRO3`, are parts rather than products. Each bundle is the
orderable part behind an option in the product's `Pre-Configured Bundles`
picker, and that option is written without the `B-` prefix
(`SRX1600-AC-EPRO3`).

When an `.isf` is built, a spec line whose SKU matches a
`Pre-Configured Bundles` option is placed as the matching SRX hardware
device, not as a loose part:

- The device uses the SRX product and the hardware part.
- `Select Model` is set to the hardware (for example `SRX1600-AC`).
- `Pre-Configured Bundles` is set to the bundle option (for example
  `SRX1600-AC-EPRO3`).
- Power cords are set for the region, as on other devices.

The `.xlsx`, `.csv`, and Juniper CSV exports keep the bundle SKU from the
spec, with its quantity, duration, and list price. No separate bare-chassis
line is added.

If an SRX SKU (a SKU starting with `SRX` or `B-SRX`) cannot be matched to an
SRX product or bundle option, the build stops before writing the `.isf` and
reports the unresolved part. Stop and ask the user how to resolve it.

Spec example:

```json
{
  "project": "Firewall refresh",
  "client": "Example Client",
  "vendor": "juniper",
  "region": "US",
  "sites": [
    {"name": "Firewall", "lines": [
      {"sku": "B-SRX1600-AC-EPRO3", "qty": 1, "duration": "36"}
    ]}
  ]
}
```

To see how a bundle resolves, run `lookup B-SRX1600-AC-EPRO3`. To see the
picker options, run `inspect SRX1600-AC --filter "select|bundle|cord"`.

## Step 4b: verify against the Form 470

Between building the `.isf` and exporting, check the built `.isf` against the
Form 470. Put the Form 470 number and its required items in the spec:

```json
"form_470": {
  "number": "<FORM-470-NUMBER>",
  "requirements": [
    {"category": "Switch", "qty": 2, "make_model": "<SWITCH-SKU>"},
    {"category": "Wireless", "qty": 4, "make_model": "<AP-SKU> or equivalent",
     "equivalents": ["<OTHER-AP-SKU>"]},
    {"category": "Labor", "qty": 1, "make_model": "Installation", "labor": true}
  ]
}
```

Each requirement has `category`, `qty` (the total), and `make_model` (the part
number). Add `or equivalent` to `make_model`, or set `"or_equivalent": true`, when the
Form 470 allows an equivalent, and list the accepted equivalent part numbers in
`equivalents`. Mark labor with `"labor": true`; a category or make/model that says
labor, installation, or professional services is also treated as labor.

```bash
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output --template ~/iris-template.isf --price-list "USA Price List (USD)"
python3 scripts/iris_bom.py verify --spec spec.json --isf ./bom-output/<project>.isf
```

- `verify` reads the parts in the built `.isf`. Each requirement must match on
  make/model (or a listed equivalent where the requirement allows one),
  category, and quantity. The category is the line's `category` if the spec gives
  one, otherwise the product type in your Iris catalog.
- Only Form 470 items are allowed. A part in the `.isf` that no requirement asks
  for is reported as an extra, such as a spare or an extra optic. Attached or
  included parts do not count as extras: child parts under a device (power
  supplies, fan trays, attached licenses), included power cords, and licenses
  inside a separate license product. A child part still counts toward a
  requirement that names it.
- Labor cannot be placed in Iris, so a missing labor requirement is never a
  mismatch.
- The report lists every mismatch with the requirement or part and the reason.
  `verify` exits with 0 when clean and 6 when it finds a mismatch.
- A spec with no Form 470 requirements, or with an empty requirements list,
  fails `verify` with a clear message. It never passes silently.
- When the spec carries `form_470`, `build` runs the same check on the `.isf` it
  builds before writing any export. If verify is not clean, the `.isf` is still
  written, the exports are not, and the build exits with 6. If no `.isf` is
  written, there is no `.isf` to check, so the export is refused. A spec without
  `form_470` is not checked against a Form 470 and still exports when the
  `.isf` is written and every line is priced.

## Step 4c: recheck an .isf saved again in Iris

Opening the generated .isf in Iris and saving it can rewrite quantities, drop
parts, or change options. Recheck the saved file before using it:

```bash
python3 scripts/iris_bom.py recheck --spec spec.json --isf ./resaved.isf

# Export from that re-saved file, only if the recheck is clean
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --resaved-isf ./resaved.isf --price-list "USA Price List (USD)" --format both
```

- `recheck` rebuilds the expected project from the spec without writing it and
  compares sites, devices, quantities, child parts, licenses, power cords and
  their quantities, and selected options. It does not change the re-saved file.
  `--template` is optional; pass the original template to reuse the layout and
  settings of the first build.
- It exits with 0 when the files match and 6 when there is any difference. Every
  difference is printed with the site, the device or part, and the expected and
  found values. Tell the user each difference.
- When the spec carries `form_470`, the re-saved file is also checked against
  those requirements. A spec without `form_470` skips that check.
- Dates, drawing positions, record order, and additional properties that Iris
  fills in are ignored. Iris may also store an included power cord as a child
  part. When that part is the same selected cord in the same quantity, it is
  accepted and exported as an `incl.` line. A different cord or quantity is
  reported as a difference.
- `build --resaved-isf` runs the same recheck first. If it fails, no exports
  are written. If it passes, the output folder gets a copy of the re-saved
  .isf and the exports are built from it, with the same catalog pricing rules.

## Exit codes

- 0: success.
- 2: preflight failed.
- 3: the `.isf` could not be written, so the exports were refused.
- 4: usage error, including a missing `--template` or an unreadable re-saved file.
- 5: pricing problem: no price list for exports, a refused price list, or an
  unpriced line.
- 6: Form 470 verify found a mismatch, or a re-saved .isf differs from the build, so the exports were refused.

## Step 5: report back

Tell the user which files were written and repeat any `note:`, `warning:`,
and `error:` lines. With pricing, say which price list and date it came from,
that the figures are list prices before discount, and name every SKU that was
not priced with its reason. For an `.isf`, ask them to open it in Iris, save it under a new name,
and check each device's model, regulatory domain, and power cords. After they save it, run `recheck` on the saved file (Step 4c).

## Limits and disclaimers

- Unofficial tool. Not affiliated with, endorsed by, or supported by Intangi
  or HPE. The `.isf` layout was inferred from files the author's own Iris
  saved; Intangi has not published it and may change it.
- Generated projects are simplified: they set quantities, model pickers,
  regulatory domain, and power cords, but not the full configurator sheet,
  ports, or add-ons. Iris may fill the rest when the file is opened.
- Output is budgetary. Pricing reads only `deploy/price_*.idx` and the one
  `deploy/plist<id>.mod` the user named. The tool never reads account files
  (`user.mod`, `deploy.mod`, anything else in `deploy/`) or saved projects
  (`systems/`), and never contacts Intangi or any other server.
- Prices are subject to the terms of the user's Intangi Iris license and of
  the vendor that published the list (for example, HPE or Juniper), including
  any confidentiality terms. Neither this tool nor CMDLAB grants any rights
  in those price lists. Tell the user to review those terms before using or
  sharing priced output. Never paste prices into chat beyond what the user
  asked to see, and never commit priced output or a price list to a
  repository. Keep generated indexes and outputs private where those terms
  require it.
