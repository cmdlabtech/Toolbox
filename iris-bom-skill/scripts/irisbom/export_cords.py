
"""Add included power cord lines to a copy of the spec used only for exports.

The cord is the one configure.choose_cord selects for each device, using the
device model's own rules. The part number comes from that selected option in
the Iris model. No cord part number is inferred from a device or family name.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import catalog, configure, modfile
from .models import SUBMODEL_SHIFT, ModelStore, PropDef

OPTIC_TYPE = re.compile(r"optic|transceiver|sfp|qsfp|\bcables?\b|power cord", re.I)
OPTIC_TEXT = re.compile(
    r"\b(?:transceivers?|optics?|optical module|sfp\w*|qsfp\w*|osfp\w*|xfp|gbic|dac|direct[- ]attach)\b",
    re.I,
)
DEVICE_TEXT = re.compile(
    r"\b(?:switch(?:es)?|routers?|firewall|gateway|access point|chassis|controller|server|appliance)\b",
    re.I,
)


def _optic_or_passive(product: dict[str, Any], part: dict[str, Any], line: dict[str, Any]) -> bool:
    kind = str(product.get("typelabel") or "")
    label = str(product.get("label") or "")
    if OPTIC_TYPE.search(kind):
        return True
    texts = [str(part.get("description") or ""), str(line.get("description") or "")]
    for text in texts:
        if OPTIC_TEXT.search(text) and not DEVICE_TEXT.search(text):
            # A powered device can mention optical ports; prefer the catalog
            # product type when that type names a powered device.
            if re.search(r"switch|router|wireless|firewall|security|gateway|server", kind, re.I):
                continue
            return True
    if OPTIC_TEXT.search(label) and not DEVICE_TEXT.search(label) and not DEVICE_TEXT.search(
        " ".join(texts)
    ):
        return True
    return False


class _CordParts:
    def __init__(self, store: ModelStore, index: dict[str, Any]):
        self.store = store
        self.by_id: dict[str, dict[str, Any]] = {}
        for p in index.get("parts", {}).values():
            self.by_id.setdefault(str(p.get("partid")), p)
        self.bodies: dict[Path, str] = {}

    def find(self, sel: PropDef, code: str) -> tuple[dict[str, Any] | None, str]:
        source = (sel.source or "").split(" (sub-model instance ")[0]
        if not source:
            return None, ""
        path = self.store.prod / source
        if path not in self.bodies:
            try:
                self.bodies[path] = modfile.read_mod(path)[1]
            except (OSError, ValueError):
                self.bodies[path] = ""
        body = self.bodies[path]
        local = str(sel.id)
        if sel.instance and local.isdigit():
            local = str(int(local) & ((1 << SUBMODEL_SHIFT) - 1))

        section_match = re.search(r"<PROPERTIES>(.*)</PROPERTIES>", body, re.S)
        section = section_match.group(1) if section_match else body
        direct: set[str] = set()
        for block in modfile.iter_blocks(section, "PROPERTY"):
            top = re.sub(r"<OPTIONS>.*?</OPTIONS>", "", block, flags=re.S)
            if modfile.field(top, "PROPERTYID") != local:
                continue
            for opt in modfile.iter_blocks(block, "OPTION"):
                if modfile.field(opt, "OPTIONID") == str(code):
                    pid = modfile.field(opt, "PARTID").strip()
                    if pid and pid != "0":
                        direct.add(pid)
        found = direct
        if not found:
            # Some models assign the cord through a sub-part rule on the
            # selected option instead of on the option itself.
            found = set()
            condition = re.compile(
                r"\(?\s*\$PROP" + re.escape(local) + r"\$\s*=\s*\$OPT" + re.escape(str(code)) + r"\$\s*\)?"
            )
            for rule in modfile.iter_blocks(body, "SUBPARTRULE"):
                if condition.fullmatch(modfile.field(rule, "CONDITION").strip()):
                    pid = modfile.field(rule, "PARTID").strip()
                    if pid and pid != "0":
                        found.add(pid)
        if len(found) == 1:
            part = self.by_id.get(next(iter(found)))
            if part:
                return part, ""
            return None, "the cord part named by the Iris model is not in your Iris part catalog"
        if found:
            return None, "the Iris model names more than one part for this cord"
        return None, "the Iris model does not name a part for this cord"


def with_included_cords(
    spec: dict[str, Any],
    *,
    index: dict[str, Any],
    store: ModelStore,
    region: str,
    country_numb: str,
    warnings: list[str],
    notes: list[str],
) -> dict[str, Any]:
    sites = spec.get("sites") or []
    lookup: _CordParts | None = None
    out_sites = []
    for number, site in enumerate(sites, 1):
        lines = list(site.get("lines") or [])
        roots: list[dict[str, Any]] = []
        by_sku: dict[str, dict[str, Any]] = {}
        children: dict[int, list[dict[str, Any]]] = {}
        for line in lines:
            sku = (line.get("sku") or "").strip()
            if not sku:
                continue
            parent = (line.get("parent") or "").strip()
            if parent and parent in by_sku:
                children.setdefault(id(by_sku[parent]), []).append(line)
            else:
                roots.append(line)
                by_sku[sku] = line
        root_ids = {id(line) for line in roots}
        prefix = f"{site.get('name') or f'Site {number}'}: "
        output: list[dict[str, Any]] = []
        for line in lines:
            output.append(line)
            if id(line) not in root_ids:
                continue
            qty = int(line.get("qty") or 0)
            if qty <= 0 or line.get("placement") == "misc":
                continue
            sku = line["sku"]
            iris_sku = line.get("iris_sku") or sku
            part = catalog.part(index, iris_sku)
            if not part:
                continue
            product, _ = catalog.resolve_product(
                index, iris_sku, family_sku=line.get("family_sku") or "", region=region
            )
            if product is None:
                continue
            if _optic_or_passive(product, part, line):
                continue
            try:
                model = store.load(product["productid"], product.get("modelver") or "1")
            except (OSError, ValueError) as exc:
                warnings.append(f"{prefix}{sku}: no included power cord line added to exports; {exc}")
                continue
            selectors = model.find(configure.CORD_SEL)
            if not selectors:
                continue
            attached = children.get(id(line), [])
            psu_children = sum(
                int(c.get("qty") or 0) > 0 and configure._is_psu(c, index) for c in attached
            )
            grouped: dict[str, dict[str, Any]] = {}
            slots = sorted({p.instance for p in selectors})
            for n, instance in enumerate(slots):
                included = n == 0 or psu_children >= n
                if not included:
                    continue
                sel = next(p for p in selectors if p.instance == instance)
                value, code, err = configure.choose_cord(
                    sel, iris_sku, line, index, region, country_numb, model
                )
                if err:
                    warnings.append(
                        f"{prefix}{sku}: no included power cord line added to exports for one cord slot; {err}"
                    )
                    continue
                if not value:
                    continue
                if value in grouped:
                    grouped[value]["qty"] += qty
                    continue
                if lookup is None:
                    lookup = _CordParts(store, index)
                cord, problem = lookup.find(sel, code)
                cord_sku = str(cord["sku"]) if cord else ""
                if problem:
                    notes.append(
                        f"{prefix}{sku}: included power cord {value!r} is exported without a part number; {problem}"
                    )
                if cord_sku and any(
                    (c.get("iris_sku") or c.get("sku") or "").strip().upper() == cord_sku.upper()
                    for c in attached
                ):
                    continue
                cord_line: dict[str, Any] = {
                    "sku": cord_sku,
                    "qty": qty,
                    "description": value,
                    "manufacturer": (
                        index.get("manufacturers", {}).get(str(cord.get("manufacturer_id") or ""), "")
                        if cord else ""
                    ),
                    "parent": sku,
                    "unit_price": "incl.",
                    "price_list": "",
                    "included": True,
                    "included_power_cord": True,
                    "standalone": False,
                }
                grouped[value] = cord_line
                output.append(cord_line)
            # Optional explicit line numbers in a spec are preserved by the
            # exporters, so give generated children corresponding numbers.
            if line.get("line"):
                existing = {str(x.get("line") or "") for x in output}
                base = str(line["line"])
                k = 1
                for cord_line in grouped.values():
                    while f"{base}.{k}" in existing:
                        k += 1
                    cord_line["line"] = f"{base}.{k}"
                    existing.add(cord_line["line"])
                    k += 1
        out_sites.append({**site, "lines": output})
    if not out_sites:
        return spec
    return {**spec, "sites": out_sites}
