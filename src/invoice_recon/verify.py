"""Stages 4–6 for the text-native path: grounding, typed comparison, triage.

Excel enters here and only here (§4 Stage 5). Values are matched against
grounded candidates; anything unfound or ambiguous degrades to unverified —
a false match is the one unforgivable output (§1, §5.4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable, Literal

from . import gazetteer
from .extract import Extraction
from .fields import AmountCandidate, Candidate, DateCandidate, FieldCandidates, Line
from .invmatch import invoice_no_match
from .pairing import InvoiceGroup
from .parsing import DateReading
from .routing import RouteKind
from .tokens import Bbox, Token
from .vendor import SourceLine, match_vendor

Verdict = Literal["match", "mismatch", "unverified"]
Triage = Literal["verified", "verified-mismatch", "couldnt-verify"]

# Confidence by invoice-# tier depth (§8: format validity — deep tiers score low).
_TIER_CONFIDENCE = {
    "exact": 0.98,
    "unicode": 0.95,
    "case": 0.95,
    "separator": 0.92,
    "punct": 0.88,
    "paren-n": 0.88,
    "dash-n": 0.88,
    "prefix": 0.85,
    "leading-zero": 0.85,
}
# AP-decoration tiers sit below the verified band on a vendor's first
# occurrence (light review); once a human approves one, the payee template
# records the convention and they verify silently (§10 priors).
_AP_DECORATION_TIERS = frozenset({"punct", "paren-n", "dash-n"})
_TRUSTED_TIER_CONFIDENCE = 0.92

VendorOcrFn = Callable[[], "tuple[Token, ...]"]
"""Lazy OCR of the letterhead region → tokens with text, confidence, bbox."""

VERIFIED_BAND = 0.90  # §8: ≥0.90 verified · 0.60–0.90 light review · <0.60 no


def triage_of(core: tuple[FieldVerdict, ...]) -> Triage:
    """Stage 6 triage over the core fields (amount, invoice #, date). Err
    toward couldn't-verify — always (§5.4)."""
    if any(v.verdict == "mismatch" and v.confidence >= VERIFIED_BAND for v in core):
        return "verified-mismatch"
    if all(v.verdict == "match" for v in core) and min(v.confidence for v in core) >= VERIFIED_BAND:
        return "verified"
    return "couldnt-verify"


@dataclass(frozen=True)
class FieldVerdict:
    verdict: Verdict
    confidence: float
    detail: str = ""
    page: int | None = None
    bbox: Bbox | None = None  # where the PDF's own (assigned) value sits
    # Where the *Excel* value appears in the PDF, when it does — e.g. a
    # mismatched ledger date that turns out to be printed as the Due Date.
    excel_page: int | None = None
    excel_bbox: Bbox | None = None


@dataclass(frozen=True)
class GroupResult:
    """§2 ``GroupResult`` contract core."""

    group_id: str  # "<batch>/<entity>/<invoice_no_raw>"
    invoice_no_raw: str
    payee_code: str
    vendor: str  # ledger vendor string (stripped)
    pdf: str
    route: RouteKind
    expected_total: Decimal
    verdicts: dict[str, FieldVerdict]
    amount_ladder_step: int | None
    triage: Triage
    evidence: dict[str, object] = field(default_factory=dict)


def _positive_amount_label(context: str) -> bool:
    return bool(gazetteer.AMOUNT_POSITIVE.search(context)) and not gazetteer.AMOUNT_ANTI.search(
        context
    )


def _amount_label_text(cands: FieldCandidates, cand: Candidate) -> str:
    """Totals-chain labels sit far left of right-aligned values ('Amount Due
    ......... $2,692.36'), so amounts consider the whole line left of the
    value, plus the adjacent-label zone."""
    from .gazetteer import normalize_context

    line = cands.line_at(cand.page, cand.line_index)
    if line is None:
        return cand.context
    left_of_value = " ".join(t.text for t in line.tokens if t.bbox[2] <= cand.bbox[0])
    return f"{cand.context} {normalize_context(left_of_value)}"


def _is_target_amount(cands: FieldCandidates, c: AmountCandidate) -> bool:
    return _positive_amount_label(_amount_label_text(cands, c.candidate))


def _verify_amount(
    group: InvoiceGroup, cands: FieldCandidates
) -> tuple[FieldVerdict, int | None]:
    expected = group.expected_total

    # Step 1 — group Σ printed verbatim, sign-aware. A negative Σ may match a
    # bare positive print only when the page carries credit markup — a
    # sign-blind match against an ordinary positive amount would be a false
    # match (§4 Stage 5: negative Σ ↔ parenthesized/negative print).
    hits = [c for c in cands.amounts if c.value == expected]
    if not hits and expected < 0 and _page_has_credit_markup(cands):
        hits = [c for c in cands.amounts if c.value == -expected]
    if hits:
        best = max(hits, key=lambda c: (_is_target_amount(cands, c), c.candidate.bbox[1]))
        confidence = 0.98 if _is_target_amount(cands, best) else 0.95
        detail = "group-total"
        if expected < 0:
            detail = "group-total (credit memo)"
        return (
            FieldVerdict(
                "match", confidence, detail, best.candidate.page, best.candidate.bbox
            ),
            1,
        )

    # Step 2 — subset/line-item reconciliation: every row pays a distinct
    # printed line, property token corroborating when printed (entity prefix
    # dropped: ledger `agrazavo` ↔ printed `swfazavo` — compare from char 3).
    step2 = _subset_reconcile(group, cands)
    if step2 is not None:
        return step2, 2

    # Step 3 — grounded printed total exists and differs ⇒ mismatch; else
    # insufficient evidence.
    printed = _assigned_total(cands)
    if printed is not None:
        return (
            FieldVerdict(
                "mismatch",
                0.9,
                f"printed total {printed.value} != group sum {expected}",
                printed.candidate.page,
                printed.candidate.bbox,
            ),
            3,
        )
    return FieldVerdict("unverified", 0.3, "no grounded total found"), 3


def _page_has_credit_markup(cands: FieldCandidates) -> bool:
    joined = " ".join(line.text for line in cands.lines).lower()
    return "credit" in joined or "memo" in joined


def _assigned_total(cands: FieldCandidates) -> AmountCandidate | None:
    """Excel-blind amount-due assignment: labeled candidates only, lowest on
    the page wins (totals chain sits bottom-right, §A.7)."""
    labeled = [c for c in cands.amounts if _is_target_amount(cands, c)]
    if not labeled:
        return None
    return max(labeled, key=lambda c: (c.candidate.page, c.candidate.bbox[3]))


def _line_text(cands: FieldCandidates, page: int, line_index: int) -> str:
    line = cands.line_at(page, line_index)
    return line.text if line is not None else ""


def _subset_reconcile(
    group: InvoiceGroup, cands: FieldCandidates
) -> FieldVerdict | None:
    from rapidfuzz import fuzz

    line_items = [
        c
        for c in cands.amounts
        if not gazetteer.AMOUNT_POSITIVE.search(_amount_label_text(cands, c.candidate))
        and not gazetteer.AMOUNT_ANTI.search(c.candidate.context)
    ]
    def key_of(c: AmountCandidate) -> tuple[int, int]:
        return (c.candidate.page, c.candidate.line_index)

    used: set[tuple[int, int]] = set()
    matched: list[AmountCandidate] = []
    for row in group.rows:
        options = [c for c in line_items if c.value == row.amount and key_of(c) not in used]
        if not options:
            return None
        prop = row.property_[3:] if len(row.property_) > 3 else row.property_
        corroborated = [
            c
            for c in options
            if prop
            and fuzz.partial_ratio(
                prop.lower(), _line_text(cands, *key_of(c)).lower()
            )
            >= 75
        ]
        chosen = (corroborated or options)[0]
        used.add(key_of(chosen))
        matched.append(chosen)

    printed_total = _assigned_total(cands)
    # Count sibling line items in the same amount column (the printed total is
    # label-excluded already).
    columns = {c.candidate.bbox[0] for c in matched}
    total_lines = {
        (c.candidate.page, c.candidate.line_index)
        for c in line_items
        if any(abs(c.candidate.bbox[0] - x) <= 15 for x in columns)
    }
    n, m = len(group.rows), max(len(total_lines), len(group.rows))
    paid = sum((c.value for c in matched), Decimal(0))
    total_txt = f"{printed_total.value:,.2f}" if printed_total else "?"
    best = matched[0]
    return FieldVerdict(
        "match",
        0.9,
        f"pays {n} of {m} lines: {paid:,.2f} of {total_txt}",
        best.candidate.page,
        best.candidate.bbox,
    )


def _verify_invoice_no(
    group: InvoiceGroup, cands: FieldCandidates, deep_tier_trusted: bool = False
) -> FieldVerdict:
    tier_rank = {tier: rank for rank, tier in enumerate(_TIER_CONFIDENCE)}
    best: tuple[int, str, Candidate] | None = None
    for cand in cands.ids:
        if gazetteer.BANK_ANTI.search(cand.context):
            # Wire-block context — never an invoice # (T21). Routing/account
            # shapes are only decoys *with* this context (Blue Air's real
            # 9-digit id passes the ABA checksum by coincidence).
            continue
        text = cand.text.lstrip("#") if cand.text.startswith("#") else cand.text
        tier = invoice_no_match(group.invoice_no_raw, text)
        if tier is None:
            continue
        rank = tier_rank[tier]
        if best is None or rank < best[0]:
            best = (rank, tier, cand)
            if tier == "exact":
                break
    if best is None:
        # Excel-blind fallback: surface what the PDF *does* print under an
        # invoice label, grounded, so the reviewer sees the disagreement
        # (Smith Fire prints 10011099 where AP keyed 1011099 — §3.4).
        suggested = _assign_invoice_no(cands)
        if suggested is not None:
            return FieldVerdict(
                "unverified",
                0.4,
                f"ledger id not found; PDF prints {suggested.text!r} under an invoice label",
                suggested.page,
                suggested.bbox,
            )
        return FieldVerdict("unverified", 0.3, "ledger id not found in PDF")
    _, tier, cand = best
    confidence = _TIER_CONFIDENCE[tier]
    if deep_tier_trusted and tier in _AP_DECORATION_TIERS:
        confidence = max(confidence, _TRUSTED_TIER_CONFIDENCE)
    return FieldVerdict("match", confidence, tier, cand.page, cand.bbox)


def _assign_invoice_no(cands: FieldCandidates) -> Candidate | None:
    """Best invoice-number candidate from document evidence alone: a
    digit-heavy single token under a positive invoice label."""
    scored: list[tuple[int, Candidate]] = []
    for cand in cands.ids:
        if " " in cand.text or len(cand.text) < 4:
            continue
        digits = sum(c.isdigit() for c in cand.text)
        if digits < 4:
            continue
        if gazetteer.BANK_ANTI.search(cand.context):
            continue
        if not gazetteer.INVOICE_POSITIVE.search(cand.context):
            continue
        if gazetteer.INVOICE_ANTI.search(cand.context):
            continue
        scored.append((digits, cand))
    if not scored:
        return None
    return max(scored, key=lambda pair: pair[0])[1]


def _date_context_ok(context: str) -> bool:
    return not gazetteer.DATE_ANTI.search(context)


def _near(inner: Bbox | None, outer: Bbox | None, distance: int = 80) -> bool:
    if inner is None or outer is None:
        return False
    dx = max(outer[0] - inner[2], inner[0] - outer[2], 0)
    dy = max(outer[1] - inner[3], inner[1] - outer[3], 0)
    return dx + dy <= distance


def _verify_date(
    group: InvoiceGroup, cands: FieldCandidates, invoice_bbox: Bbox | None, invoice_page: int | None
) -> FieldVerdict:
    excel = group.invoice_date
    usable = [
        d
        for d in cands.dates
        if _date_context_ok(d.candidate.context)
        # Signature blocks label their date just `Date` — the word `Signature`
        # elsewhere on the same line is the reliable tell (Olsen, §A.2).
        and "signature"
        not in _line_text(cands, d.candidate.page, d.candidate.line_index).lower()
    ]

    # Grounded full-date match (singleton, year-carrying reading only —
    # ambiguity never resolves toward Excel, §4 Stage 5; yearless readings
    # carry a placeholder year and can never equal a real ledger date).
    for cand in usable:
        if (
            len(cand.readings) == 1
            and not cand.readings[0].month_only
            and not cand.readings[0].yearless
        ):
            if cand.readings[0].value == excel:
                labeled = bool(gazetteer.DATE_POSITIVE.search(cand.candidate.context))
                return FieldVerdict(
                    "match",
                    0.95 if labeled else 0.9,
                    "labeled" if labeled else "unlabeled",
                    cand.candidate.page,
                    cand.candidate.bbox,
                )
    # Month-level match — capped confidence (§4, T18) ⇒ light review band.
    for cand in usable:
        if len(cand.readings) == 1 and cand.readings[0].month_only:
            value = cand.readings[0].value
            if (value.year, value.month) == (excel.year, excel.month):
                return FieldVerdict(
                    "match", 0.75, "month-only", cand.candidate.page, cand.candidate.bbox
                )

    # No match: assign the invoice date Excel-blind — positive label first,
    # then co-location beneath the anchored invoice # (Rubicon, HGR).
    assigned = _assign_date(usable, invoice_bbox, invoice_page)
    if assigned is None:
        return FieldVerdict("unverified", 0.3, "no invoice date found")
    if len(assigned.readings) > 1:
        return FieldVerdict(
            "unverified",
            0.5,
            "ambiguous reading — never auto-resolved",
            assigned.candidate.page,
            assigned.candidate.bbox,
        )
    reading: DateReading = assigned.readings[0]
    if reading.month_only or reading.yearless:
        return FieldVerdict(
            "unverified", 0.5,
            "month-only, different month" if reading.month_only else "yearless date",
            assigned.candidate.page, assigned.candidate.bbox,
        )
    # The ledger's date often IS printed — just as a different field (Climatec
    # keyed the Due Date). Ground it so the reviewer sees both sides.
    excel_hit = next(
        (
            d
            for d in cands.dates
            if len(d.readings) == 1
            and not d.readings[0].month_only
            and not d.readings[0].yearless
            and d.readings[0].value == excel
        ),
        None,
    )
    detail = f"printed {reading.value.isoformat()} vs ledger {excel.isoformat()}"
    if excel_hit is not None and excel_hit.candidate.context:
        detail += f"; the ledger's date appears near '{excel_hit.candidate.context.strip()}'"
    return FieldVerdict(
        "mismatch",
        0.9,
        detail,
        assigned.candidate.page,
        assigned.candidate.bbox,
        excel_page=excel_hit.candidate.page if excel_hit else None,
        excel_bbox=excel_hit.candidate.bbox if excel_hit else None,
    )


def _assign_date(
    usable: list[DateCandidate], invoice_bbox: Bbox | None, invoice_page: int | None
) -> DateCandidate | None:
    """§A.2 priority: strong labels (`Invoice Date`, `Issued`) → bare `Date`
    (only as the whole label) → co-location under the anchored invoice #."""
    strong = [d for d in usable if gazetteer.DATE_POSITIVE.search(d.candidate.context)]
    if strong:
        return strong[0]
    bare = [
        d
        for d in usable
        if gazetteer.is_bare_date_label(d.candidate.left_tail, d.candidate.above)
    ]
    if bare:
        return bare[0]
    if invoice_bbox is not None:
        near = [
            d
            for d in usable
            if d.candidate.page == invoice_page and _near(d.candidate.bbox, invoice_bbox)
        ]
        if near:
            return near[0]
    return None


def _verify_vendor(
    group: InvoiceGroup,
    aliases: frozenset[str],
    cands: FieldCandidates,
    vendor_ocr: VendorOcrFn | None,
) -> FieldVerdict:
    # Native search spans every page — vendor names print in footers and
    # remit-to blocks as often as letterheads (soft corroboration, §A.7).
    native = match_vendor(
        aliases,
        [SourceLine(line.text, line.page, line.bbox) for line in cands.lines],
    )
    if native is not None:
        return FieldVerdict("match", native.score / 100, "native", native.page, native.bbox)
    # OCR the letterhead whenever native search fails: many vendors (ABM)
    # print a text-rich letterhead but their *name* only inside the graphic
    # logo, so a text-presence gate would wrongly skip them (§8
    # one-source-only). Results cache per (sha, region, engine) — the cost is
    # paid once per PDF, ever.
    if vendor_ocr is not None:
        tokens = vendor_ocr()
        ocr_match = match_vendor(
            aliases, [SourceLine(t.text, t.page, t.bbox) for t in tokens]
        )
        if ocr_match is not None:
            conf = max(
                (t.conf or 0.0 for t in tokens if t.text == ocr_match.line_text),
                default=0.0,
            )
            return FieldVerdict("match", conf, "ocr-logo", ocr_match.page, ocr_match.bbox)
    # Suggest the likeliest company-name line so the reviewer can confirm the
    # alias in one click (feeds the §10 template — the cold-start loop).
    suggestion = _suggest_vendor_line(cands)
    if suggestion is not None:
        return FieldVerdict(
            "unverified",
            0.4,
            f"vendor string not found; PDF prints {suggestion.text.strip()!r} in the "
            "letterhead — Use PDF to confirm it as an alias",
            suggestion.page,
            suggestion.bbox,
        )
    return FieldVerdict("unverified", 0.4, "vendor string not found — soft flag")


_LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:inc|llc|ltd|corp|corporation|company|co)\b\.?", re.IGNORECASE
)
_NOT_VENDOR_RE = re.compile(
    r"\b(?:bill to|ship to|sold to|remit|c/o|customer)\b", re.IGNORECASE
)


