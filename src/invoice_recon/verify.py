"""Stages 4–6 for the text-native path: grounding, typed comparison, triage.

Excel enters here and only here (§4 Stage 5). Values are matched against
grounded candidates; anything unfound or ambiguous degrades to unverified —
a false match is the one unforgivable output (§1, §5.4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Callable, Literal

from . import gazetteer
from .amounts import AmountAnalysis, analyze_amounts, is_intermediate_amount
from .amounts import is_target_amount as _is_target_amount
from .extract import Extraction
from .fields import AmountCandidate, Candidate, DateCandidate, FieldCandidates, Line
from .invmatch import invoice_no_match, unicode_fold
from .pairing import InvoiceGroup
from .parsing import DateReading, date_readings
from .routing import RouteKind
from .tokens import Bbox, Token, split_line_token
from .vendor import (
    MATCH_THRESHOLD,
    SourceLine,
    SourceWord,
    match_vendor,
    scored_candidates,
)

Verdict = Literal["match", "mismatch", "unverified"]
Triage = Literal["verified", "verified-mismatch", "couldnt-verify"]

# Confidence by invoice-# tier depth (§8: format validity — deep tiers score
# lower). The boundary is representation vs content (user rule: a printed
# value that *differs in content* from the ledger's always gets a human, no
# assumptions): encoding/case/separator folds are the same characters in a
# different dress and verify; tiers where characters are actually added or
# missing (AP decorations `45545.`/`(2)`/`-N`, known prefixes, leading
# zeros) sit below the verified band so the group lands in review with the
# printed value and the tier shown.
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

VendorOcrFn = Callable[[], "tuple[Token, ...]"]
"""Lazy OCR of the letterhead region → tokens with text, confidence, bbox."""

VERIFIED_BAND = 0.90  # §8: ≥0.90 verified · 0.60–0.90 light review · <0.60 no

# Subset/line-item reconciliation is evidence for a human, never a verdict:
# AP confirmed (2026-08-16, ADR 0018) that ledger groups paying a strict
# subset of an invoice's lines are presumptively keying errors, not partial
# payments — so a step-2 landing sits below the verified band and triages to
# couldn't-verify, with the pays-N-of-M framing and printed total preserved
# as the reviewer's evidence.
SUBSET_EVIDENCE_CONFIDENCE = 0.85


def triage_of(core: tuple[FieldVerdict, ...]) -> Triage:
    """Stage 6 triage over the core fields (amount, invoice #, date). Err
    toward couldn't-verify — always (§5.4)."""
    if any(v.verdict == "mismatch" and v.confidence >= VERIFIED_BAND for v in core):
        return "verified-mismatch"
    if all(v.verdict == "match" for v in core) and min(v.confidence for v in core) >= VERIFIED_BAND:
        return "verified"
    return "couldnt-verify"


@dataclass(frozen=True)
class ExcelHit:
    """One grounded place where the *Excel* value (or a near form of it)
    appears in the PDF — dashed-highlighted so a reviewer can see where the
    ledger entry likely came from (e.g. a mismatched ledger date printed as
    the Due Date, or a row amount inside a line-item table)."""

    page: int
    bbox: Bbox
    note: str = ""


@dataclass(frozen=True)
class FieldVerdict:
    verdict: Verdict
    confidence: float
    detail: str = ""
    page: int | None = None
    bbox: Bbox | None = None  # where the PDF's own (assigned) value sits
    text: str | None = None  # the raw PDF span behind bbox, exactly as printed
    excel_hits: tuple[ExcelHit, ...] = ()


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


def _verify_amount(
    group: InvoiceGroup, cands: FieldCandidates
) -> tuple[FieldVerdict, int | None]:
    expected = group.expected_total
    analysis = analyze_amounts(cands)
    assignment = analysis.assignment
    credit_ok = expected < 0 and _page_has_credit_markup(cands)

    def is_expected(value: Decimal) -> bool:
        # Sign-aware: a negative Σ may match a bare positive print only when
        # the page carries credit markup (§4 Stage 5: negative Σ ↔
        # parenthesized/negative print).
        return value == expected or (credit_ok and value == -expected)

    # Step 1 — the ledger Σ equals the document's own assigned amount due
    # (spec §4 Stage 5: Σ(rows) == amount-due/grand-total — the slot, never
    # "any number on the page").
    if assignment is not None and is_expected(assignment.value):
        detail = "group-total (credit memo)" if expected < 0 else "group-total"
        return (
            FieldVerdict(
                "match",
                0.98 if assignment.labeled else 0.95,
                detail,
                assignment.candidate.page,
                assignment.candidate.bbox,
                text=assignment.candidate.text,
            ),
            1,
        )

    if assignment is None:
        # The assigner abstained — role-gated equality still corroborates: a
        # Σ printed outside any line-item table, uncontradicted by any
        # assignment, is the label-less layout's total (Aeroscape's bare
        # totals stack). A summand-only equality never verifies.
        hits = [
            c
            for c in cands.amounts
            if is_expected(c.value)
            and (c.candidate.page, c.candidate.line_index) not in analysis.summand_lines
            # An anti-labeled occurrence (`Subtotal 500.00` with the real
            # total lost to a graphic) is a chain member, not corroboration.
            and not is_intermediate_amount(cands, c)
        ]
        if hits:
            best = max(hits, key=lambda c: (_is_target_amount(cands, c), c.candidate.bbox[1]))
            detail = "group-total (credit memo)" if expected < 0 else "group-total"
            return (
                FieldVerdict(
                    "match",
                    0.98 if _is_target_amount(cands, best) else 0.95,
                    detail,
                    best.candidate.page,
                    best.candidate.bbox,
                    text=best.candidate.text,
                ),
                1,
            )
        # No assignment and no non-summand equality: subset reconciliation is
        # reviewer evidence (ADR 0018), else insufficient evidence.
        step2 = _subset_reconcile(group, cands)
        if step2 is not None:
            return step2, 2
        return (
            FieldVerdict(
                "unverified",
                0.3,
                "no grounded total found",
                excel_hits=_row_amount_hits(group, cands),
            ),
            3,
        )

    # The assigned amount due differs from the ledger Σ. Subset reconciliation
    # runs as evidence either way (which lines the rows pay).
    step2 = _subset_reconcile(group, cands)

    if assignment.strength in ("strong", "moderate") and any(
        is_expected(v) for v in analysis.non_summand_values
    ):
        # The ledger amount does print — as a chain member or another field
        # (Athens: CURRENT CHARGES keyed, TOTAL AMOUNT DUE differs; a keyed
        # pre-tax subtotal). Never pick by Excel; surface both (§4 Stage 5).
        return (
            FieldVerdict(
                "unverified",
                0.55,
                f"ledger amount prints on the document, but its amount due is "
                f"{assignment.value:,.2f} — surfacing both",
                assignment.candidate.page,
                assignment.candidate.bbox,
                text=assignment.candidate.text,
                excel_hits=_equality_hits(group, cands, analysis, credit_ok),
            ),
            3,
        )

    if assignment.strength in ("strong", "moderate"):
        # A confidently assigned total that differs, with the ledger amount
        # printing nowhere outside line items ⇒ verified mismatch; the subset
        # framing rides along as the explanation of what the rows do pay.
        detail = f"printed total {assignment.value} != group sum {expected}"
        if step2 is not None:
            detail += f"; {step2.detail}"
        return (
            FieldVerdict(
                "mismatch",
                0.9,
                detail,
                assignment.candidate.page,
                assignment.candidate.bbox,
                text=assignment.candidate.text,
                excel_hits=step2.excel_hits if step2 is not None else _row_amount_hits(group, cands),
            ),
            3,
        )

    # Weak assignment — not enough to accuse (or to headline in a
    # surface-both claim). Subset evidence if it exists, else surface the
    # likeliest total softly, grounding any ledger-amount printings. A Σ that
    # prints outside any line-item table is not subset billing: it is the
    # disagreement itself (Graves 812503: `Outstanding Balance $1094.95` vs a
    # typo'd `Total 1094.45`), so the reviewer must see the likeliest total,
    # not a "pays 1 of 1 lines" match that echoes the ledger value.
    if step2 is not None and not any(is_expected(v) for v in analysis.non_summand_values):
        return step2, 2
    weak_hits = _equality_hits(group, cands, analysis, credit_ok)
    return (
        FieldVerdict(
            "unverified",
            0.4,
            f"no confident total; document's likeliest total is {assignment.value:,.2f}",
            assignment.candidate.page,
            assignment.candidate.bbox,
            text=assignment.candidate.text,
            excel_hits=weak_hits or _row_amount_hits(group, cands),
        ),
        3,
    )


def _equality_hits(
    group: InvoiceGroup, cands: FieldCandidates, analysis: AmountAnalysis, credit_ok: bool
) -> tuple[ExcelHit, ...]:
    """Ground every non-summand printing of the ledger Σ — where the keyed
    amount came from, for the surface-both presentation. Sign-aware like the
    ladder itself: the negated form counts only under credit markup. One hit
    per printed amount (the `$`-joined and bare spans share a line+value)."""
    expected = group.expected_total
    hits: list[ExcelHit] = []
    seen: set[tuple[int, int, Decimal]] = set()
    for c in cands.amounts:
        if not (c.value == expected or (credit_ok and c.value == -expected)):
            continue
        if (c.candidate.page, c.candidate.line_index) in analysis.summand_lines:
            continue
        key = (c.candidate.page, c.candidate.line_index, c.value)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            ExcelHit(
                c.candidate.page,
                c.candidate.bbox,
                f"the ledger amount ({expected:,.2f}) prints here as {c.value:,.2f}",
            )
        )
    return tuple(hits[:5])


