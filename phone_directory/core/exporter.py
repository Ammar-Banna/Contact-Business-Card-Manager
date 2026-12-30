"""Write the whole merged directory to one file (a backup or a copy to share)."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from phone_directory.core.columns import CONTACT_COLUMNS
from phone_directory.core.directory import DirectoryError
from phone_directory.core.files import atomic_write, os_reason
from phone_directory.i18n import tr

EXPORT_SUFFIXES = (".xlsx", ".csv")

_PHONE_LIKE = re.compile(r"[+\-]?[\d\s().\-]+")


def _csv_cell(value: str) -> str:
    """Neutralise text a spreadsheet would run as a formula, leaving phone numbers alone."""
    if value[:1] in ("=", "@") or (value[:1] in ("+", "-") and not _PHONE_LIKE.fullmatch(value)):
        return "'" + value
    return value


def _write_csv(df: pd.DataFrame, stream: BinaryIO) -> None:
    text = io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
    writer = csv.writer(text)
    writer.writerow(CONTACT_COLUMNS)
    for row in df[list(CONTACT_COLUMNS)].itertuples(index=False, name=None):
        writer.writerow([_csv_cell(v) for v in row])
    text.flush()
    text.detach()  # leave the stream open for the caller


def _write_xlsx(df: pd.DataFrame, stream: BinaryIO) -> None:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell

    book = Workbook(write_only=True)
    sheet = book.create_sheet("Contacts")
    sheet.freeze_panes = "A2"
    for letter, width in zip("ABCDE", (32, 12, 34, 22, 20), strict=True):
        sheet.column_dimensions[letter].width = width
    sheet.append(CONTACT_COLUMNS)
    for row in df[list(CONTACT_COLUMNS)].itertuples(index=False, name=None):
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value)
            cell.data_type = "s"  # always text: "=..." must never become a formula
            cells.append(cell)
        sheet.append(cells)
    book.save(stream)


def export_contacts(df: pd.DataFrame, path: str | Path) -> int:
    """Write every contact to *path* (.xlsx or .csv) and return how many were written."""
    path = Path(path)
    writers = {".xlsx": _write_xlsx, ".csv": _write_csv}
    writer = writers.get(path.suffix.lower())
    if writer is None:
        raise DirectoryError(
            tr("Choose a file ending in {suffixes}.", suffixes=", ".join(EXPORT_SUFFIXES))
        )
    try:
        with atomic_write(path) as stream:
            writer(df, stream)
    except PermissionError as exc:
        raise DirectoryError(
            tr(
                "Could not write {file}. Close it if it is open in another program, "
                "or choose another folder.",
                file=path.name,
            )
        ) from exc
    except OSError as exc:
        raise DirectoryError(
            tr("Could not write {file}: {reason}", file=path.name, reason=os_reason(exc))
        ) from exc
    return len(df)
