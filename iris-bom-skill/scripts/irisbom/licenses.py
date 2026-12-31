"""Place standalone license lines in the Iris catalog's separate license products."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from . import catalog, modfile
from .models import ModelStore

LICENSE_TEXT = re.compile(r"licen[cs]e|subscription", re.I)
ASSIGN_ID = re.compile(r"PROP([0-9]+)(?:[.]OPT[0-9]+)?[.]PARTID[$]=([$]PARTID[(][^)]*[)]|[0-9]+)")
COMPLETE_PARTID = re.compile(r'^[$]PARTID[(]"[^"]+"[$]?[)]$')
QUOTED = re.compile(r'"([^"]+)"')


@dataclass
class Entry:
    picker: str
    labels: set[str] = field(default_factory=set)
    part_ids: set[str] = field(default_factory=set)
    license_context: bool = False


@dataclass
class RawModel:
    entries: list[Entry] = field(default_factory=list)
    submodels: list[tuple[str, str]] = field(default_factory=list)


def catalog_license(part: dict[str, Any]) -> bool:
    return bool(LICENSE_TEXT.search(str(part.get("description") or "")))


def _norm(value: str) -> str:
    return html.unescape(value or "").strip().upper()


def _device_selector(label: str) -> bool:
    return bool(catalog.SELECT_LABEL.match(label or "") or catalog.BUNDLE_LABEL.match(label or "")
                or catalog.is_selection_picker(label or ""))


class LicenseCatalog:
    def __init__(self, index: dict[str, Any], store: ModelStore):
        self.index = index
        self.store = store
        self._files: dict[Path, RawModel] = {}
        self._models: dict[tuple[str, str], list[Entry]] = {}

    def _read(self, productid: str, modelver: str) -> RawModel:
        path = self.store.model_path(str(productid), str(modelver or "1"))
        if path is None:
            return RawModel()
        if path in self._files:
            return self._files[path]
        raw = RawModel()
        self._files[path] = raw
        try:
            _, body = modfile.read_mod(path)
        except (OSError, ValueError):
            return raw

        model_label = modfile.field(body, "BVLABEL")
        model_license = bool(LICENSE_TEXT.search(model_label or ""))
        by_id: dict[str, Entry] = {}

        match = re.search(r"<PROPERTIES>(.*)</PROPERTIES>", body, re.S)
        section = match.group(1) if match else body
        for block in modfile.iter_blocks(section, "PROPERTY"):
            top = re.sub(r"<OPTIONS>.*?</OPTIONS>", "", block, flags=re.S)
            pid = modfile.field(top, "PROPERTYID")
            label = modfile.field(top, "LABEL").strip()
            group = modfile.field(top, "GROUPLABEL").strip()
            if not pid or _device_selector(label):
                continue
            entry = Entry(
                picker=label,
                license_context=bool(LICENSE_TEXT.search(label) or LICENSE_TEXT.search(group) or model_license),
            )
            for opt in modfile.iter_blocks(block, "OPTION"):
                olabel = _norm(modfile.field(opt, "LABEL"))
                tooltip = _norm(modfile.field(opt, "TOOLTIP"))
                if olabel:
                    entry.labels.add(olabel)
                    # Iris may write an option as "SKU Description".
                    first = re.split(r"[\s,:]+", olabel, maxsplit=1)[0]
                    if first:
                        entry.labels.add(first)
                if tooltip:
                    entry.labels.add(tooltip)
                partid = modfile.field(opt, "PARTID").strip()
                if partid and partid != "0":
                    entry.part_ids.add(partid)
            by_id[pid] = entry
            raw.entries.append(entry)

        for effect in modfile.iter_blocks(body, "EFFECT"):
            for m in ASSIGN_ID.finditer(html.unescape(effect)):
                pid, value = m.groups()
                entry = by_id.get(pid)
                if entry is None:
                    continue
                quoted = QUOTED.search(value)
                if quoted and not COMPLETE_PARTID.match(value):
                    continue
                if quoted:
                    part = catalog.part(self.index, quoted.group(1))
                    if part:
                        entry.part_ids.add(str(part["partid"]))
                    entry.labels.add(_norm(quoted.group(1)))
                elif value.isdigit():
                    entry.part_ids.add(value)

        # Iris writes SUBMODID/PRODID for real sub-models. Also accept the
        # alternative record forms already understood by ModelStore.
        section = re.search(r"<SUBMODELS>(.*?)</SUBMODELS>", body, re.S)
        if section:
            for tag, rec in re.findall(r"<([A-Z]+)>\n(.*?)</\1>", section.group(1), re.S):
                f = modfile.leaf_fields(rec)
                sub = ""
                for k, v in f.items():
                    if (("PRODUCT" in k or "MODEL" in k or k == "PRODID") and "VER" not in k
                            and v.isdigit() and v != str(productid)):
                        sub = v
                        break
                if sub:
                    ver = f.get("MODELVER") or f.get("SUBMODELVER") or f.get("VERSION") or "1"
                    if ver == "0":
                        ver = "1"
                    raw.submodels.append((sub, ver))
        return raw

    def entries(self, productid: str, modelver: str = "1") -> list[Entry]:
        key = (str(productid), str(modelver or "1"))
        if key in self._models:
            return self._models[key]
        raw = self._read(*key)
        result = list(raw.entries)
        seen = {key}
        for subid, ver in raw.submodels:
            subkey = (subid, ver)
            if subkey in seen:
                continue
            seen.add(subkey)
            for e in self._read(subid, ver).entries:
                result.append(Entry(
                    picker=f"{e.picker} (sub-model)",
                    labels=e.labels,
                    part_ids=e.part_ids,
                    license_context=e.license_context,
                ))
        self._models[key] = result
        return result

    def accepting(self, productid: str, modelver: str, sku: str) -> list[str]:
        part = catalog.part(self.index, sku)
        if not part:
            return []
        want = _norm(sku)
        partid = str(part["partid"])
        found: list[str] = []
        for e in self.entries(productid, modelver):
            if not (e.license_context or catalog_license(part)):
                continue
            if partid in e.part_ids or want in e.labels:
                if e.picker not in found:
                    found.append(e.picker)
        return found

    def catalog_candidates(self, sku: str) -> list[str]:
        """Products in the user's catalog that accept this license, for error messages."""
        found: dict[str, str] = {}
        seen: set[str] = set()
        for p in self.index.get("products", {}).values():
            pid = str(p["productid"])
            if pid in seen:
                continue
            seen.add(pid)
            pickers = self.accepting(pid, str(p.get("modelver") or "1"), sku)
            if pickers:
                found[pid] = f"{p['sku']} ({', '.join(pickers)})"
        return list(found.values())


