"""Limits and helpers shared by all contact-source readers."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from phone_directory.core.columns import KNOWN_KEYS, header_key
from phone_directory.core.directory import DirectoryError
from phone_directory.core.text import clean_value
from phone_directory.i18n import tr

#: Hard limits. A contact file is untrusted input: these stop a huge or hostile file
#: from exhausting memory or time.
DEFAULT_MAX_FILE_MB = 50
MAX_ROWS = 500_000
MAX_COLUMNS = 256
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # for zip-based formats (xlsx)


@dataclass
class RawTable:
    """What a reader found in a file, before cleaning. Holds recognised columns only."""

    contacts: pd.DataFrame
    skipped_lines: list[int] = field(default_factory=list)
    unused_columns: list[str] = field(default_factory=list)  # they hold data, but which?


def table_from_rows(path: Path, header: Sequence[Any], rows: Iterable[Sequence[Any]]) -> RawTable:
    """Collect the recognised columns of *rows*, whatever else a file contains.

    Unknown columns are never stored: a tiny file can claim millions of them.
    """
    known: dict[str, int] = {}
    unknown: dict[int, str] = {}
    for position, title in enumerate(header[:MAX_COLUMNS]):
        key = header_key(title)
        if key in KNOWN_KEYS:
            known.setdefault(key, position)
        elif label := clean_value(title):
            unknown[position] = label

    columns: dict[str, list[Any]] = {key: [] for key in known}
    unused: dict[int, str] = {}
    count = 0
    for row in rows:
        if all(cell is None or cell == "" for cell in row):
            continue
        count += 1
        check_row_count(path, count)
        for key, position in known.items():
            columns[key].append(row[position] if position < len(row) else "")
        for position in [p for p in unknown if p < len(row) and clean_value(row[p])]:
            unused[position] = unknown.pop(position)
    names = [unused[position] for position in sorted(unused)]
    return RawTable(pd.DataFrame(columns, dtype=object), unused_columns=names)


def check_row_count(path: Path, count: int) -> None:
    if count > MAX_ROWS:
        raise DirectoryError(
            tr("{file} has more than {limit:,} contacts.", file=path.name, limit=MAX_ROWS)
        )


def max_file_bytes() -> int:
    """Largest accepted file size; override with ``PHONE_DIRECTORY_MAX_MB``."""
    try:
        megabytes = float(os.environ.get("PHONE_DIRECTORY_MAX_MB", DEFAULT_MAX_FILE_MB))
    except ValueError:
        megabytes = DEFAULT_MAX_FILE_MB
    return int(megabytes * 1024 * 1024)


def check_size(path: Path) -> None:
    size = path.stat().st_size
    if size > max_file_bytes():
        raise DirectoryError(
            tr(
                "{file} is too large ({size:.1f} MB; the limit is {limit:.0f} MB).",
                file=path.name,
                size=size / 1024**2,
                limit=max_file_bytes() / 1024**2,
            )
        )


def read_text(path: Path) -> str:
    """Read a text file, detecting the common encodings of exported contact files.

    UTF-8 (with or without BOM) and UTF-16 are tried first; Windows Arabic (cp1256)
    is the fallback for legacy exports. NUL bytes are removed.
    """
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1256", errors="replace")
    return text.replace("\x00", "")
