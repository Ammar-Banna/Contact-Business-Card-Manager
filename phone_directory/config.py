"""Central configuration: file locations, brand colours and contact settings.

Every path is resolved from the project root (or, in a PyInstaller build, from
the bundle), so the application works no matter which directory it is started
from.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_packaged() -> bool:
    """True in the installed or portable program, False when running from source."""
    return getattr(sys, "frozen", False)


def _resource_root() -> Path:
    """Folder that holds the read-only ``assets`` directory."""
    if is_packaged():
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
    """Per-user folder for settings, the log file and the single-instance lock."""
    slug = "phone-directory"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / slug
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / slug
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / slug


def program_dir() -> Path:
    """Folder of the running executable (packaged builds only)."""
    return Path(sys.executable).resolve().parent


def is_portable() -> bool:
    """True for the zip download, which keeps its contacts beside the program."""
    return (program_dir() / "portable.txt").is_file()


def _data_dir() -> Path:
    if not is_packaged():
        return Path(__file__).resolve().parent.parent / "data"
    # An installed copy lives in Program Files, where a normal user cannot write.
    return (program_dir() if is_portable() else state_dir()) / "data"


#: Folder scanned for contact files (``.xlsx``, ``.csv``, ``.vcf``, ``.json``).
DATA_DIR = _data_dir()


def log_file() -> Path:
    return state_dir() / "logs" / "phone-directory.log"


def source_locations() -> list[Path]:
    """Files and folders the contacts are read from.

    ``PHONE_DIRECTORY_SOURCES`` (paths separated by ``os.pathsep``) wins; the older
    ``PHONE_DIRECTORY_FILE`` names a single file; otherwise the ``data`` folder is used.
    """
    multiple = os.environ.get("PHONE_DIRECTORY_SOURCES", "").split(os.pathsep)
    if paths := [Path(p.strip()) for p in multiple if p.strip()]:
        return paths
    single = os.environ.get("PHONE_DIRECTORY_FILE")
    return [Path(single)] if single else [DATA_DIR]


def import_dir() -> Path | None:
    """Folder that imported files are copied to, or ``None`` when only fixed files are read.

    It must be one of the folders being read, otherwise imports would seem to vanish.
    """
    locations = source_locations()
    if locations == [DATA_DIR]:
        return DATA_DIR  # created by the first import if necessary
    return next((p for p in locations if p.is_dir()), None)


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