def _row_amount_hits(group: InvoiceGroup, cands: FieldCandidates) -> tuple[ExcelHit, ...]:
    """Ground each ledger row amount where it prints (soft corroboration only
    — absence is never a discrepancy, T16)."""
    used: set[tuple[int, int, Bbox]] = set()
    hits: list[ExcelHit] = []
    for row in group.rows:
        for cand in cands.amounts:
            key = (cand.candidate.page, cand.candidate.line_index, cand.candidate.bbox)
            if cand.value == row.amount and key not in used:
                used.add(key)
                hits.append(
                    ExcelHit(
                        cand.candidate.page,
                        cand.candidate.bbox,
                        f"ledger row amount {row.amount:,.2f} printed here",
                    )
                )
                break
    return tuple(hits)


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
        SUBSET_EVIDENCE_CONFIDENCE,
        f"pays {n} of {m} lines: {paid:,.2f} of {total_txt}",
        best.candidate.page,
        best.candidate.bbox,
        text=printed_total.candidate.text if printed_total else best.candidate.text,
        # Every matched line item is a place a ledger row amount prints.
        excel_hits=tuple(
            ExcelHit(
                c.candidate.page,
                c.candidate.bbox,
                f"ledger row amount {c.value:,.2f} pays this line",
            )
            for c in matched
        ),
    )


