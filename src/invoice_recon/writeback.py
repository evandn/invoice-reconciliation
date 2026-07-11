"""Stage 8 write-back — the mandatory two-handle pattern (spec §9).

The read path used ``data_only=True`` handles whose formulas were replaced by
cached values *in those objects*; saving one would destroy the live ``=SUM``.
Corrections therefore go through a fresh plain handle per workbook, editing
cells in place by physical row index — never rebuilding from a DataFrame.
Supplements write back to their own filenames.
"""

from __future__ import annotations

import datetime as dt
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

from .ledger import HEADER_ROW, SHEET_NAME

CHANGED_FILL = PatternFill(fill_type="solid", start_color="FFFFF2CC", end_color="FFFFF2CC")


@dataclass(frozen=True)
class Correction:
    """§2 ``Correction``: one cell write, addressed physically."""

    row_idx: int  # physical 1-based row (duplicate-content rows exist — §5.4)
    column: str  # header name, e.g. "Amount"
    old: Any  # drift guard — must equal the current cell value
    new: Any  # typed: Decimal → float, date → datetime
    who: str
    decision_ref: str


def _values_equal(cell_value: Any, expected: Any) -> bool:
    if cell_value == expected:
        return True
    # Ledger dates are typed datetimes in cells but `date` objects in rows.
    if isinstance(cell_value, dt.datetime) and isinstance(expected, dt.date):
        return cell_value.date() == expected
    try:  # numeric equality across float/Decimal/int representations
        return Decimal(str(cell_value)) == Decimal(str(expected))
    except (InvalidOperation, ValueError, TypeError):
        return False


def _to_cell_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return dt.datetime(value.year, value.month, value.day)
    return value


def write_corrections(
    xlsx_bytes: bytes, corrections: list[Correction], out_path: Path
) -> None:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))  # no read_only / data_only
    try:
        ws = wb[SHEET_NAME]
        header = {
            str(cell.value): index
            for index, cell in enumerate(ws[HEADER_ROW], start=1)
            if cell.value is not None
        }
        for correction in corrections:
            if correction.column not in header:
                raise ValueError(f"unknown column {correction.column!r}")
            cell = ws.cell(row=correction.row_idx, column=header[correction.column])
            if not _values_equal(cell.value, correction.old):
                raise ValueError(
                    f"drift guard: row {correction.row_idx} {correction.column} is "
                    f"{cell.value!r}, expected {correction.old!r} — workbook changed "
                    "since the decision was made"
                )
            cell.value = _to_cell_value(correction.new)
            cell.fill = CHANGED_FILL
            cell.comment = Comment(
                f"{correction.old} → {correction.new} "
                f"(who={correction.who}, when={dt.datetime.now().isoformat(timespec='seconds')}, "
                f"ref={correction.decision_ref})",
                "invoice-recon",
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out_path)  # title, I/O/P, formats, =SUM all survive
    finally:
        wb.close()
    _recheck_checksum(xlsx_bytes, corrections, out_path)


def _recheck_checksum(
    xlsx_bytes: bytes, corrections: list[Correction], out_path: Path
) -> None:
    """§9: after Amount corrections, re-run the cent-level checksum against
    the new expected Σ — the written rows must sum to the original Σ plus the
    net of the applied corrections."""
    from .ledger import parse_workbook

    if not any(c.column == "Amount" for c in corrections):
        return
    amount_deltas = sum(
        (
            Decimal(str(c.new)) - Decimal(str(c.old))
            for c in corrections
            if c.column == "Amount"
        ),
        Decimal(0),
    )
    original = parse_workbook(xlsx_bytes, out_path.name)
    written_sum = _sum_amount_column(out_path)
    cent = Decimal("0.01")
    expected = (original.checksum.expected + amount_deltas).quantize(cent)
    if written_sum.quantize(cent) != expected:
        raise ValueError(
            f"post-write checksum failed: rows sum to {written_sum}, "
            f"expected {expected} after corrections"
        )


def _sum_amount_column(path: Path) -> Decimal:
    """Σ of the written file's numeric Amount cells (the Total row holds a
    formula string, so it is naturally excluded; cached values don't exist
    until Excel recalculates)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        ws = wb[SHEET_NAME]
        rows = list(ws.iter_rows(values_only=True))
        amount_col = list(rows[HEADER_ROW - 1]).index("Amount")
        return sum(
            (
                Decimal(str(values[amount_col]))
                for values in rows[HEADER_ROW:]
                if amount_col < len(values) and isinstance(values[amount_col], (int, float))
            ),
            Decimal(0),
        )
    finally:
        wb.close()
