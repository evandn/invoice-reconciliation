"""M2 — render cache and reader seams (full OCR verification lands in M4)."""

import hashlib
import zipfile
from pathlib import Path

import pytest

from invoice_recon.extract import extract_native
from invoice_recon.render import RenderCache

DIGITAL_PDF = "06022026Payables/06022026AGRPayable/agrutslsGlassMasters45545.pdf"
SCAN_PDF = "06232026Payables/06232026SLFPayable/slfcafolWesternStatesFireWSF782841.pdf"


@pytest.fixture(scope="module")
def digital_bytes(corpus_zips: list[Path]) -> bytes:
    zip_path = next(p for p in corpus_zips if p.name.startswith("06022026"))
    with zipfile.ZipFile(zip_path) as zf:
        return zf.read(DIGITAL_PDF)


@pytest.fixture(scope="module")
def scan_bytes(corpus_zips: list[Path]) -> bytes:
    zip_path = next(p for p in corpus_zips if p.name.startswith("06232026"))
    with zipfile.ZipFile(zip_path) as zf:
        return zf.read(SCAN_PDF)


def test_reader_a_native_tokens(digital_bytes: bytes) -> None:
    extraction = extract_native(digital_bytes)
    assert extraction.pdf_sha256 == hashlib.sha256(digital_bytes).hexdigest()
    assert extraction.route == "digital"
    tokens = extraction.pages[0].tokens
    assert tokens
    assert all(t.source == "native" for t in tokens)
    assert all(0 <= v <= 1000 for t in tokens for v in t.bbox)
    assert any("45545" in t.text for t in tokens)  # the invoice number is on the page


def test_render_cache_renders_once(tmp_path: Path, scan_bytes: bytes) -> None:
    cache = RenderCache(tmp_path, dpi=200)
    sha = hashlib.sha256(scan_bytes).hexdigest()
    png_first = cache.page_png(scan_bytes, sha, page=1)
    assert png_first[:8] == b"\x89PNG\r\n\x1a\n"
    files_after_first = sorted(tmp_path.rglob("*.png"))
    png_second = cache.page_png(scan_bytes, sha, page=1)
    assert png_second == png_first
    assert sorted(tmp_path.rglob("*.png")) == files_after_first  # cache hit, no re-render


def test_reader_b_both_engines_read_a_scan(tmp_path: Path, scan_bytes: bytes) -> None:
    from invoice_recon.ocr import RapidOcrReader, TesseractReader

    cache = RenderCache(tmp_path, dpi=200)
    sha = hashlib.sha256(scan_bytes).hexdigest()
    png = cache.page_png(scan_bytes, sha, page=1)

    for reader in (RapidOcrReader(), TesseractReader()):
        tokens = reader.read_page(png, page=1)
        assert tokens, f"{reader.source} produced no tokens"
        assert all(t.source == reader.source for t in tokens)
        assert all(0 <= v <= 1000 for t in tokens for v in t.bbox)
        assert all(t.conf is not None for t in tokens)
        joined = " ".join(t.text for t in tokens)
        assert any(ch.isdigit() for ch in joined)


def test_tesseract_reader_degrades_when_binary_absent(
    tmp_path: Path, scan_bytes: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No vendored/installed Tesseract must not crash a review: the second
    reader returns nothing and RapidOCR carries the scan alone (ADR 0017)."""
    from invoice_recon import ocr

    monkeypatch.setattr(ocr, "_TESSERACT_CMD", None)
    cache = RenderCache(tmp_path, dpi=200)
    sha = hashlib.sha256(scan_bytes).hexdigest()
    png = cache.page_png(scan_bytes, sha, page=1)

    assert ocr.TesseractReader().read_page(png, page=1) == ()