DEDICATED_LABEL = re.compile(r"\b(?:licen[cs]es|subscriptions)\b", re.I)
DYNAMIC_ASSIGN = re.compile(r'PROP([0-9]+)(?:[.]OPT[0-9]+)?[.]PARTID[$]=[$]PARTID[(]([^)]*)[)]')
DYNAMIC_PART = re.compile(r'\s*(?:"([^"]*)"|[$]PROP([0-9]+)[.]TOK[$])\s*')


def dedicated_license_product(product: dict[str, Any]) -> bool:
    """A catalog product that exists to collect licenses or subscriptions."""
    kind = str(product.get("typelabel") or "").strip().casefold()
    label = html.unescape(str(product.get("label") or ""))
    return kind in ("software", "services") and bool(DEDICATED_LABEL.search(label))


def _vendor(name: str) -> str:
    value = (name or "").strip().casefold()
    if value in ("hewlett packard enterprise", "hewlett packard", "hpe", "hp", "aruba", "aruba networks",
                 "hpe aruba networking", "hpe networking"):
        return "hpe aruba"
    if value in ("juniper", "juniper networks", "mist"):
        return "juniper"
    return value


def _dynamic_pattern(expression: str, tokens: dict[str, list[str]]):
    """Compile a model rule that builds a part number from picker option tokens."""
    parts: list[str] = []
    pos = 0
    expression = expression.strip()
    dynamic = False
    while pos < len(expression):
        m = DYNAMIC_PART.match(expression, pos)
        if not m or m.end() == pos:
            return None
        if m.group(1) is not None:
            parts.append(re.escape(_norm(m.group(1))))
        else:
            dynamic = True
            values = tokens.get(m.group(2) or "", [])
            if not values:
                return None
            parts.append("(?:" + "|".join(re.escape(v) for v in sorted(set(values), key=len, reverse=True)) + ")")
        pos = m.end()
        if pos < len(expression):
            if expression[pos] != "+":
                return None
            pos += 1
            if pos == len(expression):
                return None
    if not dynamic or not parts:
        return None
    return re.compile("".join(parts))


