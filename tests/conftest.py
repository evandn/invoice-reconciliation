"""Corpus fixtures. Tests read the 26 zips in `invoices/` in place (spec §0.1.5);
they skip when the corpus is absent (e.g. a clone without the private corpus)."""

from pathlib import Path

import pytest

from invoice_recon.ledger import FolderLedger, load_folder_ledger
from invoice_recon.pairing import PairingReport, pair_folder
from invoice_recon.verify import GroupResult
from invoice_recon.zipwalk import Batch, scan_batch

CORPUS_DIR = Path(__file__).resolve().parent.parent / "invoices"

SPEC_CORPUS_END = "07072026"  # last batch measured by spec §3 (on 2026-07-11)


def is_spec_batch(batch_date: str) -> bool:
    """True for the 26 spec-measured batches (2026-04-01 → 2026-07-07).
    `invoices/` also receives live batches after the measurement date;
    spec-pinned corpus tallies exclude them — new batches pin their own
    fixtures instead of silently shifting the spec constants."""
    return batch_date[4:] + batch_date[:4] <= SPEC_CORPUS_END[4:] + SPEC_CORPUS_END[:4]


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


@pytest.fixture(scope="session")
def corpus_results(
    corpus_ledgers: dict[str, FolderLedger],
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, GroupResult]:
    """Verify every digital-routed paired group in the corpus (M3 fixture)."""
    import zipfile

    from invoice_recon.extract import extract_native
    from invoice_recon.pairing import build_groups
    from invoice_recon.render import RenderCache
    from invoice_recon.vendor import alias_variants, unique_lead_aliases
    from invoice_recon.verify import verify_group

    aliases: dict[str, set[str]] = {}
    for led in corpus_ledgers.values():
        for row in led.rows:
            aliases.setdefault(row.payee_code, set()).update(alias_variants(row.vendor))
    for code, extras in unique_lead_aliases(aliases).items():
        aliases[code] |= extras

    from invoice_recon.ocrcache import OcrCache

    # Persistent across test sessions: OCR is deterministic per (sha, page,
    # region, engine), and re-running it every session costs ~10 minutes.
    cache_root = Path(__file__).parent / ".cache"
    cache = RenderCache(cache_root / "renders", dpi=200)
    ocr_cache = OcrCache(cache_root / "ocr")
    lazy_reader: list[object] = []

    def make_vendor_ocr(pdf_bytes: bytes, sha: str):  # type: ignore[no-untyped-def]
        def run():  # type: ignore[no-untyped-def]
            if not lazy_reader:
                from invoice_recon.ocr import RapidOcrReader

                lazy_reader.append(RapidOcrReader())
            png = cache.page_png(pdf_bytes, sha, page=1)
            return ocr_cache.read_page(
                lazy_reader[0],  # type: ignore[arg-type]
                png,
                sha=sha,
                page=1,
                region=(0, 0, 1000, 300),
            )

        return run

    results: dict[str, GroupResult] = {}
    for ledger in corpus_ledgers.values():
        report = pair_folder(ledger)
        groups = build_groups(ledger)
        with zipfile.ZipFile(ledger.folder.zip_path) as zf:
            for pairing in report.groups:
                if pairing.pdf is None:
                    continue
                pdf_bytes = zf.read(pairing.pdf)
                extraction = extract_native(pdf_bytes)
                if extraction.route != "digital":
                    continue
                gid = f"{report.batch}/{report.entity}/{pairing.invoice_no_raw}"
                group = groups[pairing.invoice_no_raw]
                results[gid] = verify_group(
                    group_id=gid,
                    group=group,
                    pdf=pairing.pdf,
                    extraction=extraction,
                    aliases=frozenset(aliases[group.payee_code]),
                    vendor_ocr=make_vendor_ocr(pdf_bytes, extraction.pdf_sha256),
                )
    return results
