"""On-disk OCR token cache (spec §5.3 — resume never re-extracts).

OCR is the expensive stage; tokens for a (pdf_sha256, page, region, engine)
key are deterministic, so they persist as JSON beside the render cache.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from .tokens import Bbox, Token


class OcrReader(Protocol):
    source: str

    def read_page(
        self, png: bytes, page: int, region: Bbox | None = None
    ) -> tuple[Token, ...]: ...


class OcrCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, sha: str, page: int, region: Bbox | None, source: str) -> Path:
        region_key = "full" if region is None else "-".join(map(str, region))
        return self.root / sha[:2] / f"{sha}_p{page}_{region_key}_{source}.json"

    def read_page(
        self, reader: OcrReader, png: bytes, *, sha: str, page: int, region: Bbox | None = None
    ) -> tuple[Token, ...]:
        path = self._path(sha, page, region, reader.source)
        if path.exists():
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
        tokens = reader.read_page(png, page=page, region=region)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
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
            encoding="utf-8",
        )
        tmp.replace(path)
        return tokens
