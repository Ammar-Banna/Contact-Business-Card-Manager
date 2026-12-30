"""Delimited text (.csv / .tsv), including Google Contacts and Outlook exports."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from itertools import chain
from pathlib import Path

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import RawTable, read_text, table_from_rows
from phone_directory.i18n import tr

_DELIMITERS = ",;\t"

#: Added after the last line. If it does not come back as a row of its own, a quote that was
#: never closed has swallowed the rest of the file. Control characters cannot occur in names.
_END = "\x01END"


def _delimiter(path: Path, text: str) -> str:
    """The delimiter used most in the header line."""
    header = text.lstrip().partition("\n")[0]
    preferred = "\t" if path.suffix.lower() == ".tsv" else ","
    return max(_DELIMITERS, key=lambda d: (header.count(d), d == preferred))


def read(path: Path) -> RawTable:
    text = read_text(path)
    lines = chain(io.StringIO(text, newline=""), [_END])
    reader = csv.reader(lines, delimiter=_delimiter(path, text))
    skipped: list[int] = []
    complete = False

    def rows_that_fit(width: int) -> Iterator[list[str]]:
        """Rows no wider than the header. Blank cells after the last column do not count."""
        nonlocal complete
        for row in reader:
            if row == [_END]:
                complete = True
            elif any(cell.strip() for cell in row[width:]):
                skipped.append(reader.line_num)
            else:
                yield row

    try:
        header = next((row for row in reader if any(row)), [])
        if header == [_END]:
            header, complete = [], True  # an empty file
        table = table_from_rows(path, header, rows_that_fit(len(header)))
    except csv.Error:
        complete = False
    if not complete:
        raise DirectoryError(tr("{file} is not a valid CSV file.", file=path.name))
    table.skipped_lines = skipped
    return table
