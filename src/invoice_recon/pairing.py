"""Stage 0.4–0.6 — tiered pairing, invoice groups, pre-flight report (spec §4).

Pairing is a tiered filename-suffix match, **exact first** on raw strings:
pre-normalizing punctuation would make the Olsen ``26-1220``/``26-1220.`` pair
ambiguous (spec §3.4). The ``Property`` prefix is corroboration/tie-break only —
19 legitimate pairings fail it. Ambiguity hard-fails to the report; never guess.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from .ledger import FolderLedger, LedgerRow, WorkbookChecksum
from .zipwalk import StructureWarning

Tier = Literal["exact", "punct", "none"]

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
    prefix_ok: bool
    expected_total: Decimal
    homogeneity_ok: bool


@dataclass(frozen=True)
class PairingReport:
    """§2 ``PairingReport`` contract core — the blocking pre-flight gate."""

    batch: str
    entity: str
    groups: tuple[GroupPairing, ...]
    orphan_pdfs: tuple[str, ...]
    orphan_groups: tuple[str, ...]
    checksums: tuple[WorkbookChecksum, ...]
    warnings: tuple[StructureWarning, ...]
    hard_failures: tuple[str, ...]

    @property
    def blocking(self) -> bool:
        """True ⇒ a human resolves before anything downstream runs (§4 Stage 0.6)."""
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


def _prefix_ok(stem: str, group: InvoiceGroup) -> bool:
    stem_cf = stem.casefold()
    return any(p and stem_cf.startswith(p.casefold()) for p in group.properties)


def _resolve(
    stem: str,
    candidates: list[tuple[str, str]],  # (invoice id, matched suffix)
    groups: dict[str, InvoiceGroup],
) -> str | None:
    """Collision rule (§4 Stage 0.4): longest match first, then the
    Property-prefix tie-break. None ⇒ still ambiguous — caller hard-fails."""
    longest = max(len(suffix) for _, suffix in candidates)
    finalists = [gid for gid, suffix in candidates if len(suffix) == longest]
    if len(finalists) == 1:
        return finalists[0]
    corroborated = [gid for gid in finalists if _prefix_ok(stem, groups[gid])]
    if len(corroborated) == 1:
        return corroborated[0]
    return None


def _match_pdf(
    stem: str, groups: dict[str, InvoiceGroup]
) -> tuple[str | None, Tier, list[str]]:
    """Returns (invoice id | None, tier, ambiguous finalists)."""
    stem_cf = stem.casefold()
    # Tier 1 — exact: the raw ledger id is a suffix of the stem. Never
    # pre-normalize here (Olsen dot pair, §5.4).
    exact = [(gid, gid) for gid in groups if stem_cf.endswith(gid.casefold())]
    if exact:
        chosen = _resolve(stem, exact, groups)
        return (chosen, "exact", [g for g, _ in exact]) if chosen else (None, "exact", [g for g, _ in exact])
    # Tier 2 — punct: strip trailing punctuation from the ledger id only.
    punct = [
        (gid, stripped)
        for gid in groups
        if (stripped := strip_trailing_punct(gid)) != gid
        and stripped
        and stem_cf.endswith(stripped.casefold())
    ]
    if punct:
        chosen = _resolve(stem, punct, groups)
        return (chosen, "punct", [g for g, _ in punct]) if chosen else (None, "punct", [g for g, _ in punct])
    return None, "none", []


def pair_folder(ledger: FolderLedger) -> PairingReport:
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
                "and the Property prefix cannot break the tie"
            )
        else:
            orphan_pdfs.append(pdf)

    pairings: list[GroupPairing] = []
    orphan_groups: list[str] = []
    for gid, group in groups.items():
        if not group.homogeneity_ok:
            hard_failures.append(
                f"group {gid!r} is heterogeneous in vendor/payee/date — surfacing, not merging"
            )
        matches = pdf_of_group.get(gid, [])
        if len(matches) > 1:
            hard_failures.append(
                f"group {gid!r} matched by multiple PDFs: {[m for m, _ in matches]}"
            )
        paired_pdf: str | None = None
        tier: Tier = "none"
        prefix_ok = True
        if len(matches) == 1:
            paired_pdf, tier = matches[0]
            prefix_ok = _prefix_ok(_pdf_stem(paired_pdf), group)
            if not prefix_ok:
                warnings.append(
                    StructureWarning(
                        "prefix-mismatch",
                        f"{paired_pdf} pairs to {gid!r} on a unique suffix but no row "
                        f"property prefixes the filename (corroboration only — low severity)",
                    )
                )
        elif not matches:  # multi-match is already a hard failure, not an orphan
            orphan_groups.append(gid)
        pairings.append(
            GroupPairing(
                invoice_no_raw=gid,
                payee_code=group.payee_code,
                rows=tuple(RowRef(r.workbook, r.row_idx) for r in group.rows),
                pdf=paired_pdf,
                tier=tier,
                prefix_ok=prefix_ok,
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
                "prefix_ok": g.prefix_ok,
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
    }
