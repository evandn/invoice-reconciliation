"""Stage 3 amount-due assignment — Excel-blind, role- and arithmetic-aware
(spec §4 Stage 3 "arithmetic role", §8; ADR 0019).

Every amount candidate gets a document role: *summand* (a line-item table
cell), *intermediate* (an anti-labeled chain member — Subtotal, Tax), or
*total-like*. Values are then scored on independent signals — label strength,
arithmetic (a chain the value terminates, or a line-item column that sums to
it), repetition, position — and the best-supported value is assigned as the
document's amount due. Repetition and position only corroborate: terminal
candidacy requires a label or arithmetic (a repeated PSI reading is not a
total). Every constant here was calibrated by corpus sweep: the assigner
reproduces the ledger total on every group the pre-assigner baseline
verified (1,257 across both routes), restores three more it had wrongly
demoted, and abstains rather than guess when no value carries primary
evidence.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from . import gazetteer
from .fields import AmountCandidate, Candidate, FieldCandidates
from .parsing import parse_amount

Strength = Literal["strong", "moderate", "weak"]

_X_COL_TOL = 18  # right-edge alignment tolerance for a value column (0-1000)
_SIBLING_SPAN = 4  # table rows sit within this many line indices of a sibling
_SCORE_FLOOR = 2.0  # below this, abstain — no value is evidently the total

def _is_bare_total(left: str) -> bool:
    """The label zone ends in plain `total` with no alphabetic qualifier
    before it: `Total` and `Ste. 230 Total` qualify; `Materials Total`,
    `Grand Total`, and `Sub Total` are qualified/section totals."""
    words = left.split()
    if not words or words[-1] != "total":
        return False
    return len(words) == 1 or not words[-2].isalpha()


def amount_left_text(cands: FieldCandidates, cand: Candidate) -> str:
    """The same-line label zone only: the adjacent left tail plus the whole
    line left of the value — the line above deliberately excluded."""
    line = cands.line_at(cand.page, cand.line_index)
    if line is None:
        return cand.left_tail
    left_of_value = " ".join(t.text for t in line.tokens if t.bbox[2] <= cand.bbox[0])
    return f"{cand.left_tail} {gazetteer.normalize_context(left_of_value)}"


def _labelled(cands: FieldCandidates, cand: Candidate, pat: re.Pattern[str]) -> bool:
    """Nearest context wins, in three rings: the adjacent left tail, then the
    whole line left of the value, then the line above. A value its own line
    labels `Total:` must not be vetoed by a `Fuel Surcharge` line stacked
    above it, a `Sub-Total` immediately left vetoes regardless of any header
    above (Sebert), and on a horizontal totals strip
    (`Subtotal 100.00 Tax 8.00 Total 108.00`) the tail keeps each value's own
    label from being poisoned by its neighbours' (§A.7)."""
    tail = cand.left_tail
    if gazetteer.AMOUNT_ANTI.search(tail):
        return False
    if pat.search(tail):
        return True
    left = amount_left_text(cands, cand)
    if gazetteer.AMOUNT_ANTI.search(left):
        return False
    if pat.search(left):
        return True
    return bool(pat.search(cand.above)) and not gazetteer.AMOUNT_ANTI.search(cand.above)


def is_target_amount(cands: FieldCandidates, c: AmountCandidate) -> bool:
    return _labelled(cands, c.candidate, gazetteer.AMOUNT_POSITIVE)


def _is_strong(cands: FieldCandidates, c: AmountCandidate) -> bool:
    return _labelled(cands, c.candidate, gazetteer.AMOUNT_STRONG)


def is_intermediate_amount(cands: FieldCandidates, c: AmountCandidate) -> bool:
    # Same nearest-context rings as _labelled, left side only (an anti word
    # inherited from the line above is as often a table column header as a
    # real chain label): a clean positive tail is never intermediate even
    # when the wider line carries Subtotal/Tax from a horizontal strip.
    tail = c.candidate.left_tail
    if gazetteer.AMOUNT_ANTI.search(tail):
        return True
    if gazetteer.AMOUNT_POSITIVE.search(tail):
        return False
    return bool(gazetteer.AMOUNT_ANTI.search(amount_left_text(cands, c.candidate)))


