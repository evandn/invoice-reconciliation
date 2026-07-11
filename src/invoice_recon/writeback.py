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
