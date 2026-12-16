"""Look up unit prices in the price lists Iris has already downloaded.

Iris caches each price list it can use as deploy/plist<id>.mod, and names them
in deploy/price_<org>_<stamp>.idx. This module reads only those files, at run
time, from the user's own cache. It never opens user.mod or deploy.mod, never
contacts a server, and never guesses: a line gets a price only when its part
has a plain list price in the chosen list. Everything else is reported with
the reason it was not priced.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Optional

from . import catalog, modfile
from .modfile import ForbiddenFile

# ISO 4217 numeric -> alpha, for the price lists Iris ships.
CURRENCY_CODES = {
    "036": "AUD", "124": "CAD", "156": "CNY", "203": "CZK", "356": "INR",
    "360": "IDR", "392": "JPY", "458": "MYR", "554": "NZD", "702": "SGD",
    "764": "THB", "826": "GBP", "840": "USD", "901": "TWD", "978": "EUR",
}

# Statuses a quote can have. Only PRICED yields a number.
PRICED = "priced"
ZERO = "zero"                    # the list carries 0 for this part
CONDITIONAL = "conditional"      # price depends on a core part or configuration
NOT_IN_LIST = "not_in_list"      # part exists in Iris but has no entry in this list
NOT_IN_CATALOG = "not_in_catalog"  # SKU is not in the local part catalog
UNIT_MISMATCH = "unit_mismatch"  # the part's own row states a different unit of measure

_INDEX_ENTRY = re.compile(r"plist(\d+)\.mod\x00+([^\x00]+)\x00+(\d{14})\x00")
_DETAIL = re.compile(r"<DETAIL>(.*?)</DETAIL>", re.S)
_LEAF = re.compile(r"<(PARTID|UPRICE|COREPARTID|HOSTPROD|CONDITION)>([^<]*)</\1>")
# The index cuts long names at a fixed width, so the closing paren can be missing.
_CUR_IN_LABEL = re.compile(r"\(([A-Z]{3})\)?\s*$")


class PriceListError(ValueError):
    """The requested price list is unknown or not downloaded."""


@dataclass(frozen=True)
class PriceList:
    listid: str
    label: str
    updated: str       # YYYY-MM-DD from the cache index, or ""
    currency: str      # alpha code, "" when unknown
    path: Optional[Path]  # None when Iris lists it but has not downloaded it

    @property
    def cached(self) -> bool:
        return self.path is not None


@dataclass(frozen=True)
class Quote:
    status: str
    amount: Optional[Decimal] = None
    reason: str = ""


@dataclass
class PriceBook:
    info: PriceList
    currency: str
    entries: dict[str, tuple[Decimal, bool]] = field(default_factory=dict)  # partid -> (price, conditional)
    unit_mismatch: set[str] = field(default_factory=set)  # partids whose row states a different unit

    def quote(self, partid: str) -> Quote:
        hit = self.entries.get(partid)
        label = self.info.label
        if partid in self.unit_mismatch:
            return Quote(UNIT_MISMATCH, reason=f"{label} has a unit-of-measure mismatch for this part")
        if hit is None:
            return Quote(NOT_IN_LIST, reason=f"no entry in {label}")
        amount, conditional = hit
        if conditional:
            return Quote(CONDITIONAL, reason=f"price in {label} depends on a core part or configuration; price it in Iris")
        if amount <= 0:
            return Quote(ZERO, reason=f"{label} lists this part at 0")
        return Quote(PRICED, amount)


def deploy_dir(cache: Path) -> Path:
    return Path(cache) / "deploy"


def list_price_lists(cache: Path) -> list[PriceList]:
    """Price lists named by the cache's price index, newest index first."""
    out: dict[str, PriceList] = {}
    ddir = deploy_dir(cache)
    if not ddir.is_dir():
        return []
    for idx in sorted(ddir.glob("price_*_*.idx"), reverse=True):
        if not modfile.PRICE_FILE_NAMES.match(idx.name):
            continue
        text = modfile.read_price_file(idx).decode("latin-1")
        for listid, label, stamp in _INDEX_ENTRY.findall(text):
            if listid in out:
                continue
            path = ddir / f"plist{listid}.mod"
            m = _CUR_IN_LABEL.search(label)
            out[listid] = PriceList(
                listid=listid,
                label=label.strip(),
                updated=f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}",
                currency=m.group(1) if m else "",
                path=path if path.is_file() else None,
            )
    return sorted(out.values(), key=lambda pl: (not pl.cached, pl.label.lower()))


