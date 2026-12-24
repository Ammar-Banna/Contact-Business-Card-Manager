"""JSON contact lists: ``[{...}, ...]`` or ``{"contacts": [{...}, ...]}``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources.base import MAX_ROWS, read_text
from phone_directory.i18n import tr

_LIST_KEYS = ("contacts", "people", "data", "items")


def _scalar(value: Any) -> str:
    """Flatten a JSON value to text; the first item of a list, nothing for objects."""
    if isinstance(value, list):
        value = value[0] if value else ""
    if isinstance(value, dict | list) or value is None:
        return ""
    return str(value)


def read(path: Path) -> pd.DataFrame:
    try:
        data = json.loads(read_text(path))
    except (json.JSONDecodeError, RecursionError) as exc:
        raise DirectoryError(tr("{file} is not valid JSON.", file=path.name)) from exc
    if isinstance(data, dict):
        data = next((data[k] for k in _LIST_KEYS if isinstance(data.get(k), list)), None)
    if not isinstance(data, list):
        raise DirectoryError(tr("{file} must contain a list of contacts.", file=path.name))
    if len(data) > MAX_ROWS:
        raise DirectoryError(
            tr("{file} has more than {limit:,} contacts.", file=path.name, limit=MAX_ROWS)
        )
    records = [
        {str(key): _scalar(value) for key, value in item.items()}
        for item in data
        if isinstance(item, dict)
    ]
    return pd.DataFrame(records)
