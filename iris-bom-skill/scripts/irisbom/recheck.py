"""Check an .isf that Iris opened and saved again against the spec's build."""

from __future__ import annotations

import copy
import dataclasses
import math
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from . import catalog, configure, isf, licenses, modfile, verify as verifymod
from . import isf_export
from .models import ModelStore
from .xmlfmt import Node


class RecheckError(ValueError):
    pass


@dataclass
class Report:
    differences: list[str] = field(default_factory=list)
    verify: Optional[verifymod.Report] = None
    data: Optional[bytes] = None
    sites: int = 0

    @property
    def ok(self) -> bool:
        return not self.differences

    def lines(self) -> list[str]:
        if self.ok:
            out = [f"recheck: clean. {self.sites} site(s) match the build from the spec"]
        else:
            out = [f"recheck: {len(self.differences)} difference(s)"]
            out += [f"difference: {d}" for d in self.differences]
        return out


def _text(node: Node, tag: str) -> str:
    return (node.text_of(tag) or "").strip()


def _norm(value: Any) -> str:
    return " ".join(str(value or "").split())


def _num(value: Any) -> Optional[float]:
    try:
        n = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else str(n)


def _show(value: str) -> str:
    return repr(value) if value else "(empty)"


def _same(a: str, b: str) -> bool:
    if _norm(a) == _norm(b):
        return True
    x, y = _num(a), _num(b)
    return x is not None and y is not None and x == y


def _children(node: Optional[Node], outer: str, inner: str) -> list[Node]:
    if node is None:
        return []
    block = node.find(outer)
    return block.findall(inner) if block is not None else []


def _sites(root: Node) -> list[Node]:
    block = root.find("SITES")
    return block.findall("SITE") if block is not None else []


def _qty(value: str, where: str, diffs: list[str]) -> float:
    n = _num(value)
    if n is None or n < 0 or not n.is_integer():
        diffs.append(f"{where}: quantity {_show(value)} is not a whole number")
        return 0
    return n


def _props(eq: Node) -> list[Node]:
    return _children(eq, "PROPERTYS", "PROPERTY")


def _multiplier(eq: Node, where: str, diffs: list[str]) -> float:
    for p in _props(eq):
        if catalog.QTY_LABEL.match(_text(p, "LABEL")):
            return _qty(_text(p, "VALUE"), f"{where}: Quantity Multiplier", diffs)
    diffs.append(f"{where}: Quantity Multiplier is missing")
    return 0


def _parts(eq: Node) -> list[Node]:
    return _children(eq, "EQPARTS", "EQPART")


def _own(eq: Node, index_ids: dict[str, str]) -> str:
    for p in _parts(eq):
        if _text(p, "SOURCE") == "1":
            return _sku(p, index_ids)
    return ""


def _sku(p: Node, index_ids: dict[str, str]) -> str:
    return _text(p, "PRT_NUM") or index_ids.get(_text(p, "PRT_ID"), "")


def _identity(eq: Node, ids: dict[str, str]) -> tuple[str, str]:
    own = _own(eq, ids)
    if own:
        return ("device", own.upper())
    return ("container", _text(eq, "PRODUCTID"))


def _label(eq: Node, ids: dict[str, str], index: dict[str, Any]) -> str:
    own = _own(eq, ids)
    if own:
        return own
    pid = _text(eq, "PRODUCTID")
    product = next((p for p in index.get("products", {}).values() if str(p.get("productid")) == pid), None)
    name = str((product or {}).get("label") or f"product {pid}")
    return f"{name} (license container)"


def _is_license(sku: str, index: dict[str, Any]) -> bool:
    part = catalog.part(index, sku) or {}
    return bool(licenses.LICENSE_TEXT.search(str(part.get("description") or "")))


def _child_map(eq: Node, ids: dict[str, str], where: str, diffs: list[str]) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    seen_own = False
    for p in _parts(eq):
        if _text(p, "SOURCE") == "1" and not seen_own:
            seen_own = True
            continue
        sku = _sku(p, ids)
        q = _qty(_text(p, "PRT_QTY"), f"{where}: child {sku or '(unknown)'}", diffs)
        if q == 0:
            continue
        if not sku:
            sku = f"(unknown part {_text(p, 'PRT_ID')})"
        out[sku.upper()] += q
    return out


