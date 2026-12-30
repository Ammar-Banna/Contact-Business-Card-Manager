"""Contact sources: read people from Excel, CSV, vCard or JSON files and merge them.

Every reader turns one file into a table; ``load_all`` reads all the files found in the
configured locations (files or folders), merges duplicates and reports per-file problems
so one broken file does not hide the others.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError, merge_contacts, normalize
from phone_directory.core.files import os_reason
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import csvfile, excel, jsonfile, vcard
from phone_directory.core.sources.base import RawTable, check_size
from phone_directory.i18n import tr

logger = logging.getLogger(__name__)

READERS: dict[str, Callable[[Path], RawTable]] = {
    ".xlsx": excel.read,
    ".xlsm": excel.read,
    ".csv": csvfile.read,
    ".tsv": csvfile.read,
    ".vcf": vcard.read,
    ".json": jsonfile.read,
}
SUPPORTED_SUFFIXES = tuple(READERS)


@dataclass
class SourceInfo:
    """What happened when one file was read."""

    path: Path
    count: int = 0
    error: str | None = None


@dataclass
class LoadResult:
    """The merged contacts plus a report for every file."""

    df: pd.DataFrame
    sources: list[SourceInfo] = field(default_factory=list)
    index: SearchIndex | None = None

    @property
    def failed(self) -> list[SourceInfo]:
        return [s for s in self.sources if s.error]

    @property
    def nothing_readable(self) -> bool:
        """True when there are sources but not one of them could be read."""
        return bool(self.sources) and len(self.failed) == len(self.sources)


# ------------------------------------------------------------------ one file
def is_supported(path: Path) -> bool:
    """True for a readable contact file (not an Excel lock file or a hidden file)."""
    return path.suffix.lower() in READERS and not path.name.startswith(("~$", "."))


def read_table(path: str | Path) -> RawTable:
    """Read and clean one file; the ``Source`` column holds the file name."""
    path = Path(path)
    reader = READERS.get(path.suffix.lower())
    try:
        if not path.is_file():
            raise DirectoryError(tr("File not found: {file}", file=str(path)))
        if reader is None:
            raise DirectoryError(tr("Unsupported file type: {type}", type=path.suffix or path.name))
        check_size(path)
        table = reader(path)
        table.contacts = normalize(table.contacts)
    except DirectoryError:
        raise
    except OSError as exc:
        raise DirectoryError(
            tr("Could not open {file}: {reason}", file=path.name, reason=os_reason(exc))
        ) from exc
    except Exception as exc:  # parsers raise many different exception types
        # The parser's own message may quote the file's contents: log only its type.
        logger.warning("Reader failure (%s) in a %s file", type(exc).__name__, path.suffix)
        raise DirectoryError(
            tr(
                "Could not read {file}. The file may be damaged, or it is not really a "
                "{type} file. Open it in its own program and save it again.",
                file=path.name,
                type=path.suffix,
            )
        ) from exc
    table.contacts["Source"] = path.name
    return table


def read_source(path: str | Path) -> pd.DataFrame:
    """The contacts of one file."""
    return read_table(path).contacts


# ----------------------------------------------------------------- all files
def discover(locations: Iterable[str | Path]) -> tuple[list[Path], list[SourceInfo]]:
    """Expand files and folders into the list of contact files to read.

    Folders are scanned (not recursively) for supported files. A location that does not
    exist or cannot be opened is reported as a failed source, not ignored silently.
    """
    files: list[Path] = []
    problems: list[SourceInfo] = []
    for location in map(Path, locations):
        try:
            if location.is_dir():
                found = [p for p in location.iterdir() if is_supported(p) and p.is_file()]
                files += sorted(found, key=lambda p: p.name.casefold())
            elif location.is_file():
                files.append(location)
            else:
                error = tr("File not found: {file}", file=str(location))
                problems.append(SourceInfo(location, error=error))
        except OSError as exc:
            error = tr("Could not open {file}: {reason}", file=str(location), reason=os_reason(exc))
            problems.append(SourceInfo(location, error=error))
    return list(dict.fromkeys(files)), problems


def load_all(locations: Iterable[str | Path]) -> LoadResult:
    """Read every source in *locations* and merge them. Problems are in ``result.failed``."""
    files, sources = discover(locations)
    frames: list[pd.DataFrame] = []
    for path in files:
        info = SourceInfo(path)
        try:
            frame = read_source(path)
            info.count = len(frame)
            frames.append(frame)
        except DirectoryError as exc:
            logger.warning("%s", exc)
            info.error = str(exc)
        sources.append(info)
    df = merge_contacts(frames)
    return LoadResult(df, sources, SearchIndex(df))