def choose(lists: Iterable[PriceList], wanted: str) -> PriceList:
    """Match a price list by id, exact name, or a unique piece of its name."""
    lists = list(lists)
    wanted = wanted.strip()
    if not lists:
        raise PriceListError("no price lists found in this Iris cache (open a quote in Iris so it downloads them)")
    low = wanted.lower()
    hits = [pl for pl in lists if pl.listid == wanted or pl.label.lower() == low]
    if not hits:
        # A fragment of the name, or the full name when the index cut the label short.
        hits = [pl for pl in lists if low and (low in pl.label.lower() or low.startswith(pl.label.lower()))]
    if len(hits) != 1:
        names = "; ".join(f"{pl.label}{'' if pl.cached else ' [not downloaded]'}" for pl in lists)
        why = "matches more than one price list" if hits else "is not a price list in this cache"
        raise PriceListError(f"{wanted!r} {why}. Available: {names}")
    pl = hits[0]
    if not pl.cached:
        raise PriceListError(
            f"{pl.label} is listed in Iris but not downloaded on this computer. "
            "Open a quote that uses it in Iris, then try again."
        )
    return pl


def _currency(code: str = "", label: str = "") -> str:
    alpha = CURRENCY_CODES.get(code.zfill(3), "") if code else ""
    m = re.search(r"\(([A-Z]{3})\)\s*$", label or "")
    named = m.group(1) if m else ""
    if alpha and named and alpha != named:
        raise PriceListError(
            f"{label or 'price list'} has a currency mismatch "
            f"({named} in the name, {alpha} in the list) and was not used."
        )
    return alpha or named


def load(pl: PriceList) -> PriceBook:
    """Load one downloaded list. A damaged file, or one with a currency mismatch, is refused entirely.

    A row whose unit of measure differs from the list's is not a reason to
    refuse the list: that part gets no price, and the caller warns about it.
    """
    assert pl.path is not None
    try:
        header, body = modfile.read_price_mod(pl.path)
    except (ValueError, OSError, zlib.error, ForbiddenFile) as exc:
        raise PriceListError(
            f"{pl.label} could not be read from the Iris cache and was not used ({exc})."
        ) from exc
    if "<DETAILS>" not in body or "</DETAILS>" not in body:
        raise PriceListError(f"{pl.label} is incomplete in the Iris cache and was not used.")
    if body.count("<DETAIL>") != body.count("</DETAIL>"):
        raise PriceListError(f"{pl.label} is incomplete in the Iris cache and was not used.")
    head = body[: body.find("<DETAILS>")]
    cur_m = re.search(r"<CURCODE>(\d+)</CURCODE>", head)
    label_m = re.search(r"<LABEL>([^<]+)</LABEL>", head)
    if label_m:  # the list's own name is complete; the index name can be cut short
        pl = replace(pl, label=label_m.group(1).strip())
    currency = _currency(cur_m.group(1) if cur_m else "", pl.label)
    if not currency:
        raise PriceListError(f"{pl.label} does not state a currency and was not used.")
    list_uofm = re.search(r"<UOFM>([^<]*)</UOFM>", head)
    list_uofm = list_uofm.group(1) if list_uofm else ""
    book = PriceBook(info=pl, currency=currency)
    for block in _DETAIL.findall(body):
        f: dict[str, str] = {}
        for tag, value in _LEAF.findall(block):
            f.setdefault(tag, value)
        partid, raw = f.get("PARTID"), f.get("UPRICE")
        if not partid or raw is None:
            continue
        detail_cur = re.search(r"<CURCODE>(\d+)</CURCODE>", block)
        detail_unit = re.search(r"<UOFM>([^<]*)</UOFM>", block)
        if detail_cur and _currency(detail_cur.group(1), "") and _currency(detail_cur.group(1), "") != currency:
            raise PriceListError(
                f"{pl.label} has a currency mismatch on a part and was not used."
            )
        unit_mismatch = bool(detail_unit) and detail_unit.group(1) != list_uofm
        try:
            price = Decimal(raw).quantize(Decimal("0.01"))
        except ArithmeticError:
            continue
        cond = f.get("CONDITION", "").strip()
        conditional = bool(
            f.get("COREPARTID") or f.get("HOSTPROD") or "<RULES>" in block
            or cond not in ("", "$TRUE$")
        )
        if unit_mismatch:
            # Never price a part from a row in another unit, or from another row for it.
            book.unit_mismatch.add(partid)
            book.entries.pop(partid, None)
            continue
        if partid in book.unit_mismatch:
            continue
        book.entries[partid] = (price, conditional)
    return book


