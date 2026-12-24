"""Delimited text (.csv / .tsv), including Google Contacts and Outlook exports."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import MAX_ROWS, read_text
from phone_directory.i18n import tr


def _delimiter(path: Path, text: str) -> str:
    try:
        return csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        return "\t" if path.suffix.lower() == ".tsv" else ","


def skipped_lines(path: Path) -> list[int]:
    """Line numbers that ``read`` skips because they have more cells than the header."""
    text = read_text(path)
    rows = csv.reader(io.StringIO(text), delimiter=_delimiter(path, text))
    lines = []
    try:
        header = next(rows, [])
        for row in rows:
            if len(row) > len(header):
                lines.append(rows.line_num)
    except csv.Error:  # e.g. a gigantic cell; the reader itself already coped with the file
        pass
    return lines


def read(path: Path) -> pd.DataFrame:
    text = read_text(path)
    delimiter = _delimiter(path, text)
    try:
        df = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            dtype=str,
            keep_default_na=False,
            on_bad_lines="skip",
            nrows=MAX_ROWS + 1,
        )
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except pd.errors.ParserError as exc:
        raise DirectoryError(tr("{file} is not a valid CSV file.", file=path.name)) from exc
    if len(df) > MAX_ROWS:
        raise DirectoryError(
            tr("{file} has more than {limit:,} contacts.", file=path.name, limit=MAX_ROWS)
        )
    return df
