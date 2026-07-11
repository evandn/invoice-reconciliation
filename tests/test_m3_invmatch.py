"""M3 — invoice-# comparison tiers (T17 at the string level; spec §4 Stage 5)."""

import pytest

from invoice_recon.invmatch import invoice_no_match

SOFT_HYPHEN = "­"


def test_exact_tier_first() -> None:
    assert invoice_no_match("109680", "109680") == "exact"
    assert invoice_no_match("26-1220.", "26-1220.") == "exact"


def test_unicode_fold_tier() -> None:
    # All Pro prints 214410-1 with U+00AD (T17); ASCII compare would fail (§5.4).
    assert invoice_no_match("214410-1", f"214410{SOFT_HYPHEN}1") == "unicode"


def test_case_fold_tier() -> None:
    assert invoice_no_match("W332200", "w332200") == "case"


def test_separator_strip_tier() -> None:
    assert invoice_no_match("47 - 2250408", "47-2250408") == "separator"
    assert invoice_no_match("E 2295181 SA", "E2295181SA") == "separator"


def test_ap_decoration_tiers() -> None:
    assert invoice_no_match("45545.", "45545") == "punct"
    assert invoice_no_match("72406228(2)", "72406228") == "paren-n"
    assert invoice_no_match("41818-1", "41818") == "dash-n"


def test_shallow_tier_wins_when_suffix_is_printed() -> None:
    # All Pro's -1 IS printed: deep tiers only after shallow ones fail (T17).
    assert invoice_no_match("214410-1", "214410-1") == "exact"


def test_leading_zero_tier() -> None:
    assert invoice_no_match("00036063", "36063") == "leading-zero"


def test_known_prefix_tier() -> None:
    assert invoice_no_match("INV-RU20497", "RU20497") == "prefix"


@pytest.mark.parametrize(
    ("ledger", "printed"),
    [
        ("109680", "109681"),  # off by one — never a match
        ("26-1220.", "26-1221"),
        ("12345", "2345"),  # truncation is not a tier
        ("41818-1", "41818-2"),
    ],
)
def test_no_match(ledger: str, printed: str) -> None:
    assert invoice_no_match(ledger, printed) is None
