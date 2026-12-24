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
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import csvfile, excel, jsonfile, vcard
from phone_directory.core.sources.base import check_size
from phone_directory.i18n import tr

logger = logging.getLogger(__name__)

READERS: dict[str, Callable[[Path], pd.DataFrame]] = {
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


def is_supported(path: Path) -> bool:
    """True for a readable contact file (not an Excel lock file or a hidden file)."""
    name = path.name
    return path.suffix.lower() in READERS and not name.startswith(("~$", "."))


def read_source(path: str | Path) -> pd.DataFrame:
    """Read and clean one file; the ``Source`` column holds the file name."""
    path = Path(path)
    if not path.is_file():
        raise DirectoryError(tr("File not found: {file}", file=str(path)))
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise DirectoryError(tr("Unsupported file type: {type}", type=path.suffix or path.name))
    check_size(path)
    try:
        raw = reader(path)
        df = normalize(raw)
    except DirectoryError:
        raise
    except Exception as exc:  # parsers raise many different exception types
        logger.debug("Reader failure for %s", path.name, exc_info=True)
        # The parser's own message is technical and may quote file contents: log only its type.
        logger.warning("Reader failure (%s) in a %s file", type(exc).__name__, path.suffix)
        raise DirectoryError(
            tr(
                "Could not read {file}. The file may be damaged, or it is not really a "
                "{type} file. Open it in its own program and save it again.",
                file=path.name,
                type=path.suffix,
            )
        ) from exc
    df["Source"] = path.name
    return df


def skipped_lines(path: Path) -> list[int]:
    """Line numbers the reader had to skip (only delimited text can have broken lines)."""
    return csvfile.skipped_lines(path) if path.suffix.lower() in (".csv", ".tsv") else []


def discover(locations: Iterable[str | Path]) -> tuple[list[Path], list[SourceInfo]]:
    """Expand files and folders into the list of contact files to read.

    Folders are scanned (not recursively) for supported files. A location that does not
    exist is reported as a failed source instead of being ignored silently.
    """
    files: list[Path] = []
    problems: list[SourceInfo] = []
    for location in map(Path, locations):
        if location.is_dir():
            found = sorted(
                (p for p in location.iterdir() if p.is_file() and is_supported(p)),
                key=lambda p: p.name.casefold(),
            )
            files.extend(found)
        elif location.is_file():
            files.append(location)
        else:
            problems.append(
                SourceInfo(location, error=tr("File not found: {file}", file=str(location)))
            )
    return list(dict.fromkeys(files)), problems


def load_all(locations: Iterable[str | Path]) -> LoadResult:
    """Read every source in *locations* and merge them.

    Raises ``DirectoryError`` only when nothing at all could be loaded.
    """
    locations = list(locations)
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

    if not files and not sources:
        where = ", ".join(str(p) for p in locations)
        raise DirectoryError(tr("No contact files found in: {place}", place=where))
    if sources and all(s.error for s in sources):
        raise DirectoryError(sources[0].error or tr("Could not load any contact file."))
    df = merge_contacts(frames)
    return LoadResult(df, sources, SearchIndex(df))
