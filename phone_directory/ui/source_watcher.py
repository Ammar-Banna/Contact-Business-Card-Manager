"""Noticing when a contact file is saved, added or removed."""

from __future__ import annotations

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal

from phone_directory import config
from phone_directory.core.sources import discover

DEBOUNCE_MS = 800


class SourceWatcher(QObject):
    """Emits ``changed`` once after a burst of changes to the contact files."""

    changed = pyqtSignal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._watcher = QFileSystemWatcher(self)
        self._timer = QTimer(self, singleShot=True, interval=DEBOUNCE_MS)
        self._timer.timeout.connect(self.changed)
        self._watcher.fileChanged.connect(self._on_change)
        self._watcher.directoryChanged.connect(self._on_change)
        self.refresh()

    def refresh(self) -> None:
        """Watch every source file and folder.

        Excel saves by replacing the file, which drops it from the watcher, so this runs
        again after every change.
        """
        locations = config.source_locations()
        files, _ = discover(locations)
        wanted = {str(p) for p in files} | {str(p) for p in locations if p.is_dir()}
        watched = {*self._watcher.files(), *self._watcher.directories()}
        if missing := sorted(wanted - watched):
            self._watcher.addPaths(missing)

    def remind(self) -> None:
        """Emit ``changed`` again after the usual delay."""
        self._timer.start()

    def _on_change(self, _path: str) -> None:
        self.refresh()
        self.remind()
