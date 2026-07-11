"""M5 acceptance tests T25 (write-back round-trip) and T26 (blindness)."""

import dataclasses
import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from invoice_recon.ledger import FolderLedger
from invoice_recon.writeback import Correction, write_corrections

WB_MEMBER = "04102026Payables/04102026AGRPayable/04102026AGRPayable.xlsx"
SUPPLEMENT = "04102026Payables/04102026AGRPayable/04102026AGRPayable(2).xlsx"


@pytest.fixture(scope="module")
def workbook_bytes(corpus_zips: list[Path]) -> bytes:
    zip_path = next(p for p in corpus_zips if p.name.startswith("04102026"))
    with zipfile.ZipFile(zip_path) as zf:
        return zf.read(WB_MEMBER)


def _sheet_rows(xlsx: bytes, data_only: bool = True) -> list[tuple[object, ...]]:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=data_only)
    try:
        return [tuple(r) for r in wb["Sheet1"].iter_rows(values_only=True)]
    finally:
        wb.close()


def test_t25_write_back_round_trip(workbook_bytes: bytes, tmp_path: Path) -> None:
    # Compare raw stored content (data_only=False): columns M/N hold live
    # formulas, and preservation means the stored formulas/constants survive —
    # openpyxl legitimately writes no cached values for formulas on save.
    original = _sheet_rows(workbook_bytes, data_only=False)
    header = original[1]
    amount_col = header.index("Amount")  # 0-based
    target_row = 3  # first data row, physical 1-based
    old_amount = original[target_row - 1][amount_col]
    assert isinstance(old_amount, (int, float))

    out = tmp_path / "04102026AGRPayable.xlsx"
    write_corrections(
        workbook_bytes,
        [
            Correction(
                row_idx=target_row,
                column="Amount",
                old=old_amount,
                new=Decimal("123.45"),
                who="evan",
                decision_ref="audit:1",
            )
        ],
        out,
    )

    corrected = _sheet_rows(out.read_bytes(), data_only=False)
    # The corrected cell changed; every other stored cell is identical —
    # title row, unlabeled I/O/P, and the M/N formulas included (§9).
    assert corrected[target_row - 1][amount_col] == 123.45
    for r, (before, after) in enumerate(zip(original, corrected), start=1):
        for c, (b, a) in enumerate(zip(before, after)):
            if (r, c) == (target_row, amount_col):
                continue
            assert b == a, f"cell r{r}c{c} drifted: {b!r} → {a!r}"

    total_formula = corrected[-1][amount_col]
    assert isinstance(total_formula, str) and total_formula.upper().startswith("=SUM(")

    # The changed cell carries a fill and a comment (old → new, who).
    wb = openpyxl.load_workbook(io.BytesIO(out.read_bytes()))
    cell = wb["Sheet1"].cell(row=target_row, column=amount_col + 1)
    assert cell.fill.start_color.rgb not in (None, "00000000")
    assert cell.comment is not None
    assert "123.45" in cell.comment.text and "evan" in cell.comment.text


def test_t25_drift_guard_rejects_stale_old_value(
    workbook_bytes: bytes, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="drift"):
        write_corrections(
            workbook_bytes,
            [
                Correction(
                    row_idx=3,
                    column="Amount",
                    old=999999.99,  # not the actual cell value
                    new=Decimal("1.00"),
                    who="evan",
                    decision_ref="audit:2",
                )
            ],
            tmp_path / "out.xlsx",
        )


def test_t25_supplement_writes_back_to_its_own_file(
    corpus_zips: list[Path], tmp_path: Path
) -> None:
    zip_path = next(p for p in corpus_zips if p.name.startswith("04102026"))
    with zipfile.ZipFile(zip_path) as zf:
        supplement_bytes = zf.read(SUPPLEMENT)
    rows = _sheet_rows(supplement_bytes)
    amount_col = rows[1].index("Amount")
    old = rows[2][amount_col]
    assert isinstance(old, (int, float))
    out = tmp_path / "04102026AGRPayable(2).xlsx"
    write_corrections(
        supplement_bytes,
        [Correction(3, "Amount", old, Decimal("55.55"), "evan", "audit:3")],
        out,
    )
    assert out.exists()
    assert _sheet_rows(out.read_bytes())[2][amount_col] == 55.55


# T26 — Blindness: corrupting a ledger amount cannot change extraction, and
# the verdict reports the true printed value.


def test_t26_blindness_property(corpus_ledgers: dict[str, FolderLedger]) -> None:
    from invoice_recon.extract import extract_native
    from invoice_recon.fields import FieldCandidates
    from invoice_recon.pairing import build_groups, pair_folder
    from invoice_recon.verify import _verify_amount

    # Rubicon prints a labeled AMOUNT DUE, so the corrupted comparison lands
    # at ladder step 3 with a grounded printed total to report.
    ledger = corpus_ledgers["04142026/04142026AREPayable"]
    report = pair_folder(ledger)
    groups = build_groups(ledger)
    pairing = next(g for g in report.groups if g.invoice_no_raw == "INV-RU19379")
    assert pairing.pdf is not None
    with zipfile.ZipFile(ledger.folder.zip_path) as zf:
        pdf_bytes = zf.read(pairing.pdf)

    before = extract_native(pdf_bytes)
    group = groups["INV-RU19379"]
    true_total = group.expected_total

    corrupted_rows = tuple(
        dataclasses.replace(row, amount=row.amount + Decimal("100"))
        for row in group.rows
    )
    corrupted = dataclasses.replace(group, rows=corrupted_rows)

    after = extract_native(pdf_bytes)
    assert before == after  # extraction is bit-identical — Excel never entered

    verdict, step = _verify_amount(corrupted, FieldCandidates(after))
    assert verdict.verdict == "mismatch"
    assert str(true_total) in verdict.detail  # the true printed value surfaces
