"""Synthetic test fixtures. EVERYTHING here is made up.

All ids, codes, part numbers, country numbers, and labels below are FAKE
values invented for tests (ids start with 9 and part numbers with FAKE-).
They are not copied from any Intangi catalog and do not exist in one.
"""

from __future__ import annotations

import plistlib
import re
import zlib
from pathlib import Path

FAKE_HEADER = (
    '<?xml version="1.0" encoding="UTF-8" ?>\n<INTANGI_FILE_EX>\n'
    "<FILE_TYPE>91</FILE_TYPE>\n<FILE_VERSION>0</FILE_VERSION>\n"
    "<FILE_DATE>2000-01-01:00:00:00</FILE_DATE>\n<APPLICATION>92</APPLICATION>\n"
    "<APP_VERSION>93</APP_VERSION>\n<USER_ORG>{org}</USER_ORG>\n<USER>{user}</USER>\n"
)


def wrap(payload: str, org: str = "0", user: str = "0") -> bytes:
    return FAKE_HEADER.format(org=org, user=user).encode() + zlib.compress(payload.encode(), 6) + b"</INTANGI_FILE_EX>\n"


def _leafs(**kw) -> str:
    return "".join(f"<{k}>{v}</{k}>\n" for k, v in kw.items())


def _prop(pid, label, flags="9", options=(), valuedef="", codedef=""):
    opts = ""
    if options:
        opts = "<OPTIONS>\n" + "".join(
            f"<OPTION>\n{_leafs(OPTIONID=c, LABEL=l, TOOLTIP=t, FLAGS='0')}</OPTION>\n" for c, l, t in options
        ) + "</OPTIONS>\n"
    return (
        "<PROPERTY>\n"
        + _leafs(PRODUCTID="900000", MODELVER="1", PROPERTYID=pid, LABEL=label, DATATYPE="1",
                 TOOLTIP="", PROPFLAGSDEF=flags, VALUEDEF=valuedef, CODEDEF=codedef, SEQUENCE=pid)
        + opts
        + "</PROPERTY>\n"
    )


def _model(props: str, submodels: str = "") -> str:
    return (
        "<PRODUCT>\n<PART>\n" + _leafs(LABEL="Fake product", PARTNUMBER="corepart") + "</PART>\n</PRODUCT>\n"
        "<CHILDREN>\n</CHILDREN>\n"
        f"<SUBMODELS>\n{submodels}</SUBMODELS>\n"
        f"<PROPERTIES>\n{props}</PROPERTIES>\n"
    )


FAKE_PARTS = {
    # sku: (partid, description, manufacturer id)
    "FAKE-SW-24A": ("910001", "Fake 24-port switch A", "99"),
    "FAKE-SW-24B": ("910002", "Fake 24-port PoE switch B", "99"),
    "FAKEAP7-US": ("910003", "Fake AP7 access point for US", "99"),
    "FAKE-PSU-2": ("910004", "Fake 999W AC power supply", "99"),
    "FAKE-SUB-3Y": ("910005", "Fake 3 year subscription", "99"),
    "FAKE-DAC-1M": ("910006", "Fake 1m DAC cable", "99"),
    "FAKE-SW-48Z": ("910007", "Fake 48-port switch with no picker option", "99"),
}


