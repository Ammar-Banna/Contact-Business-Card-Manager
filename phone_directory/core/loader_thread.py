"""Background thread that reads the spreadsheet without freezing the UI."""

from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from phone_directory.core.directory import DirectoryError, load_directory

logger = logging.getLogger(__name__)


class LoadingThread(QThread):
    """Load the directory in a worker thread.

    Signals:
        progress_updated(int): loading progress from 0 to 100.
        loading_complete(object): the loaded ``pandas.DataFrame``.
        error_occurred(str): a message that can be shown to the user.
    """

    progress_updated = pyqtSignal(int)
    loading_complete = pyqtSignal(object)
    error_occurred = pyqtSignal(str)

    def __init__(self, path: str | Path, parent=None):
        super().__init__(parent)
        self.path = Path(path)

    def run(self) -> None:
        logger.info("Loading directory from %s", self.path)
        self.progress_updated.emit(10)
        try:
            df = load_directory(self.path)
        except DirectoryError as exc:
            logger.error("%s", exc)
            self.error_occurred.emit(str(exc))
            return
        except Exception:
            logger.exception("Unexpected error while loading the directory")
            self.error_occurred.emit("Loading failed: unexpected error (see log).")
            return
        self.progress_updated.emit(100)
        logger.info("Loaded %d contacts", len(df))
        self.loading_complete.emit(df)