def _verify_invoice_no(group: InvoiceGroup, cands: FieldCandidates) -> FieldVerdict:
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
        # (Smith Fire prints 10011099 where AP keyed 1011099 — §3.4). Near
        # forms of the ledger id (extension/truncation — never a match tier)
        # ground as Excel hits so the reviewer sees where AP's id came from.
        near = _ledger_id_hits(group.invoice_no_raw, cands)
        suggested = _assign_invoice_no(cands)
        if suggested is not None:
            return FieldVerdict(
                "unverified",
                0.4,
                f"ledger id not found; PDF prints {suggested.text!r} under an invoice label",
                suggested.page,
                suggested.bbox,
                text=suggested.text,
                excel_hits=near,
            )
        return FieldVerdict(
            "unverified", 0.3, "ledger id not found in PDF", excel_hits=near
        )
    _, tier, cand = best
    confidence = _TIER_CONFIDENCE[tier]
    return FieldVerdict("match", confidence, tier, cand.page, cand.bbox, text=cand.text)


_SEP_STRIP_RE = re.compile(r"[\s\-_/.,;:#]+")


def _ledger_id_hits(ledger_id: str, cands: FieldCandidates) -> tuple[ExcelHit, ...]:
    """Grounded near-forms of the ledger id: one string contains the other
    after folding (ledger `1032269` ⊂ printed `10322699`). Evidence for a
    human, never a match (§3.4: extension/truncation is not a tier)."""
    needle = _SEP_STRIP_RE.sub("", unicode_fold(ledger_id).casefold())
    if len(needle) < 4:
        return ()
    hits: list[ExcelHit] = []
    seen: set[tuple[int, Bbox]] = set()
    for cand in cands.ids:
        if " " in cand.text or gazetteer.BANK_ANTI.search(cand.context):
            continue  # single tokens only — keeps the dashed box tight
        hay = _SEP_STRIP_RE.sub("", unicode_fold(cand.text).casefold())
        if len(hay) < 4 or hay == needle:
            continue
        if needle in hay or hay in needle:
            key = (cand.page, cand.bbox)
            if key not in seen:
                seen.add(key)
                hits.append(
                    ExcelHit(cand.page, cand.bbox, f"near form of the ledger id: {cand.text!r}")
                )
    return tuple(hits[:5])