def make_cache(root: Path, *, with_app: bool = True, bundle_id: str = "com.intangi.iris") -> dict[str, Path]:
    root = Path(root)
    app = root / "Applications" / "Iris.app"
    if with_app:
        (app / "Contents").mkdir(parents=True, exist_ok=True)
        with (app / "Contents" / "Info.plist").open("wb") as fh:
            plistlib.dump({"CFBundleIdentifier": bundle_id, "CFBundleShortVersionString": "0.0-fake"}, fh)
    cache = root / "Intangi" / "cache"
    for sub in ("misc", "part", "prod", "deploy", "systems"):
        (cache / sub).mkdir(parents=True, exist_ok=True)

    (cache / "misc" / "manu_9.mod").write_bytes(wrap(
        "<ORGANIZATION>\n" + _leafs(ORGID="99", NAME="Fakevendor Networks") + "</ORGANIZATION>\n"))
    (cache / "misc" / "prodlist_9.mod").write_bytes(wrap(
        "<LISTINGITEM>\n" + _leafs(PARTNUMBER="FAKE-SW-24A", PRODUCTID="900001", MODELVER="1",
                                   LABEL="Fake switch family", TYPELABEL="Switch", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"
        + "<LISTINGITEM>\n" + _leafs(PARTNUMBER="FAKEAP7-US", PRODUCTID="900002", MODELVER="1",
                                     LABEL="Fake AP7", TYPELABEL="Wireless", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"
        + "<LISTINGITEM>\n" + _leafs(PARTNUMBER="FAKE-SW-48Z", PRODUCTID="900001", MODELVER="1",
                                     LABEL="Fake switch family", TYPELABEL="Switch", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"))
    (cache / "misc" / "look_9.mod").write_bytes(wrap(
        "<LOOKUP>\n<LOOKUPID>900077</LOOKUPID>\n<LABEL>Fake Localization</LABEL>\n<FLAGS>0</FLAGS>\n<DATA>\n"
        "<COLUMN>CountryNumb\t99000\t99001\t99002</COLUMN>\n"
        "<COLUMN>Country\t0\tTestland\tUnited States</COLUMN>\n"
        "<COLUMN>c13\t0\tCord, EU, C13\tCord, US, C13</COLUMN>\n"
        "</DATA>\n</LOOKUP>\n"))
    (cache / "part" / "part_1.mod").write_bytes(wrap("".join(
        "<PART>\n" + _leafs(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID=mid) + "</PART>\n"
        for sku, (pid, desc, mid) in FAKE_PARTS.items())))

    switch_props = (
        _prop("913", "Select Model", flags="9013")
        + _prop("905", "Select Model_", flags="9005",
                options=[("901", "FAKE-SW-24A", ""), ("907", "FAKE-SW-24B", "")])
    )
    switch_subs = (
        "<SUBMODEL>\n" + _leafs(PRODUCTID="900001", SUBPRODUCTID="900009", SUBMODELVER="1", INSTANCE="5") + "</SUBMODEL>\n"
        "<SUBMODEL>\n" + _leafs(PRODUCTID="900001", SUBPRODUCTID="900009", SUBMODELVER="1", INSTANCE="6") + "</SUBMODEL>\n"
    )
    (cache / "prod" / "prod900001_1.mod").write_bytes(wrap(_model(switch_props, switch_subs)))
    cord_props = (
        _prop("31", "Power Cord Selection", flags="9101",
              options=[("951", "Cord, EU, C13", ""), ("955", "Cord, US, C13", ""), ("965", "Cord, 15A, US/Canada, C13", "")])
        + _prop("32", "Power Cord Quantity", flags="9102")
        + _prop("34", "Make Power Cords INCLUDED", flags="9104", options=[("971", "TRUE", ""), ("972", "FALSE", "")])
    )
    (cache / "prod" / "prod900009_1.mod").write_bytes(wrap(_model(cord_props)))
    ap_props = (
        _prop("924", "Fake Regulatory Domain / Region:", flags="9204",
              options=[("987", "WW", ""), ("982", "US", ""), ("988", "US Bundle", "")], valuedef="WW", codedef="987")
        + _prop("925", "Select Model", flags="9205", options=[("991", "FAKEAP7", "")])
        + _prop("960", "Quantity Multiplier", flags="9260")
    )
    (cache / "prod" / "prod900002_1.mod").write_bytes(wrap(_model(ap_props)))

    # Protected files: deliberately NOT valid modules. If the tool ever
    # opened them, decoding would fail and the tests would catch it.
    (cache / "deploy" / "user.mod").write_bytes(b"FAKE-ACCOUNT-DO-NOT-READ")
    (cache / "deploy" / "plist900123.mod").write_bytes(b"FAKE-PRICES-DO-NOT-READ")
    (cache / "misc" / "plist900124.mod").write_bytes(b"FAKE-PRICES-DO-NOT-READ")
    (cache / "systems" / "fake-project.bak").write_bytes(b"FAKE-USER-PROJECT-DO-NOT-READ")
    return {"app": app, "cache": cache}


def make_template(path: Path, *, with_equipment: bool = True, with_misc: bool = True) -> Path:
    eq = ""
    if with_equipment:
        eq = (
            "<EQUIPMENT>\n"
            + _leafs(EQUIPMENTID="1", DESIGNID="1", EQUIPSTATUS="0", EQUIPFLAGS="0", EQUIPFLAGS2="9",
                     BV_POSITIONX="1", BV_POSITIONY="1", LABELNUMBER="-1", LAYERCODE="9",
                     INSTALLDATE="2000-01-01:00:00:00", PARTID="910001", PRODUCTID="900001", MODELVERSION="1")
            + "<PROPERTYS>\n<PROPERTY>\n"
            + _leafs(PROPERTYID="9999008", LABEL="Quantity Multiplier", VALUE="1", CODE="", PROPFLAGSCUR="0")
            + "</PROPERTY>\n</PROPERTYS>\n<PORTS>\n</PORTS>\n<EQPARTS>\n</EQPARTS>\n</EQUIPMENT>\n"
        )
    misc = ""
    if with_misc:
        misc = "<MISCPARTS>\n<MISCPART>\n" + _leafs(
            MISCID="1", PARTID="910006", DESIGNID="0", MISCPARTQTY="1", QUANTITY="1", FLAGS="99", LAYERCODE="9"
        ) + "</MISCPART>\n</MISCPARTS>\n"
    payload = (
        "<SYSTEM>\n<DETAIL>\n"
        + _leafs(SYSTEMID="5", SYSGUID="00000000-fake", NAME="Template", DESCRIPTION="old text",
                 LOCATION="Somewhere", COUNTRY="99000", CREATEBY="42", CREATEDATE="x", MODIFYDATE="x",
                 OPENSITES="0,1,1", FLAGS="9")
        + "<PROPERTYS>\n</PROPERTYS>\n<INTEGDATAARRAY>\n</INTEGDATAARRAY>\n"
        "</DETAIL>\n<DESIGNS>\n<DESIGN>\n"
        + _leafs(DESIGNID="1", CUSTOMER="-1", LABEL="Template", COMMENT="old comment", OWNERUSERID="42",
                 PLISTARRAY="", ASOFDATE="x")
        + "<TEAMMEMBERS>\n</TEAMMEMBERS>\n<DISPLAYGROUP>\n" + _leafs(GROUPID="0", LABEL="All")
        + "</DISPLAYGROUP>\n</DESIGN>\n</DESIGNS>\n<USERIMAGES>\n</USERIMAGES>\n<SITES>\n<SITE>\n"
        + _leafs(SITEID="1", DESIGNID="1", SITENAME="Site 1", POSX="777", POSY="888", TYPE="9",
                 ADDRESS0="1 Fake St", CONTACT="Nobody", POSX_="x")
        .replace("<POSX_>x</POSX_>\n", "<POSX>777</POSX>\n")
        + "<DESIGNSET>\n<EQUIPMENTS>\n" + eq + "</EQUIPMENTS>\n" + misc
        + "<WORKSPACES>\n<WORKSPACE>\n" + _leafs(SPACEID="0", LABEL="Main Workspace") + "</WORKSPACE>\n</WORKSPACES>\n"
        "</DESIGNSET>\n</SITE>\n</SITES>\n<PATHS>\n</PATHS>\n"
        "<MATERIALS>\n<MATERIAL>\n" + _leafs(LABEL="Fake material") + "</MATERIAL>\n</MATERIALS>\n"
        "<LAYERS>\n<LAYER>\n" + _leafs(LABEL="Fake layer") + "</LAYER>\n</LAYERS>\n"
        "<DESGRPS>\n</DESGRPS>\n<ACTIVITYLOG>\n</ACTIVITYLOG>\n</SYSTEM>\n"
    )
    Path(path).write_bytes(wrap(payload, org="4242", user="42"))
    return Path(path)


# ---------------------------------------------------------------- price lists
# Every number below is FAKE. Part ids match FAKE_PARTS above.

def _plist(listid: str, label: str, curcode: str, rows: list[tuple[str, str, str]]) -> bytes:
    """rows: (partid, uprice text, extra leaf xml such as a COREPARTID)."""
    body = "<PRICELIST>\n" + _leafs(LISTID=listid, TYPE="2", VENDCUSTID="0", LABEL=label,
                                    FROM="2000-01-01:00:00:00", TO="2000-12-31:23:59:59", CURCODE=curcode) \
        + "</PRICELIST>\n<DETAILS>\n"
    for partid, uprice, extra in rows:
        body += "<DETAIL>\n" + _leafs(LISTID=listid, PARTID=partid, DETAILID="1", UPRICE=uprice) + extra + "</DETAIL>\n"
    body += "</DETAILS>\n<EXCHANGERATES>\n</EXCHANGERATES>\n"
    return wrap(body, org="9")


def _price_index(entries: list[tuple[str, str, str]]) -> bytes:
    """entries: (listid, label, 14-digit stamp), in Iris's NUL-padded record layout."""
    out = b""
    for listid, label, stamp in entries:
        out += (b"e\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08" + f"plist{listid}.mod".encode()
                + b"\x00" * 12 + label.encode() + b"\x00\x00" + stamp.encode() + b"\x00")
    return out


FAKE_PRICE_LIST = "Fake Price List (USD)"
FAKE_CAD_LIST = "Fake Canada List (CAD)"
FAKE_UNDOWNLOADED_LIST = "Fake Offshore List (EUR)"


def add_price_lists(cache: Path) -> None:
    """Two downloaded fake lists and one that Iris names but has not downloaded.

    In Fake Price List (USD):
      FAKE-SW-24A 100.00, FAKE-SW-24B 1234.56, FAKEAP7-US 321.00,
      FAKE-PSU-2 0 (zero), FAKE-SUB-3Y 45.50 but tied to a core part
      (conditional), FAKE-SW-48Z 95.1800000000000068 (float noise).
      FAKE-DAC-1M has no entry.
    """
    deploy = Path(cache) / "deploy"
    deploy.mkdir(parents=True, exist_ok=True)
    (deploy / "plist920001.mod").write_bytes(_plist("920001", FAKE_PRICE_LIST, "840", [
        ("910001", "100", ""),
        ("910002", "1234.56", ""),
        ("910003", "321", ""),
        ("910004", "0", ""),
        ("910005", "45.5", "<COREPARTID>910001</COREPARTID>\n<COREPARTQTY>2</COREPARTQTY>\n"),
        ("910007", "95.1800000000000068", ""),
    ]))
    (deploy / "plist920002.mod").write_bytes(_plist("920002", FAKE_CAD_LIST, "124", [("910002", "1500.25", "")]))
    (deploy / "price_9_20001231120000.idx").write_bytes(_price_index([
        ("920001", FAKE_PRICE_LIST, "20001201101500"),
        # Iris cuts long names in this index; the plist file carries the full name.
        ("920002", FAKE_CAD_LIST[:-1], "20001202101500"),
        ("920003", FAKE_UNDOWNLOADED_LIST, "20001203101500"),
    ]))
    (deploy / "deploy.mod").write_bytes(b"FAKE-DEPLOY-DO-NOT-READ")


# ---------------------------------------------------------------- SRX firewalls
# Fake SRX-style products. Ids start with 9 and every option code is invented.
# The layout mirrors what the real catalog does: the SRX hardware is the
# configurable product, its "Pre-Configured Bundles" picker lists options
# without the "B-" prefix, and the orderable part adds "B-". The power-cord
# sub-model is referenced by PRODID.

SRX_PARTS = {
    "SRX1600-AC": ("920001", "Fake SRX1600 firewall, AC power", "99"),
    "B-SRX1600-AC-EPRO3": ("920002", "Fake 3 year bundle with SRX1600-AC hardware", "99"),
    "SRX4300-AC": ("920003", "Fake SRX4300 firewall, AC power", "99"),
    "B-SRX4300-AC-DCTP5": ("920004", "Fake 5 year bundle with SRX4300-AC hardware", "99"),
    "B-SRX1600-AC-NOPE9": ("920005", "Fake SRX bundle that no picker lists", "99"),
    "SRX1500-SYS-JB-AC": ("920006", "Fake SRX1500 system listed only as a part", "99"),
}


def add_srx(cache: Path) -> None:
    cache = Path(cache)
    listing = "".join(
        "<LISTINGITEM>\n" + _leafs(PARTNUMBER=sku, PRODUCTID=pid, MODELVER="1",
                                   LABEL=label, TYPELABEL="Firewall", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"
        for sku, pid, label in (
            ("SRX1600-AC", "900201", "Fake SRX1600 Firewall"),
            ("SRX4300-AC", "900202", "Fake SRX4300 Firewall"),
        )
    )
    (cache / "misc" / "prodlist_8.mod").write_bytes(wrap(listing))
    with (cache / "part" / "part_2.mod").open("wb") as fh:
        fh.write(wrap("".join(
            "<PART>\n" + _leafs(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID=mid) + "</PART>\n"
            for sku, (pid, desc, mid) in SRX_PARTS.items())))

    def firewall(hw, bundles):
        props = (
            _prop("941", "Select Model", flags="9041", options=[("981", hw, "")])
            + _prop("942", "Pre-Configured Bundles", flags="9042",
                    options=[(str(985 + i), b, "") for i, b in enumerate(bundles)])
        )
        subs = "<SUBMODEL>\n" + _leafs(PRODID="900209", MODELVER="1", INSTANCE="2") + "</SUBMODEL>\n"
        return _model(props, subs)

    (cache / "prod" / "prod900201_1.mod").write_bytes(wrap(firewall(
        "SRX1600-AC", ["SRX1600-AC-EPRO1", "SRX1600-AC-EPRO3"])))
    (cache / "prod" / "prod900202_1.mod").write_bytes(wrap(firewall(
        "SRX4300-AC", ["SRX4300-AC-DCTP5"])))
    cord_props = (
        _prop("31", "Power Cord Selection", flags="9101",
              options=[("951", "Cord, EU, C13", ""), ("955", "Cord, US, C13", "")])
        + _prop("32", "Power Cord Quantity", flags="9102")
        + _prop("34", "Make Power Cords INCLUDED", flags="9104", options=[("971", "TRUE", ""), ("972", "FALSE", "")])
    )
    (cache / "prod" / "prod900209_1.mod").write_bytes(wrap(_model(cord_props)))


def add_srx_prices(cache: Path) -> None:
    """Fake list Fake SRX List (USD): B-SRX1600-AC-EPRO3 at 12345, SRX1600-AC at 40000."""
    deploy = Path(cache) / "deploy"
    deploy.mkdir(parents=True, exist_ok=True)
    (deploy / "plist920009.mod").write_bytes(_plist("920009", "Fake SRX List (USD)", "840", [
        ("920002", "12345", ""),
        ("920001", "40000", ""),
    ]))
    (deploy / "price_108_20001231120000.idx").write_bytes(_price_index([
        ("920009", "Fake SRX List (USD)", "20001205101500"),
    ]))


def _rewrite_body(path: Path, edit) -> None:
    from irisbom.modfile import read_price_mod
    _, body = read_price_mod(path)
    raw = path.read_bytes()
    start = next(i for i in range(len(raw) - 1) if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA, 0x9D))
    end = raw.rfind(b"</INTANGI_FILE_EX>")
    path.write_bytes(raw[:start] + zlib.compress(edit(body).encode(), 6) + raw[end:])


def add_unrelated_unit_mismatch_row(cache: Path) -> None:
    """Give the fake USD list a unit, and add FAKE-MISC-9, a made-up part that no test BOM uses,
    priced per a different unit (99 instead of the list's 4). Also adds it to the fake part catalog."""
    cache = Path(cache)
    part = cache / "part" / "part_1.mod"
    raw = part.read_bytes()
    start = next(i for i in range(len(raw) - 1) if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA, 0x9D))
    end = raw.rfind(b"</INTANGI_FILE_EX>")
    body = zlib.decompress(raw[start:end]).decode()
    body += "<PART>\n" + _leafs(PARTID="910099", PARTNUMBER="FAKE-MISC-9", DESCRIPTION="Fake unrelated part",
                             MANUFACTURERID="99") + "</PART>\n"
    part.write_bytes(raw[:start] + zlib.compress(body.encode(), 6) + raw[end:])

    def edit(body: str) -> str:
        body = body.replace("</PRICELIST>", "<UOFM>4</UOFM>\n</PRICELIST>", 1)
        row = ("<DETAIL>\n" + _leafs(LISTID="920001", PARTID="910099", DETAILID="1", UPRICE="7.25", UOFM="99")
               + "</DETAIL>\n")
        return body.replace("</DETAILS>", row + "</DETAILS>", 1)

    _rewrite_body(cache / "deploy" / "plist920001.mod", edit)


# ---------------------------------------------------------------- US cord rules
# Fake EX4400-style family. The layout mirrors the real catalog's structure
# (SUBMODID/PRODID cord sub-models, filter tags on the model options, rules
# that set the power supply from the model and the cord slot from a cable
# variable, and a country lookup for the cable variables), but every id,
# code, and part number is invented and starts with 9.

CORD_FAMILY_ID = "900301"
CORD_SUB_ID = "900309"
CORD_LOOKUP_ID = "900377"

# label: (option id, filters)
CORD_MODELS = {
    "FAKE-EX-48T": ("11", 8 | 2 | 64 | 1024),        # 48p, non-PoE, FB, AC -> 550W -> C13
    "FAKE-EX-48MP": ("28", 8 | 1 | 64 | 128 | 1024),  # 48p, PoE, FB, AC -> 1600W -> C15
    "FAKE-EX-48XP": ("54", 8 | 1 | 64 | 1024 | 16777216),  # two power-supply rules match
    "FAKE-EX-48T-DC": ("22", 8 | 2 | 64 | 2048),     # DC supply: no AC cord rule
}
CORD_PARTS = {
    "FAKE-EX-48T": ("910301", "Fake 48-port switch"),
    "FAKE-EX-48MP": ("910302", "Fake 48-port multigigabit PoE switch"),
    "FAKE-EX-48XP": ("910303", "Fake 48-port PoE switch with 2000W supply"),
    "FAKE-EX-48T-DC": ("910304", "Fake 48-port DC switch"),
    "FAKE-SFPP-10G-SR": ("910305", "Fake 10G SR SFP+ transceiver"),
    "FAKE-QSFP-100G-SR4": ("910306", "Fake 100G SR4 QSFP28 transceiver"),
    "FAKE-100G-DAC-1M": ("910307", "Fake 100G DAC cable, 1m"),
    "FAKEAP9-WW": ("910308", "Fake AP9 access point, worldwide domain only"),
}

# (option id, label) of the fake shared cord picker.
CORD_OPTIONS = [
    ("1", "No selection at this time (no changes in BOM)"),
    ("2", "Straight Power Cords"),
    ("5", "Pwr Cord, US, C13"),
    ("6", "Pwr Cord, Australia, C13"),
    ("9", "Pwr Cord, Europe, C13"),
    ("146", "Pwr Cord, 10A/250V, 2.5m, US/Canada C15 HighTemp"),
    ("137", "Pwr Cord, 10A/250V, 2.5m, Europe C15 HighTemp"),
    ("195", "Pwr Cord, 16A/250V, 2.5m, Japan/US, C19 @70-80mm"),
    ("262", "Pwr Cord, 15A/250V, 2.5m, US, C14 to C19 jumper"),
    ("164", "Pwr Cord, North America, 250V 30A, 4.5m"),
]


def _prop_filters(pid, label, options, valuedef="", codedef=""):
    """options: (option id, label, filters)."""
    opts = "<OPTIONS>\n" + "".join(
        "<OPTION>\n" + _leafs(OPTIONID=c, LABEL=l, TOOLTIP="", FILTERS=f, FLAGS="0") + "</OPTION>\n"
        for c, l, f in options
    ) + "</OPTIONS>\n" if options else ""
    return (
        "<PROPERTY>\n"
        + _leafs(PRODUCTID="900301", MODELVER="1", PROPERTYID=pid, LABEL=label, DATATYPE="1",
                 TOOLTIP="", PROPFLAGSDEF="0", VALUEDEF=valuedef, CODEDEF=codedef, SEQUENCE=pid)
        + opts + "</PROPERTY>\n"
    )


def _rule(cond, effect):
    return "<INTERPROP>\n" + _leafs(RULEID="1", CONDITION=cond, EFFECT=effect) + "</INTERPROP>\n"


def add_cord_rules(cache: Path) -> None:
    cache = Path(cache)
    with (cache / "part" / "part_3.mod").open("wb") as fh:
        fh.write(wrap("".join(
            "<PART>\n" + _leafs(PARTID=pid, PARTNUMBER=sku, DESCRIPTION=desc, MANUFACTURERID="99") + "</PART>\n"
            for sku, (pid, desc) in CORD_PARTS.items())))
    listing = "".join(
        "<LISTINGITEM>\n" + _leafs(PARTNUMBER=sku, PRODUCTID=CORD_FAMILY_ID, MODELVER="1",
                                   LABEL="Fake EX family", TYPELABEL="Switch", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"
        for sku in CORD_MODELS
    ) + (
        "<LISTINGITEM>\n" + _leafs(PARTNUMBER="FAKEAP9-WW", PRODUCTID="900302", MODELVER="1",
                                   LABEL="Fake AP9", TYPELABEL="Wireless", MANUNAME="Fakevendor Networks")
        + "</LISTINGITEM>\n"
    )
    with (cache / "misc" / "prodlist_3.mod").open("wb") as fh:
        fh.write(wrap(listing))

    props = (
        _prop_filters("5", "Select Model_", [(c, l, f) for l, (c, f) in CORD_MODELS.items()])
        + _prop_filters("21", "Power Supply in Slot 0", [
            ("1", "550W AC Power Supply, Front-to-Back airflow", ""),
            ("2", "550W DC Power Supply, Front-to-Back airflow", ""),
            ("6", "1600W AC Power Supply, Front-to-Back airflow", ""),
            ("8", "2000W AC Power Supply, Front-to-Back airflow", ""),
        ])
        + _prop_filters("29", "Power Supply in Slot 1", [
            ("8", "None", ""),
            ("1", "550W AC Power Supply, Front-to-Back airflow", ""),
            ("6", "1600W AC Power Supply, Front-to-Back airflow", ""),
        ], valuedef="None", codedef="8")
        + _prop_filters("132", "c13 cable", [])
        + _prop_filters("133", "c15 cable", [])
        + _prop_filters("134", "Unlock PS0 Cord Selection", [("1", "TRUE", ""), ("2", "FALSE", "")],
                        valuedef="FALSE", codedef="2")
        + _prop_filters("135", "Unlock PS1 Cord Selection", [("1", "TRUE", ""), ("2", "FALSE", "")],
                        valuedef="FALSE", codedef="2")
    )
    subs = "".join(
        "<SUBMODEL>\n" + _leafs(SUBMODID=inst, PRODID=CORD_SUB_ID, VERSION="0") + "</SUBMODEL>\n"
        for inst in ("1", "3")
    )
    env = (
        "<ENVIRONMENT>\n"
        + _leafs(RULEID="1", CONDITION="$TRUE$",
                 EFFECT=f"($PROP132$=$LOOK({CORD_LOOKUP_ID}|\x1eSYSTEM.CNTRY\x1e|2)UP$)"
                        f"$AND$($PROP133$=$LOOK({CORD_LOOKUP_ID}|\x1eSYSTEM.CNTRY\x1e|3)UP$)")
        + "</ENVIRONMENT>\n"
    )
    rules = "".join([
        _rule("($PROP5$&$FILTAG8$)$AND$($PROP5$&$FILTAG2$)$AND$($PROP5$&$FILTAG64$)$AND$($PROP5$&$FILTAG1024$)",
              "($PROP21$=$OPT1$$LOCK$)"),
        _rule("($PROP5$&$FILTAG8$)$AND$($PROP5$&$FILTAG1$)$AND$($PROP5$&$FILTAG1024$)", "($PROP21$=$OPT6$$LOCK$)"),
        _rule("($PROP5$&$FILTAG16777216$)", "($PROP21$=$OPT8$$LOCK$)"),
        _rule("($PROP5$&$FILTAG2048$)", "($PROP21$=$OPT2$$LOCK$)"),
        _rule("($PROP21$=$OPT1$)$AND$($PROP134$=$OPT2$)", "($PROP65567$=$PROP132$)"),
        _rule("($PROP21$=$OPT6$)$OR$($PROP21$=$OPT8$)$AND$($PROP134$=$OPT2$)", "($PROP65567$=$PROP133$)"),
        _rule("($PROP29$=$OPT1$)$AND$($PROP135$=$OPT2$)", "($PROP196639$=$PROP132$)"),
        _rule("($PROP29$=$OPT6$)$AND$($PROP135$=$OPT2$)", "($PROP196639$=$PROP133$)"),
    ])
    body = (
        _model(props, subs)
        + "<RULES>\n<ENVIRONMENTRULES>\n" + env + "</ENVIRONMENTRULES>\n"
        + "<INTERPROPRULES>\n" + rules + "</INTERPROPRULES>\n</RULES>\n"
    )
    (cache / "prod" / f"prod{CORD_FAMILY_ID}_1.mod").write_bytes(wrap(body))
    cord_props = _prop_filters("31", "Power Cord Selection", [(c, l, "") for c, l in CORD_OPTIONS],
                               valuedef="No selection at this time (no changes in BOM)", codedef="1")
    (cache / "prod" / f"prod{CORD_SUB_ID}_1.mod").write_bytes(wrap(_model(cord_props)))
    ap_props = _prop(
        "924", "Fake Regulatory Domain / Region:", flags="9204",
        options=[("987", "WW", ""), ("989", "EU", "")], valuedef="WW", codedef="987",
    )
    (cache / "prod" / "prod900302_1.mod").write_bytes(wrap(_model(ap_props)))
    (cache / "misc" / "look_3.mod").write_bytes(wrap(
        f"<LOOKUP>\n<LOOKUPID>{CORD_LOOKUP_ID}</LOOKUPID>\n<LABEL>Fake Power Cables Localization</LABEL>\n"
        "<FLAGS>0</FLAGS>\n<DATA>\n"
        "<COLUMN>CountryNumb\t99001\t99002</COLUMN>\n"
        "<COLUMN>Country\tTestland\tUnited States</COLUMN>\n"
        "<COLUMN>c13\tPwr Cord, Europe, C13\tPwr Cord, US, C13</COLUMN>\n"
        "<COLUMN>c15\tPwr Cord, 10A/250V, 2.5m, Europe C15 HighTemp\tPwr Cord, 10A/250V, 2.5m, US/Canada C15 HighTemp</COLUMN>\n"
        "</DATA>\n</LOOKUP>\n"
    ))


FULL_PRICE_LIST = "Fake Full Price List (USD)"


def add_full_price_list(cache: Path) -> None:
    """A downloaded fake list that prices every part in the fake cache at 10."""
    from irisbom import modfile
    cache = Path(cache)
    ids = []
    for path in sorted((cache / "part").glob("part_*.mod")):
        _, body = modfile.read_mod(path)
        ids += re.findall(r"<PARTID>([^<]*)</PARTID>", body)
    deploy = cache / "deploy"
    deploy.mkdir(parents=True, exist_ok=True)
    (deploy / "plist920008.mod").write_bytes(_plist(
        "920008", FULL_PRICE_LIST, "840", [(pid, "10", "") for pid in sorted(set(ids) | {str(n) for n in range(900000, 999999)})]))
    idx = deploy / "price_9_20001231120000.idx"
    entry = _price_index([("920008", FULL_PRICE_LIST, "20001204101500")])
    idx.write_bytes(idx.read_bytes() + entry if idx.exists() else entry)
