"""M1 acceptance tests T6–T10 (spec §13) — tiered pairing and grouping."""

from decimal import Decimal

from invoice_recon.ledger import FolderLedger
from invoice_recon.pairing import GroupPairing, PairingReport, pair_folder

from conftest import is_spec_batch


def _pdf_base(pairing: GroupPairing) -> str:
    assert pairing.pdf is not None
    return pairing.pdf.rsplit("/", 1)[-1]


def _by_invoice(reports: list[PairingReport]) -> dict[tuple[str, str, str], GroupPairing]:
    return {
        (r.batch, r.entity, g.invoice_no_raw): g for r in reports for g in r.groups
    }


# T6 — Pairing: 1,266/1,266 unique; suffix match on raw strings including
# internal spaces; longest match; uppercase .PDF paired.


def test_t6_all_pdfs_pair_uniquely(corpus_reports: list[PairingReport]) -> None:
    for report in corpus_reports:
        assert report.orphan_pdfs == (), (report.batch, report.entity, report.orphan_pdfs)
        assert report.orphan_groups == (), (report.batch, report.entity, report.orphan_groups)
        assert report.hard_failures == (), (report.batch, report.entity, report.hard_failures)
    pairings = [g for r in corpus_reports if is_spec_batch(r.batch) for g in r.groups]
    assert len(pairings) == 1266
    pdfs = [g.pdf for g in pairings]
    assert len(set(pdfs)) == 1266  # strictly 1:1


def test_t6_specific_pairings(corpus_reports: list[PairingReport]) -> None:
    by_pdf = {
        _pdf_base(g): g.invoice_no_raw for r in corpus_reports for g in r.groups
    }
    assert by_pdf["slfcapadHiddenEye3QTR 26 030.pdf"] == "3QTR 26 030"
    assert by_pdf["201418BayCityW332200.pdf"] == "W332200"
    assert by_pdf["slfcamodVortex47 - 2250408.pdf"] == "47 - 2250408"
    assert by_pdf["slfcalawStateofCalE 2295181 SA.pdf"] == "E 2295181 SA"


def test_t6_uppercase_pdf_extension_pairs(corpus_reports: list[PairingReport]) -> None:
    upper = [
        g for r in corpus_reports for g in r.groups
        if g.pdf is not None and g.pdf.endswith(".PDF")
    ]
    assert upper, "corpus contains .PDF members and they must pair"


# T7 — Tiers recorded; exact tier pairs 1,265; the one punct-tier case; the
# Olsen trailing-dot pair stays unambiguous at the exact tier.


def test_t7_tier_totals(corpus_reports: list[PairingReport]) -> None:
    pairings = [g for r in corpus_reports if is_spec_batch(r.batch) for g in r.groups]
    tiers = {
        t: sum(1 for g in pairings if g.tier == t) for t in ("exact", "punct", "guess")
    }
    assert tiers["exact"] == 1265
    assert tiers["punct"] == 1
    assert tiers["guess"] == 0  # ADR 0020's guess tier never fires on a clean corpus


def test_t7_glass_masters_pairs_at_punct_tier(
    corpus_reports: list[PairingReport],
) -> None:
    g = _by_invoice(corpus_reports)[("06022026", "AGR", "45545.")]
    assert _pdf_base(g) == "agrutslsGlassMasters45545.pdf"
    assert g.tier == "punct"


def test_t7_olsen_dot_pair_unambiguous_at_exact_tier(
    corpus_reports: list[PairingReport],
) -> None:
    plain = _by_invoice(corpus_reports)[("05272026", "AGR", "26-1220")]
    dotted = _by_invoice(corpus_reports)[("05272026", "AGR", "26-1220.")]
    assert _pdf_base(plain).endswith("26-1220.pdf") and not _pdf_base(plain).endswith("26-1220..pdf")
    assert _pdf_base(dotted).endswith("26-1220..pdf")
    assert plain.tier == "exact" and dotted.tier == "exact"
    assert plain.expected_total == Decimal("1432.75")
    assert dotted.expected_total == Decimal("1998.50")


def test_t7_punct_collision_noted_low_severity(
    corpus_reports: list[PairingReport],
) -> None:
    olsen = next(
        r for r in corpus_reports if r.batch == "05272026" and r.entity == "AGR"
    )
    notes = [w for w in olsen.warnings if w.code == "punct-collision"]
    assert len(notes) == 1
    assert "26-1220" in notes[0].message


# T8 — Suffix collision: `…186784.pdf`→`186784` (longest matched suffix wins),
# `…84.pdf`→`84`; no ambiguity error, no Property consulted.


def test_t8_suffix_collision_longest_wins(corpus_reports: list[PairingReport]) -> None:
    are = next(r for r in corpus_reports if r.batch == "06022026" and r.entity == "ARE")
    assert are.hard_failures == ()
    by_invoice = {g.invoice_no_raw: g for g in are.groups}
    assert _pdf_base(by_invoice["186784"]) == "201672ClassicLandscape186784.pdf"
    assert _pdf_base(by_invoice["84"]) == "201404CoastLandscaping84.pdf"


# T9 (revised) — pairing never consults the Property prefix: the 19 pairings
# whose filename disagrees with every row property (e.g. `aficar2w…` vs
# property `aficar3w`) pair silently, with no prefix warnings anywhere.


def test_t9_prefix_never_consulted(corpus_reports: list[PairingReport]) -> None:
    advanco = next(
        g
        for r in corpus_reports
        for g in r.groups
        if g.pdf is not None and g.pdf.endswith("aficar2wAdvancoFire41811-1.pdf")
    )
    assert advanco.invoice_no_raw == "41811-1"
    assert advanco.tier == "exact"
    assert not any(
        w.code == "prefix-mismatch" for r in corpus_reports for w in r.warnings
    )


# T10 — Grouping: split groups aggregate; duplicate-content rows stay distinct
# by physical index; property heterogeneity is allowed; vendor/payee/date
# homogeneity holds 1,266/1,266.


def test_t10_group_shapes(corpus_reports: list[PairingReport]) -> None:
    by_invoice = _by_invoice(corpus_reports)

    wsf = by_invoice[("06232026", "SLF", "WSF782848")]
    assert len(wsf.rows) == 4
    assert wsf.expected_total == Decimal("2870.00")

    elevator = by_invoice[("07072026", "AFI", "100402284890")]
    assert len(elevator.rows) == 12  # duplicate-content rows: one group, 12 physical rows
    assert len({(r.workbook, r.row_idx) for r in elevator.rows}) == 12

    hgr = by_invoice[("05082026", "SLF", "109701")]
    assert len(hgr.rows) == 41
    assert hgr.expected_total == Decimal("24395.00")
    assert hgr.homogeneity_ok


def test_t10_homogeneity_holds_corpus_wide(
    corpus_reports: list[PairingReport],
) -> None:
    assert all(g.homogeneity_ok for r in corpus_reports for g in r.groups)


def test_t10_41_distinct_properties_in_hgr_109701(
    corpus_ledgers: dict[str, FolderLedger],
) -> None:
    from invoice_recon.pairing import build_groups

    groups = build_groups(corpus_ledgers["05082026/05082026SLFPayable"])
    assert len(groups["109701"].properties) == 41