@dataclass
class PricingReport:
    price_list: str
    currency: str
    updated: str
    total_lines: int = 0
    priced: int = 0
    kept_supplied: int = 0
    unpriced: list[dict[str, str]] = field(default_factory=list)
    skipped_rows: list[str] = field(default_factory=list)  # part numbers of unit-mismatch rows not on the BOM
    list_total: Decimal = Decimal("0")

    def as_dict(self) -> dict[str, Any]:
        return {
            "price_list": self.price_list,
            "currency": self.currency,
            "cache_updated": self.updated,
            "lines": self.total_lines,
            "priced": self.priced,
            "kept_supplied_price": self.kept_supplied,
            "unpriced": self.unpriced,
            "list_total_before_discount": str(self.list_total),
        }


def apply(lines: Iterable[dict[str, Any]], index: dict[str, Any], book: PriceBook) -> PricingReport:
    """Fill unit_price and price_list on each line from the book, in place.

    A price the spec already supplies is never replaced. Included lines stay
    included. Lines that cannot be priced keep a blank price and get a
    price_note that the exports print next to them.
    """
    report = PricingReport(book.info.label, book.currency, book.info.updated)
    lines = list(lines)
    # partids of every SKU on the BOM, included lines and supplied prices too
    requested: set[str] = set()
    for line in lines:
        part = catalog.part(index, str(line.get("iris_sku") or line.get("sku") or ""))
        if part:
            requested.add(part["partid"])
    for line in lines:
        if line.get("included") or str(line.get("unit_price", "")).lower() == "incl.":
            continue
        report.total_lines += 1
        sku = str(line.get("sku") or "")
        if line.get("unit_price") not in (None, ""):
            report.kept_supplied += 1
            continue
        part = catalog.part(index, str(line.get("iris_sku") or sku))
        if not part:
            quote = Quote(NOT_IN_CATALOG, reason="SKU not found in your Iris part catalog")
        else:
            quote = book.quote(part["partid"])
        if quote.status == PRICED and quote.amount is not None:
            line["unit_price"] = float(quote.amount)
            line["price_list"] = book.info.label
            report.priced += 1
            report.list_total += quote.amount * int(line.get("qty") or 0)
        else:
            line["price_list"] = ""
            line["price_note"] = f"NOT PRICED: {quote.reason}"
            report.unpriced.append({"sku": sku, "status": quote.status, "reason": quote.reason})
    sku_of = {p["partid"]: p["sku"] for p in index.get("parts", {}).values()}
    report.skipped_rows = sorted(
        sku_of.get(pid, f"part id {pid}") for pid in book.unit_mismatch - requested
    )
    return report
