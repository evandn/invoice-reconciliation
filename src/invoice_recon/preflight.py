"""Pre-flight assembly: pair every folder in a batch, run the duplicate check,
and render the report (spec §4 Stage 0.6–0.7, amended by ADR 0020: problems
are surfaced for a human but no longer stop verification)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from .dupstore import DuplicateStore
from .ledger import load_folder_ledger
from .pairing import PairingReport, pair_folder
from .zipwalk import scan_batch


def preflight_zip(zip_path: Path) -> list[PairingReport]:
    """One report per entity folder in the batch."""
    batch = scan_batch(zip_path)
    reports: list[PairingReport] = []
    with zipfile.ZipFile(zip_path) as zf:
        for folder in batch.folders:
            reports.append(pair_folder(load_folder_ledger(folder, zf)))
    return reports


def record_duplicates(report: PairingReport, store: DuplicateStore) -> list[str]:
    """Run every group through the cross-batch store; returns flag messages."""
    flags: list[str] = []
    for group in report.groups:
        prior = store.check_and_record(
            group.payee_code, group.invoice_no_raw, report.batch
        )
        if prior:
            flags.append(
                f"possible duplicate payment: ({group.payee_code!r}, "
                f"{group.invoice_no_raw!r}) in {report.batch} was already seen "
                f"in {', '.join(prior)}"
            )
    return flags


def chronological(reports: list[PairingReport]) -> list[PairingReport]:
    """MMDDYYYY batch dates in true date order."""
    return sorted(reports, key=lambda r: (r.batch[4:], r.batch[:4]))


def summarize(report: PairingReport, duplicate_flags: list[str]) -> str:
    paired = sum(1 for g in report.groups if g.pdf is not None)
    tiers = {
        t: sum(1 for g in report.groups if g.tier == t) for t in ("exact", "punct", "guess")
    }
    status = (
        "NEEDS ATTENTION"
        if report.needs_attention
        else ("flagged" if duplicate_flags else "ok")
    )
    lines = [
        f"{report.batch} {report.entity}: {status} — {paired}/{len(report.groups)} "
        f"groups paired (exact {tiers['exact']}, punct {tiers['punct']}, "
        f"guess {tiers['guess']}), "
        f"{len(report.orphan_pdfs)} orphan PDFs, {len(report.hard_failures)} hard failures"
    ]
    lines.extend(f"  HARD: {h}" for h in report.hard_failures)
    lines.extend(f"  ORPHAN PDF: {o}" for o in report.orphan_pdfs)
    lines.extend(f"  ORPHAN GROUP: {o}" for o in report.orphan_groups)
    lines.extend(
        f"  GUESSED PDF: {g.invoice_no_raw} -> {g.pdf}"
        for g in report.groups
        if g.tier == "guess"
    )
    lines.extend(f"  DUP: {d}" for d in duplicate_flags)
    lines.extend(f"  warn[{w.code}]: {w.message}" for w in report.warnings)
    return "\n".join(lines)
