"""Stage 0.1 — in-memory batch zip walker (spec §4, §9).

Walks ``MMDDYYYYPayables.zip → MMDDYYYYPayables/ → MMDDYYYY{ENTITY}Payable/``
without extracting anything to disk. Entities are an open set, parsed from the
folder pattern. Date-prefix disagreements between zip, folders, and workbook
names are warnings, never failures (spec §4 Stage 0.1; fixture: ``04212026``
holds ``04262026*.xlsx``).
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

_ENTITY_DIR_RE = re.compile(r"^(?P<date>\d{8})(?P<entity>[A-Za-z]+)Payable$")
_DATE_PREFIX_RE = re.compile(r"^(\d{8})")
_SUPPLEMENT_RE = re.compile(r"\(\d+\)\.xlsx$", re.IGNORECASE)


@dataclass(frozen=True)
class StructureWarning:
    """A non-fatal structural oddity observed while walking a batch."""

    code: str
    message: str


@dataclass(frozen=True)
class EntityFolder:
    """One ``MMDDYYYY{ENTITY}Payable/`` directory inside a batch zip."""

    zip_path: Path
    batch_date: str
    folder: str  # directory basename, e.g. "04102026AGRPayable"
    folder_date: str  # 8-digit prefix of the folder name
    entity: str  # e.g. "AGR" — open set
    xlsx_names: tuple[str, ...]  # full zip member names, primary before supplements
    pdf_names: tuple[str, ...]  # full zip member names


@dataclass(frozen=True)
class Batch:
    """One ``MMDDYYYYPayables.zip``. Identity: the 8-digit date prefix."""

    zip_path: Path
    batch_date: str
    folders: tuple[EntityFolder, ...]
    warnings: tuple[StructureWarning, ...] = field(default_factory=tuple)


def workbook_sort_key(member_name: str) -> tuple[int, str]:
    """Primary workbook first, then supplements (``…(2).xlsx``), by name."""
    base = PurePosixPath(member_name).name
    return (1 if _SUPPLEMENT_RE.search(base) else 0, base)


def is_supplement(member_name: str) -> bool:
    return _SUPPLEMENT_RE.search(PurePosixPath(member_name).name) is not None


def scan_batch(zip_path: Path) -> Batch:
    """Enumerate one batch zip's entity folders from its member list.

    Metadata only — no member bytes are read here. Callers stream bytes with
    :func:`read_member` (or their own per-worker handle) one member at a time.
    """
    zip_date_m = _DATE_PREFIX_RE.match(zip_path.name)
    batch_date = zip_date_m.group(1) if zip_date_m else ""
    warnings: list[StructureWarning] = []
    if not zip_date_m:
        warnings.append(
            StructureWarning("zip-name", f"no 8-digit date prefix on {zip_path.name}")
        )

    by_folder: dict[str, tuple[list[str], list[str]]] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = PurePosixPath(info.filename).parts
            name_lower = info.filename.lower()
            if len(parts) != 3:
                warnings.append(
                    StructureWarning(
                        "unexpected-depth", f"member outside batch/entity layout: {info.filename}"
                    )
                )
                continue
            top, folder, _ = parts
            top_m = _DATE_PREFIX_RE.match(top)
            if batch_date and (not top_m or top_m.group(1) != batch_date):
                warnings.append(
                    StructureWarning(
                        "zip-folder-date-mismatch",
                        f"top folder {top!r} disagrees with zip date {batch_date}",
                    )
                )
            xlsx, pdfs = by_folder.setdefault(folder, ([], []))
            if name_lower.endswith(".xlsx"):
                xlsx.append(info.filename)
            elif name_lower.endswith(".pdf"):
                pdfs.append(info.filename)
            else:
                warnings.append(
                    StructureWarning("unknown-member", f"not a PDF or workbook: {info.filename}")
                )

    folders: list[EntityFolder] = []
    for folder, (xlsx, pdfs) in sorted(by_folder.items()):
        m = _ENTITY_DIR_RE.match(folder)
        if not m:
            warnings.append(
                StructureWarning("folder-pattern", f"folder does not match entity pattern: {folder}")
            )
            continue
        folder_date, entity = m.group("date"), m.group("entity")
        if batch_date and folder_date != batch_date:
            warnings.append(
                StructureWarning(
                    "folder-date-mismatch",
                    f"folder {folder} disagrees with zip date {batch_date}",
                )
            )
        for member in xlsx:
            wb_m = _DATE_PREFIX_RE.match(PurePosixPath(member).name)
            if wb_m and wb_m.group(1) != folder_date:
                warnings.append(
                    StructureWarning(
                        "workbook-date-mismatch",
                        f"workbook {PurePosixPath(member).name!r} disagrees with "
                        f"folder date {folder_date} — naming is a warning, not identity",
                    )
                )
        folders.append(
            EntityFolder(
                zip_path=zip_path,
                batch_date=batch_date,
                folder=folder,
                folder_date=folder_date,
                entity=entity,
                xlsx_names=tuple(sorted(xlsx, key=workbook_sort_key)),
                pdf_names=tuple(sorted(pdfs)),
            )
        )

    return Batch(
        zip_path=zip_path,
        batch_date=batch_date,
        folders=tuple(folders),
        warnings=tuple(warnings),
    )


def read_member(zip_path: Path, member_name: str) -> bytes:
    """Read one zip member into memory. One handle per call — callers doing
    bulk reads should hold their own ``zipfile.ZipFile`` (one per worker,
    handles are not thread-safe — spec §9)."""
    with zipfile.ZipFile(zip_path) as zf:
        return zf.read(member_name)