@dataclass(frozen=True)
class AmountAssignment:
    """The document's own amount due, with the evidence that earned it."""

    value: Decimal
    candidate: Candidate  # grounded occurrence: labeled preferred, then lowest
    labeled: bool
    strong: bool
    arithmetic: bool  # terminates a chain, or a line-item column sums to it
    strength: Strength


@dataclass(frozen=True)
class AmountAnalysis:
    assignment: AmountAssignment | None
    summand_lines: frozenset[tuple[int, int]]  # (page, line_index)
    non_summand_values: frozenset[Decimal]
    summand_values: frozenset[Decimal]


def _line_shape(cands: FieldCandidates) -> dict[tuple[int, int], tuple[int, int]]:
    """Per line: (amount-token count, description-prefix length). >= 3 amounts
    is the qty/rate/amount table-row shape; the prefix length separates a real
    description (>= 4 words) from a short label."""
    shape: dict[tuple[int, int], tuple[int, int]] = {}
    for line in cands.lines:
        n_amounts, prefix, seen_amount = 0, 0, False
        for tok in line.tokens:
            if parse_amount(tok.text) is not None:
                n_amounts += 1
                seen_amount = True
            elif not seen_amount and tok.text not in ("$", "USD", "US$"):
                prefix += 1
        shape[(line.page, line.index)] = (n_amounts, prefix)
    return shape


