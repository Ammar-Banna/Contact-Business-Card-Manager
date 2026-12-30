"""Small reusable widgets and helpers."""

from __future__ import annotations

import html
import logging
from collections.abc import Callable

from PyQt6.QtCore import (
    QEasingCurve,
    QLibraryInfo,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTranslator,
    pyqtSignal,
)
from PyQt6.QtGui import QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QWidget

from phone_directory import config, i18n
from phone_directory.config import Colors as C

logger = logging.getLogger(__name__)

#: Base layout unit in pixels. Every card measurement is a multiple of it, so the whole
#: card can be scaled by changing this one number.
P = 14


def plain_tooltip(text: str) -> str:
    """Return *text* as a tooltip that Qt shows literally.

    Qt renders a tooltip as HTML when it looks like markup, so data from a contact file
    must be escaped and wrapped to be shown as written.
    """
    return f"<p>{html.escape(text)}</p>".replace("\n", "<br>")


class ClickableLabel(QLabel):
    """A ``QLabel`` that emits ``clicked`` when pressed with the left button."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event):  # noqa: N802 (Qt naming)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class ImageWidget(QWidget):
    """Paint a pixmap scaled to the widget at the target device's resolution.

    ``QLabel`` caches its scaled pixmap at screen resolution, which makes logos
    and icons blurry when the card is rendered for printing or export. This
    widget scales from the original image on every paint instead.
    """

    def __init__(self, path: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.pixmap = QPixmap(path)
        if self.pixmap.isNull():
            logger.warning("Image not found: %s", path)

    def paintEvent(self, _event):  # noqa: N802
        if self.pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self.pixmap)
        painter.end()


def fit_text(
    label: QLabel, text: str, max_width: int, size_px: int, min_px: int, bold: bool = False
) -> None:
    """Show *text* in *label*, shrinking the font so it fits in *max_width*.

    If the text is still too wide at *min_px* it is elided with "..." and the
    full value is kept in the tooltip.
    """
    label.setTextFormat(Qt.TextFormat.PlainText)  # contact data is never HTML
    font = QFont(QApplication.font())
    font.setBold(bold)
    for px in range(size_px, min_px - 1, -1):
        font.setPixelSize(px)
        if QFontMetrics(font).horizontalAdvance(text) <= max_width:
            break
    metrics = QFontMetrics(font)
    shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max_width)
    if shown != text:
        label.setToolTip(plain_tooltip(text))
    label.setFont(font)
    label.setText(shown)
    label.adjustSize()


class SlideMenu(QFrame):
    """A rounded panel tucked behind the card; its toggle button peeks out.

    Clicking the toggle slides the panel down to reveal the option buttons.
    """

    def __init__(
        self,
        parent: QWidget,
        x: int,
        icon: str,
        tooltip: str,
        options: list[tuple[str, str, Callable[[], None]]],
    ):
        super().__init__(parent)
        rows = len(options)
        self.setFixedSize(7 * P, (rows + 2) * 3 * P)
        self.setStyleSheet(f"QFrame {{ background-color: {C.BUTTON}; border-radius: {P}px; }}")

        # Closed: only the toggle (the bottom row) shows under the card (y = 20P).
        self.closed_y = 20 * P - (rows + 1) * 3 * P
        # Open: every option row is below the card.
        self.open_y = 17 * P
        self.move(x, self.closed_y)
        self.is_open = False
        self._animation: QPropertyAnimation | None = None

        toggle = menu_button(self, (rows + 1) * 3 * P, tooltip, icon=icon)
        toggle.setStyleSheet(
            "QPushButton {"
            f" border-bottom-left-radius: {P}px; border-bottom-right-radius: {P}px; "
            "}"
        )
        toggle.clicked.connect(self.toggle)

        # Options are listed top-down in the order they appear when open.
        for row, (text, tip, callback) in enumerate(options):
            button = menu_button(self, (row + 1) * 3 * P, tip, text=text)
            button.clicked.connect(callback)

    def toggle(self) -> None:
        self.is_open = not self.is_open
        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(config.animation_ms(70))
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.setStartValue(self.pos())
        target_y = self.open_y if self.is_open else self.closed_y
        self._animation.setEndValue(QPoint(self.x(), target_y))
        self._animation.start()


def menu_button(
    parent: QWidget, y: int, tooltip: str, text: str = "", icon: str | None = None
) -> QPushButton:
    button = QPushButton(text, parent)
    button.setObjectName("bottomButtons")
    button.setFixedSize(7 * P, 3 * P)
    button.move(0, y)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)  # icon-only buttons need a name for screen readers
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        button.setIcon(QIcon(config.icon(icon)))
        button.setIconSize(QSize(2 * P, 2 * P))
    return button


_qt_translator = QTranslator()


def apply_language() -> None:
    """Make Qt follow the interface language: its own texts, and the layout direction."""
    QApplication.removeTranslator(_qt_translator)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if _qt_translator.load(f"qtbase_{i18n.language()}", folder):  # "OK", "Cancel", "Copy"...
        QApplication.installTranslator(_qt_translator)
    QApplication.setLayoutDirection(
        Qt.LayoutDirection.RightToLeft if i18n.is_rtl() else Qt.LayoutDirection.LeftToRight
    )


def image_label(path: str, size: tuple[int, int], fallback: str = "") -> QLabel:
    """Return a label showing the image at *path* scaled to *size*.

    ``QPixmap`` does not raise on a missing file, it returns a null pixmap, so
    that is checked explicitly and *fallback* text is shown instead.
    """
    label = QLabel()
    pixmap = QPixmap(path)
    if pixmap.isNull():
        logger.warning("Image not found: %s", path)
        label.setText(fallback)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    else:
        label.setPixmap(pixmap)
        label.setScaledContents(True)
        label.setFixedSize(*size)
    return label
