"""Stage 0.2–0.3 — ledger reader (spec §3.2, §4, §9).

Reads each workbook from bytes in memory: ``Sheet1``, row 1 title, row 2
header (``None`` at the unlabeled I/O/P columns), data from row 3 resolved by
header name. The Total row is dropped only on the compound condition
``Expense Account == 'Total'`` **and** ``Invoice #`` empty, and is checksummed
to the cent against the live ``=SUM`` formula. A folder's ledger is the union
of its workbooks; every row is tagged ``(workbook, physical row index)``.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Any

import openpyxl

from .zipwalk import EntityFolder, is_supplement

SHEET_NAME = "Sheet1"
HEADER_ROW = 2
REQUIRED_HEADERS = (
    "Location",
    "City",
    "ST",
    "Invoice Date",
    "Vendor",
    "Payee Code",
    "Property",
    "Expense Account",
    "Batch #",
    "Invoice #",
    "Amount",
    "Control",
    "Batch",
)

_CENT = Decimal("0.01")


class LedgerFormatError(ValueError):
    """A workbook departs from the validated §3.2 layout — hard-fail it into
    the pre-flight report rather than guessing."""


@dataclass(frozen=True)
class LedgerRow:
    """One data row. Identity: ``(workbook, row_idx)`` — never content
    (exact-duplicate rows exist, up to 12 per group)."""

    workbook: str  # workbook basename within the folder
    row_idx: int  # physical 1-based Excel row index
    location: Any
    city_raw: Any
    st: Any
    invoice_date: date
    vendor_raw: str
    payee_code_raw: str
    property_raw: str
    expense_account: Any
    batch_no: Any
    invoice_no_raw: str  # raw string — trailing punctuation is significant
    amount: Decimal
    control: Any
    batch: Any
    # Unlabeled columns (I/O/P): (0-based column index, value), preserved verbatim.
    unlabeled: tuple[tuple[int, Any], ...]

    # Matching views: trailing whitespace stripped; raw values kept for write-back.
    @property
    def vendor(self) -> str:
        return self.vendor_raw.rstrip()

    @property
    def payee_code(self) -> str:
        return self.payee_code_raw.rstrip()

    @property
    def property_(self) -> str:
        return self.property_raw.rstrip()

    @property
    def city(self) -> str:
        return str(self.city_raw).rstrip() if self.city_raw is not None else ""

    @property
    def expense_account_stripped(self) -> str:
        return str(self.expense_account).strip() if self.expense_account is not None else ""


@dataclass(frozen=True)
class WorkbookChecksum:
    """Cent-level checksum of Σ(row amounts) against the cached ``=SUM`` total.

    ``ok`` is the load-bearing comparison (spec §4 Stage 0.3). ``exact`` is
    informational: the cached total is an IEEE-754 double with float noise, so
    exact Decimal equality legitimately fails on some workbooks (T4)."""

    workbook: str
    expected: Decimal  # Σ(Decimal(row amounts)), exact
    cached: Decimal  # Decimal(str(cached total))
    ok: bool  # equal after quantizing both to the cent
    exact: bool  # equal without quantizing
    formula: str | None  # Total-cell formula from the non-data_only handle
    formula_ok: bool  # formula is a live =SUM


@dataclass(frozen=True)
class ParsedWorkbook:
    member_name: str  # full zip member name
    workbook: str  # basename
    is_supplement: bool
    rows: tuple[LedgerRow, ...]
    total_row_idx: int | None
    checksum: WorkbookChecksum


@dataclass(frozen=True)
class FolderLedger:
    """The folder's ledger = union of its workbooks (primary + supplements)."""

    folder: EntityFolder
    workbooks: tuple[ParsedWorkbook, ...]

    @property
    def rows(self) -> tuple[LedgerRow, ...]:
        return tuple(row for wb in self.workbooks for row in wb.rows)


