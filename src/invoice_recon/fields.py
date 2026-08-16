"""Stage 3 candidate generation — Excel-blind (spec §4, §5.4).

Native tokens cluster into lines by y (the deterministic geometry path of
ADR 0005); candidates for each slot are n-grams with their label context
(same-line left text + x-overlapping text from the line above — both label-left
and label-above occur, §A.7).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from itertools import groupby

from .extract import Extraction
from .gazetteer import normalize_context
from .parsing import DateReading, date_readings, is_decoy_shape, parse_amount
from .tokens import Bbox, Token

_LINE_TOL = 5  # 0–1000 y units: tokens within this of a line's center share it
_MAX_ID_LEN = 25


@dataclass(frozen=True)
class Line:
    page: int
    index: int  # per-page line index, top to bottom
    tokens: tuple[Token, ...]  # sorted by x

    @property
    def text(self) -> str:
        return " ".join(t.text for t in self.tokens)

    @property
    def y_center(self) -> float:
        return sum((t.bbox[1] + t.bbox[3]) / 2 for t in self.tokens) / len(self.tokens)

    @property
    def bbox(self) -> Bbox:
        return _span_bbox(self.tokens)


@dataclass(frozen=True)
class Candidate:
    """A grounded value span plus its two label contexts: the words to its
    left on the same line, and the x-overlapping words on the line above
    (label-left and label-above both occur — §A.7). Kept separate so a label
    match can anchor to the words *adjacent* to the value: a `Date` column
    header must win even when unrelated table cells sit to the left."""

    text: str
    page: int
    bbox: Bbox
    line_index: int
    left: str  # normalized, same-line words to the left
    above: str  # normalized, x-overlapping words from the line above

    @property
    def left_tail(self) -> str:
        return " ".join(self.left.split()[-3:])

    @property
    def context(self) -> str:
        """Adjacent-label zone — what gazetteer patterns match against."""
        return f"{self.left_tail} {self.above}".strip()


@dataclass(frozen=True)
class AmountCandidate:
    value: Decimal
    candidate: Candidate


@dataclass(frozen=True)
class DateCandidate:
    readings: tuple[DateReading, ...]
    candidate: Candidate


def build_lines(extraction: Extraction) -> list[Line]:
    lines: list[Line] = []
    for page in extraction.pages:
        ordered = sorted(page.tokens, key=lambda t: ((t.bbox[1] + t.bbox[3]) / 2, t.bbox[0]))
        current: list[Token] = []
        centers: list[float] = []
        index = 0
        for token in ordered:
            center = (token.bbox[1] + token.bbox[3]) / 2
            if current and abs(center - sum(centers) / len(centers)) > _LINE_TOL:
                lines.append(
                    Line(page.page, index, tuple(sorted(current, key=lambda t: t.bbox[0])))
                )
                index += 1
                current, centers = [], []
            current.append(token)
            centers.append(center)
        if current:
            lines.append(
                Line(page.page, index, tuple(sorted(current, key=lambda t: t.bbox[0])))
            )
    return lines


def _span_bbox(tokens: tuple[Token, ...]) -> Bbox:
    return (
        min(t.bbox[0] for t in tokens),
        min(t.bbox[1] for t in tokens),
        max(t.bbox[2] for t in tokens),
        max(t.bbox[3] for t in tokens),
    )


def _x_overlaps(a: Bbox, b: Bbox, slack: int = 25) -> bool:
    return a[0] - slack <= b[2] and b[0] - slack <= a[2]


# Label ↔ value gaps up to ~120 units occur in real label-left forms
# (Climatec's `DUE DATE:  04/08/26` is ~64); wider gaps are right-aligned
# value stacks or different table columns (DMG's label column sits ~170 away
# and must NOT attach — co-location handles those).
_LABEL_GAP_X = 120


def _contexts(
    line: Line, span_start: int, span_bbox: Bbox, prev_line: Line | None
) -> tuple[str, str]:
    # Left context walks outward from the value and stops at the first column
    # gap — a label is only a label when physically adjacent (table cells to
    # the left of a date column are not its label).
    left_tokens: list[Token] = []
    right_edge = span_bbox[0]
    for token in reversed(line.tokens[max(0, span_start - 5) : span_start]):
        if right_edge - token.bbox[2] > _LABEL_GAP_X:
            break
        left_tokens.append(token)
        right_edge = token.bbox[0]
    left = " ".join(t.text for t in reversed(left_tokens))
    above = ""
    if prev_line is not None:
        above = " ".join(
            t.text for t in prev_line.tokens if _x_overlaps(t.bbox, span_bbox)
        )
    return normalize_context(left), normalize_context(above)


class FieldCandidates:
    """All slot candidates for one PDF, grounded in tokens by construction."""

    def __init__(self, extraction: Extraction) -> None:
        self.lines = build_lines(extraction)
        self._line_index: dict[tuple[int, int], Line] = {
            (line.page, line.index): line for line in self.lines
        }
        self.amounts: list[AmountCandidate] = []
        self.dates: list[DateCandidate] = []
        self.ids: list[Candidate] = []
        by_page: dict[int, list[Line]] = {}
        for line in self.lines:
            by_page.setdefault(line.page, []).append(line)
        for page_lines in by_page.values():
            for pos, line in enumerate(page_lines):
                prev_line = page_lines[pos - 1] if pos > 0 else None
                self._scan_line(line, prev_line)

    def line_at(self, page: int, line_index: int) -> Line | None:
        return self._line_index.get((page, line_index))

    def _scan_line(self, line: Line, prev_line: Line | None) -> None:
        self._scan_letter_spaced(line, prev_line)
        # How many tokens on this line already parse as amounts on their own:
        # disambiguates a bare-integer two-token join. On a table row (>= 2
        # amounts: qty, rate, total) the join is a phantom gluing qty onto its
        # rate ('1 678.00' → 1678.00); on a sparse line it is a genuine
        # space-grouped amount ('Amount Due 1 432.75') that only ever parses
        # via the join.
        line_amounts = sum(1 for t in line.tokens if parse_amount(t.text) is not None)
        n = len(line.tokens)
        for start in range(n):
            for width in (1, 2, 3, 4):
                if start + width > n:
                    break
                span = line.tokens[start : start + width]
                text = " ".join(t.text for t in span)
                bbox = _span_bbox(span)

                def make(
                    text: str = text, bbox: Bbox = bbox, start: int = start
                ) -> Candidate:
                    left, above = _contexts(line, start, bbox, prev_line)
                    return Candidate(
                        text=text,
                        page=line.page,
                        bbox=bbox,
                        line_index=line.index,
                        left=left,
                        above=above,
                    )
                if width <= 2 and not (
                    width == 2 and span[0].text.isdigit() and line_amounts >= 2
                ):
                    joined = text if width == 1 else "".join(t.text for t in span)
                    value = parse_amount(joined)
                    if value is not None:
                        self.amounts.append(AmountCandidate(value, make()))
                if width <= 3:
                    readings = date_readings(text)
                    if readings:
                        self.dates.append(DateCandidate(readings, make()))
                if len(text) <= _MAX_ID_LEN and any(c.isdigit() for c in text):
                    if not is_decoy_shape(text):
                        self.ids.append(make())

    def _scan_letter_spaced(self, line: Line, prev_line: Line | None) -> None:
        """Letter-spaced and handwritten print emits one token per character
        (Silverstate: ``2 3 1 4 5``; its handwritten date ``5 - 1 - 2 6``).
        Coalesce runs of ≥4 single-char tokens: the joined run becomes a date
        candidate when it parses, and digit/letter segments become synthetic
        id candidates."""
        run: list[Token] = []

        def flush() -> None:
            if len(run) >= 4:
                bbox_all = _span_bbox(tuple(run))
                left, above = _contexts(line, 0, bbox_all, prev_line)
                joined = "".join(t.text for t in run)
                readings = date_readings(joined)
                if readings:
                    self.dates.append(
                        DateCandidate(
                            readings,
                            Candidate(joined, line.page, bbox_all, line.index, left, above),
                        )
                    )
                for _, segment_iter in groupby(run, key=lambda t: t.text.isdigit()):
                    segment = tuple(t for t in segment_iter if t.text.isalnum())
                    if not segment:
                        continue
                    text = "".join(t.text for t in segment)
                    if any(c.isdigit() for c in text) and not is_decoy_shape(text):
                        bbox = _span_bbox(segment)
                        self.ids.append(
                            Candidate(
                                text=text,
                                page=line.page,
                                bbox=bbox,
                                line_index=line.index,
                                left=left,
                                above=above,
                            )
                        )
            run.clear()

        for token in line.tokens:
            if len(token.text) == 1 and (token.text.isalnum() or token.text in "-/"):
                run.append(token)
            else:
                flush()
        flush()
