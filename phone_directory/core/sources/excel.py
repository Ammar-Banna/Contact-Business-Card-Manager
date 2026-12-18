"""Excel workbooks (.xlsx / .xlsm): the first worksheet is the contact list."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import MAX_ROWS, MAX_UNCOMPRESSED_BYTES


def _require_safe_xml() -> None:
    """Refuse to parse workbooks unless XML attacks (entity bombs, XXE) are blocked.

    openpyxl only protects itself when ``defusedxml`` is installed.
    """
    from openpyxl import xml as openpyxl_xml

    if not getattr(openpyxl_xml, "DEFUSEDXML", False):
        raise DirectoryError(
            "Reading Excel files safely requires the 'defusedxml' package (pip install defusedxml)."
        )


def _check_archive(path: Path, data: io.BytesIO) -> None:
    """Reject files that are not real workbooks or that would inflate to a huge size."""
    try:
        with zipfile.ZipFile(data) as archive:
            total = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise DirectoryError(f"{path.name} is not a valid Excel workbook.") from exc
    if total > MAX_UNCOMPRESSED_BYTES:
        raise DirectoryError(f"{path.name} expands to an unreasonable size and was rejected.")


def read(path: Path) -> pd.DataFrame:
    _require_safe_xml()
    # Read the whole file at once and close it at once. On Windows an open file cannot be
    # replaced, so holding it open while parsing would make Excel's "Save" fail whenever it
    # coincides with a reload. The size limit (checked by the caller) bounds the memory.
    data = io.BytesIO(path.read_bytes())
    _check_archive(path, data)
    df = pd.read_excel(
        data, sheet_name=0, dtype=str, keep_default_na=False, engine="openpyxl", nrows=MAX_ROWS + 1
    )
    if len(df) > MAX_ROWS:
        raise DirectoryError(f"{path.name} has more than {MAX_ROWS:,} rows.")
    return df
