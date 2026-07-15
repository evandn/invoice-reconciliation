"""Builds the demo batch: PDFs via Chromium, ledgers via openpyxl, then the zip.

Three things here are load-bearing and worth knowing before you edit:

1. **Cached formula values.** The pipeline checksums Σ(rows) against the Total
   row's *cached* ``=SUM`` read through a ``data_only`` handle, and hard-fails a
   workbook whose cached total is not numeric (``ledger.parse_workbook``).
   openpyxl writes formulas with no cached value and there is no Excel here to
   recalculate, so ``_inject_cached`` patches the ``<v>`` elements into the sheet
   XML after save. Drop that step and every workbook fails pre-flight.
2. **Scans are genuinely image-only.** ``_rasterise`` re-wraps rendered pages as
   images with no text layer, so the coherence gate routes them to OCR for real.
3. **Ledger and PDF come from one object** (``plan.Invoice``), so they agree by
   construction — except where a quirk deliberately disagrees.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pymupdf
import openpyxl
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet
from PIL import Image, ImageEnhance, ImageFilter

from .plan import Invoice, build_invoices
from .roster import BATCH_DATE, ENTITIES, PROP_BY_TOKEN, padded_code
from .templates import render_html

CHROMIUM = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")

HEADERS: list[str | None] = [
    "Location", "City", "ST", "Invoice Date", "Vendor", "Payee Code", "Property",
    "Expense Account", None, "Batch #", "Invoice #", "Amount", "Control", "Batch",
    None, None,
]
# Observed widths — cosmetic, but the register should look like the real thing.
WIDTHS = {"A": 21.0, "B": 16.71, "C": 24.29, "D": 17.71, "E": 27.29, "F": 11.29,
          "G": 13.57, "H": 36.0, "I": 24.43, "J": 24.43, "K": 15.71, "L": 20.29,
          "M": 10.14, "N": 14.86, "O": 17.43, "P": 17.57}

ARIAL = "Arial"
BATCH_NO_BASE = 1100005500
SEQ_BASE = 300040001


# --- PDF rendering ---------------------------------------------------------

def _chromium_pdf(html: str, out: Path) -> None:
    """One Chromium print-to-PDF. Each call gets its own profile so they run in parallel."""
    if CHROMIUM is None:
        raise RuntimeError("chromium not found — install it or set CHROMIUM")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "invoice.html"
        src.write_text(html, encoding="utf-8")
        cmd = [
            CHROMIUM, "--headless", "--no-sandbox", "--disable-gpu",
            "--disable-dev-shm-usage", f"--user-data-dir={td}/profile",
            "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=4000",
            f"--print-to-pdf={out}", src.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=180)
        if not out.exists():
            raise RuntimeError(f"chromium failed for {out.name}: {res.stderr.decode()[:400]}")


def _rasterise(pdf: Path, seed: int) -> None:
    """Re-wrap a rendered PDF as page images: no text layer ⇒ a genuine scan.

    Kept deliberately mild (slight skew, paper tint, light noise/blur): the real
    corpus's scans OCR at ≥0.998 untouched, so the demo's scans should verify,
    not fail. The point is to exercise the OCR route, not to break it.
    """
    doc = pymupdf.open(pdf)  # type: ignore[no-untyped-call]
    out = pymupdf.open()  # type: ignore[no-untyped-call]
    angle = [-0.45, 0.35, -0.28, 0.5][seed % 4]
    for page in doc.pages():
        pix = page.get_pixmap(dpi=200)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=246)
        img = ImageEnhance.Contrast(img).enhance(1.06)
        img = img.point(lambda v: min(255, int(v * 0.97 + 7)))  # paper tint
        img = img.filter(ImageFilter.GaussianBlur(0.35))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=78)
        newp = out.new_page(width=page.rect.width, height=page.rect.height)
        newp.insert_image(newp.rect, stream=buf.getvalue())  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    out.save(pdf, deflate=True)  # type: ignore[no-untyped-call]
    out.close()  # type: ignore[no-untyped-call]


def render_pdfs(invoices: list[Invoice], workdir: Path) -> dict[str, Path]:
    """Render every invoice; returns {filename: path}. Parallel — Chromium is the bottleneck."""
    workdir.mkdir(parents=True, exist_ok=True)
    names = {e.code: e.name for e in ENTITIES}
    out: dict[str, Path] = {}

    def one(idx_inv: tuple[int, Invoice]) -> tuple[str, Path]:
        idx, inv = idx_inv
        path = workdir / inv.filename()
        _chromium_pdf(render_html(inv, names[inv.entity]), path)
        if inv.route == "scan":
            _rasterise(path, idx)
        return inv.filename(), path

    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, path in pool.map(one, enumerate(invoices)):
            out[name] = path
    return out


# --- Ledger ----------------------------------------------------------------

@dataclass
class _RowOut:
    """One physical ledger row, ready to write."""

    location: str
    city: str
    state: str
    date: datetime
    vendor: str
    code: str
    property: str
    account: str
    memo: str
    batch_no: int
    invoice_no: str
    amount: Decimal
    seq: int


def _rows_for(invoices: list[Invoice], batch_no: int, seq_start: int) -> list[_RowOut]:
    """Flatten invoices to ledger rows, ordered like a register (vendor, invoice)."""
    ordered = sorted(invoices, key=lambda i: (i.vendor.ledger_name.lower(), i.invoice_no))
    rows: list[_RowOut] = []
    seq = seq_start
    for inv in ordered:
        for n, r in enumerate(inv.rows):
            p = PROP_BY_TOKEN[r.property]
            # Trailing whitespace on Vendor/City occurs in the real ledgers and must be
            # stripped for matching but preserved on read (spec §3.2).
            pad_v = "  " if (seq % 5 == 0) else ""
            pad_c = " " if (seq % 7 == 0) else ""
            rows.append(_RowOut(
                location="" if seq % 6 == 0 else p.street,
                city=p.city + pad_c,
                state=p.state,
                date=datetime(inv.date.year, inv.date.month, inv.date.day),
                vendor=inv.vendor.ledger_name + pad_v,
                code=padded_code(inv.vendor.code),
                property=r.property,
                account=r.account,
                memo=r.memo if n == 0 else f"{r.memo} ({n + 1})",
                batch_no=batch_no,
                invoice_no=inv.invoice_no,
                amount=r.amount,
                seq=seq,
            ))
            seq += 1
    return rows


def _style_sheet(ws: Worksheet) -> None:
    ws["A1"] = "Payable Transaction Register"
    ws["A1"].font = Font(name=ARIAL, size=12, bold=True)
    ws["A1"].alignment = Alignment(horizontal="center")
    for c, name in enumerate(HEADERS, start=1):
        if name is None:  # I/O/P carry data but no header — resolve columns by name
            continue      # tolerating None (spec §3.2 / T3)
        cell = ws.cell(row=2, column=c, value=name)
        cell.font = Font(name=ARIAL, size=11, bold=True)
        cell.alignment = Alignment(horizontal="left")
    for col, w in WIDTHS.items():
        ws.column_dimensions[col].width = w


def build_workbook(rows: list[_RowOut], drift: bool = False) -> tuple[bytes, Decimal]:
    """One `.xlsx` mirroring the real register, with cached formula values injected."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Sheet1"
    _style_sheet(ws)

    cache: dict[str, str] = {}
    r = 3
    for row in rows:
        vals: list[str | int | float | datetime] = [
            row.location, row.city, row.state, row.date, row.vendor, row.code,
            row.property, row.account, row.memo, row.batch_no, row.invoice_no,
            float(row.amount), f"=N{r}-300000000",
            f'=IF(O{r}=0,"",O{r}-1100000000)', row.seq, row.batch_no,
        ]
        for c, v in enumerate(vals, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = Font(name=ARIAL, size=8 if c >= 13 else 11)
            cell.alignment = Alignment(horizontal="left")
        ws.cell(row=r, column=4).number_format = "mm-dd-yy"
        ws.cell(row=r, column=12).number_format = "#,##0.00"
        # Cached results for the two live formulas (openpyxl cannot compute them).
        n_val = row.seq - 1100000000
        cache[f"N{r}"] = str(n_val)
        cache[f"M{r}"] = str(n_val - 300000000)
        r += 1

    total = Decimal(sum((row.amount for row in rows), Decimal("0"))).quantize(Decimal("0.01"))
    last = r - 1
    ws.cell(row=r, column=8, value="Total").font = Font(name=ARIAL, size=11, bold=True)
    tcell = ws.cell(row=r, column=12, value=f"=SUM(L3:L{last})")
    tcell.font = Font(name=ARIAL, size=11, bold=True)
    tcell.number_format = "#,##0.00"
    # Excel caches an IEEE-754 double, so a workbook's cached total can drift from
    # the exact Decimal Σ. One demo workbook reproduces that: the checksum must
    # pass to the cent while exact Decimal equality fails (spec §3.2 / T4).
    cached = f"{float(total) + 1.1e-11!r}" if drift else f"{float(total)!r}"
    cache[f"L{r}"] = cached

    buf = io.BytesIO()
    wb.save(buf)
    return _inject_cached(buf.getvalue(), cache), total


def _inject_cached(xlsx: bytes, cache: dict[str, str]) -> bytes:
    """Add `<v>` cached results to formula cells in sheet1.xml.

    Without this the Total reads back as None through a data_only handle and
    `ledger.parse_workbook` hard-fails the workbook ("Total amount is not numeric").
    """
    zin = zipfile.ZipFile(io.BytesIO(xlsx))
    target = "xl/worksheets/sheet1.xml"
    xml = zin.read(target).decode("utf-8")

    def patch(m: re.Match[str]) -> str:
        ref = m.group("ref")
        if ref not in cache:
            return m.group(0)
        return f'{m.group("open")}{m.group("f")}<v>{cache[ref]}</v></c>'

    # openpyxl emits `<c r="L13" s="5"><f>SUM(L3:L12)</f><v/></c>` — a formula with an
    # EMPTY cached value. The trailing `<v/>` must be consumed, not left in place.
    xml = re.sub(
        r'(?P<open><c r="(?P<ref>[A-Z]+\d+)"[^>]*>)(?P<f><f>.*?</f>)'
        r'(?:<v\s*/>|<v>.*?</v>)?</c>',
        patch, xml,
    )
    missing = [ref for ref in cache if f'<v>{cache[ref]}</v></c>' not in xml]
    if missing:  # fail loudly: a silent miss means every workbook fails pre-flight
        raise RuntimeError(f"cached-value injection missed {len(missing)} cells: {missing[:5]}")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item, xml.encode("utf-8") if item.filename == target
                          else zin.read(item.filename))
    return out.getvalue()