def _assign_invoice_no(cands: FieldCandidates) -> Candidate | None:
    """Best invoice-number candidate from document evidence alone: a
    digit-heavy single token under a positive invoice label."""
    scored: list[tuple[int, Candidate]] = []
    for cand in cands.ids:
        if " " in cand.text or len(cand.text) < 4:
            continue
        # A value that parses as a date is never the invoice number — else a
        # digit-rich '5/1/2026' outscores the real id and the panel shows a date
        # as the invoice number (#PM97974).
        if date_readings(cand.text):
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
    # A hard anti-label — a competing '<x> date', or a boilerplate decoy like
    # 'signature'/'printed' — always vetoes. The soft payment-terms 'due' ('due
    # on receipt') vetoes too, UNLESS the value is explicitly labeled an invoice
    # date: an adjacent terms line jammed into the context must not suppress a
    # date the letterhead plainly calls the invoice date (#9270).
    if gazetteer.DATE_HARD_ANTI.search(context):
        return False
    if gazetteer.DATE_ANTI.search(context) and not gazetteer.DATE_POSITIVE.search(context):
        return False
    return True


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
                    text=cand.candidate.text,
                )
    # Month-level match — capped confidence (§4, T18) ⇒ light review band.
    for cand in usable:
        if len(cand.readings) == 1 and cand.readings[0].month_only:
            value = cand.readings[0].value
            if (value.year, value.month) == (excel.year, excel.month):
                return FieldVerdict(
                    "match",
                    0.75,
                    "month-only",
                    cand.candidate.page,
                    cand.candidate.bbox,
                    text=cand.candidate.text,
                )

    # No match: assign the invoice date Excel-blind — positive label first,
    # then co-location beneath the anchored invoice # (Rubicon, HGR).
    assigned = _assign_date(usable, invoice_bbox, invoice_page)
    if assigned is None:
        return FieldVerdict(
            "unverified", 0.3, "no invoice date found", excel_hits=_excel_date_hits(excel, cands)
        )
    if len(assigned.readings) > 1:
        return FieldVerdict(
            "unverified",
            0.5,
            "ambiguous reading — never auto-resolved",
            assigned.candidate.page,
            assigned.candidate.bbox,
            text=assigned.candidate.text,
        )
    reading: DateReading = assigned.readings[0]
    if reading.month_only or reading.yearless:
        return FieldVerdict(
            "unverified", 0.5,
            "month-only, different month" if reading.month_only else "yearless date",
            assigned.candidate.page, assigned.candidate.bbox,
            text=assigned.candidate.text,
        )
    # The ledger's date often IS printed — just as a different field (Climatec
    # keyed the Due Date). Ground every occurrence so the reviewer sees where
    # the Excel value came from.
    excel_hits = _excel_date_hits(excel, cands)
    detail = f"printed {reading.value.isoformat()} vs ledger {excel.isoformat()}"
    if excel_hits and excel_hits[0].note:
        detail += f"; {excel_hits[0].note}"
    return FieldVerdict(
        "mismatch",
        0.9,
        detail,
        assigned.candidate.page,
        assigned.candidate.bbox,
        text=assigned.candidate.text,
        excel_hits=excel_hits,
    )


