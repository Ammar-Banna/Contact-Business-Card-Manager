"""Application bootstrap: logging, style, font and the main window."""

from __future__ import annotations

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PyQt6.QtCore import QLocale, QLockFile, QThread
from PyQt6.QtGui import QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication, QMessageBox, QStyleFactory

from phone_directory import __app_name__, __organization__, __version__, config, i18n, settings
from phone_directory.core import data_folder
from phone_directory.i18n import tr
from phone_directory.ui.widgets import apply_language

logger = logging.getLogger(__name__)


def configure_logging(log_file: Path | None = None) -> None:
    """Log to stderr and to a rotating file (3 x 512 KB).

    Set ``PHONE_DIRECTORY_DEBUG=1`` for verbose output. If the log file cannot be created
    (read-only profile, for example) the app keeps logging to stderr only.
    """
    level = logging.DEBUG if os.environ.get("PHONE_DIRECTORY_DEBUG") else logging.INFO
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    target = log_file or config.log_file()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(target, maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
        )
    except OSError:
        pass
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True,
    )


def _show_error_dialog() -> None:
    """Tell the user something went wrong, from the GUI thread only."""
    app = QApplication.instance()
    if app is None or QThread.currentThread() != app.thread():
        return
    QMessageBox.critical(
        None,
        tr("Phone Directory"),
        tr("An unexpected error occurred. The application will keep running.")
        + "\n\n"
        + tr("Details were saved to:")
        + f"\n{i18n.ltr(str(config.log_file()))}",
    )


def handle_exception(exc_type, exc, tb) -> None:
    """Log any uncaught exception instead of letting Qt abort the whole program.

    Without a hook, PyQt6 terminates the process when a slot raises.
    """
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    logger.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
    _show_error_dialog()


def install_exception_hook() -> None:
    sys.excepthook = handle_exception
    threading.excepthook = lambda args: handle_exception(
        args.exc_type, args.exc_value, args.exc_traceback
    )


def acquire_instance_lock() -> QLockFile | None:
    """Return a held lock, or ``None`` when another copy of the app is already running.

    The lock lives in the per-user state folder. Set ``PHONE_DIRECTORY_ALLOW_MULTIPLE=1``
    to disable the check.
    """
    folder = config.state_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return QLockFile(os.devnull)  # cannot lock; do not block the user
    lock = QLockFile(str(folder / "app.lock"))
    lock.setStaleLockTime(0)  # a lock left by a crashed process is taken over at once
    return lock if lock.tryLock(100) else None


def announce_to_installer() -> None:
    """Create the mutex that Setup and the uninstaller check (``AppMutex`` in installer.iss).

    Windows removes it when the process ends.
    """
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.CreateMutexW(None, False, "PhoneDirectoryIsRunning")


def load_app_font(app: QApplication) -> None:
    """Register the bundled Tajawal font (regular and bold) and make it the default."""
    family = None
    for path in config.APP_FONT_FILES:
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id == -1:
            logger.warning("Could not load font %s.", path)
        elif family is None:
            family = QFontDatabase.applicationFontFamilies(font_id)[0]
    if family is None:
        logger.warning("Using the system font.")
        return
    app.setFont(QFont(family, 10))


def choose_language() -> None:
    """Use the language the user picked, otherwise follow the system's."""
    system = (QLocale.system().uiLanguages() or ["en"])[0]
    default = i18n.ARABIC_CODE if system.startswith("ar") else i18n.ENGLISH
    i18n.set_language(settings.saved_language() or default)


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create and configure the ``QApplication`` instance."""
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__organization__)
    apply_language()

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
    install_exception_hook()
    announce_to_installer()
    choose_language()
    app = create_application()

    lock = None
    if not os.environ.get("PHONE_DIRECTORY_ALLOW_MULTIPLE"):
        lock = acquire_instance_lock()
        if lock is None:
            logger.info("Another instance is already running; exiting.")
            name = tr("Phone Directory")
            QMessageBox.information(None, name, tr("{app} is already running.", app=name))
            return 0

    try:
        data_folder.prepare()
    except OSError:
        logger.exception("Could not create the data folder")

    # Imported here so the window module is only loaded after QApplication exists.
    from phone_directory.ui.main_window import PhoneDirectoryApp

    window = PhoneDirectoryApp()
    window.show()
    code = app.exec()
    if lock is not None:
        lock.unlock()
    return code
