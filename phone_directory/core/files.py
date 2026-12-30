"""Writing files so that a crash or power cut never leaves a half-written one."""

from __future__ import annotations

import contextlib
import errno
import os
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from phone_directory.i18n import tr

TEMP_PREFIX = ".phone-directory-"  # hidden, so it is never picked up as a contact file
TEMP_SUFFIX = ".tmp"

_UNSAFE_CHARS = re.compile(r"[^\w.\- ()\u0600-\u06ff]")


def safe_name(name: str) -> str:
    """A file name that cannot escape its folder or hide as a lock/hidden file."""
    cleaned = _UNSAFE_CHARS.sub("_", Path(name).name).strip(" .")
    return cleaned.lstrip("~") or "contacts"


def safe_title(text: str) -> str:
    """*text* as a file name without extension: ``"Sales A/B"`` becomes ``"Sales A-B"``."""
    return safe_name(re.sub(r"[\\/]", "-", text))[:100].strip()


@contextlib.contextmanager
def atomic_write(target: Path) -> Iterator[BinaryIO]:
    """Write to a temporary file next to *target* and move it into place when complete."""
    # A plain open(), not mkstemp(): that would make the file unreadable for other users,
    # and the data folder may be shared.
    temp = target.parent / f"{TEMP_PREFIX}{uuid.uuid4().hex}{TEMP_SUFFIX}"
    try:
        with open(temp, "xb") as stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def os_reason(exc: OSError) -> str:
    """Why a file operation failed, in the user's language."""
    if exc.errno == errno.ENOSPC:
        return tr("the disk is full")
    if exc.errno in (errno.EACCES, errno.EPERM):
        return tr("access was denied")
    return tr("the file could not be read or written")


def remove_leftovers(folder: Path) -> None:
    """Delete temporary files left behind by a process that was killed while writing."""
    for temp in folder.glob(f"{TEMP_PREFIX}*{TEMP_SUFFIX}"):
        with contextlib.suppress(OSError):
            temp.unlink()
