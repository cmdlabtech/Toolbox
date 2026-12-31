# iris-bom (agent skill)

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

Generate an Intangi Iris project file (`.isf`), and priced BOM exports from
it, from a part list, using the Iris app and catalog installed on your own
computer. The BOM can be written as xlsx, csv, or both, with list prices
filled in from a price list your Iris has already downloaded.

Unofficial. Not affiliated with, endorsed by, or supported by Intangi or HPE.

## Install with Grok Bot

To install this skill, copy one prompt into Grok Bot. Grok Bot downloads the
folder onto the computer it is running on, installs the Python dependency,
runs the preflight check, and saves the skill. You do not need to run any
commands yourself.

### Before you start

Intangi Iris must be installed on the computer Grok Bot is running on, and
it must have been opened once so that it has downloaded its catalogs. That
computer also needs Python 3.9 or newer.

If Iris is missing or has not downloaded its catalogs, the preflight check
fails. Grok Bot then tells you, and you can install or open Iris and ask it
to run the preflight again.

### Setup prompt

Copy this prompt and paste it into Grok Bot:

```text
Set up the iris-bom skill from https://github.com/cmdlabtech/Toolbox/tree/main/iris-bom-skill.

Iris must be installed on the computer you are running on. If it is not, tell me and stop.

1. Download the iris-bom-skill folder from the main branch of https://github.com/cmdlabtech/Toolbox and save it on the computer you are running on as a folder named iris-bom, keeping every file in it. If a copy is already there, tell me and ask before replacing it.
2. Check that Python 3.9 or newer is installed. If it is not, tell me and stop.
3. Install the dependency: python3 -m pip install --user openpyxl
4. In the iris-bom folder, run the preflight: python3 scripts/iris_bom.py preflight
5. Save the folder's SKILL.md as a skill named iris-bom, and remember the folder path so the skill's scripts can be run from it.
6. Follow the README in that folder for any detail these steps do not cover.
7. Tell me the result: where the folder is, whether openpyxl installed, whether the skill was saved, and the preflight output. If the preflight fails, tell me why.
8. Ask me whether I want a routine that periodically updates this skill with changes made to the repo. Do not create the routine unless I say yes. If I say yes, create a routine that checks https://github.com/cmdlabtech/Toolbox/tree/main/iris-bom-skill for changes and, when the folder has changed, replaces the installed iris-bom folder and the saved iris-bom skill with the latest copy from main, reruns the openpyxl install and the preflight, and tells me what changed.
```

### Update prompt

An installed copy does not update itself. To get the latest version, copy
this prompt and paste it into Grok Bot:

```text
Update my iris-bom skill from https://github.com/cmdlabtech/Toolbox/tree/main/iris-bom-skill.

Iris must be installed on the computer you are running on. If it is not, tell me and stop.

1. Download the latest iris-bom-skill folder from the main branch of https://github.com/cmdlabtech/Toolbox.
2. Replace the iris-bom folder on the computer you are running on with it, keeping every file in it.
3. Run: python3 -m pip install --user openpyxl
4. In the iris-bom folder, run the preflight: python3 scripts/iris_bom.py preflight
5. Overwrite my saved iris-bom skill with the new SKILL.md.
6. Follow the README in that folder for any detail these steps do not cover.
7. Tell me what changed since my previous copy, and include the preflight output.
```

## Manual install

If you do not use Grok Bot, install from a terminal. Clone the repository and
run the dependency install and the preflight from the skill folder:

```bash
git clone --depth 1 https://github.com/cmdlabtech/Toolbox.git
cd Toolbox/iris-bom-skill
python3 -m pip install --user openpyxl
python3 scripts/iris_bom.py preflight
```

Without git, download
https://github.com/cmdlabtech/Toolbox/archive/refs/heads/main.tar.gz and
extract it. The skill folder is `Toolbox-main/iris-bom-skill`.

To use the skill with another agent that reads `SKILL.md` folders, such as
Claude Code, Codex, or Cursor, copy the `iris-bom-skill` folder into that
agent's skills directory and rename the copy `iris-bom`. Examples are
`~/.claude/skills/iris-bom` and `.cursor/skills/iris-bom`. You can also keep
the folder anywhere and run the scripts by path.

To update a manual install, download the folder from `main` again and repeat
the dependency install and the preflight.

## What it is

A self-contained skill folder that any agent which reads `SKILL.md` folders
can use (Claude Code, Codex, Cursor, Grok Bot, and others), and that a person
can run directly from a terminal. It needs Python 3.9+ standard library plus
`openpyxl`. It uses no network access.

It contains **no Intangi catalog data**: no part or product ids, property
ids, option codes, flags, prices, or catalog excerpts. All of that is read at
run time from your own Iris cache. The part index is kept privately under
`~/.iris-bom/`; prices are read from the price list you name and go only into
the files you ask for. If Iris is not installed, it refuses to run.

## Use

Run these commands from the skill folder. With a Grok Bot install, you can
also ask Grok Bot in plain language, for example "Build an Iris BOM from
this part list."

The workflow is spec → lookup → build `.isf` → verify Form 470 (optional) → open in Iris and save → recheck → priced exports.

```bash
python3 scripts/iris_bom.py lookup EX-SKU-1 AP-SKU-2        # check parts resolve

python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --template ./iris-template.isf --no-exports

python3 scripts/iris_bom.py verify --spec spec.json --isf ./bom-output/<project>.isf

python3 scripts/iris_bom.py recheck --spec spec.json --isf ./resaved.isf

python3 scripts/iris_bom.py pricelists                      # price lists Iris has downloaded

python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --resaved-isf ./resaved.isf --price-list "USA Price List (USD)" --format both
```

