"""M4 — scan/garbled verification via two independent OCR engines (spec §8).

The primary engine's tokens drive the same Stage 3–6 machinery as the digital
path; the second engine (different architecture ⇒ uncorrelated errors)
corroborates every matched value. A numeric value the engines disagree on is
a single-glyph escalation — capped confidence, human review, never
auto-resolved (§4 Stage 5, §5.4).
"""

from __future__ import annotations

from decimal import Decimal

from .extract import Extraction, PageExtraction, pdf_sha256
from .fields import FieldCandidates
from .invmatch import unicode_fold
from .ocrcache import OcrCache, OcrReader
from .pairing import InvoiceGroup
from .render import RenderCache
from .routing import Route
from .tokens import Bbox, Token
from .vendor import match_vendor
from .verify import (
    FieldVerdict,
    GroupResult,
    Triage,
    _verify_amount,
    _verify_date,
    _verify_invoice_no,
)

_SINGLE_SOURCE_CAP = 0.85  # §8: one-source-only ⇒ usable, lower support


def split_line_token(token: Token) -> list[Token]:
    """OCR line tokens ('WSF782848 04/22/2026 770.00') become word tokens with
    boxes apportioned by character position, so n-gram candidates work."""
    words = token.text.split()
    if len(words) <= 1:
        return [token]
    x0, y0, x1, y1 = token.bbox
    width = x1 - x0
    total = len(token.text)
    out: list[Token] = []
    cursor = 0
    for word in words:
        start = token.text.index(word, cursor)
        end = start + len(word)
        cursor = end
        out.append(
            Token(
                text=word,
                page=token.page,
                bbox=(
                    x0 + round(width * start / total),
                    y0,
                    x0 + round(width * end / total),
                    y1,
                ),
                source=token.source,
                conf=token.conf,
            )
        )
    return out


def ocr_extraction(
    pdf_bytes: bytes,
    sha: str,
    route: Route,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    reader: OcrReader,
) -> Extraction:
    pages: list[PageExtraction] = []
    for page_route in route.pages:
        png = render_cache.page_png(pdf_bytes, sha, page_route.page)
        raw = ocr_cache.read_page(reader, png, sha=sha, page=page_route.page)
        tokens = tuple(word for line in raw for word in split_line_token(line))
        pages.append(
            PageExtraction(
                page=page_route.page,
                kind=page_route.kind,
                tokens=tokens,
                coherence=page_route.coherence,
            )
        )
    return Extraction(
        pdf_sha256=sha, route=route.route, pages=tuple(pages), junk_markers=route.junk_markers
    )


def _normalize_ocr(text: str) -> str:
    return unicode_fold(text).casefold().replace(" ", "").replace(",", "")


def _second_engine_agrees(
    value_text: str, page: int, second: Extraction
) -> bool:
    needle = _normalize_ocr(value_text)
    if not needle:
        return False
    for p in second.pages:
        if p.page != page:
            continue
        joined = _normalize_ocr(" ".join(t.text for t in p.tokens))
        if needle in joined:
            return True
    return False


def _conf_at(extraction: Extraction, page: int | None, bbox: Bbox | None) -> float:
    """Min OCR confidence of tokens overlapping the matched region."""
    if page is None or bbox is None:
        return 0.0
    confs = [
        t.conf
        for p in extraction.pages
        if p.page == page
        for t in p.tokens
        if t.conf is not None
        and t.bbox[0] < bbox[2]
        and bbox[0] < t.bbox[2]
        and t.bbox[1] < bbox[3]
        and bbox[1] < t.bbox[3]
    ]
    return min(confs) if confs else 0.0


def _corroborate(
    verdict: FieldVerdict, value_text: str, primary: Extraction, second: Extraction
) -> FieldVerdict:
    """§8 reconciliation on the OCR route: agreement keeps the OCR confidence;
    a numeric disagreement is a single-glyph candidate — capped, for a human."""
    if verdict.verdict != "match" or verdict.page is None:
        return verdict
    ocr_conf = _conf_at(primary, verdict.page, verdict.bbox)
    if _second_engine_agrees(value_text, verdict.page, second):
        confidence = min(0.999, ocr_conf) if ocr_conf else verdict.confidence
    else:
        confidence = min(verdict.confidence, ocr_conf or _SINGLE_SOURCE_CAP, _SINGLE_SOURCE_CAP)
    return FieldVerdict(
        verdict.verdict, confidence, verdict.detail, verdict.page, verdict.bbox
    )


