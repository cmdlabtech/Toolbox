"""Compare a built .isf with the Form 470 requirements carried by the spec.

The spec names the Form 470 and lists its required items:

  "form_470": {
    "number": "123456789",
    "requirements": [
      {"category": "Switch", "qty": 2, "make_model": "SW-48", "or_equivalent": true},
      {"category": "Labor", "qty": 1, "make_model": "Installation", "labor": true}
    ]
  }

Each requirement is matched to parts in the .isf by make/model (the part
number), or by an equivalent part number listed in "equivalents", and then
checked for category and quantity. Parts in the .isf that no requirement
asks for are extras, except attached or included parts: child parts under a
device (power supplies, fan trays, attached licenses), included cords, and
licenses inside a separate license product.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from . import catalog
from .xmlfmt import Node

LABOR = re.compile(r"\b(labou?r|installation|professional services)\b", re.I)
OR_EQUIVALENT = re.compile(r"\s*(?:,|\()?[-\s]*or equivalent\)?\s*$", re.I)
INCLUDED_TEXT = re.compile(r"power cord|fan tray|\bfan\b", re.I)


@dataclass
class Item:
    sku: str
    qty: int
    attached: bool
    category: str = ""
    description: str = ""


@dataclass
class Report:
    number: str = ""
    ok: bool = False
    checked: int = 0
    mismatches: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        title = f"Form 470 {self.number}" if self.number else "Form 470"
        if self.ok:
            return [f"verify: clean. {title}: {self.checked} requirement(s) match the .isf"] + [
                f"note: {n}" for n in self.notes
            ]
        out = [f"verify: {len(self.mismatches)} mismatch(es). {title}"]
        out += [f"mismatch: {m}" for m in self.mismatches]
        out += [f"note: {n}" for n in self.notes]
        return out


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


def _requirements(spec: dict[str, Any]) -> tuple[Optional[dict[str, Any]], list[Any]]:
    block = spec.get("form_470")
    if not isinstance(block, dict):
        return None, []
    reqs = block.get("requirements")
    return block, reqs if isinstance(reqs, list) else []


def _by_partid(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in index.get("parts", {}).values():
        out.setdefault(str(p.get("partid")), p)
    return out


def _category(index: dict[str, Any], sku: str, productid: str = "") -> str:
    products = index.get("products", {})
    rec = products.get(sku.upper())
    if rec and rec.get("typelabel"):
        return str(rec["typelabel"])
    if productid:
        for other in products.values():
            if str(other.get("productid")) == str(productid) and other.get("typelabel"):
                return str(other["typelabel"])
    return ""


def read_items(root: Node, index: dict[str, Any]) -> list[Item]:
    """Parts in the .isf, marked attached when they hang under a device or license product."""
    by_id = _by_partid(index)
    items: list[Item] = []

    def add(sku: str, qty: int, attached: bool, productid: str = "") -> None:
        if not sku or qty <= 0:
            return
        rec = catalog.part(index, sku) or {}
        items.append(Item(sku=sku, qty=qty, attached=attached,
                          category=_category(index, sku, productid),
                          description=str(rec.get("description") or "")))

    for eq in root.iter_descendants():
        if eq.tag == "EQUIPMENT":
            mult = 1
            for p in (eq.find("PROPERTYS").findall("PROPERTY") if eq.find("PROPERTYS") else []):
                if _norm(p.text_of("LABEL")) == "quantity multiplier":
                    try:
                        mult = int(float(p.text_of("VALUE") or "1"))
                    except ValueError:
                        mult = 1
            productid = eq.text_of("PRODUCTID") or ""
            parts = eq.find("EQPARTS").findall("EQPART") if eq.find("EQPARTS") else []
            has_own = any((e.text_of("SOURCE") or "") == "1" for e in parts)
            for e in parts:
                sku = e.text_of("PRT_NUM") or ""
                try:
                    qty = int(float(e.text_of("PRT_QTY") or "0"))
                except ValueError:
                    qty = 0
                own = (e.text_of("SOURCE") or "") == "1"
                # A license product written without its own part only holds licenses.
                attached = not own or not has_own
                add(sku, qty * mult, attached, productid if own else "")
        elif eq.tag == "MISCPART":
            rec = by_id.get(str(eq.text_of("PARTID") or ""), {})
            try:
                qty = int(float(eq.text_of("MISCPARTQTY") or "0"))
            except ValueError:
                qty = 0
            add(str(rec.get("sku") or ""), qty, False)
    return items


def _is_labor(req: dict[str, Any]) -> bool:
    if req.get("labor") is True:
        return True
    return bool(LABOR.search(str(req.get("category") or "")) or LABOR.search(str(req.get("make_model") or "")))


def verify(spec: dict[str, Any], root: Optional[Node], index: dict[str, Any]) -> Report:
    report = Report()
    block, reqs = _requirements(spec)
    if block is None or not reqs:
        report.mismatches.append(
            "the spec has no Form 470 requirements; add form_470 with the Form 470 number and its "
            "requirements before verifying"
        )
        return report
    report.number = str(block.get("number") or "").strip()
    if not report.number:
        report.mismatches.append("form_470 has no Form 470 number")
    if root is None:
        report.mismatches.append("no built .isf to verify; build the .isf first")
        return report

    items = read_items(root, index)
    totals: dict[str, Item] = {}
    for it in items:
        key = it.sku.upper()
        if key in totals:
            totals[key].qty += it.qty
            totals[key].attached = totals[key].attached and it.attached
        else:
            totals[key] = Item(it.sku, it.qty, it.attached, it.category, it.description)

    spec_categories = {
        str(l.get("sku") or "").upper(): str(l.get("category"))
        for site in spec.get("sites") or [] for l in site.get("lines") or [] if l.get("category")
    }
    claimed: set[str] = set()
    for n, raw in enumerate(reqs, 1):
        if not isinstance(raw, dict):
            report.mismatches.append(f"requirement {n}: not an object with category, qty, and make_model")
            continue
        model_text = str(raw.get("make_model") or "").strip()
        label = f"requirement {n} ({raw.get('category') or 'no category'}, {model_text or 'no make/model'}, qty {raw.get('qty')})"
        if _is_labor(raw):
            report.notes.append(f"{label}: labor is not placed in Iris and is not checked")
            continue
        report.checked += 1
        if not model_text:
            report.mismatches.append(f"{label}: no make_model to match")
            continue
        try:
            want_qty = int(str(raw.get("qty")).split()[0])
        except (TypeError, ValueError, IndexError):
            report.mismatches.append(f"{label}: qty is not a whole number")
            continue
        model = OR_EQUIVALENT.sub("", model_text).strip()
        allows_equiv = bool(raw.get("or_equivalent")) or model != model_text
        accepted = [model] + ([str(e).strip() for e in raw.get("equivalents") or []] if allows_equiv else [])
        hits = [totals[a.upper()] for a in accepted if a.upper() in totals]
        if not hits:
            report.mismatches.append(f"{label}: {model} is not in the .isf")
            continue
        for h in hits:
            claimed.add(h.sku.upper())
        got = sum(h.qty for h in hits)
        names = ", ".join(h.sku for h in hits)
        if got != want_qty:
            report.mismatches.append(f"{label}: the .isf has {got} ({names})")
        want_cat = _norm(raw.get("category"))
        if want_cat:
            for h in hits:
                have = spec_categories.get(h.sku.upper()) or h.category
                if have and _norm(have) != want_cat:
                    report.mismatches.append(
                        f"{label}: {h.sku} is category {have} in your Iris catalog"
                    )
                elif not have:
                    report.notes.append(f"{label}: category of {h.sku} is not in your Iris catalog; not checked")
        if len(hits) and hits[0].sku.upper() != model.upper():
            report.notes.append(f"{label}: matched equivalent {names}")

    for key, it in totals.items():
        if key in claimed or it.attached:
            continue
        if INCLUDED_TEXT.search(it.description):
            continue
        report.mismatches.append(
            f"extra {it.sku} qty {it.qty}: in the .isf but not in the Form 470 requirements"
        )

    report.ok = not report.mismatches
    return report
