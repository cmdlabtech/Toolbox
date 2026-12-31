"""Describe spec lines that Iris could not resolve through a product picker."""

from __future__ import annotations

import difflib
from typing import Any

from . import catalog


def unresolved_message(index: dict[str, Any], unresolved: list[dict[str, str]], region: str) -> str:
    """One message listing every unresolved line, the checks tried, and suggestions."""
    product_names: dict[str, str] = {}
    for p in index["products"].values():
        product_names.setdefault(str(p["productid"]), p["sku"])

    entries: dict[str, list[tuple[str, str]]] = {}

    def add(key: str, option: str, picker: str, productid: str) -> None:
        product = product_names.get(str(productid), "")
        if picker == "product list":
            text = f"{option} (product list)"
        elif product:
            text = f"{option} ({picker} on {product})"
        else:
            text = f"{option} ({picker})"
        bucket = entries.setdefault(key.upper(), [])
        if (picker, text) not in bucket:
            bucket.append((picker, text))

    for key, p in index["products"].items():
        add(key, p["sku"], "product list", p["productid"])
    for key, refs in index["select_options"].items():
        for r in refs:
            add(key, key, "Select Model", r["productid"])

    selection_pickers: set[str] = set()
    for field, default in (("bundle_options", "Pre-Configured Bundles"), ("selection_options", "")):
        for key, refs in index.get(field, {}).items():
            for r in refs:
                picker = r.get("picker") or default
                if field == "selection_options":
                    selection_pickers.add(picker)
                add(key, r.get("option") or key, picker, r["productid"])

    pickers = ["product list", "Select Model", "Pre-Configured Bundles"] + sorted(selection_pickers)
    if not selection_pickers:
        pickers.append("other product selection pickers")

    lines = [
        f"{len(unresolved)} unresolved part(s) could not be placed through Iris pickers. "
        "Stop and ask the user which product or option to use."
    ]
    for item in unresolved:
        sku, iris_sku = item["sku"], item["iris_sku"]
        key_sku = iris_sku.strip().upper()
        base = catalog.strip_region(key_sku, region)
        targets = [key_sku] if base == key_sku else [key_sku, base]

        # Prefer exact ambiguous matches in the other selection pickers.
        candidates: list[str] = []
        if item.get("ambiguous") == "yes":
            for t in targets:
                for picker, text in entries.get(t, []):
                    if picker in selection_pickers and text not in candidates:
                        candidates.append(text)
        candidates = candidates[:5]

        if len(candidates) < 5:
            matcher = difflib.SequenceMatcher(None, autojunk=False)
            scored: list[tuple[float, str]] = []
            for key in entries:
                best = 0.0
                for t in targets:
                    matcher.set_seqs(key, t)
                    if matcher.real_quick_ratio() >= 0.7 and matcher.quick_ratio() >= 0.7:
                        best = max(best, matcher.ratio())
                if best >= 0.7:
                    scored.append((best, key))
            scored.sort(key=lambda x: (-x[0], x[1]))
            for _, key in scored:
                for _, text in entries[key]:
                    if len(candidates) < 5 and text not in candidates:
                        candidates.append(text)
                if len(candidates) >= 5:
                    break

        name = sku if sku == iris_sku else f"{sku} (Iris SKU {iris_sku})"
        line = f"  - {item['prefix']}{name}: {item['reason']}. Checked: {', '.join(pickers)}."
        if candidates:
            line += f" Closest candidates: {'; '.join(candidates)}."
        lines.append(line)
    lines.append(
        'To deliberately place one of these parts under Miscellaneous Parts, set "placement": "misc" '
        "on that line (CSV column: placement)."
    )
    return "\n".join(lines)
