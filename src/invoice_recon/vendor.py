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


def _clean(part: str) -> str:
    s = _LEGAL_RE.sub(" ", part.lower())
    s = _PUNCT_RE.sub(" ", s)
    return " ".join(s.split())


def alias_variants(vendor_string: str) -> frozenset[str]:
    """Both sides of dba/aka splits, legal suffixes stripped."""
    parts = _CONNECTOR_RE.split(vendor_string)
    variants = {_clean(p) for p in parts if _clean(p)}
    variants.add(_clean(vendor_string))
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


def match_vendor(aliases: frozenset[str], lines: list[SourceLine]) -> VendorMatch | None:
    best: VendorMatch | None = None
    for source in lines:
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
