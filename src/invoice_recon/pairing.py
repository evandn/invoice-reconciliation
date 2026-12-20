"""Stage 0.4–0.6 — tiered pairing, invoice groups, pre-flight report (spec §4).

Pairing is a tiered filename-suffix match, **exact first** on raw strings:
pre-normalizing punctuation would make the Olsen ``26-1220``/``26-1220.`` pair
ambiguous (spec §3.4). The ``Invoice #`` suffix alone identifies the PDF: the
``Property`` prefix is never consulted — two distinct ids that both suffix one
stem necessarily differ in length, so longest-match already breaks every
possible collision, and 19 correct corpus pairings would fail a prefix check
(``aficar2w…`` vs property ``aficar3w``). Residual ambiguity (identical ids
after the punct strip) hard-fails to the report.

Tier 3 — **guess** (ADR 0020): when file names leave a record and a PDF
unmatched (ledger ``IN50410`` → ``…Acme50410.pdf``, a typo, two
swapped files), the PDF's *content* can still pair them — it prints the full
id and the amount or vendor agrees. Finding those pairs reads PDFs, so it lives
in :mod:`.contentpair`; ``pair_folder`` applies the result it is given. The
review UI shows such a pairing as "Guessed PDF: <file>".

Pre-flight problems no longer stop a folder (ADR 0020): each group is verified
on its own when :attr:`GroupPairing.verifiable`; everything else is surfaced
for a human via :attr:`PairingReport.needs_attention`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from .ledger import FolderLedger, LedgerRow, WorkbookChecksum
from .zipwalk import StructureWarning

Tier = Literal["exact", "punct", "guess", "none"]

_TRAILING_PUNCT = ".,;: "
@dataclass(frozen=True)
class RowRef:
    """Row identity: (workbook, physical row index) — never content (§2)."""

    workbook: str
    row_idx: int


@dataclass(frozen=True)
class InvoiceGroup:
    """All rows in one folder sharing a **raw** ``Invoice #`` string — the unit
    of pairing, verification, review, and decision (§2)."""

    invoice_no_raw: str
    rows: tuple[LedgerRow, ...]

    @property
    def expected_total(self) -> Decimal:
        return sum((row.amount for row in self.rows), Decimal(0))

    @property
    def payee_code(self) -> str:
        return self.rows[0].payee_code

    @property
    def vendor(self) -> str:
        return self.rows[0].vendor

    @property
    def invoice_date(self) -> date:
        return self.rows[0].invoice_date

    @property
    def properties(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for row in self.rows:
            seen.setdefault(row.property_)
        return tuple(seen)

    @property
    def homogeneity_ok(self) -> bool:
        """Homogeneous in Vendor, Payee Code, Invoice Date (held 1,266/1,266).
        ``Property`` may legitimately vary (multi-property invoices)."""
        first = self.rows[0]
        return all(
            row.vendor == first.vendor
            and row.payee_code == first.payee_code
            and row.invoice_date == first.invoice_date
            for row in self.rows[1:]
        )


@dataclass(frozen=True)
class GroupPairing:
    """§2 ``GroupPairing`` contract core (+ payee_code for the Stage 0.7
    cross-batch duplicate check)."""

    invoice_no_raw: str
    payee_code: str
    rows: tuple[RowRef, ...]
    pdf: str | None  # full zip member name
    tier: Tier
    expected_total: Decimal
    homogeneity_ok: bool

    @property
    def verifiable(self) -> bool:
        """Verified on its own (ADR 0020): it has exactly one PDF and its rows
        agree on vendor, payee and date. Other groups are surfaced instead."""
        return self.pdf is not None and self.homogeneity_ok


@dataclass(frozen=True)
class PairingReport:
    """§2 ``PairingReport`` contract core — the pre-flight report."""

    batch: str
    entity: str
    groups: tuple[GroupPairing, ...]
    orphan_pdfs: tuple[str, ...]
    orphan_groups: tuple[str, ...]
    checksums: tuple[WorkbookChecksum, ...]
    warnings: tuple[StructureWarning, ...]
    hard_failures: tuple[str, ...]
    # Records claimed by more than one PDF: (invoice #, those PDFs). Each is
    # also a hard failure (see :func:`multi_pdf_failure`); the review UI
    # shows these grouped, with every PDF openable.
    multi_pdf_groups: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @property
    def needs_attention(self) -> bool:
        """True ⇒ something here needs a human (§4 Stage 0.6 as amended by
        ADR 0020). It no longer stops the folder: verifiable groups still
        verify, and the review UI surfaces each problem where it occurs."""
        return bool(self.orphan_pdfs or self.orphan_groups or self.hard_failures)


def build_groups(ledger: FolderLedger) -> dict[str, InvoiceGroup]:
    """Rows sharing a raw ``Invoice #``, across the folder's workbooks, in
    ledger order."""
    rows_by_id: dict[str, list[LedgerRow]] = defaultdict(list)
    for row in ledger.rows:
        rows_by_id[row.invoice_no_raw].append(row)
    return {
        invoice_no: InvoiceGroup(invoice_no_raw=invoice_no, rows=tuple(rows))
        for invoice_no, rows in rows_by_id.items()
    }


def strip_trailing_punct(invoice_no: str) -> str:
    return invoice_no.rstrip(_TRAILING_PUNCT)


def _pdf_stem(member_name: str) -> str:
    base = member_name.rsplit("/", 1)[-1]
    return base[: -len(".pdf")]  # extension already known case-insensitively


def _resolve(candidates: list[tuple[str, str]]) -> str | None:
    """Collision rule (§4 Stage 0.4): the longest matched suffix wins
    (``186784`` beats ``84``). Distinct ids sharing one matched length can
    only arise from the punct strip (``45545.``/``45545,``) — that residue is
    genuinely ambiguous. None ⇒ caller hard-fails; never guess."""
    longest = max(len(suffix) for _, suffix in candidates)
    finalists = [gid for gid, suffix in candidates if len(suffix) == longest]
    return finalists[0] if len(finalists) == 1 else None


def _match_pdf(
    stem: str, groups: dict[str, InvoiceGroup]
) -> tuple[str | None, Tier, list[str]]:
    """Returns (invoice id | None, tier, ambiguous finalists)."""
    stem_cf = stem.casefold()
    # Tier 1 — exact: the raw ledger id is a suffix of the stem. Never
    # pre-normalize here (Olsen dot pair, §5.4).
    exact = [(gid, gid) for gid in groups if stem_cf.endswith(gid.casefold())]
    if exact:
        chosen = _resolve(exact)
        return chosen, "exact", [g for g, _ in exact]
    # Tier 2 — punct: strip trailing punctuation from the ledger id only.
    punct = [
        (gid, stripped)
        for gid in groups
        if (stripped := strip_trailing_punct(gid)) != gid
        and stripped
        and stem_cf.endswith(stripped.casefold())
    ]
    if punct:
        chosen = _resolve(punct)
        return chosen, "punct", [g for g, _ in punct]
    return None, "none", []


def multi_pdf_failure(gid: str, pdfs: list[str] | tuple[str, ...]) -> str:
    """The hard-failure text for a record claimed by several PDFs."""
    return f"group {gid!r} matched by multiple PDFs: {list(pdfs)}"


def pair_folder(
    ledger: FolderLedger, content_pairs: Mapping[str, str] | None = None
) -> PairingReport:
    """Pair a folder's PDFs with its records. ``content_pairs`` ({record: pdf},
    from :func:`.contentpair.resolve_content_pairs`) adds tier 3; a pair whose
    record or PDF tiers 1–2 already matched is ignored."""
    folder = ledger.folder
    groups = build_groups(ledger)
    warnings: list[StructureWarning] = []
    hard_failures: list[str] = []

    for wb in ledger.workbooks:
        if not wb.checksum.ok:
            hard_failures.append(
                f"checksum failure: {wb.workbook} rows sum to {wb.checksum.expected} "
                f"but cached total is {wb.checksum.cached}"
            )
        if not wb.checksum.formula_ok:
            hard_failures.append(
                f"total cell is not a live =SUM in {wb.workbook}: {wb.checksum.formula!r}"
            )

    # Low-severity note: distinct ids colliding after punct-normalization —
    # same vendor, same printed number, legitimately distinct invoices (Olsen).
    by_stripped: dict[str, list[str]] = defaultdict(list)
    for gid in groups:
        by_stripped[strip_trailing_punct(gid).casefold()].append(gid)
    for collided in by_stripped.values():
        if len(collided) > 1:
            warnings.append(
                StructureWarning(
                    "punct-collision",
                    f"groups {collided} are distinct only by trailing punctuation",
                )
            )

    pdf_of_group: dict[str, list[tuple[str, Tier]]] = defaultdict(list)
    orphan_pdfs: list[str] = []
    for pdf in folder.pdf_names:
        stem = _pdf_stem(pdf)
        chosen, match_tier, finalists = _match_pdf(stem, groups)
        if chosen is not None:
            pdf_of_group[chosen].append((pdf, match_tier))
        elif finalists:
            hard_failures.append(
                f"ambiguous pairing for {pdf}: suffix matches {sorted(finalists)} "
                "with equal length — a human must resolve"
            )
        else:
            orphan_pdfs.append(pdf)

    # Tier 3 — guess, by content: only what tiers 1–2 left unmatched on both
    # sides (a stale stored pair can't take a file-name match away).
    for gid, pdf in (content_pairs or {}).items():
        if gid in groups and gid not in pdf_of_group and pdf in orphan_pdfs:
            pdf_of_group[gid].append((pdf, "guess"))
            orphan_pdfs.remove(pdf)

    pairings: list[GroupPairing] = []
    orphan_groups: list[str] = []
    multi_pdf_groups: list[tuple[str, tuple[str, ...]]] = []
    for gid, group in groups.items():
        if not group.homogeneity_ok:
            hard_failures.append(
                f"group {gid!r} is heterogeneous in vendor/payee/date — surfacing, not merging"
            )
        matches = pdf_of_group.get(gid, [])
        if len(matches) > 1:
            pdfs = tuple(m for m, _ in matches)
            multi_pdf_groups.append((gid, pdfs))
            hard_failures.append(multi_pdf_failure(gid, pdfs))
        paired_pdf: str | None = None
        tier: Tier = "none"
        if len(matches) == 1:
            paired_pdf, tier = matches[0]
        elif not matches:  # multi-match is already a hard failure, not an orphan
            orphan_groups.append(gid)
        pairings.append(
            GroupPairing(
                invoice_no_raw=gid,
                payee_code=group.payee_code,
                rows=tuple(RowRef(r.workbook, r.row_idx) for r in group.rows),
                pdf=paired_pdf,
                tier=tier,
                expected_total=group.expected_total,
                homogeneity_ok=group.homogeneity_ok,
            )
        )

    return PairingReport(
        batch=folder.batch_date,
        entity=folder.entity,
        groups=tuple(pairings),
        orphan_pdfs=tuple(orphan_pdfs),
        orphan_groups=tuple(orphan_groups),
        checksums=tuple(wb.checksum for wb in ledger.workbooks),
        warnings=tuple(warnings),
        hard_failures=tuple(hard_failures),
        multi_pdf_groups=tuple(multi_pdf_groups),
    )


def report_to_dict(report: PairingReport) -> dict[str, Any]:
    """JSON-shaped §2 contract; amounts serialize as strings."""
    return {
        "batch": report.batch,
        "entity": report.entity,
        "groups": [
            {
                "invoice_no_raw": g.invoice_no_raw,
                "payee_code": g.payee_code,
                "rows": [{"workbook": r.workbook, "row_idx": r.row_idx} for r in g.rows],
                "pdf": g.pdf,
                "tier": g.tier,
                "expected_total": str(g.expected_total),
                "homogeneity_ok": g.homogeneity_ok,
            }
            for g in report.groups
        ],
        "orphan_pdfs": list(report.orphan_pdfs),
        "orphan_groups": list(report.orphan_groups),
        "checksum": [
            {
                "workbook": c.workbook,
                "ok": c.ok,
                "expected": str(c.expected),
                "cached": str(c.cached),
            }
            for c in report.checksums
        ],
        "warnings": [{"code": w.code, "message": w.message} for w in report.warnings],
        "hard_failures": list(report.hard_failures),
        "multi_pdf_groups": [
            {"invoice_no": gid, "pdfs": list(pdfs)} for gid, pdfs in report.multi_pdf_groups
        ],
    }
