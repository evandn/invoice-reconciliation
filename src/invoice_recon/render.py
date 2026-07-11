"""Stage 1 — page render cache (spec §4).

Every page renders once at a fixed DPI; OCR, the review viewer, and any vision
fallback share the cache. Keyed by ``(pdf_sha256, page, dpi)`` so a crashed run
resumes without re-rendering (§5.3).
"""

from __future__ import annotations

from pathlib import Path

import pymupdf


class RenderCache:
    def __init__(self, root: Path, dpi: int = 200) -> None:
        self.root = root
        self.dpi = dpi

    def _path(self, sha: str, page: int) -> Path:
        return self.root / sha[:2] / f"{sha}_p{page}@{self.dpi}.png"

    def page_png(self, pdf_bytes: bytes, sha: str, page: int) -> bytes:
        """PNG for one 1-based page, rendered on first request only."""
        path = self._path(sha, page)
        if path.exists():
            return path.read_bytes()
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
            pixmap = doc[page - 1].get_pixmap(dpi=self.dpi)
            png: bytes = pixmap.tobytes("png")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(png)
        tmp.replace(path)  # atomic: a crashed run never leaves a torn cache file
        return png
