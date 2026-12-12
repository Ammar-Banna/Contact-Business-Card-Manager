"""Loading, cleaning and searching the contacts spreadsheet.

This module has no Qt dependency so it can be unit-tested on its own.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

#: Columns the application cannot work without.
REQUIRED_COLUMNS: tuple[str, ...] = ("Name", "Number", "Email")

#: Columns that are shown when present and filled with blanks otherwise.
OPTIONAL_COLUMNS: tuple[str, ...] = ("Phone", "Department")


class DirectoryError(Exception):
    """Raised when the spreadsheet cannot be used as a directory."""


def clean_value(value: Any) -> str:
    """Convert a spreadsheet cell to clean display text.

    * Empty cells (``NaN``/``None``) become ``""``.
    * Whole floats such as ``1234.0`` (pandas produces these when a numeric
      column contains blanks) become ``"1234"``.
    * Surrounding whitespace is removed.
    """
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
    return str(value).strip()


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and clean a raw contacts table.

    Column headers are stripped (the workbook ships with headers such as
    ``"Department "``), required columns are checked, optional ones are added
    when missing, every cell is turned into text and fully empty rows are
    dropped.
    """
    df = df.copy()
    df.columns = [str(col).strip() for col in df.columns]

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise DirectoryError(f"Missing column(s) in the spreadsheet: {', '.join(missing)}")

    for col in OPTIONAL_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    columns = list(REQUIRED_COLUMNS) + list(OPTIONAL_COLUMNS)
    df = df[columns].astype(object)
    df = df.apply(lambda column: column.map(clean_value))
    df = df[(df["Name"] != "") | (df["Number"] != "")]
    return df.reset_index(drop=True)


def load_directory(path: str | Path) -> pd.DataFrame:
    """Read the Excel workbook at *path* and return a normalised table."""
    path = Path(path)
    if not path.exists():
        raise DirectoryError(f"File not found: {path}")
    try:
        raw = pd.read_excel(path)
    except Exception as exc:  # openpyxl raises a variety of exception types
        raise DirectoryError(f"Could not read {path.name}: {exc}") from exc
    return normalize(raw)


def filter_contacts(df: pd.DataFrame, term: str) -> pd.DataFrame:
    """Return the rows whose name or extension contains *term* (case-insensitive)."""
    term = term.strip().casefold()
    if not term:
        return df
    names = df["Name"].str.casefold().str.contains(term, regex=False)
    numbers = df["Number"].str.contains(term, regex=False)
    return df[names | numbers]


def contact_at(df: pd.DataFrame, index: int) -> dict[str, str]:
    """Return the contact stored at row label *index* as a plain dict."""
    row: Mapping[str, str] = df.loc[index]
    return {key: str(value) for key, value in row.items()}
