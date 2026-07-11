"""Atomic file writes — a crashed run never leaves a torn cache/artifact
file (spec §5.3). One owner for the tmp-then-replace ritual."""

from __future__ import annotations

from pathlib import Path


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))