def analyze_amounts(cands: FieldCandidates) -> AmountAnalysis:
    per_line: dict[tuple[int, int], list[AmountCandidate]] = defaultdict(list)
    dedup: set[tuple[int, int, Decimal]] = set()
    for c in cands.amounts:
        key = (c.candidate.page, c.candidate.line_index, c.value)
        if key in dedup:
            continue
        dedup.add(key)
        per_line[(c.candidate.page, c.candidate.line_index)].append(c)
    shape = _line_shape(cands)

    # --- summand lines: table-row shapes ---
    # A >= 3-amount line is a qty/rate/amount table row UNLESS its amounts
    # carry positive labels — `Subtotal 100.00 Tax 8.00 Total 108.00` printed
    # as one horizontal strip is a totals line, not a line item.
    summand_lines = {
        key
        for key in per_line
        if shape.get(key, (0, 0))[0] >= 3
        and not any(
            gazetteer.AMOUNT_POSITIVE.search(amount_left_text(cands, c.candidate))
            for c in per_line[key]
        )
    }
    # Description-prefixed rows with adjacent same-page x-column siblings.
    # Labeled and anti-labeled lines are chain lines (Subtotal / Tax /
    # Amount Due stacks), never table rows; a real description runs >= 4
    # words.
    desc = [
        (key, cs)
        for key, cs in per_line.items()
        if key not in summand_lines
        and shape.get(key, (0, 0))[1] >= 4
        and 1 <= shape.get(key, (0, 0))[0] <= 2
        and not any(
            gazetteer.AMOUNT_POSITIVE.search(amount_left_text(cands, c.candidate))
            or gazetteer.AMOUNT_ANTI.search(amount_left_text(cands, c.candidate))
            for c in cs
        )
    ]
    for (page, line_index), cs in desc:
        for c in cs:
            siblings = 0
            for (page2, line2), cs2 in desc:
                if (page2, line2) == (page, line_index) or page2 != page:
                    continue
                if abs(line2 - line_index) <= _SIBLING_SPAN and any(
                    abs(c2.candidate.bbox[2] - c.candidate.bbox[2]) <= _X_COL_TOL
                    for c2 in cs2
                ):
                    siblings += 1
            if siblings >= 1:
                summand_lines.add((page, line_index))
                break

    def is_summand(c: AmountCandidate) -> bool:
        return (c.candidate.page, c.candidate.line_index) in summand_lines

    # --- non-summand entry stream (doc order, dedup per line+value) ---
    entries: list[AmountCandidate] = []
    for line_key in sorted(per_line):
        for c in per_line[line_key]:
            if not is_summand(c):
                entries.append(c)

    # --- chain discovery: 2-3 contiguous preceding entries sum to this one ---
    chain_targets: set[Decimal] = set()
    chain_members: set[Decimal] = set()
    page_entries: dict[int, list[AmountCandidate]] = defaultdict(list)
    for c in entries:
        page_entries[c.candidate.page].append(c)
    for page_cands in page_entries.values():
        vals = [c.value for c in page_cands]
        for i in range(len(vals)):
            # Addition chains, like subtraction chains below, require a
            # labeled target: unlabeled readings that happen to sum (Initial
            # + Drop = Final PSI on a test report) are coincidence, not a
            # totals chain.
            for k in (2, 3):
                if (
                    i >= k
                    and sum(vals[i - k : i]) == vals[i]
                    and vals[i] != 0
                    and is_target_amount(cands, page_cands[i])
                ):
                    chain_targets.add(vals[i])
                    chain_members.update(vals[i - k : i])
            # Payments pattern: Total Due - Payment = Balance Due. The
            # balance is the amount owed (spec §4 Stage 3 slot semantics).
            # Constraints keep instrument readings out of it: all three
            # values positive AND a labeled endpoint — a real balance chain
            # names its totals (Total Due / Balance Due); consecutive PSI
            # readings that happen to subtract cleanly do not.
            if (
                i >= 2
                and vals[i - 2] - vals[i - 1] == vals[i]
                and vals[i] > 0
                and vals[i - 1] > 0
                and (
                    is_target_amount(cands, page_cands[i])
                    or is_target_amount(cands, page_cands[i - 2])
                )
            ):
                chain_targets.add(vals[i])
                chain_members.add(vals[i - 2])
                chain_members.add(vals[i - 1])

    # --- line-sum: summand x-columns (>= 2 lines) that sum to a value ---
    summand_cells = [
        c for line_key in sorted(per_line) for c in per_line[line_key] if is_summand(c)
    ]
    columns: list[list[AmountCandidate]] = []
    for c in summand_cells:
        for col in columns:
            if abs(col[0].candidate.bbox[2] - c.candidate.bbox[2]) <= _X_COL_TOL:
                col.append(c)
                break
        else:
            columns.append([c])
    line_sums: set[Decimal] = set()
    for col in columns:
        if len({(c.candidate.page, c.candidate.line_index) for c in col}) < 2:
            continue  # a sum of one cell is not arithmetic evidence
        total = sum((c.value for c in col), Decimal(0))
        if total != 0:
            line_sums.add(total)
    summand_line_count: dict[Decimal, int] = defaultdict(int)
    for c in summand_cells:
        summand_line_count[c.value] += 1

    # --- per-value signals over non-summand occurrences ---
    occurrences: dict[Decimal, list[AmountCandidate]] = defaultdict(list)
    for c in entries:
        occurrences[c.value].append(c)
    bottom_values = {c.value for c in entries[-2:]}

    best_value: Decimal | None = None
    best: dict[str, object] | None = None
    for value, cs in occurrences.items():
        labeled = any(is_target_amount(cands, c) for c in cs)
        strong = any(_is_strong(cands, c) for c in cs)
        # A bare `Total` immediately left of the value outranks a qualified
        # section total (`Total Materials`, `Total Labor`): the grand total
        # ends the chain under the plain name.
        # The adjacent tail only: the composite left text repeats the tail
        # inside the whole-line remainder ('Total 211.13' -> 'total total'),
        # which would read as its own qualifier.
        bare_total = labeled and any(_is_bare_total(c.candidate.left_tail) for c in cs)
        # Table-value exclusion — but a positively-labeled occurrence is the
        # document naming its total, which no repetition count overrules
        # (a recurring quarterly fee can equal this period's TOTAL DUE).
        if summand_line_count[value] >= 3 and summand_line_count[value] > len(cs) and not labeled:
            continue
        intermediate = any(is_intermediate_amount(cands, c) for c in cs)
        chain_t = value in chain_targets
        line_t = value in line_sums
        # Merge same-value occurrences on adjacent, physically close lines
        # (OCR line-splitting prints one value as two reads) before counting
        # repetition. The y-bound matters: on a sparse layout a line item and
        # the Total can be consecutive line indices yet half a page apart —
        # genuinely distinct printings.
        occ_lines = sorted(
            {(c.candidate.page, c.candidate.line_index, c.candidate.bbox[1]) for c in cs}
        )
        merged: list[tuple[int, int, int]] = []
        for page, line_index, y0 in occ_lines:
            if (
                merged
                and merged[-1][0] == page
                and line_index - merged[-1][1] <= 2
                and y0 - merged[-1][2] <= 30
            ):
                merged[-1] = (page, line_index, y0)
                continue
            merged.append((page, line_index, y0))
        n_occ = len(merged)
        bottom = value in bottom_values
        score = 0.0
        # A strong amount-due label (TOTAL DUE, AMOUNT DUE, PAY THIS AMOUNT)
        # is the document saying what to pay — it dominates incidental
        # arithmetic coincidences.
        score += 4 if strong else (2 if labeled else 0)
        score += 1 if bare_total else 0
        score += 2.5 if chain_t else 0
        score += 2.5 if line_t else 0
        # Repetition scales: a statement bundle prints the recurring monthly
        # total on most pages — dominance by count, capped.
        score += min(2.0, 0.75 * (n_occ - 1))
        score += 0.75 if bottom else 0
        score -= 2 if (value in chain_members and not chain_t) else 0
        # Subtotal == Total whenever tax is zero: an anti-labeled occurrence
        # must not penalize a value the document also plainly labels a total.
        score -= 1 if (intermediate and not (labeled or strong)) else 0
        if score < _SCORE_FLOOR:
            continue
        # Repetition and position corroborate; they are never primary
        # evidence — terminal candidacy needs a label or arithmetic (§8
        # assignment certainty; a repeated PSI reading is not a total).
        if not (labeled or strong or chain_t or line_t):
            continue
        last_pos = max((c.candidate.page, c.candidate.line_index) for c in cs)
        # Ties break toward the document-bottom-most occurrence — the totals
        # chain ends at its terminal ('Total Materials 36.13' above,
        # 'Total 211.13' below: the lower one is the grand total).
        if (
            best is None
            or score > best["score"]  # type: ignore[operator]
            or (score == best["score"] and last_pos > best["last_pos"])  # type: ignore[operator]
        ):
            arithmetic = chain_t or line_t
            if (labeled or strong) and arithmetic:
                strength: Strength = "strong"
            elif (labeled or arithmetic) and (n_occ >= 2 or bottom):
                strength = "moderate"
            else:
                strength = "weak"
            best_value = value
            best = {
                "score": score, "last_pos": last_pos, "labeled": labeled,
                "strong": strong, "arithmetic": arithmetic, "strength": strength,
            }

    assignment = None
    if best_value is not None and best is not None:
        cs = occurrences[best_value]
        ground = max(
            cs,
            key=lambda c: (is_target_amount(cands, c), c.candidate.page, c.candidate.bbox[1]),
        )
        assignment = AmountAssignment(
            value=best_value,
            candidate=ground.candidate,
            labeled=bool(best["labeled"]),
            strong=bool(best["strong"]),
            arithmetic=bool(best["arithmetic"]),
            strength=best["strength"],  # type: ignore[arg-type]
        )
    return AmountAnalysis(
        assignment=assignment,
        summand_lines=frozenset(summand_lines),
        non_summand_values=frozenset(occurrences),
        summand_values=frozenset(c.value for c in summand_cells),
    )