def _locate_portions(
    group: InvoiceGroup, cands: FieldCandidates
) -> list[tuple[str, Bbox | None]]:
    """Soft corroboration: ground each row amount to a distinct printed line
    where possible. Absence is never a discrepancy (T16)."""
    used: set[tuple[int, int]] = set()
    portions: list[tuple[str, Bbox | None]] = []
    for row in group.rows:
        found: Bbox | None = None
        for cand in cands.amounts:
            key = (cand.candidate.page, cand.candidate.line_index)
            if cand.value == row.amount and key not in used:
                used.add(key)
                found = cand.candidate.bbox
                break
        portions.append((f"{row.amount:.2f}", found))
    return portions


def verify_scanned_group(
    *,
    group_id: str,
    group: InvoiceGroup,
    pdf: str,
    pdf_bytes: bytes,
    route: Route,
    aliases: frozenset[str],
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    readers: tuple[OcrReader, OcrReader],
) -> GroupResult:
    primary_reader, second_reader = readers
    sha = pdf_sha256(pdf_bytes)
    primary = ocr_extraction(pdf_bytes, sha, route, render_cache, ocr_cache, primary_reader)
    second = ocr_extraction(pdf_bytes, sha, route, render_cache, ocr_cache, second_reader)

    cands = FieldCandidates(primary)
    amount, ladder_step = _verify_amount(group, cands)
    amount = _corroborate(amount, f"{group.expected_total:.2f}", primary, second)
    invoice_no = _verify_invoice_no(group, cands)
    invoice_no = _corroborate(invoice_no, group.invoice_no_raw, primary, second)
    date = _verify_date(group, cands, invoice_no.bbox, invoice_no.page)
    if date.verdict == "mismatch":
        # An OCR-only date mismatch may be a misread glyph (5-22 vs 5-27).
        # It stands only when the second engine independently reaches the
        # same conclusion; otherwise it is a single-glyph human check (§8).
        second_cands = FieldCandidates(second)
        second_inv = _verify_invoice_no(group, second_cands)
        second_date = _verify_date(group, second_cands, second_inv.bbox, second_inv.page)
        if not (second_date.verdict == "mismatch" and second_date.detail == date.detail):
            date = FieldVerdict(
                "mismatch",
                min(date.confidence, _SINGLE_SOURCE_CAP),
                date.detail + " — single OCR source, needs human glyph check",
                date.page,
                date.bbox,
            )
    vendor_match = match_vendor(aliases, [line.text for line in cands.lines])
    vendor = (
        FieldVerdict("match", vendor_match.score / 100, "ocr")
        if vendor_match is not None
        else FieldVerdict("unverified", 0.4, "vendor string not found — soft flag")
    )

    verdicts = {"amount": amount, "invoice_no": invoice_no, "date": date, "vendor": vendor}
    core = (amount, invoice_no, date)
    if any(v.verdict == "mismatch" and v.confidence >= 0.9 for v in core):
        triage: Triage = "verified-mismatch"
    elif all(v.verdict == "match" for v in core) and min(v.confidence for v in core) >= 0.9:
        triage = "verified"
    else:
        triage = "couldnt-verify"

    return GroupResult(
        group_id=group_id,
        invoice_no_raw=group.invoice_no_raw,
        payee_code=group.payee_code,
        vendor=group.vendor,
        pdf=pdf,
        route=route.route,
        expected_total=group.expected_total,
        verdicts=verdicts,
        amount_ladder_step=None if amount.verdict == "unverified" else ladder_step,
        triage=triage,
        evidence={
            "portions": _locate_portions(group, cands) if len(group.rows) > 1 else [],
            "readers_agree": {
                "amount": amount.confidence > _SINGLE_SOURCE_CAP,
                "invoice_no": invoice_no.confidence > _SINGLE_SOURCE_CAP,
            },
            "grounded": {k: v.bbox is not None for k, v in verdicts.items()},
        },
    )
