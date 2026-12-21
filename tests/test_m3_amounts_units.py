"""Unit fixtures for the amount assigner and ladder (ADR 0019) — synthetic
token layouts reproducing the failure classes found in adversarial review.
No corpus needed; every test builds its page from words."""

from decimal import Decimal

from invoice_recon.amounts import analyze_amounts
from invoice_recon.extract import Extraction, PageExtraction
from invoice_recon.fields import FieldCandidates
from invoice_recon.ledger import LedgerRow
from invoice_recon.pairing import InvoiceGroup
from invoice_recon.routing import Coherence
from invoice_recon.tokens import Token
from invoice_recon.verify import _verify_amount


def _page(lines: list[str], page: int = 1) -> PageExtraction:
    """Words become tokens left-to-right, 60 units per word, 30 per line."""
    tokens = []
    for row, line in enumerate(lines):
        x = 40
        for word in line.split():
            width = max(30, 9 * len(word))
            tokens.append(
                Token(
                    text=word,
                    page=page,
                    bbox=(x, 40 + 30 * row, x + width, 52 + 30 * row),
                    source="native",
                )
            )
            x += width + 12
    return PageExtraction(
        page=page,
        kind="digital",
        tokens=tuple(tokens),
        coherence=Coherence(chars=999, clean_ratio=1.0, vocab_hits=99),
    )


def _cands(*pages: PageExtraction) -> FieldCandidates:
    return FieldCandidates(
        Extraction(pdf_sha256="0" * 64, route="digital", pages=pages, junk_markers=False)
    )


def _group(amounts: list[str]) -> InvoiceGroup:
    from datetime import date

    rows = tuple(
        LedgerRow(
            workbook="wb.xlsx", row_idx=3 + i, location="L", city_raw="C",
            st="ST", invoice_date=date(2026, 8, 1), vendor_raw="V",
            payee_code_raw="v001", property_raw="xxxyyzzz",
            expense_account="5000", batch_no="1", invoice_no_raw="42",
            amount=Decimal(a), control="", batch="", unlabeled=(),
        )
        for i, a in enumerate(amounts)
    )
    return InvoiceGroup(invoice_no_raw="42", rows=rows)


def test_space_grouped_thousands_still_parse_on_sparse_lines() -> None:
    # 'Amount Due 1 432.75' only ever parses via the two-token join; the
    # phantom filter must not kill it (adversarial review, issue 1).
    cands = _cands(_page(["Consulting services rendered", "Amount Due 1 432.75"]))
    verdict, step = _verify_amount(_group(["1432.75"]), cands)
    assert verdict.verdict == "match"
    assert step == 1


def test_qty_rate_phantom_still_dropped_on_table_rows() -> None:
    # 'Roof repair 1 678.00 678.00' must not yield a 1678.00 candidate.
    cands = _cands(_page(["Roof repair 1 678.00 678.00", "Total 678.00"]))
    assert Decimal("1678.00") not in {c.value for c in cands.amounts}


def test_horizontal_totals_strip_is_not_a_table_row() -> None:
    # 'Subtotal 100.00 Tax 8.00 Total 108.00' on ONE line (adversarial
    # review, issue 2): correct keying verifies; keying the line item must
    # not silently verify against it.
    lines = [
        "Widget calibration service fee 100.00",
        "Subtotal 100.00 Tax 8.00 Total 108.00",
    ]
    ok, step = _verify_amount(_group(["108.00"]), _cands(_page(lines)))
    assert ok.verdict == "match" and step == 1
    keyed_item, _ = _verify_amount(_group(["100.00"]), _cands(_page(lines)))
    assert keyed_item.verdict != "match" or keyed_item.confidence < 0.9


def test_unlabeled_addition_coincidence_never_accuses() -> None:
    # 30 + 60 = 90 on a label-less test report (adversarial review, issue
    # 3): no totals label anywhere means no mismatch accusation.
    lines = ["Initial 30.00", "Drop 60.00", "Final 90.00"]
    verdict, _ = _verify_amount(_group(["55.00"]), _cands(_page(lines)))
    assert verdict.verdict == "unverified"


