"""Build the export lines from a built .isf, so exports follow the .isf.

Each site in the .isf becomes a site of export lines. A device is a line with
the quantity stored in its Quantity Multiplier. Its child parts are lines
under it, with the per-device quantity multiplied by the device quantity.
Loose parts under Miscellaneous Parts are their own lines. A license product
written without its own part contributes its licenses as their own lines.

Included power cords are read from the cord properties written in the .isf
and become zero-cost "incl." lines under their device.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from . import catalog, configure, export_cords
from .models import ModelStore
from .xmlfmt import Node

NO_SELECTION = re.compile(r"^\s*no selection", re.I)


def _int(text: Optional[str], default: int = 0) -> int:
    try:
        return int(float(text or ""))
    except ValueError:
        return default


def _props(eq: Node) -> list[Node]:
    block = eq.find("PROPERTYS")
    return block.findall("PROPERTY") if block is not None else []


def _multiplier(eq: Node) -> int:
    for p in _props(eq):
        if (p.text_of("LABEL") or "").strip().casefold() == "quantity multiplier":
            return _int(p.text_of("VALUE"), 1)
    return 1


def materialized_cords(
    eq: Node, index: dict[str, Any], store: ModelStore, known_children: Optional[set[str]] = None
) -> dict[int, str]:
    """Included power cords that Iris also stored as child parts.

    Iris-saved projects can list the selected included cord as an EQPART with
    an INCLUDE count. Return those records mapped to the cord selection.
    """
    props = _props(eq)
    selectors = [p for p in props if configure.CORD_SEL.match(p.text_of("LABEL") or "")]
    if not selectors:
        return {}
    parts = []
    block = eq.find("EQPARTS")
    if block is not None:
        parts = block.findall("EQPART")
    candidates = [e for e in parts if (e.text_of("SOURCE") or "") != "1"
                  and _int(e.text_of("INCLUDE"), 0) > 0]
    if not candidates:
        return {}
    model = None
    try:
        model = store.load(eq.text_of("PRODUCTID") or "", eq.text_of("MODELVERSION") or "1")
    except (OSError, ValueError):
        pass
    selected: dict[str, str] = {}
    lookup = export_cords._CordParts(store, index)
    for sel in selectors:
        value = (sel.text_of("VALUE") or "").strip()
        if not value or NO_SELECTION.match(value):
            continue
        cord_sku = ""
        if model is not None:
            msel = next((p for p in model.props if p.id == str(_int(sel.text_of("PROPERTYID")))), None)
            if msel is not None:
                cord, _ = lookup.find(msel, sel.text_of("CODE") or "")
                cord_sku = str(cord["sku"]) if cord else ""
        if not cord_sku and " - " in value:
            cord_sku = value.split(" - ", 1)[0].strip()
        if cord_sku:
            selected[cord_sku.upper()] = value
    out: dict[int, str] = {}
    for e in candidates:
        sku = (e.text_of("PRT_NUM") or "").strip().upper()
        if sku in selected and (known_children is None or sku not in known_children):
            out[id(e)] = selected[sku]
    return out


def spec_from_isf(root: Node, spec: dict[str, Any], index: dict[str, Any], store: ModelStore,
                  resaved: bool = False) -> dict[str, Any]:
    by_id: dict[str, dict[str, Any]] = {}
    for p in index.get("parts", {}).values():
        by_id.setdefault(str(p.get("partid")), p)
    sites = []
    sites_node = root.find("SITES")
    for n, site in enumerate(sites_node.findall("SITE") if sites_node is not None else [], 1):
        lines: list[dict[str, Any]] = []
        design = site.find("DESIGNSET")
        if design is not None:
            eqs = design.find("EQUIPMENTS")
            for eq in eqs.findall("EQUIPMENT") if eqs is not None else []:
                lines += _equipment_lines(eq, index, store, resaved)
            misc = design.find("MISCPARTS")
            for m in misc.findall("MISCPART") if misc is not None else []:
                rec = by_id.get(str(m.text_of("PARTID") or ""), {})
                qty = _int(m.text_of("MISCPARTQTY"))
                if rec.get("sku") and qty > 0:
                    lines.append({"sku": rec["sku"], "qty": qty, "parent": "", "placement": "misc"})
        sites.append({"name": site.text_of("SITENAME") or f"Site {n}", "lines": lines})
    out = {k: v for k, v in spec.items() if k != "sites"}
    out["sites"] = _in_spec_order(sites, spec.get("sites") or [])
    return out


def _key(value: Any) -> str:
    return str(value or "").strip().upper()


def _in_spec_order(sites: list[dict[str, Any]], spec_sites: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put each site's .isf lines back in the spec's order.

    Lines are matched to spec lines by SKU and parent. A line that exists only
    in the .isf (an included power cord, or a license the .isf placed) goes
    directly under its parent, after the parent's other lines, or at the end
    of the site when it has no parent in the .isf.
    """
    by_name = {str(s.get("name") or ""): s for s in spec_sites}
    for n, site in enumerate(sites):
        spec_site = by_name.get(str(site.get("name") or ""))
        if spec_site is None and n < len(spec_sites):
            spec_site = spec_sites[n]
        spec_lines = list((spec_site or {}).get("lines") or [])
        pool = list(site["lines"])
        ordered: list[dict[str, Any]] = []
        for want in spec_lines:
            sku, parent = _key(want.get("sku")), _key(want.get("parent"))
            hit = next((l for l in pool if _key(l.get("sku")) == sku and _key(l.get("parent")) == parent), None)
            if hit is None:
                hit = next((l for l in pool if _key(l.get("sku")) == sku), None)
            if hit is not None:
                pool.remove(hit)
                # Commercial fields live only in the spec; the .isf does not store them.
                for field in ("included", "discount", "standalone", "duration", "description"):
                    if field in want and field not in hit:
                        hit[field] = want[field]
                ordered.append(hit)
        for extra in pool:
            parent = _key(extra.get("parent"))
            at = None
            if parent:
                idx = [i for i, l in enumerate(ordered)
                       if _key(l.get("sku")) == parent or _key(l.get("parent")) == parent]
                if idx:
                    at = idx[-1] + 1
            if at is None:
                ordered.append(extra)
            else:
                ordered.insert(at, extra)
        site["lines"] = ordered
    return sites


