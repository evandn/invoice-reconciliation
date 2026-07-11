"""Stage 1 — coherence-gated route classification (spec §4).

A text layer is only trusted after the coherence gate: the corpus's two
garbled PDFs *have* ~1,100 chars of text, but it is gibberish (clean ratio
0.30–0.36, zero vocabulary hits) — while every legitimate layer measures
≥ 0.77 / ≥ 11 hits. Mail-merge junk markers are tagged so they never poison
label matching, but never downgrade the route.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

import pymupdf

PageKind = Literal["text", "image", "garbled"]
RouteKind = Literal["digital", "scan", "garbled"]

MIN_CHARS = 20  # below this a page is image-only
MIN_CLEAN_RATIO = 0.5  # garbled corpus pages: 0.30–0.36; legit: ≥ 0.77

_VOCAB = frozenset(
    """invoice invoices date dated total totals amount amounts due bill billing
    billed description payment payments account customer service services
    balance remit remittance number terms tax subtotal quantity price paid
    charge charges statement order purchase""".split()
)
_WORD_RE = re.compile(r"[A-Za-z]{3,}")
_CLEAN_CHARS = frozenset(
    " \t\r\n.,:;#$%&()[]{}<>-–—_/\\@'\"!?+*=|"
)
_JUNK_RE = re.compile(r"<<\w*~|~\w*>>")


@dataclass(frozen=True)
class Coherence:
    chars: int
    clean_ratio: float
    vocab_hits: int


@dataclass(frozen=True)
class PageRoute:
    page: int  # 1-based
    kind: PageKind
    coherence: Coherence


@dataclass(frozen=True)
class Route:
    """Per-PDF classification (§2): digital / scan / garbled."""

    route: RouteKind
    pages: tuple[PageRoute, ...]
    junk_markers: bool  # mail-merge junk tagged, route never downgraded


def measure_coherence(text: str) -> Coherence:
    chars = len(text.strip())
    if chars == 0:
        return Coherence(chars=0, clean_ratio=0.0, vocab_hits=0)
    clean = sum(1 for c in text if c.isalnum() or c in _CLEAN_CHARS)
    hits = sum(1 for w in _WORD_RE.findall(text) if w.lower() in _VOCAB)
    return Coherence(chars=chars, clean_ratio=clean / len(text), vocab_hits=hits)


def _page_kind(coherence: Coherence) -> PageKind:
    if coherence.chars < MIN_CHARS:
        return "image"
    if coherence.vocab_hits == 0 or coherence.clean_ratio < MIN_CLEAN_RATIO:
        return "garbled"
    return "text"


def route_from_kinds(kinds: list[PageKind]) -> RouteKind:
    """A PDF is digital if any page carries a coherent text layer (image pages
    within it still OCR per page); garbled if text exists but nowhere coherent;
    scan if there is no text at all."""
    if "text" in kinds:
        return "digital"
    if "garbled" in kinds:
        return "garbled"
    return "scan"


def classify_pdf(pdf_bytes: bytes) -> Route:
    pages: list[PageRoute] = []
    junk = False
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
        for index, page in enumerate(doc, start=1):
            text = page.get_text()
            junk = junk or bool(_JUNK_RE.search(text))
            coherence = measure_coherence(text)
            pages.append(PageRoute(page=index, kind=_page_kind(coherence), coherence=coherence))

    return Route(
        route=route_from_kinds([p.kind for p in pages]),
        pages=tuple(pages),
        junk_markers=junk,
    )
