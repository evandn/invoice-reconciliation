"""M0 corpus stats — reproduces the structural rows of the spec §3.1 table.

Rows that need PDF content (routes, page counts, group-level domains) arrive
with M1/M2 and will extend this module.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

from .ledger import FolderLedger, load_folder_ledger
from .zipwalk import scan_batch


@dataclass(frozen=True)
class CorpusStats:
    batches: int
    entity_folders: int
    workbooks: int
    supplements: int
    ledger_rows: int
    pdfs: int
    rows_per_batch: tuple[int, int]  # min, max
    pdfs_per_batch: tuple[int, int]  # min, max
    entities: tuple[str, ...]  # sorted, open set
    payee_codes: int  # distinct, stripped
    vendor_strings: int  # distinct, stripped
    checksums_ok: int
    warning_count: int
    warnings: tuple[str, ...]


def compute_stats(zip_paths: list[Path]) -> CorpusStats:
    batches = [scan_batch(p) for p in sorted(zip_paths)]
    ledgers: list[FolderLedger] = []
    for batch in batches:
        with zipfile.ZipFile(batch.zip_path) as zf:
            ledgers.extend(load_folder_ledger(folder, zf) for folder in batch.folders)

    rows_by_batch: dict[str, int] = {b.batch_date: 0 for b in batches}
    for led in ledgers:
        rows_by_batch[led.folder.batch_date] += len(led.rows)
    pdfs_by_batch = {
        b.batch_date: sum(len(f.pdf_names) for f in b.folders) for b in batches
    }

    workbooks = [wb for led in ledgers for wb in led.workbooks]
    all_rows = [row for led in ledgers for row in led.rows]
    warnings = tuple(
        f"{b.batch_date}: [{w.code}] {w.message}" for b in batches for w in b.warnings
    )
    return CorpusStats(
        batches=len(batches),
        entity_folders=sum(len(b.folders) for b in batches),
        workbooks=len(workbooks),
        supplements=sum(1 for wb in workbooks if wb.is_supplement),
        ledger_rows=len(all_rows),
        pdfs=sum(pdfs_by_batch.values()),
        rows_per_batch=(min(rows_by_batch.values()), max(rows_by_batch.values())),
        pdfs_per_batch=(min(pdfs_by_batch.values()), max(pdfs_by_batch.values())),
        entities=tuple(sorted({f.entity for b in batches for f in b.folders})),
        payee_codes=len({row.payee_code for row in all_rows}),
        vendor_strings=len({row.vendor for row in all_rows}),
        checksums_ok=sum(1 for wb in workbooks if wb.checksum.ok),
        warning_count=len(warnings),
        warnings=warnings,
    )


def format_stats(stats: CorpusStats) -> str:
    lines = [
        "Corpus stats (spec §3.1, structural)",
        f"  Batches                          {stats.batches}",
        f"  Entity folders / workbooks       {stats.entity_folders} / {stats.workbooks}"
        f" ({stats.supplements} supplemental)",
        f"  Ledger rows                      {stats.ledger_rows:,}"
        f" ({stats.rows_per_batch[0]}–{stats.rows_per_batch[1]} per batch)",
        f"  PDFs                             {stats.pdfs:,}"
        f" ({stats.pdfs_per_batch[0]}–{stats.pdfs_per_batch[1]} per batch)",
        f"  Entities                         {', '.join(stats.entities)}",
        f"  Distinct payee codes / vendors   {stats.payee_codes} / {stats.vendor_strings}",
        f"  Checksums to the cent            {stats.checksums_ok}/{stats.workbooks}",
        f"  Warnings                         {stats.warning_count}",
    ]
    lines.extend(f"    - {w}" for w in stats.warnings)
    return "\n".join(lines)
