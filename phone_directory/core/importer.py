"""Import contact files into the data folder: inspect first, then copy all or nothing."""

from __future__ import annotations

import logging
import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError, merge_contacts
from phone_directory.core.files import atomic_write, os_reason, remove_leftovers
from phone_directory.core.sources import is_supported, read_source, skipped_lines
from phone_directory.i18n import tr
from phone_directory.utils.helpers import is_valid_email

logger = logging.getLogger(__name__)

_UNSAFE_CHARS = re.compile(r"[^\w.\- ()\u0600-\u06ff]")


@dataclass
class FilePreview:
    """What importing one file would do. Nothing has been copied yet."""

    path: Path
    count: int = 0
    issues: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class ImportPreview:
    files: list[FilePreview]
    new: int = 0  # contacts that are not in the directory yet

    @property
    def valid(self) -> list[FilePreview]:
        return [f for f in self.files if f.error is None]

    @property
    def rejected(self) -> list[FilePreview]:
        return [f for f in self.files if f.error is not None]

    @property
    def count(self) -> int:
        return sum(f.count for f in self.valid)


@dataclass(frozen=True)
class ImportedFile:
    """A copied file, remembered so that the import can be undone."""

    path: Path
    size: int
    modified_ns: int

    @classmethod
    def of(cls, path: Path) -> ImportedFile:
        stat = path.stat()
        return cls(path, stat.st_size, stat.st_mtime_ns)

    def is_unchanged(self) -> bool:
        """False once the user edited or removed the copy; undo must then leave it alone."""
        try:
            return ImportedFile.of(self.path) == self
        except OSError:
            return False


def safe_name(name: str) -> str:
    """A file name that cannot escape the data folder or hide as a lock/hidden file."""
    cleaned = _UNSAFE_CHARS.sub("_", Path(name).name).strip(" .")
    return cleaned.lstrip("~") or "contacts"


def unique_path(folder: Path, name: str) -> Path:
    """``folder/name``, or ``folder/name (2).ext`` etc. so nothing is ever overwritten."""
    target = folder / name
    stem, suffix, n = target.stem, target.suffix, 2
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


def _row_issues(df: pd.DataFrame) -> list[str]:
    """Rows that will be imported but that the user may want to fix."""
    issues = []
    for name, number, email, phone in df[["Name", "Number", "Email", "Phone"]].itertuples(
        index=False, name=None
    ):
        if email and not is_valid_email(email):
            issues.append(
                tr(
                    "{name}: \u201c{email}\u201d is not a valid e-mail address",
                    name=name,
                    email=email,
                )
            )
        elif not (number or email or phone):
            issues.append(tr("{name}: no extension, e-mail or phone", name=name))
    return issues


def inspect_files(paths: Iterable[str | Path], existing: pd.DataFrame | None) -> ImportPreview:
    """Read *paths* and describe what importing them would do, without copying anything."""
    files, frames = [], []
    for path in map(Path, paths):
        preview = FilePreview(path)
        files.append(preview)
        try:
            if not is_supported(path):
                raise DirectoryError(
                    tr("Unsupported file type: {type}", type=path.suffix or path.name)
                )
            df = read_source(path)
            if len(df) == 0:
                raise DirectoryError(tr("{file} contains no contacts.", file=path.name))
            preview.count = len(df)
            preview.issues = [
                tr("Line {line}: skipped, it has more columns than the header", line=line)
                for line in skipped_lines(path)
            ] + _row_issues(df)
            frames.append(df)
        except DirectoryError as exc:
            preview.error = str(exc)
        except OSError as exc:
            preview.error = tr(
                "Could not open {file}: {reason}", file=path.name, reason=os_reason(exc)
            )
        if preview.error:
            logger.warning("Import of a %s file rejected", path.suffix or "nameless")
    known = [existing] if existing is not None and len(existing) else []
    new = len(merge_contacts(known + frames)) - sum(map(len, known)) if frames else 0
    return ImportPreview(files, new)


def import_files(paths: Iterable[Path], dest_dir: Path) -> list[ImportedFile]:
    """Copy *paths* into *dest_dir*; if one copy fails, the ones already made are removed.

    Existing files are never overwritten, and a crash in the middle of a copy leaves no
    partial file behind for the directory to read.
    """
    copied: list[ImportedFile] = []
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        remove_leftovers(dest_dir)
        for path in paths:
            target = unique_path(dest_dir, safe_name(path.name))
            with open(path, "rb") as source, atomic_write(target) as stream:
                shutil.copyfileobj(source, stream)
            copied.append(ImportedFile.of(target))
    except OSError as exc:
        for done in copied:
            done.path.unlink(missing_ok=True)
        logger.error("Import failed and was rolled back: %s", exc.strerror)
        raise DirectoryError(tr("Nothing was imported: {reason}.", reason=os_reason(exc))) from exc
    return copied