See `SKILL.md` for the spec format, the template project, and command options.
`examples/example-spec.json` shows the shape with placeholder SKUs.

### Command reference

| Command | Purpose |
|---|---|
| `preflight` | Check Iris and its local catalog |
| `index [--rebuild]` | Build or refresh the private local catalog index |
| `lookup SKU...` | Show how SKUs resolve in the local catalog |
| `inspect SKU [--filter REGEX]` | List a product model's properties and options |
| `build ... --template FILE --no-exports` | Write only the initial `.isf` |
| `verify --spec FILE --isf FILE` | Compare an `.isf` with the Form 470 in the spec |
| `recheck --spec FILE --isf FILE` | Compare an `.isf` saved in Iris with the spec |
| `pricelists` | List price lists and whether each is downloaded |
| `build ... --template FILE --price-list LIST` | Write a new `.isf` and its priced exports |
| `build ... --resaved-isf FILE --price-list LIST` | Recheck a saved `.isf` and write its priced exports |
| `decode FILE -o FILE` | Decompress an `.isf` to its XML payload |
| `encode FILE --like FILE -o FILE` | Wrap an XML payload as an `.isf` |
| `roundtrip FILE` | Check that decoding and encoding reproduce an `.isf` |

Every `build` also requires `--spec FILE`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | No price lists found, `inspect` could not resolve the SKU, or `roundtrip` found a difference |
| 2 | Preflight failed |
| 3 | The `.isf` could not be written, so the exports were refused |
| 4 | Usage error, including a missing template or an unreadable `.isf` |
| 5 | No price list for exports, a refused price list, or an unpriced line; no exports written |
| 6 | Form 470 mismatch or a difference in a re-saved `.isf`; no exports written |

## Pricing

`build --price-list NAME` looks up each line's part in that price list. NAME is
a list id, the full name, or a piece of the name that matches one list. Run
`pricelists` to see what your Iris has downloaded. A list Iris names but has
not downloaded is refused; open a quote that uses it in Iris first.

- A priced line gets Unit Price and the list's name in Price List. The existing
  formulas (`=E*F`, `=G-G*H`) and the Quote Total stay. In the csv, Sub Total,
  Total, and Quote Total are numbers because a csv cannot hold formulas.
- Exports require 100% catalog pricing. If a part is not in your catalog, has
  no entry in the list, is listed at 0, or has a price that depends on a core
  part or configuration, the exports are refused (exit 5). The `.isf` remains,
  and each unpriced line is reported with its reason.
- Included lines and included power cords are shown as `incl.` at zero cost
  and do not need a price.
- A `unit_price` you put in the spec is ignored; exports use catalog prices only.
- Prices are list prices before discount, in the list's currency. They come
  from the list as Iris cached it on the date the summary shows.
- `--format csv` writes the same columns as the xlsx (Composite rows only).
  The separate Juniper CSV adds `Description`, `Unit Price`, and `Total`
  after its seven standard ordering columns. Whether Juniper's import accepts
  these extra columns is unverified.

## What it reads and never reads

Reads, from your Iris cache: `misc/prodlist_*.mod`, `part/part_*.mod`,
`manu_*.mod`, `look_*.mod`, and `prod/prod*_*.mod`. Plus the template `.isf`
or re-saved `.isf` you pass in. Only when you pass `--price-list` (or run `pricelists`), it also
reads `deploy/price_*.idx` and the one `deploy/plist<id>.mod` you chose.

Never reads: `user.mod`, `deploy.mod`, any other file under `deploy/`, or
anything under `systems/`. The price reader accepts only the two file names
above and refuses a symlink that points elsewhere. Generated `.isf` files have
account ids set to 0.

## Tests

Run these commands from the skill folder:

```bash
python3 -m unittest discover -s tests -v
```

Unit tests build fake catalogs and projects at test time (all values are
made up and labeled fake). The real-catalog test runs only when Iris is
installed on the machine running the tests. Set `IRIS_BOM_IT_SKUS=SKU1,SKU2`
to also check specific SKUs resolve.

## Disclaimers

- Unofficial tool. Not affiliated with, endorsed by, or supported by Intangi
  or HPE.
- Budgetary only. Exports use list prices from the price list you name; they
  are not a quote.
- Price lists are subject to the terms of your Intangi Iris license and of
  the vendor that published the list (for example, HPE or Juniper), including
  any confidentiality terms. This tool grants you no
  rights in those price lists. You are responsible for reviewing those terms
  before using or sharing priced output. Do not share the private index or
  priced files where those terms forbid it.
- The `.isf` layout is inferred, not published by Intangi, and may change.
  Generated projects are simplified; open them in Iris and check them.

## Support

If this skill is useful, consider supporting continued development:

[![Donate with PayPal](https://img.shields.io/badge/Donate_with-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white)](https://cmdlab.tech/donate)

## License

MIT, under the repository's [LICENSE](../LICENSE).

---

<p align="center">
  <sub>
    <a href="../README.md">Toolbox</a>
    · <a href="../SECURITY.md">Security</a>
    · <a href="https://cmdlab.tech/donate">Donate</a>
    · <a href="https://github.com/cmdlabtech">CMDLAB</a>
  </sub>
</p>
