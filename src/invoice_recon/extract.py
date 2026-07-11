"""Stage 2, Reader A — native text layer with per-word coordinates (spec §4).

Blind to Excel: nothing from the ledger reaches extraction (§5.4, T26).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import pymupdf

from .routing import Coherence, PageKind, RouteKind, _page_kind, measure_coherence
from .tokens import Token, normalize_bbox


@dataclass(frozen=True)
class PageExtraction:
    page: int  # 1-based
    kind: PageKind
    tokens: tuple[Token, ...]
    coherence: Coherence


@dataclass(frozen=True)
class Extraction:
    """§2 ``Extraction`` contract core."""

    pdf_sha256: str
    route: RouteKind
    pages: tuple[PageExtraction, ...]
    junk_markers: bool


def pdf_sha256(pdf_bytes: bytes) -> str:
    return hashlib.sha256(pdf_bytes).hexdigest()


def extract_native(pdf_bytes: bytes) -> Extraction:
    """One pass over the PDF: coherence-gated routing + native word tokens."""
    from .routing import _JUNK_RE, route_from_kinds

    pages: list[PageExtraction] = []
    junk = False
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
        for index, page in enumerate(doc, start=1):
            text = page.get_text()
            junk = junk or bool(_JUNK_RE.search(text))
            coherence = measure_coherence(text)
            kind = _page_kind(coherence)
            width, height = page.rect.width, page.rect.height
            tokens = tuple(
                Token(
                    text=word,
                    page=index,
                    bbox=normalize_bbox(x0, y0, x1, y1, width, height),
                    source="native",
                )
                for x0, y0, x1, y1, word, _block, _line, _word in page.get_text("words")
            )
            pages.append(
                PageExtraction(page=index, kind=kind, tokens=tokens, coherence=coherence)
            )

    return Extraction(
        pdf_sha256=pdf_sha256(pdf_bytes),
        route=route_from_kinds([p.kind for p in pages]),
        pages=tuple(pages),
        junk_markers=junk,
    )
