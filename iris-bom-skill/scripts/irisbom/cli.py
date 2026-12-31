"""Command line for iris-bom. Every command starts with the Iris preflight."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from . import __version__, catalog, clients, configure, export_cords, exports, isf, preflight, pricing, spec as specmod
from . import isf_export, recheck as recheckmod, verify as verifymod
from .models import ModelStore

EXIT_PREFLIGHT = 2
EXIT_ISF_ERRORS = 3
EXIT_USAGE = 4
EXIT_PRICING = 5
EXIT_VERIFY = 6


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="iris_bom.py",
        description=(
            "Build an Iris .isf project and priced BOM exports from your own local "
            "Intangi Iris install. Unofficial; not affiliated with Intangi or HPE."
        ),
    )
    p.add_argument("--version", action="version", version=f"iris-bom {__version__}")
    p.add_argument("--iris-app", help="Iris app location if not installed in the standard place")
    p.add_argument("--iris-cache", help="Iris catalog cache folder if not in the standard place")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("preflight", help="Check that Iris and its local catalog are installed")

    s = sub.add_parser("index", help="Build or refresh the private local catalog index")
    s.add_argument("--rebuild", action="store_true")

    s = sub.add_parser("lookup", help="Show how SKUs resolve in your local catalog")
    s.add_argument("skus", nargs="+")
    s.add_argument("--region", default="US")

    sub.add_parser("pricelists", help="List the price lists your Iris has downloaded")

    s = sub.add_parser("inspect", help="List a product model's configurator properties and options")
    s.add_argument("sku")
    s.add_argument("--filter", default="", help="Only properties whose label matches this regex")
    s.add_argument("--family-sku", default="")

    s = sub.add_parser("build", help="Write an .isf and, unless --no-exports, priced BOM exports")
    s.add_argument("--spec", required=True, help="BOM spec (.json or .csv)")
    s.add_argument("--client", default="", help="Client name (folder under --client-root)")
    s.add_argument("--client-root", default="", help="Folder holding one subfolder per client")
    s.add_argument("--out", default="", help="Output folder when --client-root is not used")
    s.add_argument("--basename", default="")
    s.add_argument("--vendor", default="", help="Override the spec vendor (juniper writes the Juniper CSV)")
    s.add_argument("--region", default=None,
                   help="Region code for AP domain and power cords (default US; US is always used)")
    s.add_argument("--country", default="", help="Country name as written in Iris, if not derivable from --region")
    s.add_argument("--format", choices=("xlsx", "csv", "both"), default="xlsx",
                   help="BOM file type: xlsx (default), csv (same columns as the xlsx), or both")
    s.add_argument("--price-list", default="",
                   help="Downloaded Iris price list (id or name; see 'pricelists'). Required for exports")
    s.add_argument("--isf", action="store_true", help="Accepted for compatibility; the .isf is always written")
    s.add_argument("--no-exports", action="store_true", help="Write only the .isf, without BOM exports")
    s.add_argument("--template", default="", help="A project you saved in your own Iris (needed unless --resaved-isf)")
    s.add_argument("--resaved-isf", default="",
                   help="Export from an .isf opened and saved in Iris, after rechecking it against the spec")
    s.add_argument("--allow-partial", action="store_true", help="Write the .isf even if some lines failed")
    s.add_argument("--json", action="store_true", help="Print a JSON summary")

    s = sub.add_parser("verify", help="Compare a built .isf with the Form 470 requirements in the spec")
    s.add_argument("--spec", required=True, help="BOM spec (.json) carrying form_470")
    s.add_argument("--isf", required=True, help="The built .isf to check")
    s.add_argument("--json", action="store_true", help="Print a JSON report")

    s = sub.add_parser("recheck", help="Check an .isf saved again in Iris against the build from the spec")
    s.add_argument("--spec", required=True, help="BOM spec (.json or .csv)")
    s.add_argument("--isf", required=True, help="The .isf saved again in Iris")
    s.add_argument("--template", default="", help="Original template (optional; the re-saved file provides the layout otherwise)")
    s.add_argument("--country", default="", help="Country name as written in Iris")
    s.add_argument("--allow-partial", action="store_true", help="Accept a spec that the original build accepted with --allow-partial")
    s.add_argument("--json", action="store_true", help="Print a JSON report")

    s = sub.add_parser("decode", help="Decompress an .isf to its XML payload")
    s.add_argument("isf_path")
    s.add_argument("-o", "--output", required=True)

    s = sub.add_parser("encode", help="Wrap an XML payload as an .isf, using a header from --like")
    s.add_argument("xml")
    s.add_argument("--like", required=True, help="An .isf whose header layout to reuse")
    s.add_argument("-o", "--output", required=True)

    s = sub.add_parser("roundtrip", help="Check that decode+encode reproduces an .isf byte-for-byte")
    s.add_argument("isf_path")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    # Test-only: pretend to be macOS/Windows so fixtures can exercise detection.
    system = os.environ.get("IRIS_BOM_TEST_PLATFORM") or None
    pf = preflight.run(app_override=args.iris_app, cache_override=args.iris_cache, system=system)
    if args.cmd == "preflight" or not pf.ok:
        print(pf.report(), file=sys.stdout if pf.ok else sys.stderr)
        return 0 if pf.ok else EXIT_PREFLIGHT
    cache = pf.cache_path
    assert cache is not None

    if args.cmd == "index":
        catalog.load_or_build(cache, rebuild=args.rebuild)
        return 0
    if args.cmd == "decode":
        iris = isf.decode_isf(Path(args.isf_path))
        Path(args.output).write_bytes(iris.payload)
        print(json.dumps(iris.header, indent=2))
        return 0
    if args.cmd == "encode":
        like = isf.decode_isf(Path(args.like))
        header = dict(like.header)
        for k in ("USER_ORG", "USER"):
            if k in header:
                header[k] = "0"
        Path(args.output).write_bytes(isf.encode(header, like.header_order, Path(args.xml).read_bytes()))
        return 0
    if args.cmd == "roundtrip":
        raw = Path(args.isf_path).read_bytes()
        iris = isf.decode_isf(raw)
        same = isf.encode(iris.header, iris.header_order, iris.payload) == raw
        tree = isf.encode_tree(iris) == raw
        print(f"payload re-encode identical: {same}; parse+serialize identical: {tree}")
        return 0 if same and tree else 1

    if args.cmd == "pricelists":
        lists = pricing.list_price_lists(cache)
        for pl in lists:
            print(json.dumps({
                "id": pl.listid, "name": pl.label, "currency": pl.currency,
                "downloaded": pl.cached, "updated": pl.updated,
            }))
        if not lists:
            print("no price lists found in this Iris cache", file=sys.stderr)
        return 0 if lists else 1

    index = catalog.load_or_build(cache, log=lambda m: print(m, file=sys.stderr))
    if args.cmd == "lookup":
        for sku in args.skus:
            part = catalog.part(index, sku)
            prod, how = catalog.resolve_product(index, sku, region=args.region)
            print(json.dumps({
                "sku": sku,
                "in_part_catalog": bool(part),
                "description": (part or {}).get("description", ""),
                "manufacturer": catalog.manufacturer_name(index, sku),
                "configurable": bool(prod),
                "resolved_by": how,
            }))
        return 0
    if args.cmd == "inspect":
        prod, how = catalog.resolve_product(index, args.sku, family_sku=args.family_sku)
        if not prod:
            print(f"{args.sku}: {how}", file=sys.stderr)
            return 1
        model = ModelStore(cache).load(prod["productid"], prod.get("modelver") or "1")
        rx = re.compile(args.filter, re.I) if args.filter else None
        print(f"{args.sku}: resolved by {how}; model file {model.path.name if model.path else 'MISSING'}")
        for prob in model.submodel_problems:
            print(f"  ! {prob}")
        for p in model.props:
            if rx and not rx.search(p.label or ""):
                continue
            opts = "; ".join(o.label for o in p.options[:12]) + (" ..." if len(p.options) > 12 else "")
            print(f"  [{'sub' if p.instance else 'own'}] {p.label}" + (f"  options: {opts}" if opts else ""))
        return 0
    if args.cmd == "build":
        return _build(args, cache, index)
    if args.cmd == "verify":
        return _verify(args, index)
    if args.cmd == "recheck":
        return _recheck(args, cache, index)
    return EXIT_USAGE


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return s[:80] or "bom"


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    for n in range(2, 1000):
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(path)


def _verify(args, index: dict[str, Any]) -> int:
    spec = specmod.load_spec(Path(args.spec))
    try:
        root = isf.decode_isf(Path(args.isf).expanduser().read_bytes()).root
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {args.isf}: {exc}", file=sys.stderr)
        return EXIT_USAGE
    report = verifymod.verify(spec, root, index)
    if args.json:
        print(json.dumps({"ok": report.ok, "form_470": report.number, "checked": report.checked,
                          "mismatches": report.mismatches, "notes": report.notes}, indent=2))
    else:
        for line in report.lines():
            print(line)
    return 0 if report.ok else EXIT_VERIFY


def _recheck(args, cache: Path, index: dict[str, Any]) -> int:
    spec = specmod.load_spec(Path(args.spec))
    try:
        report = recheckmod.run(spec, Path(args.isf).expanduser(), cache=cache, index=index,
                                template=args.template, country=args.country,
                                allow_partial=args.allow_partial)
    except recheckmod.RecheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        out: dict[str, Any] = {"ok": report.ok, "differences": report.differences}
        if report.verify is not None:
            out["verify"] = {"ok": report.verify.ok, "form_470": report.verify.number,
                             "mismatches": report.verify.mismatches}
        print(json.dumps(out, indent=2))
    else:
        for line in report.lines():
            print(line)
        if report.verify is not None and report.verify.ok:
            for line in report.verify.lines():
                print(line)
    return 0 if report.ok else EXIT_VERIFY


def _build(args, cache: Path, index: dict[str, Any]) -> int:
    spec = specmod.load_spec(Path(args.spec))
    region = (args.region or spec.get("region") or "US").upper()
    summary: dict[str, Any] = {"files": [], "notes": [], "warnings": [], "errors": []}
    if region != "US":
        # Standing rule: US regulatory domain and US power cords, always.
        summary["warnings"].append(
            f"region {region} was requested; US regulatory domain and US power cords are always used"
        )
        region = "US"
    lines = specmod.all_lines(spec)

    # Resolve the price list first, so a bad name writes nothing.
    book = None
    if args.price_list:
        try:
            book = pricing.load(pricing.choose(pricing.list_price_lists(cache), args.price_list))
        except pricing.PriceListError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_PRICING

    # Fill description/manufacturer from the local catalog for the exports.
    details: dict[str, dict[str, str]] = {}
    for line in lines:
        sku = line["sku"]
        part = catalog.part(index, line.get("iris_sku") or sku)
        if not part:
            summary["notes"].append(f"{sku} not found in your Iris part catalog (kept in exports as given)")
            continue
        details[sku] = {
            "description": part.get("description", ""),
            "manufacturer": catalog.manufacturer_name(index, line.get("iris_sku") or sku),
        }

    vendor = (args.vendor or spec.get("vendor") or "").lower()
    if not vendor:
        makers = {d["manufacturer"].lower() for d in details.values() if d.get("manufacturer")}
        if makers and all("juniper" in m for m in makers):
            vendor = "juniper"

    client = args.client or spec.get("client") or ""
    if args.client_root:
        if not client:
            print("--client is required with --client-root", file=sys.stderr)
            return EXIT_USAGE
        root = Path(args.client_root).expanduser()
        folder = clients.resolve(client, clients.existing_folders(root))
        out_dir = root / clients.safe_folder_name(folder)
    else:
        out_dir = Path(args.out or "iris-bom-output").expanduser()
        if client:
            out_dir = out_dir / clients.safe_folder_name(client)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = _slug(args.basename or spec.get("project") or Path(args.spec).stem)

    currency = "USD"

    code = 0
    built_isf: Optional[bytes] = None
    recheck_failed = False
    if args.resaved_isf:
        try:
            checked = recheckmod.run(
                spec, Path(args.resaved_isf).expanduser(), cache=cache, index=index,
                template=args.template, country=args.country, allow_partial=args.allow_partial,
            )
        except recheckmod.RecheckError as exc:
            summary["errors"].append(str(exc))
            code = EXIT_USAGE
            recheck_failed = True
        else:
            summary["recheck"] = {"ok": checked.ok, "differences": checked.differences}
            if checked.ok:
                assert checked.data is not None
                isf_path = _unique(out_dir / f"{base}.isf")
                built_isf = checked.data
                isf_path.write_bytes(built_isf)
                summary["files"].append(str(isf_path))
                summary["notes"].append("recheck: clean; exporting from the re-saved .isf")
            else:
                summary["errors"] += [f"recheck difference: {d}" for d in checked.differences]
                summary["errors"].append("export refused until the re-saved .isf matches the build")
                code = EXIT_VERIFY
                recheck_failed = True
    elif not args.template:
        summary["errors"].append(
            "--template is required: a project saved from your own Iris with one site and one device. "
            "The .isf is the default output, and exports are built from it"
        )
        code = EXIT_USAGE
    else:
        try:
            template = isf.load_template(Path(args.template).expanduser())
        except (isf.TemplateError, ValueError, OSError) as exc:
            summary["errors"].append(f"template: {exc}")
            code = EXIT_USAGE
        else:
            country_name = configure.region_country_name(region, args.country)
            country_numb = catalog.country_number(index, country_name) if country_name else ""
            store = ModelStore(cache, learned=template.learned)
            isf_warnings: list[str] = []
            placement_errors: list[str] = []
            try:
                data, notes, errors = isf.build_isf(
                    project_name=str(spec.get("project") or base),
                    sites=spec.get("sites") or [],
                    template=template,
                    index=index,
                    store=store,
                    region=region,
                    country_numb=country_numb,
                    allow_partial=args.allow_partial,
                    warnings=isf_warnings,
                    placement_errors=placement_errors,
                )
            except isf.TemplateError as exc:
                summary["errors"].append(str(exc))
                code = EXIT_USAGE
            else:
                summary["notes"] += notes
                summary["warnings"] += isf_warnings
                summary["errors"] += errors
                if placement_errors or (errors and not args.allow_partial):
                    summary["errors"].append(".isf not written because some lines failed (see above)")
                    code = EXIT_ISF_ERRORS
                else:
                    isf_path = _unique(out_dir / f"{base}.isf")
                    built_isf = data
                    isf_path.write_bytes(data)
                    summary["files"].append(str(isf_path))

    root = isf.decode_isf(built_isf).root if built_isf is not None else None
    export_allowed = not args.no_exports
    if recheck_failed:
        export_allowed = False
    elif export_allowed and root is None:
        export_allowed = False
        summary["errors"].append("export refused: exports are built from the .isf, and no .isf was written")
        code = code or EXIT_ISF_ERRORS
    if export_allowed and "form_470" in spec:
        report = verifymod.verify(spec, root, index)
        summary["verify"] = {"ok": report.ok, "form_470": report.number, "mismatches": report.mismatches}
        summary["notes"] += [l for l in report.lines() if not l.startswith("mismatch:")]
        if not report.ok:
            export_allowed = False
            summary["errors"] += [f"verify mismatch: {m}" for m in report.mismatches]
            summary["errors"].append("export refused until verify is clean")
            code = code or EXIT_VERIFY
    if export_allowed and book is None:
        export_allowed = False
        summary["errors"].append(
            "export refused: exports need 100% catalog pricing; select a downloaded price list with --price-list "
            "(see 'pricelists'), or use --no-exports to write only the .isf"
        )
        code = code or EXIT_PRICING
    if export_allowed:
        # Exports are built from the .isf that was written, never straight from the spec.
        export_spec = isf_export.spec_from_isf(root, spec, index, ModelStore(cache), resaved=bool(args.resaved_isf))
        export_lines = specmod.all_lines(export_spec)
        pricing_report = pricing.apply(export_lines, index, book)
        currency = book.currency or "USD"
        summary["pricing"] = pricing_report.as_dict()
        summary["notes"].append(
            f"priced {pricing_report.priced} of {pricing_report.total_lines} lines from {pricing_report.price_list} "
            f"(downloaded {pricing_report.updated})"
        )
        for row in pricing_report.skipped_rows:
            summary["warnings"].append(
                f"{row} skipped: {pricing_report.price_list} has a unit-of-measure mismatch on this part, "
                "which is not on this BOM"
            )
        unpriced = [
            line for line in export_lines
            if not (line.get("included") or str(line.get("unit_price", "")).lower() == "incl.")
            and not isinstance(line.get("unit_price"), (int, float))
        ]
        if unpriced:
            export_allowed = False
            for line in unpriced:
                reason = str(line.get("price_note") or "NOT PRICED").replace("NOT PRICED: ", "")
                summary["errors"].append(f"unpriced line: {line.get('sku')} qty {line.get('qty')}: {reason}")
            summary["errors"].append(
                f"export refused: {len(unpriced)} line(s) have no catalog price in {pricing_report.price_list}"
            )
            code = code or EXIT_PRICING

    if export_allowed:
        export_details: dict[str, dict[str, str]] = {}
        for line in export_lines:
            part = catalog.part(index, line.get("sku") or "")
            if part:
                export_details[line["sku"]] = {
                    "description": part.get("description", ""),
                    "manufacturer": catalog.manufacturer_name(index, line["sku"]),
                }
        if args.format in ("xlsx", "both"):
            xlsx = _unique(out_dir / f"{base}-bom.xlsx")
            exports.write_normal_xlsx(export_spec, xlsx, catalog=export_details, currency=currency)
            summary["files"].append(str(xlsx))
        if args.format in ("csv", "both"):
            bom_csv = _unique(out_dir / f"{base}-bom.csv")
            exports.write_normal_csv(export_spec, bom_csv, catalog=export_details)
            summary["files"].append(str(bom_csv))
        if vendor == "juniper":
            csv_path = _unique(out_dir / f"{base}-juniper-bom.csv")
            exports.write_juniper_csv(export_spec, csv_path)
            summary["files"].append(str(csv_path))

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        for f in summary["files"]:
            print(f"wrote {f}")
        for n in summary["notes"]:
            print(f"note: {n}")
        for w in summary["warnings"]:
            print(f"warning: {w}", file=sys.stderr)
        for e in summary["errors"]:
            print(f"error: {e}", file=sys.stderr)
    return code