class LicenseProducts:
    def __init__(self, reader: LicenseCatalog):
        self.reader = reader
        self.products: list[dict[str, Any]] = []
        seen: set[str] = set()
        for p in reader.index.get("products", {}).values():
            pid = str(p["productid"])
            if pid not in seen and dedicated_license_product(p):
                seen.add(pid)
                self.products.append(p)
        self._extra: dict[Path, list[tuple[str, str, Any]]] = {}

    def _extra_rules(self, path: Optional[Path]) -> list[tuple[str, str, Any]]:
        if path is None:
            return []
        if path in self._extra:
            return self._extra[path]
        result: list[tuple[str, str, Any]] = []
        self._extra[path] = result
        try:
            _, body = modfile.read_mod(path)
        except (OSError, ValueError):
            return result
        match = re.search(r"<PROPERTIES>(.*)</PROPERTIES>", body, re.S)
        section = match.group(1) if match else body
        tokens: dict[str, list[str]] = {}
        labels: dict[str, str] = {}
        for block in modfile.iter_blocks(section, "PROPERTY"):
            top = re.sub(r"<OPTIONS>.*?</OPTIONS>", "", block, flags=re.S)
            pid = modfile.field(top, "PROPERTYID")
            label = modfile.field(top, "LABEL").strip()
            if not pid or _device_selector(label):
                continue
            labels[pid] = label
            partid = modfile.field(top, "PARTID").strip()
            if partid and partid != "0":
                result.append(("id", partid, label))
            values = [
                _norm(modfile.field(opt, "TOKEN"))
                for opt in modfile.iter_blocks(block, "OPTION")
                if modfile.field(opt, "TOKEN").strip()
            ]
            if values:
                tokens[pid] = values
        for effect in modfile.iter_blocks(body, "EFFECT"):
            for pid, expression in DYNAMIC_ASSIGN.findall(html.unescape(effect)):
                if pid not in labels:
                    continue
                pattern = _dynamic_pattern(expression, tokens)
                if pattern is not None:
                    result.append(("pattern", labels[pid], pattern))
        return result

    def accepting(self, product: dict[str, Any], sku: str) -> list[str]:
        part = catalog.part(self.reader.index, sku)
        if not part:
            return []
        reader = self.reader
        pid = str(product["productid"])
        ver = str(product.get("modelver") or "1")
        vendor = _vendor(reader.index.get("manufacturers", {}).get(str(part.get("manufacturer_id") or ""), ""))
        product_vendor = _vendor(str(product.get("manufacturer") or ""))
        if vendor and product_vendor and vendor != product_vendor:
            return []
        found = list(reader.accepting(pid, ver, sku))
        keys = [(pid, ver)] + list(reader._read(pid, ver).submodels)
        for key in keys:
            for kind, value, detail in self._extra_rules(reader.store.model_path(*key)):
                matched = (kind == "id" and value == str(part["partid"])) or (
                    kind == "pattern" and detail.fullmatch(_norm(sku))
                )
                if matched:
                    label = (detail if kind == "id" else value) or "license model"
                    if label not in found:
                        found.append(label)
        return found

    def candidates(self, sku: str) -> list[tuple[dict[str, Any], list[str]]]:
        found = []
        for product in self.products:
            pickers = self.accepting(product, sku)
            if pickers:
                found.append((product, pickers))
        return found


def describe_product(product: dict[str, Any]) -> str:
    return f"{product.get('label') or product['sku']} ({product['sku']})"


