"""M2 acceptance test T11 (spec §13) — coherence-gated route classification."""

import zipfile
from pathlib import Path

import pytest

from invoice_recon.routing import Route, classify_pdf
from invoice_recon.zipwalk import Batch

from conftest import is_spec_batch


@pytest.fixture(scope="session")
def corpus_routes(corpus_batches: list[Batch]) -> dict[str, Route]:
    """Route for every PDF in the corpus, keyed by zip member name."""
    routes: dict[str, Route] = {}
    for batch in corpus_batches:
        with zipfile.ZipFile(batch.zip_path) as zf:
            for folder in batch.folders:
                for pdf in folder.pdf_names:
                    routes[pdf] = classify_pdf(zf.read(pdf))
    return routes


def test_t11_exactly_58_image_only(corpus_routes: dict[str, Route]) -> None:
    scans = [
        name
        for name, r in corpus_routes.items()
        if r.route == "scan" and is_spec_batch(name[:8])
    ]
    assert len(scans) == 58


def test_t11_garbled_wsf_pdfs_route_to_ocr(corpus_routes: dict[str, Route]) -> None:
    garbled = {
        name
        for name, r in corpus_routes.items()
        if r.route == "garbled" and is_spec_batch(name[:8])
    }
    assert garbled == {
        "05192026Payables/05192026AREPayable/201416WesternStatesFireWSF774548.pdf",
        "06022026Payables/06022026AREPayable/201416WesternStatesFireWSF777560.pdf",
    }
    for name in garbled:
        route = corpus_routes[name]
        # ~1,100 chars of gibberish: low clean ratio (≤ 0.45 under our clean-char
        # definition; spec measured ≤ 0.36 under its own), zero vocab hits —
        # far below every legitimate layer (≥ 0.77 / ≥ 11 hits).
        assert all(p.coherence.clean_ratio <= 0.45 for p in route.pages if p.coherence.chars >= 20)
        assert all(p.coherence.vocab_hits == 0 for p in route.pages)


def test_t11_sparse_but_valid_stays_digital(corpus_routes: dict[str, Route]) -> None:
    camelback = [name for name in corpus_routes if "Camelback" in name]
    assert camelback, "corpus contains Camelback PDFs"
    assert all(corpus_routes[name].route == "digital" for name in camelback)


def test_t11_junk_markers_flagged_without_downgrade(
    corpus_routes: dict[str, Route],
) -> None:
    junk = [name for name, r in corpus_routes.items() if r.junk_markers]
    assert len(junk) == 62
    assert all(corpus_routes[name].route == "digital" for name in junk)


def test_t11_all_routes_partition(corpus_routes: dict[str, Route]) -> None:
    spec = {n: r for n, r in corpus_routes.items() if is_spec_batch(n[:8])}
    assert len(spec) == 1266
    counts = {route: 0 for route in ("digital", "scan", "garbled")}
    for r in spec.values():
        counts[r.route] += 1
    assert counts["scan"] == 58 and counts["garbled"] == 2
    assert counts["digital"] == 1266 - 58 - 2
