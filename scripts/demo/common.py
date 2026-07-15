"""Shared helpers for the invoice layouts: formatting, logos, and common blocks.

Label choices here are not free — they must be ones the pipeline's gazetteer
actually recognises (`invoice_recon.gazetteer`):

* date      positive `Invoice Date` / `Billed date` / `Issued`, bare `Date`
            (anything ending in " date" takes the bare-label path, so
            `Transaction Date` works); anti `Due Date` / `Service Date` /
            `Completed Date` / `Inspect Date`
* invoice # positive `Invoice #` / `Invoice Number` / `Invoice Nbr` /
            `Invoice No` / `Reference No` / bare `Invoice`; anti `Customer No`
            / `PO Number` / `WO #` / `Conveyance Nbr` / `Tax ID` / bank words
* amount    positive `Amount Due` / `Balance Due` / `Total …`; anti `Subtotal`
            / `Tax` / `Rate` / `Unit Price` / `Surcharge`

Decoys are deliberate — every layout prints at least one anti-labelled value
that must never win a field slot.
"""

from __future__ import annotations

import base64
import io
from datetime import date, timedelta
from decimal import Decimal

from PIL import Image, ImageDraw, ImageFont

from .plan import Invoice
from .roster import AGENT_ADDR, MANAGING_AGENT, PROP_BY_TOKEN, Property, Vendor

FONT_DIR = "/usr/share/fonts/truetype"
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")

BANK = {  # fictional — a decoy block only; the routing number fails its ABA checksum
    "name": "First Meridian Bank, N.A.",
    "routing": "129000999",
    "account": "4471820355",
}


# --- formatting ------------------------------------------------------------

def fmt_date(d: date, fmt: str) -> str:
    """The nine §A.1 format families, plus two decoy-only shapes."""
    mon = MONTHS[d.month - 1]
    match fmt:
        case "M/D/YYYY":
            return f"{d.month}/{d.day}/{d.year}"
        case "MM/DD/YYYY":
            return f"{d.month:02d}/{d.day:02d}/{d.year}"
        case "Month D, YYYY":
            return f"{mon} {d.day}, {d.year}"
        case "Mon D, YYYY":
            return f"{mon[:3]} {d.day:02d}, {d.year}"
        case "DD-Mon-YYYY":
            return f"{d.day:02d}-{mon[:3]}-{d.year}"
        case "YYYY-MM-DD":
            return f"{d.year}-{d.month:02d}-{d.day:02d}"
        case "MM-DD-YY":
            return f"{d.month:02d}-{d.day:02d}-{d.year % 100:02d}"
        case "M-D-YY":
            return f"{d.month}-{d.day}-{d.year % 100:02d}"
        case "Month YYYY":
            return f"{mon} {d.year}"
        case "M/D/YY":  # decoy-only (service dates)
            return f"{d.month}/{d.day}/{d.year % 100:02d}"
        case "MM/DD/YY":  # decoy-only
            return f"{d.month:02d}/{d.day:02d}/{d.year % 100:02d}"
        case "MM-DD":  # decoy-only (service-period ranges — never an invoice date)
            return f"{d.month:02d}-{d.day:02d}"
    raise ValueError(f"unknown date format {fmt!r}")


def fmt_money(x: Decimal, *, bare: bool = False) -> str:
    """`$1,234.56`; negatives print parenthesised, as credit memos do."""
    body = f"{abs(x):,.2f}"
    unit = "" if bare else "$"
    if x < 0:
        return f"({unit}{body})"
    return f"{unit}{body}"


def fmt_qty(q: Decimal) -> str:
    return f"{q:,.2f}"


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# --- logos -----------------------------------------------------------------