def _cell(row_values: tuple[Any, ...], idx: int) -> Any:
    return row_values[idx] if idx < len(row_values) else None


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def parse_workbook(xlsx_bytes: bytes, member_name: str) -> ParsedWorkbook:
    """Parse one workbook from bytes using the two-handle pattern: values from
    the ``data_only`` handle, the Total formula from the plain handle."""
    basename = PurePosixPath(member_name).name
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    try:
        if SHEET_NAME not in wb.sheetnames:
            raise LedgerFormatError(f"{basename}: no sheet named {SHEET_NAME!r}")
        all_rows: list[tuple[Any, ...]] = [
            tuple(row) for row in wb[SHEET_NAME].iter_rows(values_only=True)
        ]
    finally:
        wb.close()
    if len(all_rows) < HEADER_ROW:
        raise LedgerFormatError(f"{basename}: no header row")

    header = all_rows[HEADER_ROW - 1]
    col: dict[str, int] = {str(v): i for i, v in enumerate(header) if v is not None}
    missing = [name for name in REQUIRED_HEADERS if name not in col]
    if missing:
        raise LedgerFormatError(f"{basename}: missing headers {missing}")
    unlabeled_cols = tuple(i for i, v in enumerate(header) if v is None)

    rows: list[LedgerRow] = []
    total_row_idx: int | None = None
    cached_value: Any = None
    for row_idx, values in enumerate(all_rows, start=1):
        if row_idx <= HEADER_ROW:
            continue
        expense_account = _cell(values, col["Expense Account"])
        invoice_no = _cell(values, col["Invoice #"])
        is_total_label = (
            isinstance(expense_account, str) and expense_account.strip() == "Total"
        )
        # Compound condition only — a data row may legitimately say 'Total' (§5.4).
        if is_total_label and _is_empty(invoice_no):
            if total_row_idx is not None:
                raise LedgerFormatError(f"{basename}: multiple Total rows")
            total_row_idx = row_idx
            cached_value = _cell(values, col["Amount"])
            continue
        if all(v is None for v in values):
            continue
        rows.append(_parse_row(basename, row_idx, values, col, unlabeled_cols))

    if total_row_idx is None:
        raise LedgerFormatError(f"{basename}: no Total row")
    if not isinstance(cached_value, (int, float)):
        raise LedgerFormatError(f"{basename}: Total amount is not numeric: {cached_value!r}")

    formula = _total_formula(xlsx_bytes, total_row_idx, col["Amount"])
    expected = sum((row.amount for row in rows), Decimal(0))
    cached = Decimal(str(cached_value))
    return ParsedWorkbook(
        member_name=member_name,
        workbook=basename,
        is_supplement=is_supplement(member_name),
        rows=tuple(rows),
        total_row_idx=total_row_idx,
        checksum=WorkbookChecksum(
            workbook=basename,
            expected=expected,
            cached=cached,
            ok=expected.quantize(_CENT) == cached.quantize(_CENT),
            exact=expected == cached,
            formula=formula if isinstance(formula, str) else None,
            formula_ok=isinstance(formula, str) and formula.upper().startswith("=SUM("),
        ),
    )


def _parse_row(
    workbook: str,
    row_idx: int,
    values: tuple[Any, ...],
    col: dict[str, int],
    unlabeled_cols: tuple[int, ...],
) -> LedgerRow:
    where = f"{workbook} row {row_idx}"
    invoice_date = _cell(values, col["Invoice Date"])
    if not isinstance(invoice_date, datetime):
        raise LedgerFormatError(f"{where}: Invoice Date is not typed datetime: {invoice_date!r}")
    amount = _cell(values, col["Amount"])
    if not isinstance(amount, (int, float)):
        raise LedgerFormatError(f"{where}: Amount is not numeric: {amount!r}")
    invoice_no = _cell(values, col["Invoice #"])
    if _is_empty(invoice_no):
        raise LedgerFormatError(f"{where}: empty Invoice #")
    return LedgerRow(
        workbook=workbook,
        row_idx=row_idx,
        location=_cell(values, col["Location"]),
        city_raw=_cell(values, col["City"]),
        st=_cell(values, col["ST"]),
        invoice_date=invoice_date.date(),
        vendor_raw=str(_cell(values, col["Vendor"]) or ""),
        payee_code_raw=str(_cell(values, col["Payee Code"]) or ""),
        property_raw=str(_cell(values, col["Property"]) or ""),
        expense_account=_cell(values, col["Expense Account"]),
        batch_no=_cell(values, col["Batch #"]),
        invoice_no_raw=str(invoice_no),
        amount=Decimal(str(amount)),
        control=_cell(values, col["Control"]),
        batch=_cell(values, col["Batch"]),
        unlabeled=tuple((i, _cell(values, i)) for i in unlabeled_cols),
    )


def _total_formula(xlsx_bytes: bytes, total_row_idx: int, amount_col: int) -> Any:
    """Read the Total cell from a non-``data_only`` handle, where a live
    formula surfaces as its ``=SUM(...)`` string (spec §4 Stage 0.3)."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=False)
    try:
        for values in wb[SHEET_NAME].iter_rows(
            min_row=total_row_idx, max_row=total_row_idx, values_only=True
        ):
            return _cell(tuple(values), amount_col)
        return None
    finally:
        wb.close()


def load_folder_ledger(
    folder: EntityFolder, zf: zipfile.ZipFile | None = None
) -> FolderLedger:
    """Load the folder's ledger as the union of every workbook it holds.

    Pass an open ``zf`` to reuse a handle (one per worker — spec §9);
    otherwise the folder's zip is opened for the duration of the load.
    """
    own_handle = zf is None
    zf = zf or zipfile.ZipFile(folder.zip_path)
    try:
        workbooks = tuple(
            parse_workbook(zf.read(name), name) for name in folder.xlsx_names
        )
    finally:
        if own_handle:
            zf.close()
    return FolderLedger(folder=folder, workbooks=workbooks)
