"""M4 acceptance tests T15/T16 — scan & garbled verification via two-engine OCR."""

import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from invoice_recon.ledger import FolderLedger
from invoice_recon.verify import VERIFIED_BAND, GroupResult

from conftest import is_spec_batch


@pytest.fixture(scope="module")
def scan_results(
    corpus_ledgers: dict[str, FolderLedger],
) -> dict[str, GroupResult]:
    """Verify every scan/garbled-routed paired group in the corpus."""
    from invoice_recon.ocr import RapidOcrReader, TesseractReader
    from invoice_recon.ocrcache import OcrCache
    from invoice_recon.pairing import build_groups, pair_folder
    from invoice_recon.render import RenderCache
    from invoice_recon.routing import classify_pdf
    from invoice_recon.scanverify import verify_scanned_group
    from invoice_recon.vendor import alias_variants

    aliases: dict[str, set[str]] = {}
    for led in corpus_ledgers.values():
        for row in led.rows:
            aliases.setdefault(row.payee_code, set()).update(alias_variants(row.vendor))

    cache_root = Path(__file__).parent / ".cache"
    render_cache = RenderCache(cache_root / "renders", dpi=200)
    ocr_cache = OcrCache(cache_root / "ocr")
    rapid, tess = RapidOcrReader(), TesseractReader()

    results: dict[str, GroupResult] = {}
    for ledger in corpus_ledgers.values():
        report = pair_folder(ledger)
        groups = build_groups(ledger)
        with zipfile.ZipFile(ledger.folder.zip_path) as zf:
            for pairing in report.groups:
                if pairing.pdf is None:
                    continue
                pdf_bytes = zf.read(pairing.pdf)
                route = classify_pdf(pdf_bytes)
                if route.route == "digital":
                    continue
                gid = f"{report.batch}/{report.entity}/{pairing.invoice_no_raw}"
                group = groups[pairing.invoice_no_raw]
                results[gid] = verify_scanned_group(
                    group_id=gid,
                    group=group,
                    pdf=pairing.pdf,
                    pdf_bytes=pdf_bytes,
                    route=route,
                    aliases=frozenset(aliases[group.payee_code]),
                    render_cache=render_cache,
                    ocr_cache=ocr_cache,
                    readers=(rapid, tess),
                )
    return results


def test_scan_fixture_covers_all_non_digital_groups(
    scan_results: dict[str, GroupResult],
) -> None:
    spec = [gid for gid in scan_results if is_spec_batch(gid[:8])]
    assert len(spec) == 60  # 58 scans + 2 garbled


# T15 — Scanned splits via OCR: portions and totals located with high conf.


def test_t15_wsf782841_portions_and_total(scan_results: dict[str, GroupResult]) -> None:
    r = scan_results["06232026/SLF/WSF782841"]
    assert r.verdicts["amount"].verdict == "match"
    assert r.verdicts["amount"].bbox is not None
    portions = r.evidence["portions"]
    assert isinstance(portions, list)
    assert {amount for amount, _ in portions} == {"170.00", "600.00"}
    assert all(bbox is not None for _, bbox in portions)
    assert r.expected_total == Decimal("770.00")


def test_t15_wsf782848_all_four_portions(scan_results: dict[str, GroupResult]) -> None:
    r = scan_results["06232026/SLF/WSF782848"]
    assert r.expected_total == Decimal("2870.00")
    assert r.verdicts["amount"].verdict == "match"
    # Two agreeing engines keep OCR-earned confidence up to the verdict's own
    # semantic cap — corroboration confirms an assignment, it cannot outrank
    # it (the clamp that keeps sub-band subset evidence sub-band).
    assert r.verdicts["amount"].confidence >= VERIFIED_BAND
    portions = r.evidence["portions"]
    assert isinstance(portions, list)
    assert len(portions) == 4
    assert all(bbox is not None for _, bbox in portions)


def test_garbled_wsf_pdfs_verify_via_ocr(scan_results: dict[str, GroupResult]) -> None:
    garbled = [
        r
        for gid, r in scan_results.items()
        if r.route == "garbled" and is_spec_batch(gid[:8])
    ]
    assert len(garbled) == 2
    for r in garbled:
        assert r.verdicts["amount"].verdict == "match", r.group_id
        assert r.verdicts["invoice_no"].verdict == "match", r.group_id