def _excel_date_hits(excel: date, cands: FieldCandidates) -> tuple[ExcelHit, ...]:
    """Every grounded printing of the ledger's exact date — anti-labeled
    candidates included on purpose: 'the ledger holds the Due Date' is the
    single most useful thing a reviewer can learn from a date mismatch."""
    hits: list[ExcelHit] = []
    seen: set[tuple[int, Bbox]] = set()
    for d in cands.dates:
        if (
            len(d.readings) == 1
            and not d.readings[0].month_only
            and not d.readings[0].yearless
            and d.readings[0].value == excel
        ):
            key = (d.candidate.page, d.candidate.bbox)
            if key in seen:
                continue
            seen.add(key)
            context = d.candidate.context.strip()
            note = f"the ledger's date appears near '{context}'" if context else ""
            hits.append(ExcelHit(d.candidate.page, d.candidate.bbox, note))
    return tuple(hits[:5])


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


def source_lines_of(lines: list[Line]) -> list[SourceLine]:
    """Native lines → positioned words, so vendor matches ground to exactly
    the words that matched — never the whole printed line."""
    return [
        SourceLine(tuple(SourceWord(t.text, t.bbox) for t in line.tokens), line.page)
        for line in lines
    ]


def ocr_source_lines(tokens: tuple[Token, ...]) -> list[SourceLine]:
    """OCR line tokens → one SourceLine of word-apportioned boxes each."""
    return [
        SourceLine(
            tuple(SourceWord(w.text, w.bbox) for w in split_line_token(t)), t.page
        )
        for t in tokens
    ]


def _overlaps(a: Bbox, b: Bbox) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _vendor_match_confidence(score: float) -> float:
    """A native window that cleared the match bar is a match, not a near-miss:
    map the score band [MATCH_THRESHOLD, 100] onto the verified band
    [0.90, 1.0], so a strong-but-imperfect name ('Electric Drain & Sewer
    Rooter' for ledger '… Rooter Service, Inc.') reads as matched rather than a
    light review. The raw score still shows in the explanation panel. Vendor is
    a soft signal (triage excludes it), so trusting a cleared bar is safe; the
    OCR-logo and scan paths keep their own lower, OCR-earned confidences."""
    span = 100.0 - MATCH_THRESHOLD
    if span <= 0:
        return 1.0
    return round(0.90 + 0.10 * min(score - MATCH_THRESHOLD, span) / span, 3)


def _verify_vendor(
    group: InvoiceGroup,
    aliases: frozenset[str],
    cands: FieldCandidates,
    vendor_ocr: VendorOcrFn | None,
) -> FieldVerdict:
    # Native search spans every page — vendor names print in footers and
    # remit-to blocks as often as letterheads (soft corroboration, §A.7).
    native = match_vendor(aliases, source_lines_of(cands.lines))
    if native is not None:
        return FieldVerdict(
            "match",
            _vendor_match_confidence(native.score),
            "native",
            native.page,
            native.bbox,
            text=native.matched_text,
        )
    # OCR the letterhead whenever native search fails: many vendors (ABM)
    # print a text-rich letterhead but their *name* only inside the graphic
    # logo, so a text-presence gate would wrongly skip them (§8
    # one-source-only). Results cache per (sha, region, engine) — the cost is
    # paid once per PDF, ever.
    if vendor_ocr is not None:
        tokens = vendor_ocr()
        ocr_match = match_vendor(aliases, ocr_source_lines(tokens))
        if ocr_match is not None:
            conf = max(
                (
                    t.conf or 0.0
                    for t in tokens
                    if ocr_match.bbox is not None
                    and t.page == ocr_match.page
                    and _overlaps(t.bbox, ocr_match.bbox)
                ),
                default=ocr_match.score / 100,
            )
            return FieldVerdict(
                "match",
                min(conf, ocr_match.score / 100),
                "ocr-logo",
                ocr_match.page,
                ocr_match.bbox,
                text=ocr_match.matched_text,
            )
    # Suggest the likeliest company-name line so the reviewer sees the
    # probable printed vendor at a glance (soft flag — never blocks).
    suggestion = _suggest_vendor_line(cands)
    if suggestion is not None:
        return FieldVerdict(
            "unverified",
            0.4,
            f"vendor string not found; PDF prints {suggestion.text.strip()!r} in the letterhead",
            suggestion.page,
            suggestion.bbox,
            text=suggestion.text.strip(),
        )
    return FieldVerdict("unverified", 0.4, "vendor string not found — soft flag")


_LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:inc|llc|ltd|corp|corporation|company|co)\b\.?", re.IGNORECASE
)
_NOT_VENDOR_RE = re.compile(
    r"\b(?:bill to|ship to|sold to|remit|c/o|customer)\b", re.IGNORECASE
)


# A letterhead line often prints the company name beside address/contact
# columns; the not-found hint should show the name alone. Words further apart
# than this are a different column block.
_HINT_COLUMN_GAP = 35  # 0–1000 page units


def _company_segment(line: Line) -> Line:
    """The column segment of `line` carrying the legal-suffix token — the
    letterhead name, not the address or contact column printed beside it
    ('Woodlawns Landscape Company', not '… Amy McConnell Net 30')."""
    segments: list[list[Token]] = []
    current: list[Token] = []
    for tok in line.tokens:  # already x-sorted
        if current and tok.bbox[0] - current[-1].bbox[2] > _HINT_COLUMN_GAP:
            segments.append(current)
            current = []
        current.append(tok)
    if current:
        segments.append(current)
    for seg in segments:
        if _LEGAL_SUFFIX_RE.search(" ".join(t.text for t in seg)):
            return Line(line.page, line.index, tuple(seg))
    return line


def _suggest_vendor_line(cands: FieldCandidates) -> Line | None:
    """Heuristic: the topmost page-1 line carrying a legal-suffix token that
    is not inside a bill-to/remit block — likeliest to be the issuing
    company's name (§A.7 warns those blocks name *other* companies). Narrowed
    to the name's own column so the hint doesn't span the contact block."""
    page_lines = [line for line in cands.lines if line.page == 1 and line.y_center < 400]
    for index, line in enumerate(page_lines):
        if not _LEGAL_SUFFIX_RE.search(line.text):
            continue
        neighborhood = " ".join(
            l.text for l in page_lines[max(0, index - 2) : index + 1]
        )
        if _NOT_VENDOR_RE.search(neighborhood):
            continue
        return _company_segment(line)
    return None


def verify_group(
    *,
    group_id: str,
    group: InvoiceGroup,
    pdf: str,
    extraction: Extraction,
    aliases: frozenset[str],
    vendor_ocr: VendorOcrFn | None = None,
) -> GroupResult:
    cands = FieldCandidates(extraction)

    amount, ladder_step = _verify_amount(group, cands)
    invoice_no = _verify_invoice_no(group, cands)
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
            "vendor_candidates": vendor_candidates(aliases, cands),
        },
    )


def vendor_candidates(
    aliases: frozenset[str], cands: FieldCandidates
) -> list[dict[str, object]]:
    """Top vendor windows by score, threshold or not — the explanation panel
    shows the reviewer exactly what the matcher saw and how close it came."""
    return [
        {
            "text": m.matched_text,
            "score": round(m.score, 1),
            "method": m.method,
            "page": m.page,
            "bbox": list(m.bbox) if m.bbox else None,
        }
        for m in scored_candidates(aliases, source_lines_of(cands.lines))
    ]
