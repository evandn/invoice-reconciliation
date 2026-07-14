"""M3 acceptance tests T12–T14, T18–T24 (text-native scope) — spec §13.

The session fixture verifies every digital-routed paired group in the corpus;
tests assert the spec's exact measured counts.
"""

from decimal import Decimal

import pytest

from invoice_recon.verify import GroupResult


def _amount_steps(results: dict[str, GroupResult]) -> dict[int | None, int]:
    counts: dict[int | None, int] = {}
    for r in results.values():
        counts[r.amount_ladder_step] = counts.get(r.amount_ladder_step, 0) + 1
    return counts


# T12 — Amount ladder step 1: group Σ printed verbatim in 1,198 digital groups
# (of 1,208 text-native = 1,206 digital + 2 garbled; the 8 HGR subset cases
# resolve at step 2, the garbled pair is M4's problem).


def test_t12_group_sum_found_at_step_1(corpus_results: dict[str, GroupResult]) -> None:
    assert len(corpus_results) == 1206  # digital-routed paired groups
    steps = _amount_steps(corpus_results)
    assert steps.get(1) == 1198
    assert steps.get(2) == 8  # every step-1 miss resolves at step 2 (T13)


def test_t12_otis_split_aggregates(corpus_results: dict[str, GroupResult]) -> None:
    otis = [r for r in corpus_results.values() if "Otis" in r.vendor]
    split = [r for r in otis if r.expected_total == Decimal("1621.77")]
    assert split, "Otis 1,469.00 + 152.77 = 1,621.77 group exists"
    assert all(r.amount_ladder_step == 1 for r in split)
    assert all(r.verdicts["amount"].verdict == "match" for r in split)


def test_t12_rubicon_chain(corpus_results: dict[str, GroupResult]) -> None:
    rub = corpus_results["04142026/ARE/INV-RU19379"]
    assert rub.verdicts["amount"].verdict == "match"
    assert rub.amount_ladder_step == 1


# T13 — Ladder step 2 (subset billing): HGR 109680 pays 7 of 12 lines;
# 109701 41/41; none reported as mismatch.


def test_t13_hgr_subset_cases(corpus_results: dict[str, GroupResult]) -> None:
    r109680 = corpus_results["04172026/AGR/109680"]
    assert r109680.verdicts["amount"].verdict == "match"
    assert r109680.amount_ladder_step == 2
    assert "7" in r109680.verdicts["amount"].detail  # pays 7 of 12 lines
    assert "4,165.00" in r109680.verdicts["amount"].detail

    r109701 = corpus_results["05082026/SLF/109701"]
    assert r109701.amount_ladder_step == 2
    assert r109701.verdicts["amount"].verdict == "match"

    step2 = [r for r in corpus_results.values() if r.amount_ladder_step == 2]
    assert len(step2) == 8
    assert all(r.verdicts["amount"].verdict == "match" for r in step2)


# T14 — Credit memo: −6,225.18 parses, groups, verifies — no sign-related
# false mismatch.


def test_t14_credit_memo(corpus_results: dict[str, GroupResult]) -> None:
    memo = corpus_results["04172026/ARE/109678"]
    assert memo.expected_total == Decimal("-6225.18")
    assert memo.verdicts["amount"].verdict == "match"
    assert memo.triage != "verified-mismatch"


# T24 — Identical-amount distinct invoices verify independently with
# per-file grounding.


def test_t24_identical_amounts_independent(
    corpus_results: dict[str, GroupResult],
) -> None:
    blue = [
        r
        for r in corpus_results.values()
        if r.invoice_no_raw in ("500006207", "500006208")
    ]
    assert len(blue) == 2
    assert all(r.expected_total == Decimal("1330.00") for r in blue)
    assert all(r.verdicts["amount"].verdict == "match" for r in blue)
    assert blue[0].pdf != blue[1].pdf  # grounded each in its own file
    assert all(r.verdicts["amount"].bbox is not None for r in blue)


# T17 (corpus level) — every recorded invoice-# tier surfaces.


def test_t17_corpus_tiers(corpus_results: dict[str, GroupResult]) -> None:
    def tier(gid: str) -> str:
        return corpus_results[gid].verdicts["invoice_no"].detail

    assert tier("06252026/AFI/214410-1") == "unicode"  # U+00AD in print
    assert tier("04012026/SLF/41818-1") == "dash-n"  # -N unprinted
    assert tier("06092026/SWF/72406228(2)") == "paren-n"
    assert tier("06022026/AGR/45545.") == "punct"


