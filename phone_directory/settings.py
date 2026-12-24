"""The user's own preferences, kept in a small JSON file in the per-user folder."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from phone_directory import config
from phone_directory.core.files import atomic_write

logger = logging.getLogger(__name__)


def _path() -> Path:
    return config.state_dir() / "settings.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("The settings file could not be read; using the defaults")
        return {}
    return data if isinstance(data, dict) else {}


def saved_language() -> str | None:
    """The language the user picked, or ``None`` if they never did."""
    value = _load().get("language")
    return value if isinstance(value, str) else None


def save_language(code: str) -> None:
    """Remember *code* for the next start. Raises ``OSError`` if it cannot be written."""
    data = {**_load(), "language": code}
    _path().parent.mkdir(parents=True, exist_ok=True)
    with atomic_write(_path()) as stream:
        stream.write(json.dumps(data, indent=2).encode("utf-8"))
