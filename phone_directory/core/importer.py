"""Import contact files into the data folder."""

from __future__ import annotations

import logging
import re
import shutil
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources import is_supported, read_source

logger = logging.getLogger(__name__)

_UNSAFE_CHARS = re.compile(r"[^\w.\- ()\u0600-\u06ff]")


@dataclass
class ImportResult:
    imported: list[Path] = field(default_factory=list)
    rejected: list[tuple[Path, str]] = field(default_factory=list)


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


def import_files(paths: Iterable[str | Path], dest_dir: Path) -> ImportResult:
    """Copy valid contact files into *dest_dir*.

    A file is only copied after it was read successfully and holds at least one contact,
    so a broken file never lands in the data folder. Existing files are never overwritten.
    """
    result = ImportResult()
    for path in map(Path, paths):
        try:
            if not is_supported(path):
                raise DirectoryError(f"Unsupported file type: {path.suffix or path.name}")
            if len(read_source(path)) == 0:
                raise DirectoryError(f"{path.name} contains no contacts.")
            dest_dir.mkdir(parents=True, exist_ok=True)
            target = unique_path(dest_dir, safe_name(path.name))
            shutil.copyfile(path, target)
        except (DirectoryError, OSError) as exc:
            logger.warning("Import of %s rejected: %s", path.name, exc)
            result.rejected.append((path, str(exc)))
        else:
            result.imported.append(target)
    return result
