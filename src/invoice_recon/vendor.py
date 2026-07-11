"""Vendor identity — soft flag only (spec §4 Stage 5, §A.5).

Identity is the payee code; strings drift (renames, dba/aka splits). The alias
set holds every ledger string seen for the code; matching strips dangling
connectors and legal suffixes, then token-fuzzy compares against page-1 lines.
Wordmark-logo vendors (Rubicon) fall back to OCR on the letterhead region.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import jellyfish
from rapidfuzz import fuzz

from .tokens import Bbox

_LEGAL_RE = re.compile(
    r"\b(?:inc|llc|ltd|corp|corporation|co|company|incorporated|lp|llp|pllc)\b\.?",
    re.IGNORECASE,
)
_CONNECTOR_RE = re.compile(r"\b(?:dba|aka|d/b/a|a/k/a)\b", re.IGNORECASE)
_PUNCT_RE = re.compile(r"[^a-z0-9& ]+")

MATCH_THRESHOLD = 85.0


_PAREN_RE = re.compile(r"\([^)]*\)")


def _clean(part: str) -> str:
    # Apostrophes vanish (Cahill's ↔ Cahills), they never separate tokens.
    s = part.lower().replace("'", "").replace("’", "")
    s = _LEGAL_RE.sub(" ", s)
    s = _PUNCT_RE.sub(" ", s)
    return " ".join(s.split())


def alias_variants(vendor_string: str) -> frozenset[str]:
    """Both sides of dba/aka splits, legal suffixes stripped, plus a variant
    without parenthesized AP qualifiers ('(SO CAL)' is a region tag, not part
    of the printed name)."""
    parts = _CONNECTOR_RE.split(vendor_string)
    variants = {_clean(p) for p in parts if _clean(p)}
    variants.add(_clean(vendor_string))
    variants.add(_clean(_PAREN_RE.sub(" ", vendor_string)))
    return frozenset(v for v in variants if len(v) >= 3)


@dataclass(frozen=True)
class SourceLine:
    """One searchable line with its location, so a vendor match can be
    highlighted in the PDF (wordmark logos included)."""

    text: str
    page: int | None = None
    bbox: Bbox | None = None


@dataclass(frozen=True)
class VendorMatch:
    score: float  # 0–100 fuzzy score of the best alias ↔ line pairing
    line_text: str
    page: int | None = None
    bbox: Bbox | None = None


def _merge_bbox(a: Bbox | None, b: Bbox | None) -> Bbox | None:
    if a is None or b is None:
        return a or b
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def match_vendor(aliases: frozenset[str], lines: list[SourceLine]) -> VendorMatch | None:
    # Company names wrap across visual lines (WSF prints 'Western States' /
    # 'Fire Protection Co.' on two): also try consecutive-line joins.
    joined_pairs = [
        SourceLine(
            f"{a.text} {b.text}",
            a.page,
            _merge_bbox(a.bbox, b.bbox) if a.page == b.page else a.bbox,
        )
        for a, b in zip(lines, lines[1:])
        if a.page == b.page
    ]
    best: VendorMatch | None = None
    for source in list(lines) + joined_pairs:
        line = _clean(source.text)
        if len(line) < 3:
            continue
        for alias in aliases:
            score = float(fuzz.token_set_ratio(alias, line))
            if score < MATCH_THRESHOLD:
                # Phonetic hedge (ADR 0008, user-chosen): catches OCR-mangled
                # spellings token fuzzy misses ("Kirkegard" ↔ "Kirkegaard").
                # Strict cut — Jaro-Winkler is loose on prefix-similar names.
                jw = jellyfish.jaro_winkler_similarity(alias, line)
                if jw >= 0.92:
                    score = 100 * jw
            if score >= MATCH_THRESHOLD and (best is None or score > best.score):
                best = VendorMatch(
                    score=score, line_text=source.text, page=source.page, bbox=source.bbox
                )
    return best
