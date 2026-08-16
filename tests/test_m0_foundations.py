"""M0 acceptance tests T1–T5 (spec §13), run against the corpus in place."""

import datetime as dt
from decimal import Decimal

from invoice_recon.ledger import FolderLedger
from invoice_recon.zipwalk import Batch

from conftest import is_spec_batch

# T1 — Ingest all 26 zips: 129 folders, 132 workbooks, 1,603 rows, 1,266 PDFs;
# entities {AFI, AGR, ARE, SLF, SWF, KWF} parsed from folder names.


def test_t1_batch_and_folder_counts(corpus_batches: list[Batch]) -> None:
    spec = [b for b in corpus_batches if is_spec_batch(b.batch_date)]
    assert len(spec) == 26
    folders = [f for b in spec for f in b.folders]
    assert len(folders) == 129
    assert sum(len(f.xlsx_names) for f in folders) == 132
    assert sum(len(f.pdf_names) for f in folders) == 1266
    assert {f.entity for f in folders} == {"AFI", "AGR", "ARE", "SLF", "SWF", "KWF"}


def test_t1_every_folder_has_at_least_one_workbook(
    corpus_batches: list[Batch],
) -> None:
    for b in corpus_batches:
        for f in b.folders:
            assert f.xlsx_names, f"{f.folder} has no workbook"
            assert f.pdf_names, f"{f.folder} has no PDFs"


def test_t1_ledger_row_count(corpus_ledgers: dict[str, FolderLedger]) -> None:
    spec = [led for key, led in corpus_ledgers.items() if is_spec_batch(key[:8])]
    assert sum(len(led.rows) for led in spec) == 1603


# T3 — Header parse: columns by name including None at I/O/P, all 132 workbooks;
# Total row excluded only by the compound condition (spec §3.2, §4 Stage 0.2).


def test_t3_headers_and_total_row(corpus_ledgers: dict[str, FolderLedger]) -> None:
    spec_wbs = [
        wb
        for key, led in corpus_ledgers.items()
        if is_spec_batch(key[:8])
        for wb in led.workbooks
    ]
    assert len(spec_wbs) == 132
    # The structural invariants must hold for every batch, live ones included.
    workbooks = [wb for led in corpus_ledgers.values() for wb in led.workbooks]
    for wb in workbooks:
        # Exactly one row satisfied the compound Total condition and was dropped.
        assert wb.total_row_idx is not None, f"{wb.workbook}: no Total row found"
        for row in wb.rows:
            # No surviving data row satisfies the compound condition.
            assert not (
                row.expense_account_stripped == "Total" and not row.invoice_no_raw
            ), f"{wb.workbook} r{row.row_idx}: Total row leaked into data"


def test_t3_typed_fields(corpus_ledgers: dict[str, FolderLedger]) -> None:
    for led in corpus_ledgers.values():
        for row in led.rows:
            assert type(row.invoice_date) is dt.date, row
            assert isinstance(row.amount, Decimal), row
            assert isinstance(row.invoice_no_raw, str) and row.invoice_no_raw, row
            assert row.payee_code, row
            # Unlabeled columns I/O/P carry data and are preserved.
            assert row.unlabeled, row


# T4 — Checksum: 132/132 balance to the cent; exact-Decimal comparison fails on
# exactly 22 primary workbooks (float drift ≤ 1.5e-11) — tolerance is load-bearing.


def test_t4_checksums_to_the_cent(corpus_ledgers: dict[str, FolderLedger]) -> None:
    spec_checks = [
        wb.checksum
        for key, led in corpus_ledgers.items()
        if is_spec_batch(key[:8])
        for wb in led.workbooks
    ]
    assert len(spec_checks) == 132
    checks = [wb.checksum for led in corpus_ledgers.values() for wb in led.workbooks]
    bad = [c.workbook for c in checks if not c.ok]
    assert bad == [], f"cent-level checksum failures: {bad}"
    no_formula = [c.workbook for c in checks if not c.formula_ok]
    assert no_formula == [], f"Total cell not a live =SUM: {no_formula}"


def test_t4_exact_decimal_fails_on_exactly_22_primaries(
    corpus_ledgers: dict[str, FolderLedger],
) -> None:
    primaries = [
        wb
        for key, led in corpus_ledgers.items()
        if is_spec_batch(key[:8])
        for wb in led.workbooks
        if not wb.is_supplement
    ]
    assert len(primaries) == 129
    inexact = [wb for wb in primaries if not wb.checksum.exact]
    assert len(inexact) == 22, f"expected 22 float-noise workbooks, got {len(inexact)}"
    for wb in inexact:
        drift = abs(wb.checksum.expected - wb.checksum.cached)
        assert drift <= Decimal("1.5E-11"), f"{wb.workbook}: drift {drift}"


# T2 — Multi-workbook folders: 04102026 AGR/SLF/SWF hold 2 workbooks each with
# disjoint rows; the folder ledger is the union; the 16 supplemental rows cover
# otherwise-orphan PDFs (full pairing is M1 — here: filename-suffix presence).


def test_t2_supplemental_workbooks_union(
    corpus_ledgers: dict[str, FolderLedger],
) -> None:
    supplemented = {
        key: led for key, led in corpus_ledgers.items() if len(led.workbooks) > 1
    }
    assert set(supplemented) == {
        "04102026/04102026AGRPayable",
        "04102026/04102026SLFPayable",
        "04102026/04102026SWFPayable",
    }

    supplement_rows = 0
    for led in supplemented.values():
        assert len(led.workbooks) == 2
        primary, supplement = led.workbooks
        assert not primary.is_supplement and supplement.is_supplement
        # Union: the folder ledger is exactly both workbooks' rows.
        assert len(led.rows) == len(primary.rows) + len(supplement.rows)
        # Disjoint: the supplement covers invoices the primary does not.
        primary_invoices = {r.invoice_no_raw for r in primary.rows}
        supplement_invoices = {r.invoice_no_raw for r in supplement.rows}
        assert not (primary_invoices & supplement_invoices)
        supplement_rows += len(supplement.rows)
        # Each supplemental invoice has its PDF in the folder (suffix presence).
        pdf_stems = [name.rsplit("/", 1)[-1][: -len(".pdf")] for name in led.folder.pdf_names]
        for inv in supplement_invoices:
            assert any(stem.endswith(inv) for stem in pdf_stems), inv

    assert supplement_rows == 16


# T5 — Naming tolerance: 04212026 ingests despite 04262026*.xlsx inside
# 04212026* folders — a warning, not a failure.


def test_t5_workbook_date_prefix_mismatch_is_a_warning(
    corpus_batches: list[Batch], corpus_ledgers: dict[str, FolderLedger]
) -> None:
    batch = next(b for b in corpus_batches if b.batch_date == "04212026")
    mismatches = [w for w in batch.warnings if w.code == "workbook-date-mismatch"]
    assert len(mismatches) == 2
    assert {w.message.split("'")[1] for w in mismatches} == {
        "04262026AGRPayable.xlsx",
        "04262026KWFPayable.xlsx",
    }
    # Ingestion succeeded regardless: all five folders parsed with rows.
    folders = [key for key in corpus_ledgers if key.startswith("04212026/")]
    assert len(folders) == 5
    assert all(corpus_ledgers[key].rows for key in folders)


def test_t5_no_other_batch_warns(corpus_batches: list[Batch]) -> None:
    for batch in corpus_batches:
        if batch.batch_date == "04212026":
            continue
        assert not batch.warnings, (batch.batch_date, batch.warnings)
