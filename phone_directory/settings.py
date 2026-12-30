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


def _text(key: str) -> str | None:
    value = _load().get(key)
    return value if isinstance(value, str) else None


def _save(key: str, value: str) -> None:
    """Raises ``OSError`` if the file cannot be written."""
    data = {**_load(), key: value}
    _path().parent.mkdir(parents=True, exist_ok=True)
    with atomic_write(_path()) as stream:
        stream.write(json.dumps(data, indent=2).encode("utf-8"))


def saved_language() -> str | None:
    """The language the user picked, or ``None`` if they never did."""
    return _text("language")


def save_language(code: str) -> None:
    _save("language", code)


def country_code() -> str:
    """Digits put before local phone numbers for WhatsApp, such as ``"966"``, or ``""``."""
    code = _text("country_code") or ""
    return code if code.isascii() and code.isdigit() else ""


def save_country_code(code: str) -> None:
    _save("country_code", code)