# --- Assembly --------------------------------------------------------------

def build(outdir: Path, workdir: Path) -> Path:
    invoices = build_invoices()
    print(f"rendering {len(invoices)} PDFs ...")
    pdfs = render_pdfs(invoices, workdir)

    outdir.mkdir(parents=True, exist_ok=True)
    zip_path = outdir / f"{BATCH_DATE}Payables.zip"
    root = f"{BATCH_DATE}Payables"

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for e_idx, ent in enumerate(ENTITIES):
            folder = f"{root}/{BATCH_DATE}{ent.code}Payable"
            mine = [i for i in invoices if i.entity == ent.code]
            batch_no = BATCH_NO_BASE + e_idx
            seq = SEQ_BASE + e_idx * 1000

            primary = [i for i in mine if i.workbook == "primary"]
            supplement = [i for i in mine if i.workbook == "supplement"]

            rows = _rows_for(primary, batch_no, seq)
            # VER carries the float-drift cached total (§3.2) — one workbook, as observed.
            book, total = build_workbook(rows, drift=(ent.code == "VER"))
            zf.writestr(f"{folder}/{BATCH_DATE}{ent.code}Payable.xlsx", book)
            print(f"  {ent.code}: {len(rows)} rows, {len(mine)} PDFs, Σ {total:,.2f}")

            if supplement:
                srows = _rows_for(supplement, batch_no, seq + 900)
                sbook, stotal = build_workbook(srows)
                zf.writestr(f"{folder}/{BATCH_DATE}{ent.code}Payable(2).xlsx", sbook)
                print(f"  {ent.code}: + supplement (2).xlsx, {len(srows)} rows, Σ {stotal:,.2f}")

            for inv in mine:
                zf.write(pdfs[inv.filename()], f"{folder}/{inv.filename()}")

    return zip_path