def _compare_map(prefix: str, want: dict[str, float], got: dict[str, float], diffs: list[str]) -> None:
    for sku in want:
        if sku not in got:
            diffs.append(f"{prefix} {sku}: missing; expected qty {_fmt(want[sku])}")
        elif want[sku] != got[sku]:
            diffs.append(f"{prefix} {sku}: quantity changed; expected {_fmt(want[sku])}, found {_fmt(got[sku])}")
    for sku in got:
        if sku not in want:
            diffs.append(f"{prefix} {sku}: extra; not in the build, found qty {_fmt(got[sku])}")


def _cord_label(label: str) -> bool:
    return any(r.match(label) for r in (configure.CORD_SEL, configure.CORD_QTY, configure.CORD_INC))


def _instance(p: Node) -> int:
    n = _num(_text(p, "PROPERTYID"))
    return int(n) >> 16 if n is not None else 0


def _compare_props(where: str, want: Node, got: Node, diffs: list[str]) -> None:
    actual = _props(got)
    used: set[int] = set()
    for p in _props(want):
        label = _text(p, "LABEL")
        if catalog.QTY_LABEL.match(label):
            continue
        pid = _text(p, "PROPERTYID")
        hit = next((a for a in actual if id(a) not in used and _text(a, "PROPERTYID") == pid
                    and _same(_text(a, "LABEL").casefold(), label.casefold())), None)
        if hit is None:
            hit = next((a for a in actual if id(a) not in used
                        and _norm(_text(a, "LABEL")).casefold() == _norm(label).casefold()
                        and _instance(a) == _instance(p)), None)
        expected = _text(p, "VALUE")
        cord = _cord_label(label)
        kind = "power cord" if cord else "option"
        slot = f" (slot {_instance(p)})" if cord and _instance(p) else ""
        if hit is None:
            if expected:
                diffs.append(f"{where}: {kind} '{label}'{slot}: missing; expected {_show(expected)}")
            continue
        used.add(id(hit))
        found = _text(hit, "VALUE")
        if not _same(expected, found):
            diffs.append(f"{where}: {kind} '{label}'{slot}: changed; expected {_show(expected)}, found {_show(found)}")
            continue
        ec, fc = _text(p, "CODE"), _text(hit, "CODE")
        if expected and ec and fc and ec != fc:
            diffs.append(f"{where}: {kind} '{label}'{slot}: option code changed; expected {ec}, found {fc}")
    for a in actual:
        if id(a) in used:
            continue
        label = _text(a, "LABEL")
        value = _text(a, "VALUE")
        if configure.CORD_SEL.match(label) and value and not value.lower().startswith("no selection"):
            slot = f" (slot {_instance(a)})" if _instance(a) else ""
            diffs.append(f"{where}: power cord '{label}'{slot}: extra; not in the build, found {_show(value)}")


def _content_summary(eq: Node, ids: dict[str, str]) -> str:
    rows = []
    for p in _parts(eq):
        if _text(p, "SOURCE") != "1":
            rows.append(f"{_sku(p, ids) or _text(p, 'PRT_ID')} x {_text(p, 'PRT_QTY')}")
    return f"; attached parts per device: {', '.join(rows)}" if rows else ""