def _wordmark_png(vendor: Vendor) -> str:
    """Render the vendor wordmark to a PNG data URI.

    Only for `logo="image"` vendors: the name then exists solely as pixels, so
    the text layer never carries it and OCR must read it off the logo.
    """
    name = vendor.name.upper()
    font = ImageFont.truetype(f"{FONT_DIR}/dejavu/DejaVuSans-Bold.ttf", 86)
    # Size the canvas to the text — a fixed width silently clips longer names.
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    box = probe.textbbox((0, 0), name, font=font)
    text_w, text_h = box[2] - box[0], box[3] - box[1]
    mark_right, gap, pad = 240, 40, 60
    w, h = int(mark_right + gap + text_w + pad), 210
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.polygon([(60, 96), (150, 40), (240, 96), (150, 78)], fill=vendor.accent)
    d.rectangle([60, 108, 240, 124], fill=vendor.accent)
    d.text((mark_right + gap, (h - text_h) / 2 - box[1]), name, font=font, fill="#4a4a4a")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _initials(v: Vendor) -> str:
    return "".join(w[0] for w in v.name.split()[:2] if w[0].isalpha()).upper()


def logo_html(v: Vendor, *, size: str = "m") -> str:
    """Eight logo treatments, so letterheads don't rhyme across vendors."""
    n, a, ini = esc(v.name), v.accent, _initials(v)
    tag = f'<i>{esc(v.tagline)}</i>' if v.tagline else ""
    match v.logo:
        case "image":
            return f'<img class="logo-img" src="{_wordmark_png(v)}" alt="">'
        case "mark":
            return (f'<div class="lg lg-mark"><span class="mk" style="background:{a}">{ini}</span>'
                    f'<span class="nm"><b>{n}</b>{tag}</span></div>')
        case "seal":
            return (f'<div class="lg lg-seal"><span class="sl" style="border-color:{a};color:{a}">'
                    f'<em>{ini}</em><small>EST 1978</small></span>'
                    f'<span class="nm"><b>{n}</b>{tag}</span></div>')
        case "heavy":
            return (f'<div class="lg lg-heavy"><span class="hv">{n.upper()}</span>'
                    f'{f"<span class=hvsub>{esc(v.tagline)}</span>" if v.tagline else ""}</div>')
        case "crest":
            return (f'<div class="lg lg-crest"><span class="cr" style="background:{a}">{ini}</span>'
                    f'<span class="nm"><b>{n}</b>{tag}</span></div>')
        case "chrome":
            return f'<div class="lg lg-chrome"><span class="ch">{n}</span></div>'
        case "bug":
            return (f'<div class="lg lg-bug"><span class="bg" style="color:{a}">&#9670;</span>'
                    f'<span class="nm"><b style="color:{a}">{n}</b>{tag}</span></div>')
        case _:  # badge
            return (f'<div class="lg lg-badge"><span class="sq" style="background:{a}">{ini}</span>'
                    f'<span class="nm"><b>{n}</b>{tag}</span></div>')


# --- common blocks ---------------------------------------------------------

def bill_to(inv: Invoice, entity_name: str, *, br: str = "<br>") -> str:
    """Billed party, care-of the managing agent — a `c/o` block naming a company
    that is NOT the vendor (§A.7)."""
    street, city, _ = AGENT_ADDR
    return (f"{esc(entity_name)}{br}c/o {esc(MANAGING_AGENT)}{br}"
            f"ATTN: Accounts Payable{br}{esc(street)}{br}{esc(city)}")


def job_addr(inv: Invoice, *, br: str = "<br>") -> str:
    p = PROP_BY_TOKEN[inv.rows[0].property]
    return f"{esc(inv.site)}{br}{esc(p.street)}{br}{esc(p.city)}, {p.state} {p.zip}"


def prop_of(inv: Invoice) -> Property:
    return PROP_BY_TOKEN[inv.rows[0].property]


def dates(inv: Invoice) -> tuple[str, str]:
    """(invoice date, due date). The due date is §A.2's most dangerous decoy — it
    is always printed, always +30d, and must never win the date slot."""
    if inv.month_only:
        return fmt_date(inv.shown_date, "Month YYYY"), ""
    d = fmt_date(inv.shown_date, inv.vendor.date_format)
    due = fmt_date(inv.shown_date + timedelta(days=30), inv.vendor.date_format)
    return d, due


def narrative(inv: Invoice) -> str:
    first = inv.lines[0].desc
    return (f"Technician arrived on site and checked in with the property manager. "
            f"Scope of work: {first.lower()}. Work was completed during the scheduled "
            f"visit and the area was left clean. The manager was advised of findings "
            f"and a follow-up will be scheduled if the condition recurs. All labour "
            f"and materials are billed at the rates in the current service agreement.")