def test_t17_print_quirks(corpus_results: dict[str, GroupResult]) -> None:
    # Silverstate prints letter-spaced (one token per char) — coalesced (§3.4).
    assert corpus_results["05122026/AFI/23145"].verdicts["invoice_no"].verdict == "match"
    # Blue Air's real 9-digit id passes the ABA checksum — shape alone must
    # not disqualify it (§3.4).
    assert (
        corpus_results["06162026/SWF/500006122"].verdicts["invoice_no"].verdict == "match"
    )
    # McKinstry prints 10322699 for ledger 1032269 — an extra digit. Extension
    # is never a tier; this must surface for a human, not match (§3.4).
    mckinstry = corpus_results["04102026/SWF/1032269"]
    assert mckinstry.verdicts["invoice_no"].verdict != "match"
    assert mckinstry.triage == "couldnt-verify"


def test_t17_invoice_no_found_in_1204_of_text_native(
    corpus_results: dict[str, GroupResult],
) -> None:
    # §3.5 measured 1,204/1,208 found under plain normalized search; its 4
    # misses were the 2 garbled PDFs (not in this digital-only fixture) plus
    # 41818-1 and 72406228(2) — which the deep AP-decoration tiers recover.
    # So the digital floor here is 1,204 of 1,206, and the two decorated ids
    # must match at their deep tiers (asserted in test_t17_corpus_tiers).
    matched = [
        r for r in corpus_results.values() if r.verdicts["invoice_no"].verdict == "match"
    ]
    assert len(matched) >= 1204


# T19 — real date mismatches surface as verified mismatches, grounded.


def test_t19_real_date_mismatches(corpus_results: dict[str, GroupResult]) -> None:
    vortex = corpus_results["04212026/SLF/47 - 2250408"]
    assert vortex.verdicts["date"].verdict == "mismatch"
    assert vortex.verdicts["date"].bbox is not None

    tiger = corpus_results["06022026/SLF/196"]
    assert tiger.verdicts["date"].verdict == "mismatch"

    # Three genuine mismatches found during M3, beyond the spec's original two
    # (§3.4 correction): AP keyed the printed *due* date for Climatec
    # 947014331; DMG 2600501513 and IN276226 are keyed one and two days off.
    keyed_due = corpus_results["04142026/SLF/947014331"]
    assert keyed_due.verdicts["date"].verdict == "mismatch"
    assert "2026-03-09" in keyed_due.verdicts["date"].detail


def test_t19_exactly_five_date_mismatches_corpus_wide(
    corpus_results: dict[str, GroupResult],
) -> None:
    # Boilerplate decoys (signature dates, 'date printed', 'get started')
    # must degrade to unverified, never to a false mismatch (§A.2, T20).
    mismatched = sorted(
        gid for gid, r in corpus_results.items() if r.verdicts["date"].verdict == "mismatch"
    )
    assert mismatched == [
        "04142026/SLF/947014331",
        "04212026/SLF/47 - 2250408",
        "06022026/SLF/196",
        "06092026/AGR/2600501513",
        "07022026/AGR/IN276226",
    ]


# T22 — Rubicon vendor comes from OCR on the wordmark, grounded, high conf.


def test_t22_rubicon_logo_vendor(corpus_results: dict[str, GroupResult]) -> None:
    rub = corpus_results["04142026/ARE/INV-RU19379"]
    assert rub.verdicts["vendor"].verdict == "match"
    assert rub.verdicts["vendor"].detail == "ocr-logo"
    assert rub.verdicts["vendor"].confidence >= 0.99
    # The wordmark itself is grounded, so the UI can highlight the logo.
    assert rub.verdicts["vendor"].bbox is not None
    assert rub.verdicts["vendor"].page == 1


# T23 — vendor rename: div001 verifies under both ledger strings; Wendt/Hidden
# Eye raises the informational flag (alias-quieting is M7).


def test_vendor_apostrophe_and_wrapped_names(
    corpus_results: dict[str, GroupResult],
) -> None:
    # Cahills: ledger 'Cahills Plumbing Inc.' vs printed "Cahill's Plumbing &
    # Heating Inc." — apostrophes fold away (M6 walkthrough round 3).
    cahills = next(r for r in corpus_results.values() if r.group_id.endswith("/26-947"))
    assert cahills.verdicts["vendor"].verdict == "match"


