"""M3 — typed parsers (spec §A.1, ADR 0007) and decoy shapes (T21 unit level)."""

import datetime as dt
from decimal import Decimal

import pytest

from invoice_recon.parsing import (
    DateReading,
    date_readings,
    is_decoy_shape,
    parse_amount,
)

# --- money ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1,469.00", Decimal("1469.00")),
        ("$375.00", Decimal("375.00")),
        ("$ 4,165.00", Decimal("4165.00")),
        ("1.650,00", Decimal("1650.00")),  # locale (spec §4 Stage 5)
        ("(6,225.18)", Decimal("-6225.18")),  # credit memo print
        ("-6,225.18", Decimal("-6225.18")),
        ("6,225.18-", Decimal("-6225.18")),
        ("97,375.00", Decimal("97375.00")),
        ("152.77", Decimal("152.77")),
        ("770.00", Decimal("770.00")),
    ],
)
def test_parse_amount(text: str, expected: Decimal) -> None:
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "invoice",  # words
        "06/07/2026",  # a date
        "12345678",  # bare digit run — account-number shaped, not money
        "7528973269",  # NationsRoof bank account (T21)
        "021407912",  # routing number (T21)
        "85254-1234",  # ZIP+4 (T21)
        "",
        "#12",
    ],
)
def test_parse_amount_rejects_non_money(text: str) -> None:
    assert parse_amount(text) is None


# --- dates (§A.1: all nine families) --------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("7/1/2026", dt.date(2026, 7, 1)),  # M/D/YYYY
        ("6/19/2026", dt.date(2026, 6, 19)),
        ("08/14/2026", dt.date(2026, 8, 14)),  # MM/DD/YYYY
        ("June 23, 2026", dt.date(2026, 6, 23)),  # Month D, YYYY
        ("Apr 02, 2026", dt.date(2026, 4, 2)),  # Mon D, YYYY
        ("24-Jun-2026", dt.date(2026, 6, 24)),  # DD-Mon-YYYY
        ("31 Mar 2026", dt.date(2026, 3, 31)),  # D Mon YYYY, spaced (IN106611)
        ("31 Mar, 2026", dt.date(2026, 3, 31)),
        ("May 19th 2026", dt.date(2026, 5, 19)),  # ordinal day, Month Dth YYYY (#26-1196)
        ("May 1st 2026", dt.date(2026, 5, 1)),
        ("19th May 2026", dt.date(2026, 5, 19)),  # ordinal day, Dth Mon YYYY
        ("2026-06-03", dt.date(2026, 6, 3)),  # YYYY-MM-DD
        ("04-30-26", dt.date(2026, 4, 30)),  # MM-DD-YY
        ("5-1-26", dt.date(2026, 5, 1)),  # M-D-YY
        ("5/26/2028", dt.date(2028, 5, 26)),  # Tiger's wrong year still parses (T19)
    ],
)
def test_date_single_reading(text: str, expected: dt.date) -> None:
    readings = date_readings(text)
    assert readings == (DateReading(value=expected, month_only=False),)


def test_date_month_only_reading() -> None:
    readings = date_readings("June 2026")
    assert readings == (DateReading(value=dt.date(2026, 6, 1), month_only=True),)


def test_date_yearless_pair_is_ambiguous() -> None:
    # Two viable readings ⇒ unverifiable downstream, never auto-resolved (§4).
    readings = date_readings("06/07")
    values = {r.value for r in readings}
    assert len(values) == 2


@pytest.mark.parametrize("text", ["hello", "12345", "1,469.00", "", "Suite 200"])
def test_date_rejects_non_dates(text: str) -> None:
    assert date_readings(text) == ()


# --- decoy shapes (T21 unit level; corpus-level in verify tests) -----------


@pytest.mark.parametrize(
    "text",
    [
        "85254-1234",  # ZIP+4
        "(480) 555-1234",  # phone
        "480-555-1234",  # phone
    ],
)
def test_decoy_shapes_detected(text: str) -> None:
    assert is_decoy_shape(text)


@pytest.mark.parametrize("text", ["109680", "26-1220.", "INV-RU20497", "1,469.00"])
def test_legit_values_are_not_decoys(text: str) -> None:
    assert not is_decoy_shape(text)


def test_routing_shape_needs_context_not_shape_alone() -> None:
    from invoice_recon.parsing import is_routing_shaped

    assert is_routing_shaped("021407912")  # NationsRoof routing (T21)
    assert is_routing_shaped("122042807")  # HGR wire block (T21)
    # Blue Air's real 9-digit invoice id passes the ABA checksum by
    # coincidence — shape alone must never disqualify it.
    assert is_routing_shaped("500006122")
    assert not is_decoy_shape("500006122")
