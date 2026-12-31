"""Find the US power cord that a product model's own rules choose.

Some models (for example the EX4400 family) offer many US cord options in
one "Power Cord Selection" picker. The model file itself says which cord
type each power supply takes: its rules set the cord slot from a cable-type
variable ("c13 cable", "c15 cable"), and an environment rule fills that
variable from a country lookup table ("Power Cables and APs Localization").
This module reads those rules from the user's own Iris cache and returns the
cord label they choose, or a reason when they do not settle on one cord.
Nothing here is a SKU map or a global default.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from . import catalog, modfile
from .models import Model, PropDef

SELECT_LABEL = catalog.SELECT_LABEL
CORD_SEL_LABEL = re.compile(r"^\s*power cord selection\s*$", re.I)

NO_SELECTION = re.compile(r"^\s*no selection", re.I)
JUMPER = re.compile(r"jumper", re.I)
CORD_WORD = re.compile(r"cord|cable", re.I)
CORD_TYPE = re.compile(r"\bC(?:1[3-9]|2[01])\b", re.I)
# A US plug/region: "US", "US/Canada", "US 110V". Not "JP/US", "Japan/US",
# "North America", or "NA".
US_REGION = re.compile(r"(?<![A-Za-z/])(?:US|U\.S\.)(?:/Canada)?(?![A-Za-z/])", re.I)

# ($PROP132$=$LOOK(266338305|<RS>SYSTEM.CNTRY<RS>|2)UP$)
_LOOK = re.compile(r"\(\$PROP(\d+)\$=\$LOOK\((\d+)[^\d)]*?SYSTEM\.CNTRY[^\d)]*?(\d+)\)UP\$\)")
_ASSIGN_PROP = re.compile(r"\$PROP(\d+)\$=\$PROP(\d+)\$")
_ASSIGN_OPT = re.compile(r"\$PROP(\d+)\$=\$OPT(\d+)\$")
_PROP_OPT = re.compile(r"\$PROP(\d+)\$=\$OPT")


def _model_body(model: Model) -> str:
    if model.path is None:
        return ""
    try:
        return modfile.read_mod(model.path)[1]
    except Exception:
        return ""


def _rules(body: str, section: str, tag: str) -> list[tuple[str, str]]:
    m = re.search(rf"<{section}>(.*?)</{section}>", body, re.S)
    if not m:
        return []
    return [
        (modfile.field(b, "CONDITION"), modfile.field(b, "EFFECT"))
        for b in modfile.iter_blocks(m.group(1), tag)
    ]


def _strip_parens(t: str) -> str:
    while t.startswith("(") and t.endswith(")"):
        depth = 0
        closes_at_end = True
        for i, ch in enumerate(t):
            depth += ch == "("
            depth -= ch == ")"
            if depth == 0 and i != len(t) - 1:
                closes_at_end = False
                break
        if not closes_at_end:
            break
        t = t[1:-1].strip()
    return t


def _eval(cond: str, filters: dict[str, int], values: dict[str, Optional[str]]) -> Optional[bool]:
    """Evaluate an Iris rule condition left to right ($AND$ and $OR$ share one
    precedence level in the rules seen). None means the condition is unknown."""
    result: Optional[bool] = None
    op = ""
    for tok in re.split(r"(\$AND\$|\$OR\$)", cond.strip()):
        tok = tok.strip()
        if tok in ("$AND$", "$OR$"):
            op = tok
            continue
        v = _atom(tok, filters, values)
        if v is None:
            return None
        if result is None:
            result = v
        elif op == "$AND$":
            result = result and v
        else:
            result = result or v
    return result


def _atom(tok: str, filters: dict[str, int], values: dict[str, Optional[str]]) -> Optional[bool]:
    t = _strip_parens(tok)
    if "$AND$" in t or "$OR$" in t:
        return _eval(t, filters, values)
    if t == "$TRUE$":
        return True
    if re.fullmatch(r"\(?\$PROP\d+\$\$UMOD\$", t):
        return True  # "not modified by the user": true for a generated device
    m = re.fullmatch(r"\$PROP(\d+)\$(!?)&\$FILTAG(\d+)\$", t)
    if m:
        hit = bool(filters.get(m.group(1), 0) & int(m.group(3)))
        return (not hit) if m.group(2) else hit
    m = re.fullmatch(r"\$PROP(\d+)\$=\$OPT(\d+)\$", t)
    if m:
        val = values.get(m.group(1))
        return None if val is None else val == m.group(2)
    return None


def _lookup_label(index: dict[str, Any], lookupid: str, col: int, country_numb: str) -> str:
    """Column `col` (0-based) of lookup `lookupid`, for one country."""
    cache = index.get("cache")
    if not cache or not country_numb:
        return ""
    for path in modfile.safe_glob(Path(cache), ["**/look_*.mod"]):
        try:
            _, body = modfile.read_mod(path)
        except Exception:
            continue
        for look in modfile.iter_blocks(body, "LOOKUP"):
            if modfile.field(look, "LOOKUPID") != lookupid:
                continue
            cols = [c.split("\t") for c in re.findall(r"<COLUMN>([^<]*)</COLUMN>", look)]
            numbs = next((c for c in cols if c[0].strip() == "CountryNumb"), None)
            if numbs is None or col >= len(cols):
                return ""
            keys = [n.strip() for n in numbs]
            if country_numb not in keys:
                return ""
            i = keys.index(country_numb)
            return cols[col][i].strip() if i < len(cols[col]) else ""
    return ""


def _unlock_ids(props: list[tuple[str, str, str, list]]) -> set[str]:
    return {pid for pid, label, _, _ in props if re.search(r"unlock.*cord", label or "", re.I)}


def model_cord_label(
    model: Model, sel: PropDef, sku: str, line: dict[str, Any], index: dict[str, Any],
    region: str, country_numb: str,
) -> tuple[str, str]:
    """(cord option label, "") that this model's own rules choose for this cord
    slot, or ("", reason) when the rules do not settle on one cord."""
    body = _model_body(model)
    if "<INTERPROPRULES>" not in body:
        return "", "the model has no cord rules"

    cable_col: dict[str, tuple[str, int]] = {}
    for _, effect in _rules(body, "ENVIRONMENTRULES", "ENVIRONMENT"):
        for pid, look, col in _LOOK.findall(effect):
            cable_col[pid] = (look, int(col))
    if not cable_col:
        return "", "the model has no country cord lookup"

    inter = _rules(body, "INTERPROPRULES", "INTERPROP")
    cord_rules = [
        (cond, src)
        for cond, effect in inter
        for target, src in _ASSIGN_PROP.findall(effect)
        if target == sel.id and src in cable_col
    ]
    if not cord_rules:
        return "", "the model has no rule that sets this cord slot"

    props: list[tuple[str, str, str, list]] = []
    for block in modfile.iter_blocks(body, "PROPERTY"):
        top = re.sub(r"<OPTIONS>.*?</OPTIONS>", "", block, flags=re.S)
        props.append((
            modfile.field(top, "PROPERTYID"),
            modfile.field(top, "LABEL"),
            modfile.field(top, "CODEDEF"),
            [
                (modfile.field(o, "OPTIONID"), modfile.field(o, "LABEL"), modfile.field(o, "FILTERS"))
                for o in modfile.iter_blocks(block, "OPTION")
            ],
        ))
    values: dict[str, Optional[str]] = {pid: (code or None) for pid, _, code, _ in props}
    filters: dict[str, int] = {}
    unlock = _unlock_ids(props)

    targets = [t for t in (line.get("model_option"), sku, catalog.strip_region(sku, region)) if t]
    model_pid = ""
    for pid, label, _, opts in props:
        if not SELECT_LABEL.search(label or ""):
            continue
        for t in targets:
            hit = [o for o in opts if o[1].strip().casefold() == str(t).strip().casefold()]
            if len(hit) == 1 and hit[0][2]:
                model_pid = pid
                values[pid] = hit[0][0]
                filters[pid] = int(hit[0][2])
                break
        if model_pid:
            break
    if not model_pid:
        return "", "the selected model option was not found in the model's rules"

    # Power-supply pickers named by the cord rules (not the unlock guards).
    slot_props: set[str] = set()
    for cond, _ in cord_rules:
        slot_props.update(_PROP_OPT.findall(cond))
    slot_props -= unlock
    # Every power-supply picker that any cord slot's rules name. A redundant
    # slot that is "None" by default follows the first slot's supply.
    all_slot_props: set[str] = set()
    cord_ids = {
        p.id for p in model.props if CORD_SEL_LABEL.match(p.label or "")
    }
    for cond, effect in inter:
        if any(t in cord_ids and src in cable_col for t, src in _ASSIGN_PROP.findall(effect)):
            all_slot_props.update(_PROP_OPT.findall(cond))
    all_slot_props -= unlock

    def psu_choice(slot: str) -> Optional[str]:
        chosen: set[str] = set()
        for cond, effect in inter:
            sets = [o for p, o in _ASSIGN_OPT.findall(effect) if p == slot]
            if not sets or f"$PROP{model_pid}$" not in cond:
                continue
            if _eval(cond, filters, values):
                chosen.update(sets)
        return chosen.pop() if len(chosen) == 1 else None

    slot_values = {slot: psu_choice(slot) for slot in all_slot_props}
    for slot, val in slot_values.items():
        if val is not None:
            values[slot] = val

    def cord_sources() -> set[str]:
        return {src for cond, src in cord_rules if _eval(cond, filters, values)}

    sources = cord_sources()
    if not sources:
        # An empty slot (for example slot 1 = None) follows the first slot's cord type.
        for slot in slot_props:
            label = next((lab for pid, _, _, opts in props if pid == slot for oid, lab, _ in opts
                          if oid == values.get(slot)), "")
            if values.get(slot) is None or re.fullmatch(r"\s*none\s*", label or "", re.I):
                others = {val for other, val in slot_values.items() if other != slot and val is not None}
                if len(others) == 1:
                    values[slot] = others.pop()
        sources = cord_sources()
    if len(sources) != 1:
        return "", "the model's rules do not pick one cord type for this device"
    look, col = cable_col[sources.pop()]
    label = _lookup_label(index, look, col, country_numb)
    if not label:
        return "", "the country cord lookup has no US entry for this cord type"
    return label, ""


def us_cord_candidates(sel: PropDef) -> list:
    out = []
    for o in sel.options:
        label = o.label or ""
        if NO_SELECTION.match(label) or JUMPER.search(label) or not CORD_WORD.search(label):
            continue
        if not US_REGION.search(label):
            continue
        out.append(o)
    return out
