"""The demo batch's content plan: 50 invoices with their quirks pinned.

Everything here is invented. The *shapes* deliberately mirror the fixtures the
real corpus forces (spec §3.4): a credit memo, subset billing, split groups,
scans, a wordmark-only vendor, a trailing-dot pair, a suffix collision,
duplicate rows, and exactly two genuine discrepancies for the review queue.

The ledger (rows) and the PDF (lines) are built from one object, so they agree
by construction — except where a quirk says otherwise.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .roster import LINE_ITEMS, VENDOR_BY_CODE, Vendor

# `Invoice` has a field literally named `date`, which shadows the `date` type
# inside the class body — annotations there would resolve to the field, not the
# type. Annotate with this alias instead; construct values with `date(...)`.
Date = date

RNG = random.Random(20260818)

# Sales tax by state — applied only to invoices flagged taxable (materials).
TAX_RATE: dict[str, Decimal] = {
    "AZ": Decimal("0.086"), "NV": Decimal("0.08375"), "UT": Decimal("0.0725"),
    "CA": Decimal("0.0775"), "CO": Decimal("0.08"), "TX": Decimal("0.0825"),
    "IL": Decimal("0.1025"), "OR": Decimal("0"),
}


def money(x: object) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


@dataclass
class Line:
    """One printed line item on the PDF."""

    desc: str
    qty: Decimal
    rate: Decimal
    amount: Decimal
    detail: str = ""
    property_token: str | None = None  # printed on multi-property statements


@dataclass
class Row:
    """One ledger row (spec: identity is (workbook, physical row index))."""

    property: str
    amount: Decimal
    account: str
    memo: str


@dataclass
class Invoice:
    entity: str
    vendor: Vendor
    invoice_no: str  # ledger raw `Invoice #` — the pairing key
    date: Date  # ledger `Invoice Date`
    rows: list[Row]
    lines: list[Line]
    site: str  # job address / property printed on the PDF
    tax: Decimal = Decimal("0.00")
    printed_no: str | None = None  # PDF prints this instead of invoice_no
    printed_date: Date | None = None  # PDF prints this instead of date
    printed_total: Decimal | None = None  # overrides sum(lines)+tax
    route: str = "digital"  # digital | scan
    pages: int = 1
    po: str = ""
    workbook: str = "primary"  # primary | supplement
    month_only: bool = False  # print "August 2026" (no day)
    note: str = ""  # what this fixture demonstrates

    @property
    def subtotal(self) -> Decimal:
        return money(sum((line.amount for line in self.lines), Decimal("0")))

    @property
    def total(self) -> Decimal:
        """The grand total the PDF prints."""
        if self.printed_total is not None:
            return self.printed_total
        return money(self.subtotal + self.tax)

    @property
    def ledger_total(self) -> Decimal:
        """Σ of the ledger rows — what the pipeline reconciles against."""
        return money(sum((r.amount for r in self.rows), Decimal("0")))

    @property
    def shown_no(self) -> str:
        return self.printed_no if self.printed_no is not None else self.invoice_no

    @property
    def shown_date(self) -> Date:
        return self.printed_date if self.printed_date is not None else self.date

    def filename(self) -> str:
        """`{property}{VendorCamel}{invoice_no}.pdf` — the id must survive as a suffix."""
        camel = "".join(w for w in self.vendor.name.title() if w.isalnum())[:18]
        return f"{self.rows[0].property}{camel}{self.invoice_no}.pdf"


def _memo(desc: str) -> str:
    return desc[0].lower() + desc[1:]


def _pick(trade: str, n: int) -> list[Line]:
    """n distinct catalogue items for a trade, qty 1, priced as listed."""
    items = RNG.sample(LINE_ITEMS[trade], min(n, len(LINE_ITEMS[trade])))
    return [
        Line(desc=d, qty=Decimal("1.00"), rate=money(p), amount=money(p))
        for d, p in items
    ]


def _inv(
    entity: str,
    code: str,
    no: str,
    prop: str,
    site: str,
    day: int,
    n_lines: int = 2,
    taxable: bool = False,
    state: str = "AZ",
    **kw: object,
) -> Invoice:
    """Ordinary single-row invoice: ledger row == printed grand total."""
    v = VENDOR_BY_CODE[code]
    lines = _pick(v.trade, n_lines)
    sub = money(sum((line.amount for line in lines), Decimal("0")))
    tax = money(sub * TAX_RATE[state]) if taxable else Decimal("0.00")
    total = money(sub + tax)
    inv = Invoice(
        entity=entity,
        vendor=v,
        invoice_no=no,
        date=date(2026, 8, day) if day > 0 else date(2026, 7, -day),
        rows=[Row(prop, total, v.account, _memo(lines[0].desc))],
        lines=lines,
        site=site,
        tax=tax,
        po=f"{RNG.randint(10000, 99999)}",
        **kw,  # type: ignore[arg-type]
    )
    return inv


def build_invoices() -> list[Invoice]:
    """The 50-invoice plan, folder by folder."""
    inv: list[Invoice] = []

    # ================= NOR — Northwind Retail Group (12) =================
    inv.append(_inv("NOR", "sie001", "118472", "norazphx", "Northwind Central", 4, 2))
    inv.append(_inv("NOR", "cop002", "31844", "noraztem", "Northwind Riverside", 5, 1))
    inv.append(_inv("NOR", "des010", "0072194-NV", "norazmes", "Northwind Superstition", 6, 2,
                    taxable=True, state="AZ"))
    inv.append(_inv("NOR", "cob024", "771043", "norazphx", "Northwind Central", 7, 1,
                    taxable=True, state="AZ"))
    inv.append(_inv("NOR", "wil025", "62190", "noraztem", "Northwind Riverside", 10, 2))
    inv.append(_inv("NOR", "cac008", "0048217", "norazmes", "Northwind Superstition", 11, 1,
                    note="vendor soft-flag: ledger holds the legal entity, PDF prints the trade name"))
    inv.append(_inv("NOR", "tra017", "9142", "norcasac", "Northwind Arden", 12, 1,
                    taxable=True, state="CA"))
    inv.append(_inv("NOR", "jun031", "417392", "norazphx", "Northwind Central", 13, 2,
                    note="suffix collision: this stem also ends in `92` — longest match must win"))
    inv.append(_inv("NOR", "cle030", "92", "norazphx", "Northwind Central", 13, 1,
                    route="scan",
                    note="suffix collision partner (short id `92`) + scanned route"))
    inv.append(_inv("NOR", "mer020", "2600881", "norcasac", "Northwind Arden", 14, 1,
                    taxable=True, state="CA"))

    # Month-only date: the PDF prints "August 2026" — month-level match, capped confidence.
    cas = _inv("NOR", "cas012", "88213", "norcasac", "Northwind Arden", 1, 1)
    cas.month_only = True
    cas.date = date(2026, 8, 1)
    cas.note = "month-only printed date (`August 2026`) — month-level match, capped confidence"
    inv.append(cas)

    # A 13-month-old invoice is legitimate — no freshness check may fire.
    old = _inv("NOR", "pon021", "14872", "norazmes", "Northwind Superstition", 3, 1)
    old.date = date(2025, 7, 9)
    old.printed_date = date(2025, 7, 9)
    old.note = "13-month-old invoice date — legitimate, must not be flagged as stale"
    inv.append(old)

    # ================= CST — Coastline Property Holdings (11) =================
    inv.append(_inv("CST", "sum005", "1042318", "cstnvlas", "Coastline Rainbow", 4, 2,
                    note="decoy-rich: PO No / Reference No / licence number on the same page"))
    inv.append(_inv("CST", "des010", "0072210-NV", "cstnvhen", "Coastline Sunset", 5, 1,
                    taxable=True, state="NV"))
    inv.append(_inv("CST", "har016", "HW448120", "cstcalgb", "Coastline Willow", 6, 2))
    inv.append(_inv("CST", "lak022", "30518", "cstcalgb", "Coastline Willow", 7, 1,
                    taxable=True, state="CA"))
    inv.append(_inv("CST", "jun031", "417408", "cstnvlas", "Coastline Rainbow", 10, 1))
    inv.append(_inv("CST", "loc013", "2QTR 26 077", "cstnvhen", "Coastline Sunset", 11, 2,
                    note="invoice id with internal spaces — suffix match on the raw string"))
    inv.append(_inv("CST", "cop002", "31902", "cstnvlas", "Coastline Rainbow", 12, 1))

    # Bank-routing decoy: a legitimate 9-digit invoice id alongside a wire block.
    bea = _inv("CST", "bea026", "500007311", "cstnvlas", "Coastline Rainbow", 13, 2)
    bea.note = "9-digit invoice id + printed wire block — routing/account decoys must not win"
    inv.append(bea)

    # Future-dated invoice — also legitimate.
    fut = _inv("CST", "sil018", "73102", "cstnvhen", "Coastline Sunset", 17, 1)
    fut.date = date(2026, 9, 2)
    fut.printed_date = date(2026, 9, 2)
    fut.note = "future-dated invoice — legitimate, no freshness warning"
    inv.append(fut)

    # ---- REVIEW CASE 1 of 2: genuine date mismatch ----
    dm = _inv("CST", "sil018", "73155", "cstnvlas", "Coastline Rainbow", 5, 1)
    dm.printed_date = date(2026, 8, 3)  # ledger says the 5th; the PDF prints the 3rd
    dm.note = "REVIEW: printed invoice date 8/3/2026 vs ledger 2026-08-05 — genuine mismatch"
    inv.append(dm)

    # Scanned split: two rows, both portions and the total printed.
    asp = _inv("CST", "asp015", "47318", "cstcalgb", "Coastline Willow", 14, 2)
    asp.route = "scan"
    asp.rows = [
        Row("cstcalgb", asp.lines[0].amount, asp.vendor.account, _memo(asp.lines[0].desc)),
        Row("cstcalgb", money(asp.total - asp.lines[0].amount), asp.vendor.account,
            _memo(asp.lines[1].desc)),
    ]
    asp.note = "scanned (image-only) split group — OCR must locate both portions and the total"
    inv.append(asp)

    # ================= VER — Verdant Communities (10) =================
    inv.append(_inv("VER", "pin011", "2600714823", "verutslc", "Verdant Downtown", 4, 1,
                    note="long numeric invoice id"))
    # `cover_sheet` puts a windowed-envelope mailing page first and the invoice on
    # page 2 — so pages MUST be 2, or the batch ships an invoice with no number,
    # date or total on it at all.
    inv.append(_inv("VER", "foo023", "FA-22841", "verutdra", "Verdant Pioneer", 5, 1,
                    taxable=True, state="UT", pages=2,
                    note="mailing cover page first — page 1 carries no field values, "
                         "every value lives on page 2"))
    inv.append(_inv("VER", "sie001", "118510", "verutsan", "Verdant Sandy", 6, 2))
    inv.append(_inv("VER", "tim027", "8837", "verutslc", "Verdant Downtown", 7, 2,
                    taxable=True, state="UT"))
    inv.append(_inv("VER", "cop002", "31955", "verutdra", "Verdant Pioneer", 11, 1))
    inv.append(_inv("VER", "gra014", "55921", "verutsan", "Verdant Sandy", 12, 1, route="scan",
                    note="scanned (image-only) route"))
    # A public-agency form: its own page prints `Conveyance Nbr` and `Inspect Date`
    # right beside the real id and date — both are anti-labels that must lose.
    inv.append(_inv("VER", "mar032", "E 4471902 MC", "verutslc", "Verdant Downtown", 6, 1,
                    note="government inspection form with a detachable remittance stub; "
                         "id has internal spaces; Conveyance Nbr / Inspect Date decoys"))

    # The trailing-dot pair: two DISTINCT invoices whose ledger ids differ only by a
    # trailing dot; both PDFs print the same number. Pairing must be exact-first.
    d1 = _inv("VER", "vis009", "26-4471", "verutdra", "Verdant Pioneer", 10, 1)
    d1.printed_no = "26-4471"
    d1.note = "trailing-dot pair (1 of 2): ledger `26-4471` — amounts distinguish the pair"
    inv.append(d1)
    d2 = _inv("VER", "vis009", "26-4471.", "verutdra", "Verdant Pioneer", 10, 2)
    d2.printed_no = "26-4471"  # both print the same id — only the ledger dot differs
    d2.note = "trailing-dot pair (2 of 2): ledger `26-4471.` — pre-normalising ids breaks this"
    inv.append(d2)

    # ---- REVIEW CASE 2 of 2: genuine amount mismatch (digit transposition) ----
    am = _inv("VER", "nor019", "61204", "verutsan", "Verdant Sandy", 13, 1)
    am.rows = [Row("verutsan", money("1024.00"), am.vendor.account, _memo(am.lines[0].desc))]
    am.lines = [Line("Overhead door spring replacement", Decimal("1.00"),
                     money("1240.00"), money("1240.00"))]
    am.tax = Decimal("0.00")
    am.note = "REVIEW: ledger 1,024.00 vs printed 1,240.00 — transposed keying, genuine mismatch"
    inv.append(am)

    # Split group across two properties, both portions printed.
    blu = _inv("VER", "blu006", "BME-40318", "verutslc", "Verdant Downtown", 14, 2)
    blu.rows = [
        Row("verutslc", blu.lines[0].amount, blu.vendor.account, "monthly PM car 1"),
        Row("verutdra", money(blu.total - blu.lines[0].amount), blu.vendor.account,
            "monthly PM car 2"),
    ]
    blu.note = "split group over two properties — group Σ, not per-row, is the authority"
    inv.append(blu)

    # ================= MPL — Maplewood Estates (9) =================
    inv.append(_inv("MPL", "asp015", "47402", "mplcobou", "Maplewood Pearl", 4, 2))
    inv.append(_inv("MPL", "sto028", "44120", "mplcoden", "Maplewood Arapahoe", 5, 1,
                    taxable=True, state="CO"))
    inv.append(_inv("MPL", "tra017", "9188", "mpltxaus", "Maplewood Congress", 6, 1,
                    taxable=True, state="TX"))
    inv.append(_inv("MPL", "har016", "HW448355", "mplcoden", "Maplewood Arapahoe", 7, 1))
    inv.append(_inv("MPL", "bea026", "500007402", "mplcobou", "Maplewood Pearl", 11, 1))
    inv.append(_inv("MPL", "cac008", "0048390", "mpltxaus", "Maplewood Congress", 12, 1))
    inv.append(_inv("MPL", "sto028", "44201", "mplcoden", "Maplewood Arapahoe", 13, 2,
                    taxable=True, state="CO"))

    # Wordmark-logo-only vendor: the vendor name is a raster image, absent from the
    # text layer, so OCR must read it off the logo. Also the multi-page case.
    iro = _inv("MPL", "iro003", "INV-IW20714", "mplcobou", "Maplewood Pearl", 10, 4)
    iro.pages = 2
    iro.note = "wordmark-only vendor (name is a raster logo, not text) + 2-page invoice"
    inv.append(iro)

    # Duplicate rows: same invoice, account and property, 6 identical rows. Identity
    # is the physical row index — never the content tuple.
    rid = _inv("MPL", "rid029", "100402551730", "mplcoden", "Maplewood Arapahoe", 14, 1)
    rid.lines = [Line("Weekly uniform rental and laundering", Decimal("6.00"),
                      money("285.00"), money("1710.00"))]
    rid.tax = Decimal("0.00")
    rid.rows = [Row("mplcoden", money("285.00"), rid.vendor.account, "weekly uniform rental")
                for _ in range(6)]
    rid.note = "6 duplicate-content rows in one group — physical-row-index identity"
    inv.append(rid)

    # ================= KWD — Kingswood Partners (8) =================
    inv.append(_inv("KWD", "lak022", "30604", "kwdilchi", "Kingswood Clybourn", 4, 1,
                    taxable=True, state="IL"))
    inv.append(_inv("KWD", "rid029", "100402551844", "kwdtxdal", "Kingswood Maple", 5, 1))
    inv.append(_inv("KWD", "loc013", "2QTR 26 084", "kwdtxdal", "Kingswood Maple", 6, 1))
    inv.append(_inv("KWD", "pin011", "2600715044", "kwdilchi", "Kingswood Clybourn", 7, 1))
    inv.append(_inv("KWD", "cle030", "104", "kwdtxdal", "Kingswood Maple", 11, 1, route="scan",
                    note="scanned (image-only) route"))

    # Subset-shaped multi-property statement: 12 lines printed, the folder
    # pays 5. The assigned total (7,140.00) confidently differs from the
    # group sum, so this is a verified mismatch (ADR 0018/0019), with the
    # pays-N-of-M reconciliation riding along as the explanation.
    sub_props = ["kwdtxdal", "kwdilchi"]
    sub_lines: list[Line] = []
    all_sites = [
        ("kwdtxdal", "Kingswood Maple"), ("kwdilchi", "Kingswood Clybourn"),
        ("mplcoden", "Maplewood Arapahoe"), ("mplcobou", "Maplewood Pearl"),
        ("mpltxaus", "Maplewood Congress"), ("norazphx", "Northwind Central"),
        ("noraztem", "Northwind Riverside"), ("norazmes", "Northwind Superstition"),
        ("norcasac", "Northwind Arden"), ("cstnvlas", "Coastline Rainbow"),
        ("cstnvhen", "Coastline Sunset"), ("cstcalgb", "Coastline Willow"),
    ]
    for token, site in all_sites:
        sub_lines.append(Line("Monthly management fee", Decimal("1.00"), money("595.00"),
                              money("595.00"), detail=site, property_token=token))
    red = Invoice(
        entity="KWD", vendor=VENDOR_BY_CODE["red007"], invoice_no="210455",
        date=date(2026, 8, 1),
        rows=[Row(t, money("595.00"), VENDOR_BY_CODE["red007"].account, f"monthly management fee - {s}")
              for t, s in all_sites if t.startswith(("kwd", "mpl"))],
        lines=sub_lines, site="Portfolio - August 2026", pages=2,
        note="subset shape: 12 lines printed, this folder pays 5 — a verified "
             "amount mismatch (printed total 7,140.00 != group sum 2,975.00) with "
             "'pays 5 of 12 lines' as the explanation (ADR 0018/0019)",
    )
    inv.append(red)

    # Credit memo: a negative group with its own PDF.
    cm = Invoice(
        entity="KWD", vendor=VENDOR_BY_CODE["red007"], invoice_no="210488",
        date=date(2026, 8, 12),
        rows=[Row("kwdtxdal", money("-3462.50"), VENDOR_BY_CODE["red007"].account,
                  "credit - overbilled common area repair")],
        lines=[Line("Credit - common area repair coordination, over-billed May-July",
                    Decimal("1.00"), money("-3462.50"), money("-3462.50"))],
        site="Kingswood Maple",
        note="credit memo: negative total, parenthesised print — no sign-related false mismatch",
    )
    inv.append(cm)

    # Supplemental workbook: these rows live in `(2).xlsx`; the folder ledger is the
    # UNION of both workbooks, so without the supplement these PDFs look orphaned.
    for no, prop, site, day, code in (
        ("118604", "kwdtxdal", "Kingswood Maple", 13, "sie001"),
        ("62255", "kwdilchi", "Kingswood Clybourn", 14, "wil025"),
    ):
        s = _inv("KWD", code, no, prop, site, day, 1)
        s.workbook = "supplement"
        s.note = "row lives in the supplemental (2).xlsx — folder ledger = union of workbooks"
        inv.append(s)

    return inv


if __name__ == "__main__":  # quick sanity dump
    plan = build_invoices()
    print(f"{len(plan)} invoices, {sum(len(i.rows) for i in plan)} rows")
    for i in plan:
        flag = "" if i.ledger_total == i.total else f"  <-- ledger {i.ledger_total} vs printed {i.total}"
        print(f"  {i.entity} {i.invoice_no:<14} {i.vendor.code} {i.total:>10}{flag}")
