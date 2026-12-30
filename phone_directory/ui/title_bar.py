"""The bar at the top of the frameless main window."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPoint, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from phone_directory import config
from phone_directory.i18n import tr
from phone_directory.ui import styles
from phone_directory.ui.widgets import image_label

HEIGHT = 30


class TitleBar(QFrame):
    """Icon, title and the import, menu, minimize and close buttons."""

    import_clicked = pyqtSignal()
    menu_clicked = pyqtSignal()
    minimize_clicked = pyqtSignal()
    close_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(HEIGHT)
        self.setStyleSheet(f"background-color: {config.Colors.BACKGROUND};")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(10, 5, 5, 5)

        self._layout.addWidget(image_label(str(config.BRANDING_DIR / "icon.png"), (21, 21)))
        title = QLabel(tr("Phone Directory"))
        title.setStyleSheet(styles.TITLE_TEXT)
        self._layout.addWidget(title)
        self._layout.addStretch()

        import_button = self._add_button("+", tr("Import contacts"), self.import_clicked.emit)
        import_button.setToolTip(tr("Import contacts (or drop files on the window)"))
        self.menu_button = self._add_button("\u22ef", tr("More actions"), self.menu_clicked.emit)
        self.minimize_button = self._add_button("", tr("Minimize"), self.minimize_clicked.emit)
        self.show_minimized(False)
        close_button = self._add_button("✕", tr("Close"), self.close_clicked.emit)
        close_button.setStyleSheet(styles.CLOSE_BUTTON)

    def _add_button(self, text: str, name: str, action: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setFixedSize(34, 22)
        button.setStyleSheet(styles.MINIMIZE_BUTTON)
        button.clicked.connect(lambda _checked: action())
        self._layout.addWidget(button)
        return button

    def show_minimized(self, minimized: bool) -> None:
        """Make the minimize button offer the opposite of the current state."""
        self.minimize_button.setText("▲" if minimized else "▼")
        self.minimize_button.setToolTip(tr("Restore") if minimized else tr("Minimize to bar"))

    def menu_position(self) -> QPoint:
        return self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft())
