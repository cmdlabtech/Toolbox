# iris-bom (agent skill)

<p align="left">
  <a href="../README.md"><img src="https://img.shields.io/badge/Toolbox-cmdlabtech-181717?style=flat-square&logo=github" alt="Toolbox"/></a>
  <a href="../LICENSE"><img src="https://img.shields.io/badge/License-MIT-0A7B3E?style=flat-square" alt="MIT"/></a>
  <a href="https://cmdlab.tech/donate"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=flat-square&logo=paypal&logoColor=white" alt="Donate"/></a>
</p>

Generate Intangi Iris style BOM exports, and on request an Iris project file
(`.isf`), from a part list, using the Iris app and catalog installed on your
own computer. The BOM can be written as xlsx, csv, or both, with list prices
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

```bash
python3 scripts/iris_bom.py lookup EX-SKU-1 AP-SKU-2        # check parts resolve
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output
python3 scripts/iris_bom.py pricelists                      # price lists Iris has downloaded
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --price-list "USA Price List (USD)" --format both        # priced xlsx and csv
python3 scripts/iris_bom.py build --spec spec.json --out ./bom-output \
    --isf --template ~/iris-template.isf                     # .isf only on request
python3 scripts/iris_bom.py inspect SKU --filter "select|cord|domain"
```

See `SKILL.md` for the spec format, the template project, region options,
and how failures are reported. `examples/example-spec.json` shows the shape
with placeholder SKUs.

| Command | Does |
|---|---|
| `preflight` | Verifies the Iris app (macOS bundle id `com.intangi.iris`, or a Windows install) and its local catalog cache |
| `index [--rebuild]` | Builds the private local index from your cache |
| `lookup SKU...` | Shows whether each SKU is in your catalog and configurable |
| `pricelists` | One JSON line per price list Iris names: id, name, currency, whether it is downloaded, when it was cached |
| `inspect SKU` | Lists a product model's property labels and option texts |
| `build` | Writes the BOM as xlsx (default), csv, or both (`--format`), the Juniper CSV (vendor juniper), and an `.isf` (`--isf`). `--price-list` fills Unit Price |
| `decode` / `encode` / `roundtrip` | Low-level `.isf` utilities |

Exit codes: 0 ok, 2 Iris not installed, 3 some `.isf` lines failed (no
`.isf` written), 4 usage or template problem, 5 price list unknown, ambiguous,
or not downloaded (nothing written).

## Pricing

`build --price-list NAME` looks up each line's part in that price list. NAME is
a list id, the full name, or a piece of the name that matches one list. Run
`pricelists` to see what your Iris has downloaded. A list Iris names but has
not downloaded is refused; open a quote that uses it in Iris first.

- A priced line gets Unit Price and the list's name in Price List. The existing
  formulas (`=E*F`, `=G-G*H`) and the Quote Total stay. In the csv, Sub Total,
  Total, and Quote Total are numbers because a csv cannot hold formulas.
- A line is **not priced**, never guessed, when the part is not in your
  catalog, has no entry in the list, is listed at 0, or has a price that
  depends on a core part or configuration (price those in Iris). Each one gets
  a `Price Note` column entry (and a yellow Unit Price cell in the xlsx) and a
  `warning:` line in the summary. Unit Price stays blank.
- The Quote Total label says "(excludes N unpriced lines)" when any line was
  left out of it.
- A `unit_price` you put in the spec is kept as is.
- Prices are list prices before discount, in the list's currency. They come
  from the list as Iris cached it on the date the summary shows.
- `--format csv` writes the same columns as the xlsx (Composite rows only).
  The Juniper-format CSV is separate and unchanged.

## What it reads and never reads

Reads, from your Iris cache: `misc/prodlist_*.mod`, `part/part_*.mod`,
`manu_*.mod`, `look_*.mod`, and `prod/prod*_*.mod`. Plus the template `.isf`
you pass in. Only when you pass `--price-list` (or run `pricelists`), it also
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
- Budgetary only. Prices are blank unless you supply them or name a price
  list, and then they are list prices, not a quote.
- Price lists are subject to the terms of your Intangi Iris license and of
  the vendor that published the list (for example, HPE or Juniper), including
  any confidentiality terms. Neither this tool nor CMDLAB grants you any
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
