"""Application bootstrap: logging, style, font and the main window."""

from __future__ import annotations

import logging
import os
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication, QStyleFactory

from phone_directory import __app_name__, __organization__, __version__, config

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    """Log to stderr. Set ``PHONE_DIRECTORY_DEBUG=1`` for verbose output."""
    level = logging.DEBUG if os.environ.get("PHONE_DIRECTORY_DEBUG") else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


def load_app_font(app: QApplication) -> None:
    """Register the bundled Arabic/Latin font and make it the default."""
    font_id = QFontDatabase.addApplicationFont(str(config.APP_FONT_FILE))
    if font_id == -1:
        logger.warning("Could not load font %s; using the system font.", config.APP_FONT_FILE)
        return
    family = QFontDatabase.applicationFontFamilies(font_id)[0]
    app.setFont(QFont(family, 10))


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create and configure the ``QApplication`` instance."""
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__organization__)
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    # Native look on Windows, Fusion everywhere else.
    available = {key.lower(): key for key in QStyleFactory.keys()}
    style = available.get("windowsvista") or available.get("fusion")
    if style:
        app.setStyle(style)

    load_app_font(app)
    return app


def main() -> int:
    """Entry point used by ``main.py`` and ``python -m phone_directory``."""
    configure_logging()
    app = create_application()

    # Imported here so the window module is only loaded after QApplication exists.
    from phone_directory.ui.main_window import PhoneDirectoryApp

    window = PhoneDirectoryApp()
    window.show()
    return app.exec()
