"""Stage 2, Reader B — two OCR engines with unrelated architectures (ADR 0004).

Full-page on scan/garbled routes; region-scoped on digital (the second,
independent reader of §8). Pixel boxes map into the same 0–1000 page space as
native tokens via the rendered page dimensions. Blind to Excel.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytesseract
from PIL import Image

from .tokens import Bbox, Token, normalize_bbox

_RegionCrop = tuple[Any, int, int]  # (image, left_px, top_px)

_log = logging.getLogger(__name__)


def _resolve_tesseract_cmd() -> str | None:
    """Locate the tesseract binary, in priority order: an explicit
    ``INVOICE_RECON_TESSERACT`` override, the standard Windows install
    locations, then the system ``PATH``. The UB Mannheim installer defaults to a
    per-user ``%LOCALAPPDATA%/Programs/Tesseract-OCR`` directory that it does not
    add to ``PATH`` (ADR 0017), so those spots are probed explicitly. Returns
    ``None`` when nothing is found, so the second reader degrades gracefully
    instead of crashing a review already in progress: RapidOCR still verifies
    scans, only without the cross-engine corroboration of §8 (verdicts fall back
    to single-source confidence)."""
    override = os.environ.get("INVOICE_RECON_TESSERACT")
    if override and Path(override).is_file():
        return override
    if os.name == "nt":
        candidates: list[Path] = []
        local = os.environ.get("LOCALAPPDATA")
        if local:  # per-user install (installer default)
            candidates.append(Path(local) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
        for base_env in ("PROGRAMW6432", "PROGRAMFILES", "PROGRAMFILES(X86)"):
            base = os.environ.get(base_env)
            if base:  # all-users install
                candidates.append(Path(base) / "Tesseract-OCR" / "tesseract.exe")
        for cand in candidates:
            if cand.is_file():
                return str(cand)
    return shutil.which("tesseract")


_TESSERACT_CMD = _resolve_tesseract_cmd()
if _TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = _TESSERACT_CMD
else:
    _log.warning(
        "Tesseract binary not found; scans will be verified by RapidOCR alone "
        "(no cross-engine corroboration). Install it (see docs/windows-delivery.md) "
        "or set the INVOICE_RECON_TESSERACT environment variable to enable it."
    )


def _decode_png(png: bytes) -> Any:
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)


def _crop(img: Any, region: Bbox | None) -> _RegionCrop:
    """Crop a 0–1000 page-space region out of the rendered page."""
    if region is None:
        return img, 0, 0
    height, width = img.shape[:2]
    x0, y0, x1, y1 = region
    left, top = x0 * width // 1000, y0 * height // 1000
    right, bottom = -(-x1 * width // 1000), -(-y1 * height // 1000)
    return img[top:bottom, left:right], left, top


class RapidOcrReader:
    """Primary OCR (PP-OCR via ONNX). Per-line text + confidence + quad boxes."""

    source = "rapidocr"

    def __init__(self) -> None:
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        from rapidocr import RapidOCR

        self._engine = RapidOCR()

    def read_page(self, png: bytes, page: int, region: Bbox | None = None) -> tuple[Token, ...]:
        full = _decode_png(png)
        page_h, page_w = full.shape[:2]
        img, left, top = _crop(full, region)
        result = self._engine(img)
        if result.boxes is None:
            return ()
        tokens: list[Token] = []
        for quad, text, score in zip(result.boxes, result.txts, result.scores):
            xs = [pt[0] + left for pt in quad]
            ys = [pt[1] + top for pt in quad]
            tokens.append(
                Token(
                    text=str(text),
                    page=page,
                    bbox=normalize_bbox(min(xs), min(ys), max(xs), max(ys), page_w, page_h),
                    source=self.source,
                    conf=float(score),
                )
            )
        return tuple(tokens)


class TesseractReader:
    """Second reader — different architecture, uncorrelated errors (§8)."""

    source = "tesseract"

    def read_page(self, png: bytes, page: int, region: Bbox | None = None) -> tuple[Token, ...]:
        if _TESSERACT_CMD is None:
            return ()
        full = _decode_png(png)
        page_h, page_w = full.shape[:2]
        img, left, top = _crop(full, region)
        try:
            data = pytesseract.image_to_data(
                Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)),
                output_type=pytesseract.Output.DICT,
            )
        except pytesseract.TesseractNotFoundError:
            return ()
        tokens: list[Token] = []
        for text, conf, x, y, w, h in zip(
            data["text"], data["conf"], data["left"], data["top"], data["width"], data["height"]
        ):
            if not str(text).strip() or float(conf) < 0:  # -1 = structural rows
                continue
            tokens.append(
                Token(
                    text=str(text),
                    page=page,
                    bbox=normalize_bbox(
                        x + left, y + top, x + left + w, y + top + h, page_w, page_h
                    ),
                    source=self.source,
                    conf=float(conf) / 100.0,
                )
            )
        return tuple(tokens)


def _to_png_bytes(img: Any) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise ValueError("PNG encode failed")
    return bytes(buf.tobytes())


def preprocess_low_confidence(png: bytes) -> bytes:
    """Conditional deskew/denoise (ADR 0006) — only invoked when OCR confidence
    is low; corpus scans read ≥0.998 untouched (spec §4 Stage 1)."""
    img = _decode_png(png)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray, h=10)
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    return _to_png_bytes(cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR))
