"""Invoice-# comparison tiers (spec §4 Stage 5) — shallow first, tier recorded.

The ledger id is the link key, not ground truth. Deep tiers exist because AP
decorates ids (trailing punctuation, ``(N)`` dedupe, ``-N`` suffixes) and
printers mangle them (U+00AD dashes) — but a deep tier only fires after every
shallower one fails: All Pro's ``-1`` IS printed, so ``214410-1`` must match at
the exact tier, never at the ``-N`` strip.
"""

from __future__ import annotations

import re
import unicodedata

# Order matters — recorded tier is the shallowest that matches.
_DASH_CLASS = dict.fromkeys(
    [0x00AD, 0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212], "-"
)
_DASH_CLASS[0x00A0] = " "  # NBSP → space

# '.' is NOT a separator: trailing dots are AP decoration (the punct tier) and
# distinguish real ids (Olsen 26-1220 vs 26-1220.).
_SEPARATORS_RE = re.compile(r"[\s\-_/]+")
_PAREN_N_RE = re.compile(r"\(\d+\)$")
_DASH_N_RE = re.compile(r"-\d+$")
_KNOWN_PREFIXES = ("INV-", "INV", "#")


def unicode_fold(s: str) -> str:
    return unicodedata.normalize("NFKC", s).translate(_DASH_CLASS)


def _strip_separators(s: str) -> str:
    return _SEPARATORS_RE.sub("", s)


# Tiers under which the printed number still carries every character of the
# ledger id (letters included) — only these confirm a *guessed* PDF pairing
# (ADR 0020). `prefix` drops INV/#, `leading-zero` drops zeros: a PDF matched
# that way doesn't prove the file the filename-digits guess picked.
CONFIRMING_TIERS = frozenset({"exact", "unicode", "case", "separator"})


def confirms_full_id(verdict: str, tier: str | None) -> bool:
    """True when an invoice-# verdict shows the PDF prints the full ledger id."""
    return verdict == "match" and tier in CONFIRMING_TIERS


def invoice_no_match(ledger_id: str, printed: str) -> str | None:
    """Shallowest matching tier name, or None. Both sides fold progressively;
    AP-decoration strips apply to the *ledger* id (the decorated side)."""
    if ledger_id == printed:
        return "exact"

    lu, pu = unicode_fold(ledger_id), unicode_fold(printed)
    if lu == pu:
        return "unicode"

    lc, pc = lu.casefold(), pu.casefold()
    if lc == pc:
        return "case"

    ls, ps = _strip_separators(lc), _strip_separators(pc)
    if ls and ls == ps:
        return "separator"

    # AP decorations on the ledger side (§A.6), compared separator-stripped.
    punct_stripped = lc.rstrip(".,;:")
    if punct_stripped != lc and _strip_separators(punct_stripped) == ps:
        return "punct"

    paren_stripped = _PAREN_N_RE.sub("", lc)
    if paren_stripped != lc and _strip_separators(paren_stripped) == ps:
        return "paren-n"

    dash_stripped = _DASH_N_RE.sub("", lc)
    if dash_stripped != lc and _strip_separators(dash_stripped) == ps:
        return "dash-n"

    for prefix in _KNOWN_PREFIXES:
        pl = prefix.casefold()
        if ls.startswith(_strip_separators(pl)) and _strip_separators(pl):
            if ls[len(_strip_separators(pl)) :] == ps:
                return "prefix"
        if lc.startswith(pl) and _strip_separators(lc[len(pl) :]) == ps:
            return "prefix"

    lz, pz = ls.lstrip("0"), ps.lstrip("0")
    if lz and lz == pz and (ls != lz or ps != pz):
        return "leading-zero"

    return None
