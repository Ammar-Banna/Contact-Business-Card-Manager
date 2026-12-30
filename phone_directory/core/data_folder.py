"""The contacts folder of a packaged build: creating it, and removing the sample from it."""

from __future__ import annotations

import contextlib
import filecmp
import shutil
from pathlib import Path

from phone_directory import config


def _bundled_sample() -> Path:
    """The sample inside a packaged build. It does not exist when running from source."""
    return config.RESOURCE_ROOT / "sample"


def prepare() -> None:
    """Create the contacts folder of a packaged build the first time it starts.

    Contacts found beside the program (from a version that kept them there) are moved to
    the user's folder; otherwise the sample is copied. An existing folder is never touched,
    and an interrupted copy is started again instead of being mistaken for a complete one.
    """
    if not config.is_packaged() or config.DATA_DIR.exists():
        return
    old = config.program_dir() / "data"
    moving = old != config.DATA_DIR and old.is_dir() and any(old.iterdir())

    partial = config.DATA_DIR.with_name("data.partial")
    if partial.exists():
        shutil.rmtree(partial)
    shutil.copytree(old if moving else _bundled_sample(), partial)
    partial.rename(config.DATA_DIR)

    if moving:
        # Keep the original under a name that shows it is no longer read. In Program Files
        # this is not permitted; it then simply stays where it was.
        with contextlib.suppress(OSError):
            old.rename(old.with_name("data (moved to AppData)"))


def sample_files() -> list[Path]:
    """Sample files still in the contacts folder. One that the user edited does not count."""
    if not config.is_packaged():
        return []
    try:
        pairs = [(file, config.DATA_DIR / file.name) for file in _bundled_sample().iterdir()]
        return [c for file, c in pairs if c.is_file() and filecmp.cmp(file, c, shallow=False)]
    except OSError:
        return []


def remove_sample() -> bool:
    """Delete the unedited sample files; False if one could not be deleted."""
    for file in sample_files():
        with contextlib.suppress(OSError):
            file.unlink()
    return not sample_files()
