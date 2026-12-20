"""M1 — T27 gate cases (doctored inputs) + cross-batch duplicate store."""

import dataclasses
import json
from pathlib import Path

from invoice_recon.dupstore import DuplicateStore
from invoice_recon.ledger import FolderLedger
from invoice_recon.pairing import PairingReport, pair_folder, report_to_dict


def _doctored(ledger: FolderLedger, pdf_names: tuple[str, ...]) -> FolderLedger:
    return dataclasses.replace(
        ledger, folder=dataclasses.replace(ledger.folder, pdf_names=pdf_names)
    )


# T27 (as amended by ADR 0020) — Pre-flight findings: remove a PDF → group
# unpaired pre-flight and surfaced, while every other group stays verifiable;
# alien PDF → orphan; duplicated (payee, invoice #) across batches →
# duplicate flag. Findings need a human but no longer stop the folder.


def test_t27_removed_pdf_surfaces_only_that_group(
    corpus_ledgers: dict[str, FolderLedger],
) -> None:
    ledger = corpus_ledgers["04102026/04102026AFIPayable"]
    removed, *rest = ledger.folder.pdf_names
    report = pair_folder(_doctored(ledger, tuple(rest)))
    assert len(report.orphan_groups) == 1
    assert report.needs_attention
    (orphan,) = report.orphan_groups
    others = [g for g in report.groups if g.invoice_no_raw != orphan]
    assert others and all(g.verifiable for g in others)
    assert not next(g for g in report.groups if g.invoice_no_raw == orphan).verifiable


def test_t27_alien_pdf_is_an_orphan(corpus_ledgers: dict[str, FolderLedger]) -> None:
    ledger = corpus_ledgers["04102026/04102026AFIPayable"]
    alien = ledger.folder.folder + "/zzzAlienVendor99999.pdf"
    report = pair_folder(_doctored(ledger, ledger.folder.pdf_names + (alien,)))
    assert report.orphan_pdfs == (alien,)
    assert report.needs_attention
    assert all(g.verifiable for g in report.groups)  # the alien stops nothing


def test_t27_cross_batch_duplicate_flags(tmp_path: Path) -> None:
    store = DuplicateStore(tmp_path / "dupes.json")
    assert store.check_and_record("abc001", "12345", "04012026") == ()
    # Same batch re-run: not a duplicate.
    assert store.check_and_record("abc001", "12345", "04012026") == ()
    # Same invoice in a later batch: flagged with the prior sighting.
    assert store.check_and_record("abc001", "12345", "04152026") == ("04012026",)
    # Different payee, same number: clean (amount/number are never identity alone).
    assert store.check_and_record("xyz009", "12345", "04152026") == ()

    store.save()
    reloaded = DuplicateStore(tmp_path / "dupes.json")
    assert reloaded.check_and_record("abc001", "12345", "05012026") == (
        "04012026",
        "04152026",
    )


def test_duplicate_store_clean_on_full_corpus(
    corpus_reports: list[PairingReport],
) -> None:
    from invoice_recon.preflight import record_duplicates

    store = DuplicateStore()
    flags = []
    chronological = sorted(corpus_reports, key=lambda r: (r.batch[4:], r.batch[:4]))
    for report in chronological:
        flags.extend(record_duplicates(report, store))
    assert flags == []  # clean baseline: zero recurrences in 26 batches


def test_report_serializes_to_json(corpus_reports: list[PairingReport]) -> None:
    report = corpus_reports[0]
    payload = json.loads(json.dumps(report_to_dict(report)))
    assert payload["batch"] == report.batch
    assert len(payload["groups"]) == len(report.groups)
    assert all(isinstance(g["expected_total"], str) for g in payload["groups"])