def group_standalone_licenses(
    roots: list[dict[str, Any]],
    index: dict[str, Any],
    store: ModelStore,
    region: str,
    prefix: str,
    notes: list[str],
    grouping_errors: list[str],
) -> list[dict[str, Any]]:
    standalone = []
    devices = []
    for rec in roots:
        if rec["qty"] == 0:
            continue
        sku = rec.get("iris_sku") or rec["sku"]
        if not catalog.part(index, sku) or rec.get("placement") == "misc":
            continue
        product, _ = catalog.resolve_product(
            index, sku, family_sku=rec.get("family_sku") or "", region=region
        )
        if product is not None:
            devices.append((rec, product))
        elif not (rec.get("parent") or "").strip() and not rec.get("family_sku"):
            # Included licenses belong to a device or bundle, not to a separate order.
            if rec.get("included") or str(rec.get("unit_price") or "").strip().lower() == "incl.":
                continue
            standalone.append(rec)

    if not standalone:
        return roots

    reader = getattr(store, "_license_catalog", None)
    if reader is None or reader.index is not index:
        reader = LicenseCatalog(index, store)
        store._license_catalog = reader
    license_products = getattr(reader, "_license_products", None)
    if license_products is None:
        license_products = LicenseProducts(reader)
        reader._license_products = license_products

    removed: set[int] = set()
    replacements: dict[int, dict[str, Any]] = {}
    containers: dict[str, dict[str, Any]] = {}
    ask = (
        ' Stop and ask the user which license product or device should hold it, and set "parent" on the license line, '
        'or set "placement": "misc" on the line to keep it under Miscellaneous Parts.'
    )

    for rec in standalone:
        sku = rec["sku"]
        iris_sku = rec.get("iris_sku") or sku
        part = catalog.part(index, iris_sku) or {}
        candidates = license_products.candidates(iris_sku)
        if not candidates and not catalog_license(part):
            identified = any(
                reader.accepting(str(product["productid"]), str(product.get("modelver") or "1"), iris_sku)
                for _, product in devices
            )
            if not identified and not reader.catalog_candidates(iris_sku):
                continue

        removed.add(id(rec))
        if not candidates:
            grouping_errors.append(
                f"{prefix}license {sku} has no parent and no separate license product in your Iris catalog accepts it."
                + ask
            )
            continue
        if len(candidates) > 1:
            listing = "; ".join(
                f"{describe_product(product)} through {', '.join(pickers)}"
                for product, pickers in candidates
            )
            grouping_errors.append(
                f"{prefix}license {sku} has no parent and {len(candidates)} separate license products could hold it. "
                f"Candidates: {listing}." + ask
            )
            continue

        product, pickers = candidates[0]
        pid = str(product["productid"])
        name = describe_product(product)
        if rec["children"]:
            grouping_errors.append(
                f"{prefix}license {sku} could be placed in {name}, but it has child lines of its own. "
                "Stop and ask the user how to place it."
            )
            continue

        container = containers.get(pid)
        if container is None:
            existing = [device for device, p in devices if str(p["productid"]) == pid]
            if len(existing) > 1:
                listing = "; ".join(
                    f"{device['sku']} (quantity {device['qty']}, top-level line "
                    f"{next(i for i, r in enumerate(roots, 1) if r is device)})"
                    for device in existing
                )
                grouping_errors.append(
                    f"{prefix}license {sku} has no parent and this site lists {name} {len(existing)} times. "
                    f"Candidates: {listing}." + ask
                )
                continue
            if existing:
                container = existing[0]
            else:
                product_sku = str(product["sku"])
                if not catalog.part(index, product_sku):
                    grouping_errors.append(
                        f"{prefix}license {sku}: license product {name} is not in your Iris part catalog." + ask
                    )
                    continue
                container = {
                    "sku": product_sku,
                    "qty": 1,
                    "children": [],
                    "parent": "",
                    "license_container": True,
                }
                replacements[id(rec)] = container
            containers[pid] = container

        container["children"].append(rec)
        notes.append(f"{prefix}license {sku} placed in separate license product {name} through {', '.join(pickers)}")

    result = []
    for rec in roots:
        if id(rec) in replacements:
            result.append(replacements[id(rec)])
        if id(rec) not in removed:
            result.append(rec)
    return result
