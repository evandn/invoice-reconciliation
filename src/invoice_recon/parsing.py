"""Typed value parsers (ADR 0007) and decoy shapes (spec §A.1, §A.3, T21).

Amounts are ``Decimal`` end-to-end. Dates parse to a *set* of plausible
readings — an ambiguous yearless pair keeps both readings and is never
auto-resolved toward Excel (§4 Stage 5). Decoy shapes are the type gate's
unambiguous cases; context (anti-labels) handles the rest in assignment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

_CURRENCY_RE = re.compile(r"^(?:USD?|US\$|\$)\s*")
_MONEY_RE = re.compile(r"^(\d{1,3}(?:([.,])\d{3})*|\d+)([.,])(\d{2})$")

_MONTHS = {
    name.lower(): i
    for i, names in enumerate(
        [
            ("january", "jan"), ("february", "feb"), ("march", "mar"),
            ("april", "apr"), ("may",), ("june", "jun"), ("july", "jul"),
            ("august", "aug"), ("september", "sep", "sept"), ("october", "oct"),
            ("november", "nov"), ("december", "dec"),
        ],
        start=1,
    )
    for name in names
}
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))

_NUMERIC_DATE_RE = re.compile(r"^(\d{1,4})([/-])(\d{1,2})(?:\2(\d{2,4}))?$")
# The day may carry an ordinal suffix — invoices write `May 19th 2026`
# (#26-1196) and `19th May 2026` as often as the plain form.
_ORDINAL = r"(?:st|nd|rd|th)?"
_MONTH_D_Y_RE = re.compile(
    rf"^({_MONTH_ALT})\.?\s+(\d{{1,2}}){_ORDINAL},?\s+(\d{{4}})$", re.IGNORECASE
)
# Hyphenated (`24-Jun-2026`, Collins) and spaced (`31 Mar 2026`) both occur;
# a spaced form that only month-parses would wrongly cap a real full-date
# match at month level.
_D_MON_Y_RE = re.compile(
    rf"^(\d{{1,2}}){_ORDINAL}(?:-|\s+)({_MONTH_ALT})\.?(?:-|,?\s+)(\d{{4}})$", re.IGNORECASE
)
_MONTH_Y_RE = re.compile(rf"^({_MONTH_ALT})\.?\s+(\d{{4}})$", re.IGNORECASE)

_ZIP4_RE = re.compile(r"^\d{5}-\d{4}$")
_PHONE_RE = re.compile(r"^\(?\d{3}\)?[ .-]?\d{3}[.-]\d{4}$")
_NINE_DIGITS_RE = re.compile(r"^\d{9}$")


def parse_amount(text: str) -> Decimal | None:
    """Money with an explicit cents part: ``1,469.00``, ``$375.00``, locale
    ``1.650,00``, parenthesized/signed negatives. Bare digit runs are not
    money (bank accounts aren't money-shaped — §4 Stage 3)."""
    s = text.strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    if s.startswith("-"):
        negative, s = True, s[1:].strip()
    if s.endswith("-"):
        negative, s = True, s[:-1].strip()
    s = _CURRENCY_RE.sub("", s).strip()
    m = _MONEY_RE.fullmatch(s)
    if m is None:
        return None
    int_part, group_sep, decimal_sep, cents = m.group(1), m.group(2), m.group(3), m.group(4)
    if group_sep is not None and group_sep == decimal_sep:
        return None  # "1,650,00" — separators must differ
    digits = int_part.replace(",", "").replace(".", "")
    value = Decimal(f"{digits}.{cents}")
    return -value if negative else value


@dataclass(frozen=True)
class DateReading:
    value: date
    month_only: bool = False
    yearless: bool = False  # placeholder year — may corroborate, never verdict


def _valid_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _expand_year(raw: str) -> int:
    value = int(raw)
    return 2000 + value if value < 100 else value


def date_readings(text: str) -> tuple[DateReading, ...]:
    """Plausible readings for one printed date string (§A.1 families).

    With a year present, M/D/Y is the primary reading (US corpus); D/M/Y is
    considered only when M/D/Y is invalid. A yearless pair returns *both*
    viable readings — the caller must treat >1 readings as unverifiable.
    """
    s = " ".join(text.split()).strip().rstrip(".,;:")
    if not s:
        return ()

    if m := _NUMERIC_DATE_RE.fullmatch(s):
        a, b, year_raw = m.group(1), m.group(3), m.group(4)
        if year_raw is None:
            if len(m.group(1)) > 2:
                return ()
            # Yearless pair: assume the ledger's year domain is irrelevant here —
            # both orderings are viable readings of e.g. "06/07".
            placeholder_year = 2000  # value identity is (month, day) only
            readings = []
            for month, day in ((int(a), int(b)), (int(b), int(a))):
                d = _valid_date(placeholder_year, month, day)
                if d is not None:
                    reading = DateReading(d, yearless=True)
                    if reading not in readings:
                        readings.append(reading)
            return tuple(readings)
        if len(m.group(1)) == 4:  # YYYY-MM-DD
            d = _valid_date(int(a), int(b), int(m.group(4)))
            return (DateReading(d),) if d else ()
        year = _expand_year(year_raw)
        mdy = _valid_date(year, int(a), int(b))
        if mdy is not None:
            return (DateReading(mdy),)
        dmy = _valid_date(year, int(b), int(a))
        return (DateReading(dmy),) if dmy else ()

    if m := _MONTH_D_Y_RE.fullmatch(s):
        d = _valid_date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
        return (DateReading(d),) if d else ()

    if m := _D_MON_Y_RE.fullmatch(s):
        d = _valid_date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
        return (DateReading(d),) if d else ()

    if m := _MONTH_Y_RE.fullmatch(s):
        d = _valid_date(int(m.group(2)), _MONTHS[m.group(1).lower()], 1)
        return (DateReading(d, month_only=True),) if d else ()

    return ()


def _aba_checksum_ok(digits: str) -> bool:
    weights = (3, 7, 1, 3, 7, 1, 3, 7, 1)
    return sum(w * int(c) for w, c in zip(weights, digits)) % 10 == 0


def is_decoy_shape(text: str) -> bool:
    """Unambiguously never an invoice # or amount: ZIP+4 and phones.

    Routing/account numbers are NOT shape-decidable: a legitimate 9-digit
    invoice id can pass the ABA checksum by coincidence (1-in-10 — the corpus's
    Blue Air ``500006122`` does), and 10+-digit accounts collide with long
    numeric ids (``2600534909``). Those are excluded by bank anti-label
    *context* in assignment (§A.3), with :func:`is_routing_shaped` as the
    corroborating signal."""
    s = text.strip()
    return bool(_ZIP4_RE.fullmatch(s) or _PHONE_RE.fullmatch(s))


def is_routing_shaped(text: str) -> bool:
    """Nine digits passing the ABA checksum — a routing number *shape*. Only a
    decoy when bank context corroborates; never sufficient alone."""
    s = text.strip()
    return bool(_NINE_DIGITS_RE.fullmatch(s)) and _aba_checksum_ok(s)