def compare(expected: Node, actual: Node, index: dict[str, Any], store: Optional[ModelStore] = None) -> list[str]:
    diffs: list[str] = []
    ids: dict[str, str] = {}
    for p in index.get("parts", {}).values():
        ids.setdefault(str(p.get("partid")), str(p.get("sku") or ""))

    def site_map(root: Node) -> dict[tuple[str, int], Node]:
        out = {}
        counts: Counter = Counter()
        for n, s in enumerate(_sites(root), 1):
            name = _text(s, "SITENAME") or f"Site {n}"
            counts[name] += 1
            out[(name, counts[name])] = s
        return out

    want_sites, got_sites = site_map(expected), site_map(actual)

    def misc(site: Node, name: str, report: list[str]) -> dict[str, float]:
        out: dict[str, float] = defaultdict(float)
        for m in _children(site.find("DESIGNSET"), "MISCPARTS", "MISCPART"):
            pid = _text(m, "PARTID")
            sku = ids.get(pid) or f"(unknown part {pid})"
            q = _qty(_text(m, "MISCPARTQTY"), f"{name}: loose part {sku}", report)
            if q:
                out[sku.upper()] += q
        return out

    for key, wsite in want_sites.items():
        name = key[0]
        gsite = got_sites.get(key)
        if gsite is None:
            diffs.append(f"{name}: site missing from the re-saved .isf")
            continue
        want_eq = _children(wsite.find("DESIGNSET"), "EQUIPMENTS", "EQUIPMENT")
        got_eq = _children(gsite.find("DESIGNSET"), "EQUIPMENTS", "EQUIPMENT")
        remaining = list(got_eq)

        # Match identical equipment first, so reordering repeated devices is harmless.
        pairs: dict[int, Node] = {}
        for i, w in enumerate(want_eq):
            for g in remaining:
                if _identity(w, ids) == _identity(g, ids):
                    trial: list[str] = []
                    _compare_eq(f"{name}: {_label(w, ids, index)}", w, g, ids, index, trial, store)
                    if not trial:
                        pairs[i] = g
                        remaining.remove(g)
                        break
        for i, w in enumerate(want_eq):
            if i in pairs:
                continue
            g = next((g for g in remaining if _identity(w, ids) == _identity(g, ids)), None)
            if g is not None:
                pairs[i] = g
                remaining.remove(g)

        seen: Counter = Counter()
        for i, w in enumerate(want_eq):
            label = _label(w, ids, index)
            seen[label] += 1
            total_same = sum(1 for x in want_eq if _label(x, ids, index) == label)
            where = f"{name}: {label}" + (f" #{seen[label]}" if total_same > 1 else "")
            if i not in pairs:
                q = _multiplier(w, where, [])
                diffs.append(f"{where}: missing; expected qty {_fmt(q)}{_content_summary(w, ids)}")
                continue
            _compare_eq(where, w, pairs[i], ids, index, diffs, store)
        for g in remaining:
            where = f"{name}: {_label(g, ids, index)}"
            q = _multiplier(g, where, diffs)
            diffs.append(f"{where}: extra; not in the build, found qty {_fmt(q)}{_content_summary(g, ids)}")

        _compare_map(f"{name}: loose part", misc(wsite, name, []), misc(gsite, name, diffs), diffs)

        # Exports read only the site's DESIGNSET. Anything stored elsewhere would be lost.
        read = {id(n) for n in got_eq} | {id(n) for n in _children(gsite.find("DESIGNSET"), "MISCPARTS", "MISCPART")}
        for n in gsite.iter_descendants():
            if n.tag in ("EQUIPMENT", "MISCPART") and id(n) not in read:
                diffs.append(f"{name}: extra {n.tag} outside the site's main design set; exports would not include it")

    for key in got_sites:
        if key not in want_sites:
            diffs.append(f"{key[0]}: extra site; not in the build")

    in_sites = {id(n) for s in _sites(actual) for n in s.iter_descendants()}
    for n in actual.iter_descendants():
        if n.tag in ("EQUIPMENT", "MISCPART") and id(n) not in in_sites:
            diffs.append(f"extra {n.tag} outside any site; exports would not include it")
    return diffs


def _compare_eq(where: str, w: Node, g: Node, ids: dict[str, str], index: dict[str, Any],
                diffs: list[str], store: Optional[ModelStore] = None) -> None:
    for tag, label in (("PRODUCTID", "product"), ("MODELVERSION", "model version")):
        a, b = _text(w, tag), _text(g, tag)
        if a != b:
            diffs.append(f"{where}: {label} changed; expected {_show(a)}, found {_show(b)}")
    container = not _own(w, ids)
    wq = _multiplier(w, where, [])
    gq = _multiplier(g, where, diffs)
    if wq != gq:
        diffs.append(f"{where}: quantity changed; expected {_fmt(wq)}, found {_fmt(gq)}")
    wc = _child_map(w, ids, where, [])
    gc = _child_map(g, ids, where, diffs)
    if store is not None and _own(w, ids):
        stored = isf_export.materialized_cords(g, index, store, set(wc))
        if stored:
            expected_cords: dict[str, float] = defaultdict(float)
            expected_desc: dict[str, str] = {}
            for line in isf_export._cord_lines(
                w, _own(w, ids), int(wq) or 1,
                [{"sku": k, "qty": v * (int(wq) or 1)} for k, v in wc.items()], index, store
            ):
                if line.get("sku"):
                    k = str(line["sku"]).upper()
                    expected_cords[k] += line["qty"]
                    expected_desc[k] = str(line.get("description") or "")
            handled = set()
            for part in _parts(g):
                if id(part) not in stored:
                    continue
                sku = _sku(part, ids).upper()
                if sku in handled or sku not in expected_cords:
                    continue
                handled.add(sku)
                total = gc.pop(sku) * gq
                if total != expected_cords[sku]:
                    diffs.append(
                        f"{where}: power cord {sku} ({expected_desc[sku]}): quantity changed; "
                        f"expected total {_fmt(expected_cords[sku])}, found total {_fmt(total)}"
                    )
    for sku in list(wc) + [s for s in gc if s not in wc]:
        kind = "license" if container or _is_license(sku, index) else "child part"
        prefix = f"{where}: {kind} {sku}"
        if sku not in gc:
            diffs.append(f"{prefix}: missing; expected total qty {_fmt(wc[sku] * wq)}")
        elif sku not in wc:
            diffs.append(f"{prefix}: extra; not in the build, found total qty {_fmt(gc[sku] * gq)}")
        elif wc[sku] != gc[sku] or wc[sku] * wq != gc[sku] * gq:
            diffs.append(
                f"{prefix}: quantity changed; expected total {_fmt(wc[sku] * wq)} "
                f"({_fmt(wc[sku])} per device), found total {_fmt(gc[sku] * gq)} ({_fmt(gc[sku])} per device)"
            )
    _compare_props(where, w, g, diffs)


