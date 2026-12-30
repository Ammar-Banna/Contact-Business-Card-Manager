"""The list of contacts, and the message shown in its place when there are none."""

from __future__ import annotations

import pandas as pd
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phone_directory.i18n import ltr, tr
from phone_directory.ui import styles
from phone_directory.ui.widgets import plain_tooltip

NAME_WIDTH, NUMBER_WIDTH = 240, 78  # the number fits six digits
LONG_NAME_CHARS = 20  # longer names and numbers get a tooltip, since the columns clip them
LONG_NUMBER_CHARS = 6
ROW_LABEL = Qt.ItemDataRole.UserRole


class ContactList(QStackedWidget):
    """Shows contacts, or says what to do when there are none."""

    opened = pyqtSignal(int)  # the row label of the contact in the directory
    clear_search_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.tree = self._create_tree()
        self.addWidget(self.tree)
        self._message_page = self._create_message_page()
        self.addWidget(self._message_page)

    def _create_tree(self) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setColumnCount(2)
        tree.setRootIsDecorated(False)
        tree.setAlternatingRowColors(True)
        tree.setHeaderHidden(True)
        tree.setUniformRowHeights(True)
        tree.setAccessibleName(tr("Contacts"))
        tree.setStyleSheet(styles.RESULTS_TREE)
        for column, width in enumerate((NAME_WIDTH, NUMBER_WIDTH)):
            tree.header().setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            tree.header().resizeSection(column, width)

        tree.itemClicked.connect(self._open)
        for key in ("Return", "Enter"):  # Enter is the one on the number pad
            shortcut = QShortcut(QKeySequence(key), tree)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(lambda: self._open(self.tree.currentItem()))
        return tree

    def _create_message_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)
        self.empty_title = QLabel()
        self.empty_hint = QLabel()
        for label, style in (
            (self.empty_title, styles.EMPTY_TITLE),
            (self.empty_hint, styles.EMPTY_HINT),
        ):
            label.setTextFormat(Qt.TextFormat.PlainText)  # shows search text and file names
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(style)
            layout.addWidget(label)
        self.clear_search_button = QPushButton(tr("Clear search"))
        self.clear_search_button.setStyleSheet(styles.CLOSE_BUTTON)
        self.clear_search_button.setFixedSize(120, 30)
        self.clear_search_button.clicked.connect(self.clear_search_clicked)
        layout.addWidget(self.clear_search_button, alignment=Qt.AlignmentFlag.AlignCenter)
        return page

    # ----------------------------------------------------------------- content
    def show_contacts(self, contacts: pd.DataFrame) -> None:
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        rows = zip(contacts.index, contacts["Name"], contacts["Number"], strict=True)
        self.tree.addTopLevelItems([self._create_item(*row) for row in rows])
        self.tree.setUpdatesEnabled(True)
        self.setCurrentWidget(self.tree)

    def show_message(self, title: str, hint: str, *, can_clear_search: bool = False) -> None:
        self.tree.clear()
        self.empty_title.setText(title)
        self.empty_hint.setText(hint)
        self.clear_search_button.setVisible(can_clear_search)
        self.setCurrentWidget(self._message_page)

    @staticmethod
    def _create_item(label: int, name: str, number: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([name, ltr(number) if number else "–"])
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if len(name) > LONG_NAME_CHARS:
            item.setToolTip(0, plain_tooltip(name))
        if len(number) > LONG_NUMBER_CHARS:
            item.setToolTip(1, plain_tooltip(number))
        # Extensions are not unique, so they cannot be used to look the contact up again.
        item.setData(0, ROW_LABEL, int(label))
        return item

    # --------------------------------------------------------------- selection
    def selected(self) -> int | None:
        """The row label of the selected contact."""
        item = self.tree.currentItem()
        return None if item is None else item.data(0, ROW_LABEL)

    def select(self, label: int) -> None:
        """Select a contact again after the list was refilled, without scrolling."""
        for position in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(position)
            if item.data(0, ROW_LABEL) == label:
                scroll = self.tree.verticalScrollBar().value()
                self.tree.setCurrentItem(item)
                self.tree.verticalScrollBar().setValue(scroll)
                return

    def focus_first(self) -> None:
        if first := self.tree.topLevelItem(0):
            self.tree.setFocus()
            self.tree.setCurrentItem(first)

    def open_first(self) -> None:
        self._open(self.tree.topLevelItem(0))

    def _open(self, item: QTreeWidgetItem | None) -> None:
        if item is not None:
            self.opened.emit(item.data(0, ROW_LABEL))
