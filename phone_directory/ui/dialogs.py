"""Small dialogs of the main window: import preview, contact sources, shortcuts and about."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from phone_directory import __app_name__, __version__
from phone_directory.core.importer import ImportPreview
from phone_directory.core.sources import SourceInfo
from phone_directory.ui import styles

MAX_ISSUES_SHOWN = 200
WIDTH = 420

SHORTCUTS = (
    ("Ctrl+F", "Search"),
    ("Down", "Move from the search box to the list"),
    ("Enter", "Open the selected contact, or the first result"),
    ("Esc", "Clear the search, or close a card"),
    ("Ctrl+O", "Import contacts"),
    ("Ctrl+E", "Export all contacts"),
    ("F5", "Reload"),
    ("F1", "Show this list"),
)


def plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def _text(text: str, style: str = styles.DIALOG_TEXT) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)  # may contain file and contact names
    label.setWordWrap(True)
    label.setStyleSheet(style)
    return label


def _fit_height(dialog: QDialog) -> None:
    """Give wrapped text its full height; Qt's own size hint assumes unwrapped lines."""
    dialog.resize(WIDTH, dialog.layout().heightForWidth(WIDTH))


class ImportDialog(QDialog):
    """Shows what an import would do and asks for the go-ahead."""

    def __init__(self, preview: ImportPreview, parent: QWidget | None = None):
        super().__init__(parent)
        files, count = preview.valid, preview.count
        self.setWindowTitle("Import contacts")
        self.setFixedWidth(WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        source = files[0].path.name if len(files) == 1 else f"{len(files)} files"
        layout.addWidget(_text(f"Import {plural(count, 'contact')} from {source}", styles.HEADING))
        self.summary = _text(
            f"{preview.new:,} new · {count - preview.new:,} already in the directory\n"
            "The original file is not changed, and you can undo the import afterwards."
        )
        layout.addWidget(self.summary)

        problems = [f"{f.path.name}: not imported. {f.error}" for f in preview.rejected]
        many = len(preview.files) > 1
        for file in files:
            prefix = f"{file.path.name}, " if many else ""
            problems += [prefix + issue for issue in file.issues]
        self.issues = QListWidget()
        if problems:
            layout.addWidget(_text(f"{plural(len(problems), 'thing')} to check:"))
            self.issues.setAccessibleName("Things to check")
            self.issues.setWordWrap(True)
            self.issues.setMinimumHeight(120)
            self.issues.addItems(problems[:MAX_ISSUES_SHOWN])
            if len(problems) > MAX_ISSUES_SHOWN:
                self.issues.addItem(f"... and {len(problems) - MAX_ISSUES_SHOWN:,} more")
            self.issues.setStyleSheet(styles.DIALOG_LIST)
            layout.addWidget(self.issues)

        buttons = QDialogButtonBox()
        cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        accept = buttons.addButton(
            f"Import {plural(count, 'contact')}", QDialogButtonBox.ButtonRole.AcceptRole
        )
        cancel.setStyleSheet(styles.SECONDARY_BUTTON)
        accept.setStyleSheet(styles.PRIMARY_BUTTON)
        accept.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        accept.setFocus()
        _fit_height(self)


class InfoDialog(QDialog):
    """A heading and rows of two columns, with a Close button."""

    def __init__(self, title: str, rows: Sequence[tuple[str, str]], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedWidth(WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(_text(title, styles.HEADING))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for row, (left, right) in enumerate(rows):
            grid.addWidget(_text(left, styles.DIALOG_KEY), row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(_text(right), row, 1)
        layout.addLayout(grid)
        close = QPushButton("Close")
        close.setStyleSheet(styles.SECONDARY_BUTTON)
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        _fit_height(self)


def shortcuts_dialog(parent: QWidget | None) -> InfoDialog:
    return InfoDialog("Keyboard shortcuts", SHORTCUTS, parent)


def sources_dialog(sources: Sequence[SourceInfo], parent: QWidget | None) -> InfoDialog:
    # Files with a problem come first: they are the reason to open this dialog.
    ordered = sorted(sources, key=lambda s: s.error is None)
    rows = [(s.path.name, s.error or plural(s.count, "contact")) for s in ordered]
    return InfoDialog("Contact sources", rows, parent)


def about_dialog(log_folder: str, parent: QWidget | None) -> InfoDialog:
    rows = (("Version", __version__), ("Error log", log_folder))
    return InfoDialog(f"About {__app_name__}", rows, parent)