_LINE_NOTES = (
    "Performed during the scheduled visit; area left clean on completion.",
    "Completed per the current service agreement. No further action required.",
    "Materials and labour included. Manager advised of findings on site.",
    "Billed at contracted rates. Follow-up only if the condition recurs.",
    "Carried out during normal business hours; access via the loading dock.",
)


def line_note(inv: Invoice, i: int) -> str:
    """A per-line detail sentence. Must vary by line — repeating one narrative
    under every row is the tell that gives a synthetic invoice away."""
    return _LINE_NOTES[(i + len(inv.invoice_no)) % len(_LINE_NOTES)]


def wire_block(v: Vendor, inv: Invoice) -> str:
    """Routing/account decoys in genuine bank context (§A.3 / T21)."""
    return (f'Bank: {BANK["name"]} &middot; Routing #: {BANK["routing"]} &middot; '
            f'Account Number: {BANK["account"]}<br>'
            f'Beneficiary: {esc(v.name)} &middot; Tax ID: 88-{inv.po}')


BASE_CSS = """
@page { size: letter; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; -webkit-print-color-adjust: exact;
             print-color-adjust: exact; }
body { font-family: 'Liberation Sans', Arial, sans-serif; color: #111;
       font-size: 9.6pt; line-height: 1.42; }
.page { width: 8.5in; min-height: 11in; padding: 0.6in 0.64in; position: relative;
        page-break-after: always; }
.page:last-child { page-break-after: auto; }
table { border-collapse: collapse; width: 100%; }
td, th { vertical-align: top; }
.r { text-align: right; } .c { text-align: center; }
.muted { color: #6b7280; }
.small { font-size: 8.1pt; }
.tiny { font-size: 6.8pt; line-height: 1.35; color: #6b7280; }
.b { font-weight: bold; }

/* --- logos --- */
.lg { display: flex; align-items: center; gap: 10px; }
.lg .nm b { display: block; font-size: 13pt; letter-spacing: -0.2px; }
.lg .nm i { display: block; font-style: normal; font-size: 6.4pt; letter-spacing: 1.5px;
            color: #6b7280; margin-top: 1px; }
.lg-badge .sq { width: 42px; height: 42px; border-radius: 6px; color: #fff; font-weight: bold;
                font-size: 15pt; display: flex; align-items: center; justify-content: center; }
.lg-mark .mk { width: 36px; height: 36px; border-radius: 50%; color: #fff; font-weight: bold;
               font-size: 12pt; display: flex; align-items: center; justify-content: center; }
.lg-seal .sl { width: 74px; height: 74px; border-radius: 50%; border: 3px double currentColor;
               display: flex; flex-direction: column; align-items: center;
               justify-content: center; }
.lg-seal .sl em { font-style: normal; font-weight: bold; font-size: 15pt; }
.lg-seal .sl small { font-size: 4.6pt; letter-spacing: 0.8px; }
.lg-heavy .hv { display: block; font-family: 'Liberation Sans Narrow', sans-serif;
                font-weight: bold; font-size: 25pt; letter-spacing: -0.5px; background: #111;
                color: #fff; padding: 2px 12px; }
.lg-heavy .hvsub { display: block; background: #111; color: #fff; font-size: 6.4pt;
                   letter-spacing: 3px; text-align: center; padding: 1px 0; margin-top: 1px; }
.lg-crest .cr { width: 40px; height: 46px; color: #fff; font-weight: bold; font-size: 13pt;
                display: flex; align-items: center; justify-content: center;
                border-radius: 5px 5px 50% 50%; }
/* Metallic wordmark. No gradient: `background-clip:text` does not survive
   print-to-PDF, so the gradient renders as a grey rectangle behind the glyphs.
   A solid colour plus a highlight shadow reads as chrome and prints reliably. */
.lg-chrome .ch { font-size: 20pt; font-weight: bold; font-style: italic; letter-spacing: -0.5px;
                 color: #374151; text-shadow: 0 1px 0 #d1d5db, 0 -1px 0 #9ca3af; }
.lg-bug .bg { font-size: 26px; }
.logo-img { height: 62px; }
"""
