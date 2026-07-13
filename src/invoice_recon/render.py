"""Stage 1 — page render cache (spec §4).

Every page renders once at a fixed DPI; OCR, the review viewer, and any vision
fallback share the cache. Keyed by ``(pdf_sha256, page, dpi)`` so a crashed run
resumes without re-rendering (§5.3). A per-key lock keeps concurrent callers
(verify worker + API request threads) from rendering the same page twice.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pymupdf

from .fsatomic import atomic_write_bytes


class RenderCache:
    def __init__(self, root: Path, dpi: int = 200) -> None:
        self.root = root
        self.dpi = dpi
        self._locks: dict[tuple[str, int], threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _path(self, sha: str, page: int) -> Path:
        return self.root / sha[:2] / f"{sha}_p{page}@{self.dpi}.png"

    def _lock_for(self, sha: str, page: int) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault((sha, page), threading.Lock())

    def page_png(self, pdf_bytes: bytes, sha: str, page: int) -> bytes:
        """PNG for one 1-based page, rendered on first request only."""
        path = self._path(sha, page)
        if path.exists():
            return path.read_bytes()
        with self._lock_for(sha, page):
            if path.exists():  # a concurrent caller rendered it meanwhile
                return path.read_bytes()
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
                pixmap = doc[page - 1].get_pixmap(dpi=self.dpi)
                png: bytes = pixmap.tobytes("png")
            atomic_write_bytes(path, png)
            return png
