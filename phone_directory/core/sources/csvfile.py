"""Delimited text (.csv / .tsv), including Google Contacts and Outlook exports."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import MAX_ROWS, read_text


def read(path: Path) -> pd.DataFrame:
    text = read_text(path)
    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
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
        raise DirectoryError(f"{path.name} is not a valid delimited file: {exc}") from exc
    if len(df) > MAX_ROWS:
        raise DirectoryError(f"{path.name} has more than {MAX_ROWS:,} rows.")
    return df
