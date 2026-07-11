"""Corpus fixtures. Tests read the 26 zips in `invoices/` in place (spec §0.1.5);
they skip when the corpus is absent (e.g. a clone without the private corpus)."""

from pathlib import Path

import pytest

from invoice_recon.ledger import FolderLedger, load_folder_ledger
from invoice_recon.pairing import PairingReport, pair_folder
from invoice_recon.zipwalk import Batch, scan_batch

CORPUS_DIR = Path(__file__).resolve().parent.parent / "invoices"


@pytest.fixture(scope="session")
def corpus_zips() -> list[Path]:
    if not CORPUS_DIR.is_dir():
        pytest.skip("corpus not present (invoices/ missing)")
    zips = sorted(CORPUS_DIR.glob("*.zip"))
    if not zips:
        pytest.skip("corpus not present (no zips in invoices/)")
    return zips


@pytest.fixture(scope="session")
def corpus_batches(corpus_zips: list[Path]) -> list[Batch]:
    return [scan_batch(p) for p in corpus_zips]


@pytest.fixture(scope="session")
def corpus_ledgers(corpus_batches: list[Batch]) -> dict[str, FolderLedger]:
    """Every folder ledger in the corpus, keyed by '<batch_date>/<folder>'."""
    ledgers: dict[str, FolderLedger] = {}
    for batch in corpus_batches:
        for folder in batch.folders:
            ledgers[f"{batch.batch_date}/{folder.folder}"] = load_folder_ledger(folder)
    return ledgers


@pytest.fixture(scope="session")
def corpus_reports(corpus_ledgers: dict[str, FolderLedger]) -> list[PairingReport]:
    return [pair_folder(led) for led in corpus_ledgers.values()]
