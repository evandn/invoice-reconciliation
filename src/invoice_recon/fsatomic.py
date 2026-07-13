"""Atomic file writes — a crashed run never leaves a torn cache/artifact
file (spec §5.3). One owner for the tmp-then-replace ritual.

Each writer gets its own temp file: a shared tmp name races when several
threads (verify worker, /api/tokens, /api/region-read) cache the same page —
the loser's replace() finds its tmp already consumed and crashes.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))
