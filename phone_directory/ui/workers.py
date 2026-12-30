"""Background threads, so that reading and writing files never freezes the window."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from phone_directory.core.directory import DirectoryError, empty_directory
from phone_directory.core.sources import LoadResult, SourceInfo, load_all
from phone_directory.i18n import tr

logger = logging.getLogger(__name__)


def _unexpected_error() -> str:
    return tr("Something unexpected went wrong. Details are in the error log.")


class LoadingThread(QThread):
    """Read every contact source. Problems are part of the result, never an exception."""

    #: A file that is being saved can be unreadable or missing for a moment (half-written,
    #: locked by Excel). Loading is retried this many times before the problem is reported.
    RETRIES = 2
    RETRY_DELAY_SECONDS = 0.4

    progress_updated = pyqtSignal(int)  # 0 to 100
    loading_complete = pyqtSignal(object)  # LoadResult

    def __init__(self, locations: Iterable[str | Path], parent: QObject | None = None):
        super().__init__(parent)
        self.locations = [Path(p) for p in locations]

    def run(self) -> None:
        logger.info("Loading contacts from %s", ", ".join(p.name for p in self.locations))
        self.progress_updated.emit(10)
        try:
            result = self._load_with_retries()
        except Exception:
            logger.exception("Unexpected error while loading the contacts")
            source = SourceInfo(self.locations[0], error=_unexpected_error())
            result = LoadResult(empty_directory(), [source])
        self.progress_updated.emit(100)
        logger.info("Loaded %d contacts from %d file(s)", len(result.df), len(result.sources))
        self.loading_complete.emit(result)

    def _load_with_retries(self) -> LoadResult:
        result = load_all(self.locations)
        for attempt in range(1, self.RETRIES + 1):
            complete = result.sources and not result.failed
            if complete or self.isInterruptionRequested():
                break
            logger.info("A source could not be read; retrying (%d/%d)", attempt, self.RETRIES)
            self.msleep(int(self.RETRY_DELAY_SECONDS * 1000))
            result = load_all(self.locations)
        return result


class TaskThread(QThread):
    """Run one function in the background and report its result or a readable error."""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, task: Callable[[], Any], parent: QObject | None = None):
        super().__init__(parent)
        self._task = task

    def run(self) -> None:
        try:
            result = self._task()
        except DirectoryError as exc:
            self.failed.emit(str(exc))
        except Exception:
            logger.exception("Background task failed")
            self.failed.emit(_unexpected_error())
        else:
            self.succeeded.emit(result)
