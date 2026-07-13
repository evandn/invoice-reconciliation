"""On-disk OCR token cache (spec §5.3 — resume never re-extracts).

OCR is the expensive stage; tokens for a (pdf_sha256, page, region, engine)
key are deterministic, so they persist as JSON beside the render cache.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Protocol

from .fsatomic import atomic_write_text
from .tokens import Bbox, Token


class OcrReader(Protocol):
    source: str

    def read_page(
        self, png: bytes, page: int, region: Bbox | None = None
    ) -> tuple[Token, ...]: ...


class OcrCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._locks: dict[Path, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _path(self, sha: str, page: int, region: Bbox | None, source: str) -> Path:
        region_key = "full" if region is None else "-".join(map(str, region))
        return self.root / sha[:2] / f"{sha}_p{page}_{region_key}_{source}.json"

    def _lock_for(self, path: Path) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(path, threading.Lock())

    def cached(
        self, *, sha: str, page: int, region: Bbox | None = None, source: str
    ) -> bool:
        """True when tokens for this key are already on disk — callers can
        skip rendering the page at all."""
        return self._path(sha, page, region, source).exists()

    def read_page(
        self, reader: OcrReader, png: bytes, *, sha: str, page: int, region: Bbox | None = None
    ) -> tuple[Token, ...]:
        path = self._path(sha, page, region, reader.source)

        def load() -> tuple[Token, ...]:
            return tuple(
                Token(
                    text=t["text"],
                    page=t["page"],
                    bbox=(t["bbox"][0], t["bbox"][1], t["bbox"][2], t["bbox"][3]),
                    source=t["source"],
                    conf=t["conf"],
                )
                for t in json.loads(path.read_text(encoding="utf-8"))
            )

        if path.exists():
            return load()
        lock = self._lock_for(path)
        with lock:
            if path.exists():  # a concurrent caller OCR'd it meanwhile
                return load()
            tokens = reader.read_page(png, page=page, region=region)
            atomic_write_text(
                path,
                json.dumps(
                    [
                        {
                            "text": t.text,
                            "page": t.page,
                            "bbox": list(t.bbox),
                            "source": t.source,
                            "conf": t.conf,
                        }
                        for t in tokens
                    ]
                ),
            )
            return tokens
