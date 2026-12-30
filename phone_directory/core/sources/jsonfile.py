"""JSON contact lists: ``[{...}, ...]`` or ``{"contacts": [{...}, ...]}``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from phone_directory.core.columns import CONTACT_COLUMNS, KNOWN_KEYS, header_key
from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import (
    MAX_COLUMNS,
    RawTable,
    check_row_count,
    read_text,
)
from phone_directory.core.text import clean_value
from phone_directory.i18n import tr

_LIST_KEYS = ("contacts", "people", "data", "items")


def _scalar(value: Any) -> Any:
    """The first item of a list, and nothing for objects."""
    if isinstance(value, list):
        value = value[0] if value else None
    return None if isinstance(value, dict | list) else value


def _contact_list(path: Path) -> list[Any]:
    try:
        data = json.loads(read_text(path))
    except (json.JSONDecodeError, RecursionError) as exc:
        raise DirectoryError(tr("{file} is not valid JSON.", file=path.name)) from exc
    if isinstance(data, dict):
        data = next((data[k] for k in _LIST_KEYS if isinstance(data.get(k), list)), None)
    if not isinstance(data, list):
        raise DirectoryError(tr("{file} must contain a list of contacts.", file=path.name))
    return data


def read(path: Path) -> RawTable:
    items = [item for item in _contact_list(path) if isinstance(item, dict)]
    check_row_count(path, len(items))
    if not items:
        return RawTable(pd.DataFrame(columns=list(CONTACT_COLUMNS)))

    # Only recognised keys are kept: if every item had a key of its own, a table of all of
    # them would need gigabytes for a small file.
    records: list[dict[str, Any]] = []
    unused: dict[str, None] = {}
    for item in items:
        record: dict[str, Any] = {}
        for title, raw in item.items():
            value = _scalar(raw)
            if (key := header_key(title)) in KNOWN_KEYS:
                record.setdefault(key, value)
            elif value not in (None, "") and len(unused) < MAX_COLUMNS:
                unused.setdefault(clean_value(title))
        records.append(record)
    return RawTable(pd.DataFrame(records), unused_columns=list(unused))
