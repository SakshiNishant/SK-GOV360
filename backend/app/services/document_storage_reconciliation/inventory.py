from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


_YEAR_RE = re.compile(r"^[0-9]{4}$")
_FILENAME_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|docx)$")
_TEMP_SUFFIX = ".tmp"
_REPARSE_POINT = 0x0400


@dataclass(frozen=True, slots=True)
class InventoryFile:
    storage_key: str
    size_bytes: int
    modified_at_utc: datetime


@dataclass(frozen=True, slots=True)
class InventoryReport:
    files: tuple[InventoryFile, ...]
    skipped_temp_files: int
    skipped_unexpected_entries: int
    skipped_unsafe_entries: int

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def total_size_bytes(self) -> int:
        return sum(item.size_bytes for item in self.files)


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)


def _is_real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not _is_reparse_point(info)


def _validate_root_path(root: Path) -> Path:
    absolute = Path(os.path.abspath(root))
    current = Path(absolute.anchor)

    # Reject symlinks and Windows reparse points in every existing
    # component, not only at the final storage-root path.
    for part in absolute.parts[1:]:
        current = current / part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
            raise ValueError(
                "Document storage root cannot contain symlink/reparse components"
            )
        if current != absolute and not stat.S_ISDIR(info.st_mode):
            raise ValueError("Document storage root path contains a non-directory")

    root_info = absolute.lstat()
    if not _is_real_directory(root_info):
        raise ValueError("Document storage root must be a real directory")

    return absolute


def _entry_info(entry: os.DirEntry) -> os.stat_result:
    # lstat semantics: never follow a symlink.
    return entry.stat(follow_symlinks=False)


def _safe_directory(entry: os.DirEntry) -> bool:
    return _is_real_directory(_entry_info(entry))


def _safe_regular_file(entry: os.DirEntry) -> tuple[bool, os.stat_result]:
    info = _entry_info(entry)
    return (
        stat.S_ISREG(info.st_mode) and not _is_reparse_point(info),
        info,
    )


def build_inventory(storage_root: str | Path) -> InventoryReport:
    """Build a read-only inventory of generated PDF/DOCX storage objects.

    Accepted layout:
        documents/YYYY/MM/<32-lowercase-hex-uuid>.pdf|docx

    Filesystem errors abort the operation. A partial inventory is never
    returned as a successful report.
    """
    root = Path(storage_root)

    try:
        root = _validate_root_path(root)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Configured document storage root does not exist: {root}"
        ) from exc

    documents_dir = root / "documents"

    try:
        documents_info = documents_dir.lstat()
    except FileNotFoundError:
        return InventoryReport((), 0, 0, 0)

    if not _is_real_directory(documents_info):
        return InventoryReport((), 0, 0, 1)

    files: list[InventoryFile] = []
    skipped_temp = 0
    skipped_unexpected = 0
    skipped_unsafe = 0
    current_year = datetime.now(timezone.utc).year

    with os.scandir(documents_dir) as years:
        for year_entry in years:
            if not _YEAR_RE.fullmatch(year_entry.name):
                skipped_unexpected += 1
                continue

            year_value = int(year_entry.name)
            if not 2000 <= year_value <= current_year:
                skipped_unexpected += 1
                continue

            if not _safe_directory(year_entry):
                skipped_unsafe += 1
                continue

            with os.scandir(year_entry.path) as months:
                for month_entry in months:
                    if (
                        len(month_entry.name) != 2
                        or not month_entry.name.isdigit()
                        or not 1 <= int(month_entry.name) <= 12
                    ):
                        skipped_unexpected += 1
                        continue

                    if not _safe_directory(month_entry):
                        skipped_unsafe += 1
                        continue

                    with os.scandir(month_entry.path) as entries:
                        for entry in entries:
                            if entry.name.lower().endswith(_TEMP_SUFFIX):
                                skipped_temp += 1
                                continue

                            if not _FILENAME_RE.fullmatch(entry.name):
                                skipped_unexpected += 1
                                continue

                            safe, info = _safe_regular_file(entry)
                            if not safe:
                                skipped_unsafe += 1
                                continue

                            storage_key = (
                                f"documents/{year_entry.name}/"
                                f"{month_entry.name}/{entry.name}"
                            )
                            files.append(
                                InventoryFile(
                                    storage_key=storage_key,
                                    size_bytes=info.st_size,
                                    modified_at_utc=datetime.fromtimestamp(
                                        info.st_mtime,
                                        tz=timezone.utc,
                                    ),
                                )
                            )

    files.sort(key=lambda item: item.storage_key)
    return InventoryReport(
        files=tuple(files),
        skipped_temp_files=skipped_temp,
        skipped_unexpected_entries=skipped_unexpected,
        skipped_unsafe_entries=skipped_unsafe,
    )