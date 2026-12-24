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

from phone_directory import __version__
from phone_directory.core.importer import ImportPreview
from phone_directory.core.sources import SourceInfo
from phone_directory.i18n import isolate, ltr, plural, tr
from phone_directory.ui import styles

MAX_ISSUES_SHOWN = 200
WIDTH = 420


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
        self.setWindowTitle(tr("Import contacts"))
        self.setFixedWidth(WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        source = files[0].path.name if len(files) == 1 else plural(len(files), "file")
        contacts = plural(count, "contact")
        heading = tr("Import {contacts} from {source}", contacts=contacts, source=source)
        layout.addWidget(_text(heading, styles.HEADING))
        self.summary = _text(
            tr(
                "{new:,} new · {known:,} already in the directory",
                new=preview.new,
                known=count - preview.new,
            )
            + "\n"
            + tr("The original file is not changed, and you can undo the import afterwards.")
        )
        layout.addWidget(self.summary)

        problems = [
            tr("{file}: not imported. {reason}", file=f.path.name, reason=f.error)
            for f in preview.rejected
        ]
        many = len(preview.files) > 1
        for file in files:
            prefix = f"{isolate(file.path.name)}, " if many else ""
            problems += [prefix + issue for issue in file.issues]
        self.issues = QListWidget()
        if problems:
            layout.addWidget(_text(tr("{notes} to check:", notes=plural(len(problems), "note"))))
            self.issues.setAccessibleName(tr("Things to check"))
            self.issues.setWordWrap(True)
            self.issues.setMinimumHeight(120)
            self.issues.addItems(problems[:MAX_ISSUES_SHOWN])
            if len(problems) > MAX_ISSUES_SHOWN:
                self.issues.addItem(
                    tr("... and {count:,} more", count=len(problems) - MAX_ISSUES_SHOWN)
                )
            self.issues.setStyleSheet(styles.DIALOG_LIST)
            layout.addWidget(self.issues)

        buttons = QDialogButtonBox()
        cancel = buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        accept = buttons.addButton(
            tr("Import {contacts}", contacts=contacts), QDialogButtonBox.ButtonRole.AcceptRole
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
        close = QPushButton(tr("Close"))
        close.setStyleSheet(styles.SECONDARY_BUTTON)
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        _fit_height(self)


def shortcuts_dialog(parent: QWidget | None) -> InfoDialog:
    rows = (
        ("Ctrl+F", tr("Search")),
        ("\u2193", tr("Move from the search box to the list")),
        ("Enter", tr("Open the selected contact, or the first result")),
        ("Esc", tr("Clear the search, or close a card")),
        ("Ctrl+O", tr("Import contacts")),
        ("Ctrl+E", tr("Export all contacts")),
        ("F5", tr("Reload")),
        ("F1", tr("Show this list")),
    )
    return InfoDialog(tr("Keyboard shortcuts"), rows, parent)


def sources_dialog(sources: Sequence[SourceInfo], parent: QWidget | None) -> InfoDialog:
    # Files with a problem come first: they are the reason to open this dialog.
    ordered = sorted(sources, key=lambda s: s.error is None)
    rows = [(ltr(s.path.name), s.error or plural(s.count, "contact")) for s in ordered]
    return InfoDialog(tr("Contact sources"), rows, parent)


def about_dialog(log_folder: str, parent: QWidget | None) -> InfoDialog:
    rows = ((tr("Version"), __version__), (tr("Error log"), ltr(log_folder)))
    return InfoDialog(tr("About {app}", app=tr("Phone Directory")), rows, parent)
