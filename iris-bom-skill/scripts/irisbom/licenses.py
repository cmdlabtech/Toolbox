"""Group standalone license lines under the device whose Iris model accepts them."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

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
    for position, rec in enumerate(roots, 1):
        if rec["qty"] == 0:
            continue
        sku = rec.get("iris_sku") or rec["sku"]
        if not catalog.part(index, sku) or rec.get("placement") == "misc":
            continue
        product, _ = catalog.resolve_product(
            index, sku, family_sku=rec.get("family_sku") or "", region=region
        )
        if product is not None:
            devices.append((position, rec, product))
        elif not (rec.get("parent") or "").strip() and not rec.get("family_sku"):
            standalone.append(rec)

    if not standalone:
        return roots

    reader = getattr(store, "_license_catalog", None)
    if reader is None or reader.index is not index:
        reader = LicenseCatalog(index, store)
        store._license_catalog = reader

    removed: set[int] = set()
    for rec in standalone:
        sku = rec["sku"]
        iris_sku = rec.get("iris_sku") or sku
        part = catalog.part(index, iris_sku) or {}
        owners = []
        for _, device, product in devices:
            pickers = reader.accepting(str(product["productid"]), str(product.get("modelver") or "1"), iris_sku)
            if pickers:
                owners.append((device, pickers))

        if not owners:
            elsewhere = reader.catalog_candidates(iris_sku)
            if not catalog_license(part) and not elsewhere:
                continue
            candidates = "; ".join(elsewhere[:10]) if elsewhere else "none found in your Iris catalog"
            if len(elsewhere) > 10:
                candidates += f"; and {len(elsewhere) - 10} more"
            grouping_errors.append(
                f"{prefix}license {sku} has no parent and no device on this site accepts it in a license picker. "
                f"Catalog products that accept it: {candidates}. "
                'Stop and ask the user: add a matching device, set "parent" on the line, '
                'or set "placement": "misc" on the line to keep it under Miscellaneous Parts.'
            )
            removed.add(id(rec))
            continue

        removed.add(id(rec))
        if len(owners) > 1:
            candidates = []
            for device, pickers in owners:
                line_no = next((i for i, r in enumerate(roots, 1) if r is device), 0)
                candidates.append(
                    f"{device['sku']} (quantity {device['qty']}, top-level line {line_no}; {', '.join(pickers)})"
                )
            grouping_errors.append(
                f"{prefix}license {sku} has no parent and {len(owners)} devices on this site could own it. "
                f"Candidates: {'; '.join(candidates)}. "
                'Stop and ask the user which device should own it, and set "parent" on the license line '
                '(split the license into several lines if it belongs to more than one device), '
                'or set "placement": "misc" on the line to keep it under Miscellaneous Parts.'
            )
            continue

        device, pickers = owners[0]
        if rec["children"]:
            grouping_errors.append(
                f"{prefix}license {sku} could be grouped under {device['sku']}, but it has child lines of its own. "
                "Stop and ask the user how to place it."
            )
            continue
        device["children"].append(rec)
        notes.append(
            f"{prefix}license {sku} grouped under {device['sku']} "
            f"through {', '.join(pickers)}"
        )
    return [r for r in roots if id(r) not in removed]