def test_scan_matches_survive_a_weak_engine_dissent(
    scan_results: dict[str, GroupResult],
) -> None:
    # A scanned value the primary engine read equal to the independently-keyed
    # ledger reads as a match, not a single-source review — whether the second
    # engine corroborated it once its own box was re-OCR'd at region fidelity (a
    # total the coarse full-page pass missed, $750.00 / $1,085.00, or an id it
    # split, '26-41 995'), or merely stumbled on one glyph the near-certain
    # primary got right ('$045801' vs 'S045801', '1N274592' vs 'IN274592'). The
    # weaker engine's low-confidence dissent no longer forces a human review.
    for gid, field in [
        ("04212026/ARE/188", "amount"),
        ("05052026/SWF/26-41995", "invoice_no"),
        ("05122026/SLF/191", "amount"),
        ("04102026/ARE/S045801", "invoice_no"),
        ("05122026/AGR/IN274592", "invoice_no"),
    ]:
        v = scan_results[gid].verdicts[field]
        assert v.verdict == "match", gid
        assert v.confidence >= 0.90, (gid, v.confidence)


def test_date_column_never_assigned_as_invoice_number(
    scan_results: dict[str, GroupResult],
) -> None:
    # #PM97974's ledger id isn't printed (the scan shows 'PM64641'); the
    # Excel-blind fallback must surface a real printed id, never the neighbouring
    # 'Invoice Date' value '5/1/2026' just because it carries more digits.
    inv = scan_results["05292026/SLF/PM97974"].verdicts["invoice_no"]
    assert inv.verdict == "unverified"  # ledger id genuinely absent from the PDF
    assert inv.text is None or "/" not in inv.text  # never a date like 5/1/2026


def test_scan_amounts_overall(scan_results: dict[str, GroupResult]) -> None:
    matched = [r for r in scan_results.values() if r.verdicts["amount"].verdict == "match"]
    # Scans OCR at ≥0.998 on this corpus (§7 D4) — expect near-total coverage;
    # anything unmatched must degrade safely, never to a false verdict.
    assert len(matched) >= 55
    # No scan group reaches verified-mismatch: the corpus's one candidate
    # (17628, printed 5-22-26 read by a single engine vs ledger 5/27) is a
    # single-glyph human check, not a confident mismatch (§8).
    mismatched = [r.group_id for r in scan_results.values() if r.triage == "verified-mismatch"]
    assert mismatched == []
    seventeen = scan_results["05292026/SWF/17628"]
    assert seventeen.triage == "couldnt-verify"
    assert "single OCR source" in seventeen.verdicts["date"].detail


# T16 — Portion softness: unprinted portions on text-native splits are not
# discrepancies; the group-level check is authority.


def test_wsf_wrapped_letterhead_vendor_matches(
    scan_results: dict[str, GroupResult],
) -> None:
    # 'Western States' / 'Fire Protection Co.' wrap across two OCR lines and
    # the ledger adds a '(SO CAL)' qualifier — joined-pair matching + the
    # paren-stripped alias variant recover it (M6 walkthrough round 3).
    wsf = scan_results["04012026/ARE/WSF763815"]
    assert wsf.verdicts["vendor"].verdict == "match"


def test_smith_fire_dropped_zero_surfaces_printed_id(
    scan_results: dict[str, GroupResult],
) -> None:
    # §3.4 (added during the M6 walkthrough): AP keyed 1011099 but the scan
    # prints `Invoice No. 10011099` (both engines agree). Never a match —
    # but the printed id is surfaced, grounded, for the human to decide.
    smith = scan_results["04012026/AFI/1011099"]
    assert smith.verdicts["invoice_no"].verdict == "unverified"
    assert "10011099" in smith.verdicts["invoice_no"].detail
    assert smith.verdicts["invoice_no"].bbox is not None
    assert smith.triage == "couldnt-verify"


def test_t16_unprinted_portions_are_not_discrepancies(
    corpus_results: dict[str, GroupResult],
) -> None:
    elevator = corpus_results["07072026/AFI/100402284890"]
    assert elevator.amount_ladder_step == 1  # group Σ printed; portions absent
    assert elevator.verdicts["amount"].verdict == "match"
    assert elevator.triage != "verified-mismatch"

    multi_row = [r for r in corpus_results.values() if len(r.verdicts) and r.amount_ladder_step in (1, 2)]
    assert all(r.verdicts["amount"].verdict == "match" for r in multi_row)
