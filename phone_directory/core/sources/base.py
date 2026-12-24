"""Limits and helpers shared by all contact-source readers."""

from __future__ import annotations

import os
from pathlib import Path

from phone_directory.core.directory import DirectoryError
from phone_directory.i18n import tr

#: Hard limits. A contact file is untrusted input: these stop a huge or hostile file
#: from exhausting memory or time.
DEFAULT_MAX_FILE_MB = 50
MAX_ROWS = 500_000
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # for zip-based formats (xlsx)


def max_file_bytes() -> int:
    """Largest accepted file size; override with ``PHONE_DIRECTORY_MAX_MB``."""
    try:
        megabytes = float(os.environ.get("PHONE_DIRECTORY_MAX_MB", DEFAULT_MAX_FILE_MB))
    except ValueError:
        megabytes = DEFAULT_MAX_FILE_MB
    return int(megabytes * 1024 * 1024)


def check_size(path: Path) -> None:
    size = path.stat().st_size
    if size > max_file_bytes():
        raise DirectoryError(
            tr(
                "{file} is too large ({size:.1f} MB; the limit is {limit:.0f} MB).",
                file=path.name,
                size=size / 1e6,
                limit=max_file_bytes() / 1e6,
            )
        )


def read_text(path: Path) -> str:
    """Read a text file, detecting the common encodings of exported contact files.

    UTF-8 (with or without BOM) and UTF-16 are tried first; Windows Arabic (cp1256)
    is the fallback for legacy exports. NUL bytes are removed.
    """
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1256", errors="replace")
    return text.replace("\x00", "")
