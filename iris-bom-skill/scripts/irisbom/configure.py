"""Choose configurator properties for a generated EQUIPMENT by label and
option text, using the user's own product models.

Region defaults (configurable with --region, default US):
  * Regulatory domain: on any model with a "... Regulatory Domain ..."
    property, pick the option whose label is exactly the region code.
  * Model picker: on "Select Model" / "Select Model_" / "Select_Model"
    properties, pick the option whose label is the exact SKU (or the SKU
    without its -<REGION> suffix, or the line's model_option). Other picker
    properties on the same model are written empty, the way Iris saves a
    filter that was not used.
  * Power cords: on every "Power Cord Selection" property (including those
    in sub-models, one per power-supply slot) pick the option for the region.

If a needed property or option can't be found, the line gets an error and is
left out of the .isf (unless --allow-partial). Nothing is guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from . import catalog, cord_rules
from .models import Model, PropDef

DOMAIN_LABEL = re.compile(r"regulatory\s+domain", re.I)
SELECT_LABEL = catalog.SELECT_LABEL
CORD_SEL = re.compile(r"^\s*power cord selection\s*$", re.I)
CORD_QTY = re.compile(r"^\s*power cord (?:quantity|qty)\s*$", re.I)
CORD_INC = re.compile(r"^\s*make power cords included\s*$", re.I)
PSU_TEXT = re.compile(r"power supply|\bPSU\b", re.I)
PSU_COVER = re.compile(r"\bblank\b|\bfiller\b", re.I)

# ISO 3166 alpha-2 -> English country name as written in Iris localization
# tables. Public reference data, used to look up the country number in the
# user's own catalog.
REGION_COUNTRY = {
    "US": "United States",
    "CA": "Canada",
    "MX": "Mexico",
    "GB": "United Kingdom",
    "UK": "United Kingdom",
    "IE": "Ireland",
    "AU": "Australia",
    "NZ": "New Zealand",
    "DE": "Germany",
    "FR": "France",
    "NL": "Netherlands",
    "JP": "Japan",
    "IN": "India",
    "BR": "Brazil",
}


@dataclass
class Choice:
    props: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def prop_out(p: PropDef, value: str, code: str) -> dict[str, str]:
    return {"id": p.id, "label": p.label, "value": value, "code": code, "flags": p.flags or "0"}


def equipment_properties(
    *,
    sku: str,
    line: dict[str, Any],
    model: Model,
    children: list[dict[str, Any]],
    index: dict[str, Any],
    region: str,
    country_numb: str,
    bundle: Optional[dict[str, Any]] = None,
) -> Choice:
    """bundle, when given, is a resolved pre-configured bundle or selection
    picker option: {"option": option text, "hardware": hardware SKU or "",
    "picker": picker label regex or None for "Pre-Configured Bundles"}."""
    out = Choice()
    if model.path is None:
        out.errors.append(f"{sku}: product model file for this product is not in your Iris cache")
        return out
    for problem in model.submodel_problems:
        out.notes.append(f"{sku}: {problem}; sub-model options (such as power cords) may use Iris defaults")

    # 1. Regulatory domain (always US)
    domains = model.find(DOMAIN_LABEL, include_sub=False)
    domain_set = []
    for p in domains:
        opt = p.option_by_label(region)
        if opt is None:
            out.errors.append(f"{sku}: '{p.label}' has no option labeled {region!r}; the US regulatory domain could not be set")
        else:
            out.props.append(prop_out(p, opt.label, opt.code))
            domain_set.append(opt.label)

    # 2. Model picker
    pickers = model.find(SELECT_LABEL, include_sub=False)
    if pickers:
        if bundle is not None:
            # A bundle SKU is not a model option; the model is the hardware.
            hardware = bundle.get("hardware") or ""
            targets = [t for t in (line.get("model_option"), hardware) if t]
            if not targets:
                out.errors.append(
                    f"{sku}: could not tell which hardware this pre-configured bundle belongs to; "
                    "set model_option on the line to the exact 'Select Model' option text shown in Iris"
                )
        else:
            targets = [t for t in (line.get("model_option"), sku, catalog.strip_region(sku, region)) if t]
        matched: list[tuple[PropDef, str, str]] = []
        for p in pickers:
            opt = _match_option(p, targets, sku)
            if opt is not None:
                matched.append((p, opt.label, opt.code))
        if not matched and not (bundle is not None and not targets):
            out.errors.append(
                f"{sku}: no option in {', '.join(repr(p.label) for p in pickers)} matches "
                f"{' / '.join(targets)}; set model_option on the line to the exact option text shown in Iris"
            )
        else:
            hit = {id(p) for p, _, _ in matched}
            for p in pickers:
                if id(p) not in hit:
                    out.props.append(prop_out(p, "", ""))
            for p, label, code in matched:
                out.props.append(prop_out(p, label, code))

    # 2b. Pre-configured bundle picker
    if bundle is not None:
        option = bundle.get("option") or ""
        picker_label = bundle.get("picker") or catalog.BUNDLE_LABEL
        picker_name = bundle.get("picker_name") or "Pre-Configured Bundles"
        bundle_pickers = model.find(picker_label, include_sub=False)
        chosen = [(p, p.option_by_label(option)) for p in bundle_pickers]
        chosen = [(p, o) for p, o in chosen if o is not None]
        if not bundle_pickers:
            out.errors.append(f"{sku}: this product model has no '{picker_name}' picker")
        elif not chosen:
            out.errors.append(f"{sku}: no '{picker_name}' option is labeled {option!r}")
        else:
            hit = {id(p) for p, _ in chosen}
            for p in bundle_pickers:
                if id(p) not in hit:
                    out.props.append(prop_out(p, "", ""))
            for p, o in chosen:
                out.props.append(prop_out(p, o.label, o.code))

    # 3. Power cords (per slot)
    selectors = model.find(CORD_SEL)
    cords_set = []
    if selectors:
        quantities = cord_quantities(model, line, children, index)
        for instance, count in quantities.items():
            sel = next(p for p in selectors if p.instance == instance)
            value, code, err = choose_cord(sel, sku, line, index, region, country_numb, model)
            if err:
                out.errors.append(f"{sku}: {err}")
                continue
            included = count > 0
            out.props.append(prop_out(sel, value, code))
            cords_set.append(f"slot {instance}: {value}" if instance else value)
            qty = next((p for p in model.find(CORD_QTY) if p.instance == instance), None)
            if qty is not None:
                out.props.append(prop_out(qty, str(count), ""))
            inc = next((p for p in model.find(CORD_INC) if p.instance == instance), None)
            if inc is not None:
                want = "TRUE" if included else "FALSE"
                opt = inc.option_by_label(want)
                if opt is None:
                    out.errors.append(f"{sku}: '{inc.label}' has no {want} option")
                else:
                    out.props.append(prop_out(inc, opt.label, opt.code))
    if domains or selectors:
        domain_text = ", ".join(domain_set) if domain_set else ("not set" if domains else "no regulatory domain picker")
        cord_text = "; ".join(cords_set) if cords_set else ("not set" if selectors else "no power cord picker")
        out.notes.append(f"{sku}: regulatory domain {domain_text}; power cord {cord_text}")
    return out


def _match_option(p: PropDef, targets: list[str], sku: str):
    for t in targets:
        opt = p.option_by_label(t)
        if opt is not None:
            return opt
    token = re.compile(rf"(?<![A-Z0-9-]){re.escape(sku.upper())}(?![A-Z0-9-])")
    hits = [o for o in p.options if token.search(f"{o.label} {o.tooltip}".upper())]
    return hits[0] if len(hits) == 1 else None


def _is_psu(child: dict[str, Any], index: dict[str, Any]) -> bool:
    rec = catalog.part(index, child.get("iris_sku") or child.get("sku") or "") or {}
    text = " ".join(str(x or "") for x in (child.get("description"), rec.get("description")))
    return bool(PSU_TEXT.search(text)) and not PSU_COVER.search(text)


def cord_quantities(
    model: Model, line: dict[str, Any], children: list[dict[str, Any]], index: dict[str, Any]
) -> dict[int, int]:
    """Number of power cords per device for each cord slot."""
    slots = sorted({p.instance for p in model.find(CORD_SEL)})
    parent_qty = int(line.get("qty") or 1)
    psus = 0
    for child in children:
        total = int(child.get("qty") or 0)
        if total > 0 and _is_psu(child, index):
            # The .isf writer reports child quantities that do not divide evenly.
            psus += total // parent_qty if parent_qty > 0 else 0
    if len(slots) == 1:
        # One selector shared by every power supply: its quantity holds them all.
        return {slots[0]: psus if psus > 0 else 1}
    # Separate slots: the first cord belongs to the device, and each listed
    # power supply enables a further slot.
    return {instance: (1 if n == 0 or psus >= n else 0) for n, instance in enumerate(slots)}


def choose_cord(
    sel: PropDef,
    sku: str,
    line: dict[str, Any],
    index: dict[str, Any],
    region: str,
    country_numb: str,
    model: Optional[Model] = None,
) -> tuple[str, str, str]:
    """Return (value, code, error). Never returns a "No selection" option."""
    override = (line.get("power_cord") or "").strip()
    if override:
        opt = sel.option_by_label(override)
        if opt is None:
            matches = [o for o in sel.options if override.casefold() in o.label.casefold()]
            opt = matches[0] if len(matches) == 1 else None
        if opt is None:
            return "", "", f"power_cord {override!r} is not an option of '{sel.label}'"
        if cord_rules.NO_SELECTION.match(opt.label or ""):
            return "", "", (
                f"power_cord {override!r} leaves '{sel.label}' on \"No selection\"; "
                "set power_cord to the US cord this device uses"
            )
        return opt.label, opt.code, ""

    candidates = cord_rules.us_cord_candidates(sel)
    if not candidates:
        return "", "", (
            f"stop and ask: no '{sel.label}' option is a US power cord; "
            "set power_cord on the line to the cord to use"
        )
    if len(candidates) == 1:
        return candidates[0].label, candidates[0].code, ""

    # More than one US cord is offered. Ask the model's own rules which cord
    # type this device's power supply takes, then keep that one US cord.
    why = "the model is not available"
    if model is not None:
        label, why = cord_rules.model_cord_label(model, sel, sku, line, index, region, country_numb)
        if label:
            hits = [o for o in candidates if o.label.strip().casefold() == label.strip().casefold()]
            if len(hits) == 1:
                return hits[0].label, hits[0].code, ""
            why = f"the model's rules choose {label!r}, which is not one US cord option here"
    # The model's rules did not settle it. If every US candidate is the same
    # cord type, the country's own localization entry for that type decides.
    types = {m.group(0).upper() for o in candidates for m in [cord_rules.CORD_TYPE.search(o.label or "")] if m}
    if country_numb and len(types) == 1 and all(cord_rules.CORD_TYPE.search(o.label or "") for o in candidates):
        want = types.pop().casefold()
        localized = {
            v.strip().casefold()
            for _, col, v in catalog.localized_values(index, country_numb)
            if col.strip().casefold() == want
        }
        hits = [o for o in candidates if o.label.strip().casefold() in localized]
        if len(hits) == 1:
            return hits[0].label, hits[0].code, ""

    labels = "; ".join(o.label for o in candidates)
    return "", "", (
        f"stop and ask: several '{sel.label}' options are US power cords and {why} ({labels}); "
        "set power_cord on the line to the one you want"
    )


def region_country_name(region: str, override: str = "") -> str:
    return override or REGION_COUNTRY.get(region.upper(), "")