def test_silverstate_handwritten_letter_spaced_date(
    corpus_results: dict[str, GroupResult],
) -> None:
    # The handwritten date extracts as single-char tokens '5 - 1 - 2 6';
    # run-coalescing reconstructs 5-1-26 → 2026-05-01 (M6 walkthrough round 3).
    silver = corpus_results["05122026/AFI/23145"]
    assert silver.verdicts["date"].verdict == "match"
    assert silver.verdicts["date"].bbox is not None


def test_ap_decoration_tiers_land_in_review(
    corpus_results: dict[str, GroupResult],
) -> None:
    # Advanco 41818-1 matches at the dash-n tier — the printed number lacks
    # AP's `-1` decoration. Content differs from the ledger value, so per the
    # no-assumptions rule the group goes to a human, with the printed value
    # and the tier surfaced in the explanation.
    advanco = corpus_results["04012026/SLF/41818-1"]
    assert advanco.verdicts["invoice_no"].verdict == "match"
    assert advanco.verdicts["invoice_no"].detail == "dash-n"
    assert advanco.verdicts["invoice_no"].confidence < 0.9
    assert advanco.triage == "couldnt-verify"


def test_vendor_name_only_in_graphic_logo_reads_via_ocr(
    corpus_results: dict[str, GroupResult],
) -> None:
    # ABM prints a text-rich letterhead but its name only inside the logo —
    # a text-presence gate must not skip the OCR fallback (M6 walkthrough).
    abm = next(
        r for r in corpus_results.values() if r.group_id.endswith("/10000697176")
    )
    assert abm.verdicts["vendor"].verdict == "match"
    assert abm.verdicts["vendor"].detail == "ocr-logo"
    assert abm.verdicts["vendor"].bbox is not None


def test_vendor_name_followed_by_trailing_word_is_full_match(
    corpus_results: dict[str, GroupResult],
) -> None:
    # The vendor name prints exactly, just run together with the next word —
    # 'Contact Secure-A-Door to pay.', 'R&H Mechanical, 1711 …'. The name IS
    # the identity; a trailing sentence/address word must not demote it to a
    # near-miss review. It reads as a complete high-confidence match.
    for gid in ("04012026/SLF/15070", "04012026/SWF/71887815"):
        vendor = corpus_results[gid].verdicts["vendor"]
        assert vendor.verdict == "match", gid
        assert vendor.confidence >= 0.9, (gid, vendor.confidence)


def test_invoice_date_labeled_survives_adjacent_due_terms(
    corpus_results: dict[str, GroupResult],
) -> None:
    # #9270 prints 'Invoice date: 04/14/2026' with a 'due on receipt' terms line
    # jammed into the same context window. The explicit invoice-date label must
    # not be vetoed by the payment-terms 'due' — the date matches the ledger.
    r = corpus_results["04172026/SLF/9270"]
    assert r.verdicts["date"].verdict == "match"
    assert r.verdicts["date"].bbox is not None


def test_ordinal_invoice_date_matches_ledger(
    corpus_results: dict[str, GroupResult],
) -> None:
    # #26-1196 prints 'Date: May 19th 2026' — the ordinal 'th' must parse so the
    # invoice date matches the ledger (2026-05-19), not read as 'not found'.
    r = corpus_results["05212026/ARE/26-1196"]
    assert r.verdicts["date"].verdict == "match"
    assert r.verdicts["date"].bbox is not None


def test_vendor_name_minus_descriptor_reads_as_match(
    corpus_results: dict[str, GroupResult],
) -> None:
    # Ledger 'Electric Drain & Sewer Rooter Service, Inc.' prints 'Electric
    # Drain & Sewer Rooter' — the same name minus a trailing descriptor. It
    # cleared the match bar, so it sits in the verified band, not a sub-0.9
    # light review dragged down by the missing 'Service'.
    r = corpus_results["04102026/AGR/904984"]
    assert r.verdicts["vendor"].verdict == "match"
    assert r.verdicts["vendor"].confidence >= 0.90


def test_t23_vendor_rename_and_soft_flag(
    corpus_results: dict[str, GroupResult],
) -> None:
    div = [r for r in corpus_results.values() if r.payee_code == "div001"]
    assert len(div) >= 20
    assert all(r.verdicts["vendor"].verdict == "match" for r in div)

    wendt = [r for r in corpus_results.values() if r.payee_code == "hes001"]
    assert wendt
    for r in wendt:
        assert r.verdicts["vendor"].verdict == "unverified"  # soft flag only
        assert r.triage != "verified-mismatch" or r.verdicts["amount"].verdict == "mismatch"
