"""Central configuration: file locations, brand colours and contact settings.

Every path is resolved from the project root (or, in a PyInstaller build, from
the bundle), so the application works no matter which directory it is started
from.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
from pathlib import Path


def _resource_root() -> Path:
    """Folder that holds the read-only ``assets`` directory."""
    if getattr(sys, "frozen", False):
        # PyInstaller unpacks bundled resources into ``sys._MEIPASS``.
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


RESOURCE_ROOT = _resource_root()
ASSETS_DIR = RESOURCE_ROOT / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
BRANDING_DIR = ASSETS_DIR / "branding"
FONTS_DIR = ASSETS_DIR / "fonts"


def reduce_motion() -> bool:
    """True when animations should be skipped (``PHONE_DIRECTORY_REDUCE_MOTION=1``)."""
    return os.environ.get("PHONE_DIRECTORY_REDUCE_MOTION", "").lower() in ("1", "true", "yes")


def animation_ms(milliseconds: int) -> int:
    """Animation length, or 0 when the user prefers reduced motion."""
    return 0 if reduce_motion() else milliseconds


def state_dir() -> Path:
    """Per-user folder for the log file and the single-instance lock (never shared)."""
    slug = "phone-directory"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / slug
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / slug
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / slug


def _program_dir() -> Path:
    """Folder of the running executable (packaged builds only)."""
    return Path(sys.executable).resolve().parent


def is_portable() -> bool:
    """True for the zip download, which keeps its contacts beside the program."""
    return (_program_dir() / "portable.txt").is_file()


def _data_dir() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent.parent / "data"
    # An installed copy lives in Program Files, where a normal user cannot write.
    return (_program_dir() if is_portable() else state_dir()) / "data"


#: Folder scanned for contact files (``.xlsx``, ``.csv``, ``.vcf``, ``.json``).
DATA_DIR = _data_dir()


def log_file() -> Path:
    return state_dir() / "logs" / "phone-directory.log"


def source_locations() -> list[Path]:
    """Files and folders the contacts are read from.

    ``PHONE_DIRECTORY_SOURCES`` (paths separated by ``os.pathsep``) wins; the older
    ``PHONE_DIRECTORY_FILE`` names a single file; otherwise the ``data`` folder is used.
    """
    multiple = os.environ.get("PHONE_DIRECTORY_SOURCES")
    if multiple:
        return [Path(p) for p in multiple.split(os.pathsep) if p.strip()]
    single = os.environ.get("PHONE_DIRECTORY_FILE")
    return [Path(single)] if single else [DATA_DIR]


def import_dir() -> Path | None:
    """Folder that imported files are copied to, or ``None`` when only fixed files are read.

    It must be one of the folders being read, otherwise imports would seem to vanish.
    """
    if not os.environ.get("PHONE_DIRECTORY_SOURCES") and not os.environ.get("PHONE_DIRECTORY_FILE"):
        return DATA_DIR
    return next((p for p in source_locations() if p.is_dir()), None)


def prepare_data_folder() -> None:
    """Create the contacts folder of a packaged build the first time it starts.

    Contacts found beside the program (from a version that kept them there) are moved to
    the user's folder; otherwise the sample is copied. An existing folder is never touched,
    and an interrupted copy is started again instead of being mistaken for a complete one.
    """
    if not getattr(sys, "frozen", False) or DATA_DIR.exists():
        return
    old = _program_dir() / "data"
    moving = old != DATA_DIR and old.is_dir() and any(old.iterdir())

    partial = DATA_DIR.with_name("data.partial")
    if partial.exists():
        shutil.rmtree(partial)
    shutil.copytree(old if moving else RESOURCE_ROOT / "sample", partial)
    partial.rename(DATA_DIR)

    if moving:
        # Keep the original under a name that shows it is no longer read. In Program Files
        # this is not permitted; it then simply stays where it was.
        with contextlib.suppress(OSError):
            old.rename(old.with_name("data (moved to AppData)"))


APP_FONT_FILES = (FONTS_DIR / "Tajawal-Regular.ttf", FONTS_DIR / "Tajawal-Bold.ttf")

#: Window/taskbar icon.
APP_ICON_FILE = BRANDING_DIR / "icon.ico"

#: Logo shown on the splash screen and on every business card. Replace
#: ``assets/branding/logo.png`` with your organisation's logo, or point the
#: ``PHONE_DIRECTORY_LOGO`` environment variable at another image.
LOGO_FILE = Path(os.environ.get("PHONE_DIRECTORY_LOGO", BRANDING_DIR / "logo.png"))


def icon(name: str) -> str:
    """Return the absolute path of an icon in ``assets/icons`` as a string."""
    return str(ICONS_DIR / name)


class Colors:
    """Brand palette used across the interface."""

    PRIMARY = "#8c321e"
    PRIMARY_HOVER = "#be3415"
    BUTTON = "#7c321e"
    BUTTON_HOVER = "#9c321e"
    BUTTON_PRESSED = "#6c321e"
    TEXT_DARK = "#340B01"
    MUTED = "#7f8c8d"  # decoration only (scrollbar); too light for text
    MUTED_TEXT = "#545c5d"  # >= 4.5:1 on every surface it is used on
    PLACEHOLDER = "#6b6b6b"
    BACKGROUND = "#f0f0f0"
    SURFACE = "#e0e0e0"
    SURFACE_LIGHT = "#ecf0f1"
    SURFACE_BUTTON = "#d3d3d3"
    TOOLTIP = "#2c2c2c"


#: Prefix prepended to the internal extension to form the full landline number,
#: e.g. ``"+1 555 010 "``. When empty, the card shows ``"Ext. 1234"`` instead.
LANDLINE_PREFIX = ""

#: Width of the side-docked main window, in pixels.
WINDOW_WIDTH = 370
