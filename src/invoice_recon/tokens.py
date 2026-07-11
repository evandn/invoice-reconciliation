"""§2 ``Token`` — the atom both readers emit; all grounding resolves to tokens.

One bbox convention everywhere: LayoutLM-style 0–1000 integers normalized to
page size. Native PDF-space rects and OCR pixel boxes both transform into it.
"""

from __future__ import annotations

from dataclasses import dataclass

Bbox = tuple[int, int, int, int]  # x0, y0, x1, y1 in 0–1000 page-normalized space


@dataclass(frozen=True)
class Token:
    text: str
    page: int  # 1-based
    bbox: Bbox
    source: str  # "native" | "rapidocr" | "tesseract" | …
    conf: float | None = None  # OCR confidence 0–1; None for native text


def _clamp(value: float) -> int:
    return max(0, min(1000, round(value)))


def normalize_bbox(
    x0: float, y0: float, x1: float, y1: float, width: float, height: float
) -> Bbox:
    """Map a box in page units (PDF points or rendered pixels) to 0–1000."""
    return (
        _clamp(x0 * 1000 / width),
        _clamp(y0 * 1000 / height),
        _clamp(x1 * 1000 / width),
        _clamp(y1 * 1000 / height),
    )