def _equipment_lines(eq: Node, index: dict[str, Any], store: ModelStore, resaved: bool = False) -> list[dict[str, Any]]:
    mult = _multiplier(eq)
    block = eq.find("EQPARTS")
    parts = block.findall("EQPART") if block is not None else []
    own = next((e for e in parts if (e.text_of("SOURCE") or "") == "1"), None)
    lines: list[dict[str, Any]] = []
    parent = ""
    if own is not None:
        parent = own.text_of("PRT_NUM") or ""
        lines.append({"sku": parent, "qty": mult, "parent": ""})
    children: list[dict[str, Any]] = []
    stored_cords = materialized_cords(eq, index, store) if resaved and own is not None else {}
    for e in parts:
        if e is own:
            continue
        sku = e.text_of("PRT_NUM") or ""
        qty = _int(e.text_of("PRT_QTY")) * mult
        if not sku or qty <= 0:
            continue
        child: dict[str, Any] = {"sku": sku, "qty": qty, "parent": parent}
        if id(e) in stored_cords:
            child.update({
                "description": stored_cords[id(e)],
                "unit_price": "incl.",
                "price_list": "",
                "included": True,
                "included_power_cord": True,
                "standalone": False,
            })
        children.append(child)
    lines += children
    if own is not None and not _optic_or_passive(eq, parent, index):
        lines += _cord_lines(eq, parent, mult, children, index, store)
    return lines


def _optic_or_passive(eq: Node, sku: str, index: dict[str, Any]) -> bool:
    product = index.get("products", {}).get(sku.upper())
    if product is None:
        productid = eq.text_of("PRODUCTID") or ""
        product = next((p for p in index.get("products", {}).values()
                        if str(p.get("productid")) == productid), {})
    return export_cords._optic_or_passive(product or {}, catalog.part(index, sku) or {}, {"sku": sku})


def _cord_lines(
    eq: Node, sku: str, mult: int, children: list[dict[str, Any]],
    index: dict[str, Any], store: ModelStore,
) -> list[dict[str, Any]]:
    props = _props(eq)
    selectors = [p for p in props if configure.CORD_SEL.match(p.text_of("LABEL") or "")]
    if not selectors:
        return []
    productid = eq.text_of("PRODUCTID") or ""
    model = None
    try:
        model = store.load(productid, eq.text_of("MODELVERSION") or "1")
    except (OSError, ValueError):
        model = None
    lookup = export_cords._CordParts(store, index)
    grouped: dict[str, dict[str, Any]] = {}
    order: list[dict[str, Any]] = []
    # A model can store a cord choice in a slot that is not in use (a second
    # power supply slot on a single-PSU device). Count cords the same way the
    # .isf writer does, from the power supplies listed under the device.
    quantities = None
    if model is not None:
        quantities = configure.cord_quantities(model, {"qty": mult}, children, index)
    for sel in selectors:
        value = (sel.text_of("VALUE") or "").strip()
        if not value or NO_SELECTION.match(value):
            continue
        pid = _int(sel.text_of("PROPERTYID"))
        instance = pid >> 16
        if quantities is not None and quantities.get(instance, 0) <= 0:
            continue
        same = [p for p in props if _int(p.text_of("PROPERTYID")) >> 16 == instance]
        qty_prop = next((p for p in same if configure.CORD_QTY.match(p.text_of("LABEL") or "")), None)
        inc_prop = next((p for p in same if configure.CORD_INC.match(p.text_of("LABEL") or "")), None)
        if quantities is not None:
            count = quantities[instance]
        elif qty_prop is not None:
            count = _int(qty_prop.text_of("VALUE"))
        elif inc_prop is not None:
            count = 1 if (inc_prop.text_of("VALUE") or "").strip().upper() == "TRUE" else 0
        else:
            count = 1
        if count <= 0:
            continue
        cord_sku = ""
        if model is not None:
            msel = next((p for p in model.props if p.id == str(pid)), None)
            if msel is not None:
                cord, _ = lookup.find(msel, sel.text_of("CODE") or "")
                cord_sku = str(cord["sku"]) if cord else ""
        if cord_sku and any(c["sku"].strip().upper() == cord_sku.upper() for c in children):
            continue
        if value in grouped:
            grouped[value]["qty"] += mult * count
            continue
        cord_part = catalog.part(index, cord_sku) if cord_sku else None
        line = {
            "sku": cord_sku,
            "qty": mult * count,
            "description": value,
            "manufacturer": (
                index.get("manufacturers", {}).get(str(cord_part.get("manufacturer_id") or ""), "")
                if cord_part else ""
            ),
            "parent": sku,
            "unit_price": "incl.",
            "price_list": "",
            "included": True,
            "included_power_cord": True,
            "standalone": False,
        }
        grouped[value] = line
        order.append(line)
    # Keep each cord directly after its device and the device's parts.
    return order