def _suggest_vendor_line(cands: FieldCandidates) -> Line | None:
    """Heuristic: the topmost page-1 line carrying a legal-suffix token that
    is not inside a bill-to/remit block — likeliest to be the issuing
    company's name (§A.7 warns those blocks name *other* companies)."""
    page_lines = [line for line in cands.lines if line.page == 1 and line.y_center < 400]
    for index, line in enumerate(page_lines):
        if not _LEGAL_SUFFIX_RE.search(line.text):
            continue
        neighborhood = " ".join(
            l.text for l in page_lines[max(0, index - 2) : index + 1]
        )
        if _NOT_VENDOR_RE.search(neighborhood):
            continue
        return line
    return None


def verify_group(
    *,
    group_id: str,
    group: InvoiceGroup,
    pdf: str,
    extraction: Extraction,
    aliases: frozenset[str],
    vendor_ocr: VendorOcrFn | None = None,
    deep_tier_trusted: bool = False,
) -> GroupResult:
    cands = FieldCandidates(extraction)

    amount, ladder_step = _verify_amount(group, cands)
    invoice_no = _verify_invoice_no(group, cands, deep_tier_trusted)
    date = _verify_date(group, cands, invoice_no.bbox, invoice_no.page)
    vendor = _verify_vendor(group, aliases, cands, vendor_ocr)

    verdicts = {"amount": amount, "invoice_no": invoice_no, "date": date, "vendor": vendor}
    triage = triage_of((amount, invoice_no, date))

    return GroupResult(
        group_id=group_id,
        invoice_no_raw=group.invoice_no_raw,
        payee_code=group.payee_code,
        vendor=group.vendor,
        pdf=pdf,
        route=extraction.route,
        expected_total=group.expected_total,
        verdicts=verdicts,
        amount_ladder_step=None if amount.verdict == "unverified" else ladder_step,
        triage=triage,
        evidence={
            "grounded": {k: v.bbox is not None for k, v in verdicts.items()},
            "tiers": {"invoice_no": invoice_no.detail},
            "junk_markers": extraction.junk_markers,
        },
    )
