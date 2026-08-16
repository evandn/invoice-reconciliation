"""Label gazetteers (spec §A.2–A.4) — positive and anti-labels, matched on
word boundaries so 'total' never fires inside 'subtotal'."""

from __future__ import annotations

import re


def _compile(phrases: list[str]) -> re.Pattern[str]:
    alts = "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))
    return re.compile(rf"\b(?:{alts})\b")


# Strong positives may appear anywhere in the label context; the bare 'Date'
# label (§A.2's lowest priority) only counts when it is the *entire* context —
# otherwise boilerplate like 'get started date' or 'date printed' misfires.
DATE_POSITIVE = _compile(["invoice date", "billed date", "issued", "invoice dt"])
DATE_ANTI = _compile(
    [
        "due date", "invoice due date", "due", "service date", "completed date",
        "billing date", "inspect date", "signature", "printed", "started",
        "expires", "expiration",
    ]
)
# The anti-labels an explicit 'invoice date' can NOT override: competing '<x>
# date' labels and boilerplate decoys. Bare 'due' (payment terms, 'due on
# receipt') is the one soft anti — an invoice-date label printed right beside
# it must still count (see verify._date_context_ok).
DATE_HARD_ANTI = _compile(
    [
        "due date", "invoice due date", "service date", "completed date",
        "billing date", "inspect date", "signature", "printed", "started",
        "expires", "expiration",
    ]
)


def is_bare_date_label(left_tail: str, above: str) -> bool:
    """The §A.2 lowest-priority label: a bare `Date`/`DATE:` immediately left
    of the value, or a bare `Date` column header directly above it."""
    return above.strip() == "date" or left_tail.strip().endswith(" date") or left_tail.strip() == "date"

INVOICE_POSITIVE = _compile(
    ["invoice #", "invoice number", "invoice nbr", "invoice no", "reference no", "invoice"]
)
INVOICE_ANTI = _compile(
    [
        "customer ref", "customer #", "customer order no", "customer no",
        "po number", "p o number", "customer po", "wo #", "afe #", "cl #",
        "lic", "contractor lic", "broker lic", "tax id", "conveyance nbr",
        "customer", "account", "acct", "routing", "aba", "wire", "bank",
        "swift", "phone", "fax", "zip",
    ]
)
# Bank-ish context only — used to exclude id candidates sitting in wire blocks.
BANK_ANTI = _compile(
    ["routing", "aba", "wire", "bank", "account number", "account #", "acct", "swift"]
)

AMOUNT_POSITIVE = _compile(
    [
        "amount due", "balance due", "total invoice", "total amount",
        "total due", "amount owed", "pay this amount", "please pay", "total",
    ]
)
# The subset that names the amount owed outright — the document telling the
# payer what to pay, which outranks bare totals in assignment (ADR 0019).
AMOUNT_STRONG = _compile(
    [
        "amount due", "balance due", "total due", "amount owed",
        "total invoice", "total amount", "pay this amount", "please pay",
    ]
)
# "sub total": normalize_context splits `Sub-Total` into two words, which
# escapes the one-word form here while the bare `total` positive still fires
# on it — the anti list must cover the normalized spelling too (Sebert).
AMOUNT_ANTI = _compile(
    [
        "subtotal", "sub-total", "sub total", "payments to date", "tax",
        "rate", "unit price", "surcharge",
    ]
)


def normalize_context(text: str) -> str:
    return re.sub(r"[^a-z0-9# ]+", " ", text.lower()).strip()
