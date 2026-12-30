"""Importing and exporting contacts from the main window, without freezing it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
from PyQt6.QtCore import QDir, QFile, QObject, QStandardPaths, pyqtSignal
from PyQt6.QtWidgets import QDialog, QFileDialog, QWidget

from phone_directory import config
from phone_directory.core import data_folder
from phone_directory.core.exporter import export_contacts
from phone_directory.core.importer import (
    ImportedFile,
    ImportPreview,
    import_files,
    inspect_files,
)
from phone_directory.core.sources import SUPPORTED_SUFFIXES
from phone_directory.i18n import plural, tr
from phone_directory.ui.dialogs import ImportDialog
from phone_directory.ui.workers import TaskThread

IMPORT_FAILED = "Import failed: {reason}"  # translated where they are shown
EXPORT_FAILED = "Export failed: {reason}"


class ContactTransfer(QObject):
    """Import, undo and export. One operation runs at a time."""

    message = pyqtSignal(str)
    #: Files were added to or removed from the data folder; carries the message to show.
    data_changed = pyqtSignal(str)

    def __init__(self, window: QWidget, contacts: Callable[[], pd.DataFrame | None]):
        super().__init__(window)
        self._window = window
        self._contacts = contacts
        self._last_import: list[ImportedFile] = []
        self._replace_sample = False  # chosen in the import dialog
        self.thread_: TaskThread | None = None

    # -------------------------------------------------------------- plumbing
    @property
    def busy(self) -> bool:
        return self.thread_ is not None

    @property
    def can_undo(self) -> bool:
        return bool(self._last_import)

    def wait(self) -> None:
        """Let a running copy or export finish (used when the window closes)."""
        thread, self.thread_ = self.thread_, None
        if thread is not None:
            thread.succeeded.disconnect()  # no import dialog for a closed window
            thread.wait()

    def _start(self, task: Callable[[], Any], done: Callable[[Any], None], failure: str) -> None:
        thread = TaskThread(task, self)
        self.thread_ = thread

        def finish(callback: Callable[[], None]) -> None:
            self.thread_ = None
            thread.finished.connect(thread.deleteLater)
            callback()

        thread.succeeded.connect(lambda result: finish(lambda: done(result)))
        thread.failed.connect(
            lambda text: finish(lambda: self.message.emit(tr(failure, reason=text)))
        )
        thread.start()

    def _refuse_if_busy(self) -> bool:
        if self.busy:
            self.message.emit(tr("Please wait until the current import or export is done."))
        return self.busy

    # ---------------------------------------------------------------- import
    def choose_and_import(self) -> None:
        patterns = " ".join(f"*{suffix}" for suffix in SUPPORTED_SUFFIXES)
        paths, _ = QFileDialog.getOpenFileNames(
            self._window, tr("Import contacts"), "", f"{tr('Contact files')} ({patterns})"
        )
        if paths:
            self.import_paths(paths)

    def import_paths(self, paths: list[str]) -> None:
        """Inspect *paths* in the background, show the preview, then copy them."""
        if self._refuse_if_busy():
            return
        folder = config.import_dir()
        if folder is None:
            self.message.emit(
                tr("Import is not available: this directory is set up to read fixed files only.")
            )
            return
        self.message.emit(tr("Checking the files..."))
        existing = self._contacts()
        self._start(
            lambda: inspect_files(paths, existing),
            lambda preview: self._review(preview, folder),
            IMPORT_FAILED,
        )

    def confirm(self, preview: ImportPreview) -> bool:
        dialog = ImportDialog(preview, self._window, has_sample=bool(data_folder.sample_files()))
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self._replace_sample = dialog.replaces_sample
        dialog.deleteLater()
        return accepted

    def _review(self, preview: ImportPreview, folder: Path) -> None:
        if not preview.valid:
            self.message.emit(tr(IMPORT_FAILED, reason=preview.rejected[0].error))
            return
        if not self.confirm(preview):
            self.message.emit(tr("Import cancelled; nothing was changed."))
            return
        # A drop or a shortcut can start another operation while the dialog is open.
        if self._refuse_if_busy():
            return

        def copy() -> list[ImportedFile]:
            copied = import_files([f.path for f in preview.valid], folder)
            if self._replace_sample:
                data_folder.remove_sample()
            return copied

        self._start(
            copy,
            lambda copied: self._imported(copied, preview.count),
            IMPORT_FAILED,
        )

    def _imported(self, copied: list[ImportedFile], count: int) -> None:
        self._last_import = copied
        self.data_changed.emit(tr("Imported {contacts}", contacts=plural(count, "contact")))

    def undo_import(self) -> None:
        """Move the files of the last import to the recycle bin."""
        if not self._last_import or self._refuse_if_busy():
            return
        if not all(f.is_unchanged() for f in self._last_import):
            self.message.emit(
                tr(
                    "Not undone: an imported file was edited since. Remove it from the data "
                    "folder yourself if you no longer need it."
                )
            )
            return
        kept = [f for f in self._last_import if not self._trash(f.path)]
        removed = len(kept) < len(self._last_import)
        self._last_import = kept
        text = (
            tr(
                "Could not move an imported file to the recycle bin; "
                "delete it from the data folder."
            )
            if kept
            else tr("Import undone; the files are in the recycle bin.")
        )
        (self.data_changed if removed else self.message).emit(text)

    @staticmethod
    def _trash(path: Path) -> bool:
        result = QFile.moveToTrash(str(path))
        return result[0] if isinstance(result, tuple) else bool(result)

    def remove_sample(self) -> None:
        if data_folder.remove_sample():
            self.data_changed.emit(tr("The sample contacts were removed."))
        else:
            self.message.emit(tr("The sample contacts could not be removed."))

    # ---------------------------------------------------------------- export
    def choose_and_export(self) -> None:
        if self._refuse_if_busy():
            return
        df = self._contacts()
        if df is None or df.empty:
            self.message.emit(tr("There are no contacts to export yet."))
            return
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        path, chosen = QFileDialog.getSaveFileName(
            self._window,
            tr("Export all contacts"),
            QDir(documents).filePath(tr("Contacts") + ".xlsx"),
            f"{tr('Excel workbook')} (*.xlsx);;{tr('CSV file')} (*.csv)",
        )
        if path:
            if not Path(path).suffix:
                path += ".csv" if "*.csv" in chosen else ".xlsx"
            self.export_to(Path(path))

    def export_to(self, path: Path) -> None:
        df = self._contacts()
        if df is None or self._refuse_if_busy():
            return
        if any(path.parent.resolve() == p.resolve() for p in config.source_locations()):
            self.message.emit(
                tr("Choose another folder: files in the data folder are read as contacts.")
            )
            return
        self.message.emit(tr("Exporting..."))
        self._start(
            lambda: export_contacts(df, path),
            lambda count: self.message.emit(
                tr(
                    "Exported {contacts} to {file}",
                    contacts=plural(count, "contact"),
                    file=path.name,
                )
            ),
            EXPORT_FAILED,
        )
