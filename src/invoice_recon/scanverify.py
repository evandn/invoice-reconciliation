"""M4 — scan/garbled verification via two independent OCR engines (spec §8).

The primary engine's tokens drive the same Stage 3–6 machinery as the digital
path; the second engine (different architecture ⇒ uncorrelated errors)
corroborates every matched value. A numeric value the engines disagree on is
a single-glyph escalation — capped confidence, human review, never
auto-resolved (§4 Stage 5, §5.4).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Callable

from .extract import Extraction, PageExtraction, pdf_sha256
from .fields import FieldCandidates
from .invmatch import unicode_fold
from .ocrcache import OcrCache, OcrReader
from .pairing import InvoiceGroup
from .render import RenderCache
from .routing import Route
from .tokens import Bbox, Token, split_line_token
from .vendor import match_vendor
from .verify import (
    VERIFIED_BAND,
    FieldVerdict,
    GroupResult,
    _verify_amount,
    _verify_date,
    _verify_invoice_no,
    source_lines_of,
    triage_of,
    vendor_candidates,
)

_SINGLE_SOURCE_CAP = 0.85  # §8: one-source-only ⇒ usable, lower support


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
    # Only spaces and thousands commas fold away. Currency marks and other
    # punctuation stay as separators on purpose: stripping them would glue
    # neighbors ('payment terms $045801' → 'terms045801'), and a value's lead
    # char would spuriously match the tail of an adjacent word. Value-internal
    # separators (a dropped hyphen) are recovered by the region re-OCR instead.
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
    verdict: FieldVerdict,
    value_text: str,
    primary: Extraction,
    second: Extraction,
    region_agrees: Callable[[int, Bbox, str], bool] | None = None,
) -> tuple[FieldVerdict, bool]:
    """§8 reconciliation on the OCR route: two agreeing engines keep the OCR
    confidence; when they disagree, weight them — a near-certain primary read
    of the ledger's own value stands, an unsure one is a human check.
    Returns the (possibly capped) verdict plus the raw agreement flag — the
    confidence clamp means agreement can no longer be inferred from the
    confidence value (a 0.85-capped subset landing reads the same either
    way), so evidence reporting needs the flag itself."""
    if verdict.verdict != "match" or verdict.page is None:
        return verdict, False
    ocr_conf = _conf_at(primary, verdict.page, verdict.bbox)
    agrees = _second_engine_agrees(value_text, verdict.page, second)
    # Full-page OCR is coarse — a total the second engine dropped page-wide can
    # still read cleanly when its own box is re-OCR'd at region fidelity (the
    # very read the explanation panel already shows). Corroborate there before
    # capping to single-source.
    if not agrees and region_agrees is not None and verdict.bbox is not None:
        agrees = region_agrees(verdict.page, verdict.bbox, value_text)
    if agrees:
        # Corroboration may never LIFT a verdict above its semantic cap: the
        # ladder's own confidence (0.85 subset evidence, 0.95 unlabeled,
        # 0.98 labeled) encodes assignment certainty that two agreeing OCR
        # engines cannot add to — without the clamp, a sub-band subset
        # landing would ride a 0.99 OCR read back over the verified band.
        confidence = min(verdict.confidence, ocr_conf) if ocr_conf else verdict.confidence
    elif ocr_conf >= VERIFIED_BAND and ocr_conf >= _conf_at(second, verdict.page, verdict.bbox):
        # Disagreement, but weight by confidence rather than let the weaker
        # engine veto: the primary read the ledger's exact value more
        # confidently than the dissenter and clears the verified band. That
        # near-certain read plus the independently-keyed ledger are
        # corroboration enough — Tesseract misreading 'S045801' as '$045801' at
        # lower confidence is its error, not a real ambiguity.
        confidence = min(verdict.confidence, ocr_conf)
    else:
        # The primary is itself unsure (or the dissenter is the more confident
        # reader) — a genuine single-source human check.
        confidence = min(verdict.confidence, ocr_conf or _SINGLE_SOURCE_CAP, _SINGLE_SOURCE_CAP)
    return replace(verdict, confidence=confidence), agrees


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

    def region_agrees(page: int, bbox: Bbox, value_text: str) -> bool:
        """Does the second engine read `value_text` when its own box is
        re-OCR'd at region fidelity? (pad matches server /api/region-read.)"""
        pad = 6
        region: Bbox = (
            max(0, bbox[0] - pad),
            max(0, bbox[1] - pad),
            min(1000, bbox[2] + pad),
            min(1000, bbox[3] + pad),
        )
        png = render_cache.page_png(pdf_bytes, sha, page)
        tokens = ocr_cache.read_page(second_reader, png, sha=sha, page=page, region=region)
        joined = _normalize_ocr(" ".join(t.text for t in tokens))
        return _normalize_ocr(value_text) in joined

    cands = FieldCandidates(primary)
    amount, ladder_step = _verify_amount(group, cands)
    amount, amount_agrees = _corroborate(
        amount, f"{group.expected_total:.2f}", primary, second, region_agrees
    )
    invoice_no = _verify_invoice_no(group, cands)
    invoice_no, invoice_agrees = _corroborate(
        invoice_no, group.invoice_no_raw, primary, second, region_agrees
    )
    date = _verify_date(group, cands, invoice_no.bbox, invoice_no.page)
    if date.verdict == "mismatch":
        # An OCR-only date mismatch may be a misread glyph (5-22 vs 5-27).
        # It stands only when the second engine independently reaches the
        # same conclusion; otherwise it is a single-glyph human check (§8).
        second_cands = FieldCandidates(second)
        second_inv = _verify_invoice_no(group, second_cands)
        second_date = _verify_date(group, second_cands, second_inv.bbox, second_inv.page)
        if not (second_date.verdict == "mismatch" and second_date.detail == date.detail):
            date = replace(
                date,
                confidence=min(date.confidence, _SINGLE_SOURCE_CAP),
                detail=date.detail + " — single OCR source, needs human glyph check",
            )
    vendor_match = match_vendor(aliases, source_lines_of(cands.lines))
    vendor = (
        FieldVerdict(
            "match",
            vendor_match.score / 100,
            "ocr",
            vendor_match.page,
            vendor_match.bbox,
            text=vendor_match.matched_text,
        )
        if vendor_match is not None
        else FieldVerdict("unverified", 0.4, "vendor string not found — soft flag")
    )

    verdicts = {"amount": amount, "invoice_no": invoice_no, "date": date, "vendor": vendor}
    triage = triage_of((amount, invoice_no, date))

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
                "amount": amount_agrees,
                "invoice_no": invoice_agrees,
            },
            "grounded": {k: v.bbox is not None for k, v in verdicts.items()},
            "vendor_candidates": vendor_candidates(aliases, cands),
        },
    )
