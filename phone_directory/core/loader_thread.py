"""Background thread that reads the contact sources without freezing the UI."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from phone_directory.core.directory import DirectoryError
from phone_directory.core.sources import load_all
from phone_directory.i18n import tr

logger = logging.getLogger(__name__)


class LoadingThread(QThread):
    """Load every configured contact source in a worker thread.

    Signals:
        progress_updated(int): loading progress from 0 to 100.
        loading_complete(object): the ``LoadResult`` (merged table + per-file report).
        error_occurred(str): a message that can be shown to the user.
    """

    #: A file that is being saved can be unreadable for a moment (half-written, locked
    #: by Excel). Loading is retried this many extra times before an error is reported.
    RETRIES = 2
    RETRY_DELAY_SECONDS = 0.4

    progress_updated = pyqtSignal(int)
    loading_complete = pyqtSignal(object)
    error_occurred = pyqtSignal(str)

    def __init__(self, locations: Iterable[str | Path], parent=None):
        super().__init__(parent)
        self.locations = [Path(p) for p in locations]

    def _load_with_retries(self):
        """Run ``load_all``, retrying while any file fails to read; return the last outcome."""
        for attempt in range(self.RETRIES + 1):
            try:
                result = load_all(self.locations)
            except DirectoryError:
                if attempt == self.RETRIES:
                    raise
            else:
                if not result.failed or attempt == self.RETRIES:
                    return result
            logger.info("A source could not be read; retrying (%d/%d)", attempt + 1, self.RETRIES)
            time.sleep(self.RETRY_DELAY_SECONDS)
        raise AssertionError("unreachable")  # pragma: no cover

    def run(self) -> None:
        logger.info("Loading contacts from %s", ", ".join(p.name for p in self.locations))
        self.progress_updated.emit(10)
        try:
            result = self._load_with_retries()
        except DirectoryError as exc:
            logger.error("%s", exc)
            self.error_occurred.emit(str(exc))
            return
        except Exception:
            logger.exception("Unexpected error while loading the contacts")
            self.error_occurred.emit(
                tr("Something unexpected went wrong. Details are in the error log.")
            )
            return
        self.progress_updated.emit(100)
        logger.info("Loaded %d contacts from %d file(s)", len(result.df), len(result.sources))
        self.loading_complete.emit(result)
