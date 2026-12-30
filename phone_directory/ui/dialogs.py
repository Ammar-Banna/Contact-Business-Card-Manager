"""Small dialogs of the main window: import preview, contact sources, shortcuts and about."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from phone_directory import __version__, settings
from phone_directory.core.importer import ImportPreview
from phone_directory.core.sources import SourceInfo
from phone_directory.core.text import digits_only
from phone_directory.i18n import isolate, ltr, plural, tr
from phone_directory.ui import styles

logger = logging.getLogger(__name__)

SOURCE_CODE_URL = "https://github.com/Ammar-Banna/Contact-Business-Card-Manager"
MAX_ISSUES_SHOWN = 200
WIDTH = 420
MARGIN = 20


def _text(text: str, style: str = styles.DIALOG_TEXT) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)  # may contain file and contact names
    label.setWordWrap(True)
    label.setStyleSheet(style)
    return label


def _fit_height(dialog: QDialog) -> None:
    """Give wrapped text its full height; Qt's own size hint assumes unwrapped lines."""
    dialog.resize(WIDTH, dialog.layout().heightForWidth(WIDTH))


def _scrollable(content: QWidget, width: int) -> QScrollArea:
    """*content* at its full height, or scrolling if that would not fit on the screen."""
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    limit = QApplication.primaryScreen().availableGeometry().height() * 2 // 3
    area.setFixedHeight(min(content.layout().heightForWidth(width), limit))
    return area


class ImportDialog(QDialog):
    """Shows what an import would do and asks for the go-ahead."""

    def __init__(
        self, preview: ImportPreview, parent: QWidget | None = None, *, has_sample: bool = False
    ):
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
        summary = tr(
            "{new:,} new · {known:,} already in the directory",
            new=preview.new,
            known=preview.known,
        )
        if preview.repeated:
            summary += " · " + tr("{count:,} repeated", count=preview.repeated)
        note = tr("The original file is not changed, and you can undo the import afterwards.")
        self.summary = _text(f"{summary}\n{note}")
        layout.addWidget(self.summary)

        self._sample_box = QCheckBox(tr("Remove the sample contacts"))
        self._sample_box.setStyleSheet(styles.DIALOG_TEXT)
        self._sample_box.setChecked(has_sample)
        self._sample_box.setVisible(has_sample)
        layout.addWidget(self._sample_box)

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

    @property
    def replaces_sample(self) -> bool:
        return self._sample_box.isChecked()


class InfoDialog(QDialog):
    """A heading and rows of two columns, with a Close button."""

    def __init__(self, title: str, rows: Sequence[tuple[str, str]], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, 20, MARGIN, 16)
        layout.setSpacing(12)
        layout.addWidget(_text(title, styles.HEADING))
        table = QWidget()
        grid = QGridLayout(table)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for row, (left, right) in enumerate(rows):
            grid.addWidget(_text(left, styles.DIALOG_KEY), row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(_text(right), row, 1)
        layout.addWidget(_scrollable(table, WIDTH - 2 * MARGIN))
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
    licence = tr(
        "Free software without any warranty. The packaged program contains PyQt6 and is under "
        "the GNU GPL version 3; the licences are in the program folder. Source code: {url}",
        url=SOURCE_CODE_URL,
    )
    rows = (
        (tr("Version"), __version__),
        (tr("License"), licence),
        (tr("Error log"), ltr(log_folder)),
    )
    return InfoDialog(tr("About {app}", app=tr("Phone Directory")), rows, parent)


def ask_country_code(parent: QWidget | None) -> str:
    """Ask for the country code of local numbers and remember it. ``""`` if none was given."""
    text, accepted = QInputDialog.getText(
        parent,
        tr("Country code"),
        tr(
            "WhatsApp needs the country code. Which one belongs to numbers written without it, "
            "such as 05...? For example: 966"
        ),
        text=settings.country_code(),
    )
    code = digits_only(text).lstrip("0")
    if not accepted or not re.fullmatch(r"\d{1,3}", code):
        return ""
    try:
        settings.save_country_code(code)
    except OSError:
        logger.warning("The country code could not be saved")
    return code
