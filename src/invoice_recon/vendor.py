"""Vendor identity — soft signal only (spec §4 Stage 5, §A.5).

Identity is the payee code; strings drift (renames, dba/aka splits). The alias
set holds every ledger string seen for the code. Matching slides a token
window across each line (and across same-page line wraps — WSF prints
'Western States' / 'Fire Protection Co.' on two lines): the best-scoring
window wins and the highlight is that window's span, never the whole printed
line — letterhead lines carry invoice #s and dates the vendor box must not
cover. Wordmark-logo vendors (Rubicon) fall back to OCR on the letterhead.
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
_PUNCT_RE = re.compile(r"[^a-z0-9 ]+")
_PAREN_RE = re.compile(r"\([^)]*\)")

MATCH_THRESHOLD = 87.0
# Word-level phonetic gate: every alias token must find a window token this
# close (catches OCR-mangled spellings: 'Kirkegard' ↔ 'Kirkegaard').
_PHONETIC_TOKEN_MIN = 0.90


def _clean(part: str) -> str:
    # Apostrophes vanish (Cahill's ↔ Cahills), they never separate tokens;
    # '&' and 'and' are the same word ('PLUMBING & DRAIN' ↔ '… and Drain').
    s = part.lower().replace("'", "").replace("’", "").replace("&", " and ")
    s = _LEGAL_RE.sub(" ", s)
    s = _PUNCT_RE.sub(" ", s)
    return " ".join(s.split())


def alias_variants(vendor_string: str) -> frozenset[str]:
    """Both sides of dba/aka splits, legal suffixes stripped, each also
    without parenthesized AP qualifiers — '(Modesto)' in 'dba Preferred
    Plumbing and Drain (Modesto)' is a ledger region tag the letterhead
    never prints."""
    parts = [*_CONNECTOR_RE.split(vendor_string), vendor_string]
    variants: set[str] = set()
    for part in parts:
        variants.add(_clean(part))
        variants.add(_clean(_PAREN_RE.sub(" ", part)))
    return frozenset(v for v in variants if len(v) >= 3)


def _lead_token(alias: str) -> str | None:
    lead = alias.split()[0] if alias.split() else ""
    return lead if len(lead) >= 3 and not lead.isdigit() else None


def unique_lead_aliases(aliases_by_payee: dict[str, set[str]]) -> dict[str, set[str]]:
    """Wordmark logos often print only the distinctive lead of the name
    (RUBICON, ABM). A lead token owned by exactly one payee code across the
    whole ledger set is safe as a standalone alias; shared leads (two
    'Summit Fire' vendors, two 'Graves') stay ambiguous on purpose — a
    partial print must never bless the wrong sibling vendor."""
    owners: dict[str, set[str]] = {}
    for code, aliases in aliases_by_payee.items():
        for alias in aliases:
            lead = _lead_token(alias)
            if lead is not None:
                owners.setdefault(lead, set()).add(code)
    return {
        code: {
            lead
            for alias in aliases
            if (lead := _lead_token(alias)) is not None and len(owners[lead]) == 1
        }
        for code, aliases in aliases_by_payee.items()
    }


@dataclass(frozen=True)
class SourceWord:
    """One positioned word — the unit the highlight is built from."""

    text: str
    bbox: Bbox | None = None


@dataclass(frozen=True)
class SourceLine:
    """One visual line as positioned words, so a match grounds to exactly the
    words that matched."""

    words: tuple[SourceWord, ...]
    page: int | None = None

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass(frozen=True)
class VendorMatch:
    score: float  # 0–100 best window score
    matched_text: str  # the raw words of the winning window only
    method: str  # "window" (fuzzy) | "phonetic" (per-token Jaro-Winkler)
    page: int | None = None
    bbox: Bbox | None = None


def _words_bbox(words: list[SourceWord]) -> Bbox | None:
    boxes = [w.bbox for w in words if w.bbox is not None]
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def _phonetic_score(alias_tokens: list[str], window_tokens: list[str]) -> float:
    """Mean of each alias token's best Jaro-Winkler pairing in the window,
    gated so one unmatchable token sinks the whole window. Token counts must
    agree — this path exists for OCR-mangled *spellings* ('Kirkegard' ↔
    'Kirkegaard'), never for subset matches."""
    if len(alias_tokens) != len(window_tokens):
        return 0.0
    total = 0.0
    for a in alias_tokens:
        best = max(
            (jellyfish.jaro_winkler_similarity(a, w) for w in window_tokens),
            default=0.0,
        )
        if best < _PHONETIC_TOKEN_MIN:
            return 0.0
        total += best
    return 100 * total / len(alias_tokens)


def _contains_run(needle: list[str], haystack: list[str]) -> bool:
    """True when `needle` appears as a contiguous run of whole tokens inside
    `haystack` — the alias printed intact, extra neighboring words aside."""
    n = len(needle)
    if n == 0 or n > len(haystack):
        return False
    return any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


def _score_window(alias: str, alias_tokens: list[str], window_tokens: list[str]) -> tuple[float, str]:
    window_text = " ".join(window_tokens)
    # The alias printed intact — a contiguous run of whole tokens — is an exact
    # identity, not a near-miss: a trailing address or sentence word
    # ('Secure-A-Door to', 'R&H Mechanical, 1711') must not drag it below the
    # bar. Whole-token, never char-substring, so 'Ace Fire' can't ride
    # 'Ace Fireworks' (nor 'ABM' ride 'ABMISSION') to a false 100.
    if _contains_run(alias_tokens, window_text.split()):
        return 100.0, "window"
    fuzzy = float(fuzz.token_sort_ratio(alias, window_text))
    phonetic = _phonetic_score(alias_tokens, window_tokens)
    if phonetic > fuzzy:
        return phonetic, "phonetic"
    return fuzzy, "window"


def match_vendor(
    aliases: frozenset[str], lines: list[SourceLine]
) -> VendorMatch | None:
    """Best alias ↔ token-window pairing across all lines, or None below the
    threshold. The window (±1 of the alias length) keeps both the score and
    the highlight tied to the vendor words alone."""
    candidates = list(scored_candidates(aliases, lines, limit=1))
    if candidates and candidates[0].score >= MATCH_THRESHOLD:
        return candidates[0]
    return None


def scored_candidates(
    aliases: frozenset[str], lines: list[SourceLine], limit: int = 3
) -> list[VendorMatch]:
    """Top windows by score (even below threshold — the explanation panel
    shows near-misses so a reviewer sees what the matcher saw)."""
    best_by_key: dict[tuple[int | None, str], VendorMatch] = {}
    for stretch, page in _stretches(lines):
        words = [w for w in stretch if _clean(w.text)]
        if not words:
            continue
        cleaned = [_clean(w.text) for w in words]
        for alias in aliases:
            alias_tokens = alias.split()
            k = len(alias_tokens)
            for width in {max(1, k - 1), k, k + 1}:
                if width > len(words):
                    continue
                # A single-token alias (unique wordmark lead — 'RUBICON',
                # 'ABM') only counts standing alone: embedded occurrences
                # ('ABM Project #') are labels, not the letterhead identity.
                if k == 1 and (width != 1 or len(words) != 1):
                    continue
                for start in range(len(words) - width + 1):
                    window = words[start : start + width]
                    score, method = _score_window(
                        alias, alias_tokens, cleaned[start : start + width]
                    )
                    if score < 50:
                        continue
                    matched_text = " ".join(w.text for w in window)
                    key = (page, matched_text)
                    prior = best_by_key.get(key)
                    if prior is None or score > prior.score:
                        best_by_key[key] = VendorMatch(
                            score=score,
                            matched_text=matched_text,
                            method=method,
                            page=page,
                            bbox=_words_bbox(window),
                        )
    ranked = sorted(
        best_by_key.values(), key=lambda m: (-m.score, m.page or 0, (m.bbox or (0,))[0])
    )
    return ranked[:limit]


# A visual line often carries several layout columns (letterhead name on the
# left, address on the right). Words further apart than this are different
# columns — a window must never straddle the gap, or highlights span fields
# that have nothing to do with the vendor.
_COLUMN_GAP = 35  # 0–1000 page units


def _segments(line: SourceLine) -> list[list[SourceWord]]:
    segments: list[list[SourceWord]] = []
    current: list[SourceWord] = []
    for word in line.words:
        if (
            current
            and word.bbox is not None
            and current[-1].bbox is not None
            and word.bbox[0] - current[-1].bbox[2] > _COLUMN_GAP
        ):
            segments.append(current)
            current = []
        current.append(word)
    if current:
        segments.append(current)
    return segments


def _x_overlap(a: list[SourceWord], b: list[SourceWord]) -> bool:
    boxes_a = _words_bbox(a)
    boxes_b = _words_bbox(b)
    if boxes_a is None or boxes_b is None:
        return True  # unpositioned words can't be ruled out
    return boxes_a[0] < boxes_b[2] and boxes_b[0] < boxes_a[2]


# Wrapped-name joins are geometric, not reading-order: a stacked logo's two
# words ('CERTIFIED' / 'FIRE') can have an unrelated right-column line (a
# phone number) land *between* them in y-order, so "consecutive lines" would
# never pair them. Look a few lines ahead and require the pieces to be
# vertically adjacent (small gap or overlap) in the same column.
_JOIN_LOOKAHEAD = 3
_JOIN_MAX_GAP = 15  # 0–1000 page units between the boxes' vertical extents


def _vertically_adjacent(a: list[SourceWord], b: list[SourceWord]) -> bool:
    box_a = _words_bbox(a)
    box_b = _words_bbox(b)
    if box_a is None or box_b is None:
        return False
    if box_b[1] < box_a[1]:  # b starts above a — not a wrap continuation
        return False
    return box_b[1] - box_a[3] <= _JOIN_MAX_GAP


def _stretches(
    lines: list[SourceLine],
) -> list[tuple[list[SourceWord], int | None]]:
    """Column segments of each line, plus vertical joins of x-overlapping,
    vertically adjacent segments from nearby lines — company names wrap
    across visual lines (WSF prints 'Western States' / 'Fire Protection Co.'
    beside its address column); the join follows the *column*, so a window
    never absorbs the neighboring fields."""
    per_line = [(line, _segments(line)) for line in lines]
    out: list[tuple[list[SourceWord], int | None]] = []
    for line, segments in per_line:
        for segment in segments:
            out.append((segment, line.page))
    for i, (line_a, segs_a) in enumerate(per_line):
        for line_b, segs_b in per_line[i + 1 : i + 1 + _JOIN_LOOKAHEAD]:
            if line_a.page != line_b.page:
                break
            for seg_a in segs_a:
                for seg_b in segs_b:
                    if _x_overlap(seg_a, seg_b) and _vertically_adjacent(seg_a, seg_b):
                        out.append((seg_a + seg_b, line_a.page))
    return out