def _layout(root: Node, path: Path) -> isf.Template:
    """Use the re-saved file only as a layout for rebuilding the expected project."""
    found = [n for n in root.iter_descendants() if n.tag == "EQUIPMENT"]
    equipment = found[0] if found else isf._branch("EQUIPMENT", [isf._leaf("EQUIPMENTID", "1")])
    misc = next((n for n in root.iter_descendants() if n.tag == "MISCPART"), None)
    sites = _sites(root)
    if not sites:
        raise RecheckError(f"{path}: the .isf has no site; pass the original --template")
    if root.find("DETAIL") is None or root.find("DESIGNS") is None or not root.find("DESIGNS").findall("DESIGN"):
        raise RecheckError(f"{path}: the .isf is missing its project details; pass the original --template")
    iris = isf.decode_isf(path)
    qty = None
    for p in _props(equipment):
        if catalog.QTY_LABEL.match(_text(p, "LABEL")):
            qty = {"id": _text(p, "PROPERTYID"), "label": _text(p, "LABEL"),
                   "flags": _text(p, "PROPFLAGSCUR") or "0"}
    return isf.Template(iris=iris, site=sites[0], equipment=equipment, miscpart=misc,
                        qty_prop=qty, learned={})


def run(spec: dict[str, Any], path: Path, *, cache: Path, index: dict[str, Any],
        template: str = "", country: str = "", allow_partial: bool = False) -> Report:
    try:
        modfile.assert_allowed(path)
        data = path.read_bytes()
        actual = isf.decode_isf(data).root
    except (OSError, ValueError, zlib.error) as exc:
        raise RecheckError(f"cannot read {path}: {exc}") from exc
    try:
        if template:
            layout = isf.load_template(Path(template).expanduser())
        else:
            layout = _layout(actual, path)
    except (isf.TemplateError, OSError, ValueError, zlib.error) as exc:
        raise RecheckError(f"template: {exc}") from exc
    if layout.miscpart is None:
        # A re-save may have dropped every loose part. Rebuild a comparison-only
        # layout so the missing loose parts can still be reported.
        layout = dataclasses.replace(layout, miscpart=isf._branch("MISCPART", [
            isf._leaf("MISCID", "1"), isf._leaf("PARTID", ""), isf._leaf("MISCPARTQTY", "1")]))
    region = "US"
    country_name = configure.region_country_name(region, country)
    country_numb = catalog.country_number(index, country_name) if country_name else ""
    placement_errors: list[str] = []
    try:
        built, _, errors = isf.build_isf(
            project_name=str(spec.get("project") or "P"),
            sites=copy.deepcopy(spec.get("sites") or []),
            template=layout,
            index=index,
            store=ModelStore(cache, learned=layout.learned),
            region=region,
            country_numb=country_numb,
            allow_partial=allow_partial,
            placement_errors=placement_errors,
        )
    except isf.TemplateError as exc:
        raise RecheckError(str(exc)) from exc
    if placement_errors or (errors and not allow_partial):
        raise RecheckError("cannot rebuild the expected .isf from the spec:\n" + "\n".join(errors))
    expected = isf.decode_isf(built).root
    report = Report(
        differences=compare(expected, actual, index, ModelStore(cache, learned=layout.learned)),
        data=data, sites=len(_sites(actual)),
    )
    if "form_470" in spec:
        report.verify = verifymod.verify(spec, actual, index)
        if not report.verify.ok:
            for m in report.verify.mismatches:
                report.differences.append(f"Form 470: {m}")
            if not report.verify.mismatches:
                report.differences.append("Form 470: verify is not clean")
    return report