def test_anti_labeled_subtotal_never_corroborates() -> None:
    # Only 'Subtotal 500.00 / Tax 40.00' in the text layer (total lost to a
    # graphic); ledger keyed the pre-tax 500.00 (adversarial review, issue
    # 4): must not verify.
    lines = ["Subtotal 500.00", "Tax 40.00"]
    verdict, _ = _verify_amount(_group(["500.00"]), _cands(_page(lines)))
    assert verdict.verdict != "match"


def test_surface_both_needs_a_confident_assignment() -> None:
    # The keyed amount prints, a labeled amount due differs, arithmetic
    # corroborates the assignment — surface both, never a silent match.
    lines = [
        "Current Charges 564.94",
        "Payments Received 67.34",
        "Total Amount Due 497.60",
    ]
    verdict, _ = _verify_amount(_group(["564.94"]), _cands(_page(lines)))
    assert verdict.verdict == "unverified"
    assert "surfacing both" in verdict.detail
    assert verdict.excel_hits
    # One hit per printed amount, ledger amount named with its printed form.
    assert len(verdict.excel_hits) == 1
    assert "564.94" in verdict.excel_hits[0].note


def test_balance_chain_beats_total_due() -> None:
    # Total Due − Payment = Balance Due: the balance is the amount owed.
    lines = [
        "Service call 900.00",
        "Total Due 900.00",
        "Payment 400.00",
        "Balance Due 500.00",
    ]
    verdict, step = _verify_amount(_group(["500.00"]), _cands(_page(lines)))
    assert verdict.verdict == "match" and step == 1
    assert verdict.confidence == 0.98


def test_bare_total_outranks_qualified_section_total() -> None:
    # 'Materials Total' is a section total; the bare 'Total' below wins.
    lines = [
        "Materials Total 36.13",
        "Labor charge summary 175.00",
        "Total 211.13",
    ]
    analysis = analyze_amounts(_cands(_page(lines)))
    assert analysis.assignment is not None
    assert analysis.assignment.value == Decimal("211.13")


def _placed(rows: list[tuple[int, int, str]]) -> PageExtraction:
    """Words at explicit positions: (x, y, text) per line, words spaced as in
    `_page` — for layouts where column alignment matters."""
    tokens = []
    for x, y, line in rows:
        for word in line.split():
            width = max(30, 9 * len(word))
            tokens.append(
                Token(text=word, page=1, bbox=(x, y, x + width, y + 12), source="native")
            )
            x += width + 12
    return PageExtraction(
        page=1,
        kind="digital",
        tokens=tuple(tokens),
        coherence=Coherence(chars=999, clean_ratio=1.0, vocab_hits=99),
    )


def test_weak_total_with_ledger_sum_printed_surfaces_the_disagreement() -> None:
    # Graves 812503: the ledger 1094.95 prints under a `Total` column header
    # and as the Outstanding Balance, while a typo'd `Total 1094.45` closes the
    # itemized list and wins a weak assignment. That is not subset billing:
    # the reviewer must see 1094.45 (grounded) with both 1094.95 printings as
    # Excel hits — never a "pays 1 of 1 lines" match echoing the ledger value.
    page = _placed(
        [
            (400, 370, "Description Of Work"),
            (840, 370, "Total"),
            (40, 390, "The technician replaced the flush valve"),
            (819, 390, "$1094.95"),
            (40, 420, "Warranty: one year on connections."),
            (40, 600, "Labor $440"),
            (40, 615, "Material $580"),
            (40, 630, "Fuel $20"),
            (40, 645, "Admin $10"),
            (40, 660, "Sales tax $44.95"),
            (40, 676, "Total 1094.45"),
            (40, 709, "Outstanding Balance $1094.95"),
            (40, 738, "Late fees are $25.00 for invoices up to $500.00"),
            (40, 752, "and $50.00 for invoices $500.00 or greater."),
        ]
    )
    verdict, _ = _verify_amount(_group(["1094.95"]), _cands(page))
    assert verdict.verdict == "unverified"
    assert "pays" not in verdict.detail
    assert verdict.text == "1094.45"
    assert verdict.bbox is not None and verdict.bbox[1] == 676  # the typo'd Total
    assert len(verdict.excel_hits) == 2
    assert all("1,094.95" in hit.note for hit in verdict.excel_hits)
