"""Excel workbooks (.xlsx / .xlsm): the first worksheet is the contact list."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import (
    MAX_COLUMNS,
    MAX_UNCOMPRESSED_BYTES,
    RawTable,
    table_from_rows,
)
from phone_directory.i18n import tr

#: What a formula that failed shows; never a real value.
_CELL_ERRORS = {"#N/A", "#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#NULL!", "#NUM!"}


def _require_safe_xml() -> None:
    """Refuse to parse workbooks unless XML attacks (entity bombs, XXE) are blocked.

    openpyxl only protects itself when ``defusedxml`` is installed.
    """
    from openpyxl import xml as openpyxl_xml

    if not getattr(openpyxl_xml, "DEFUSEDXML", False):
        raise DirectoryError(
            tr(
                "Reading Excel files safely requires the 'defusedxml' package "
                "(pip install defusedxml)."
            )
        )


def _check_archive(path: Path, data: io.BytesIO) -> None:
    """Reject files that are not real workbooks or that would inflate to a huge size."""
    try:
        with zipfile.ZipFile(data) as archive:
            total = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise DirectoryError(tr("{file} is not a valid Excel workbook.", file=path.name)) from exc
    if total > MAX_UNCOMPRESSED_BYTES:
        raise DirectoryError(
            tr("{file} expands to an unreasonable size and was rejected.", file=path.name)
        )


def _rows(sheet: Any) -> Iterator[list[Any]]:
    # The width is limited here because openpyxl fills every gap: one stray cell in the last
    # column would otherwise cost gigabytes.
    for row in sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True):
        yield [None if isinstance(c, str) and c in _CELL_ERRORS else c for c in row]


def read(path: Path) -> RawTable:
    from openpyxl import load_workbook

    _require_safe_xml()
    # Read the whole file at once and close it at once. On Windows an open file cannot be
    # replaced, so holding it open while parsing would make Excel's "Save" fail whenever it
    # coincides with a reload. The size limit (checked by the caller) bounds the memory.
    data = io.BytesIO(path.read_bytes())
    _check_archive(path, data)
    with closing(load_workbook(data, read_only=True, data_only=True, keep_links=False)) as book:
        sheet = book.worksheets[0]
        sheet.reset_dimensions()  # some programs write a wrong size
        rows = _rows(sheet)
        header = next((row for row in rows if any(row)), [])
        return table_from_rows(path, header, rows)
