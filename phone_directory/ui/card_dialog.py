"""The business-card dialog: shows one contact and lets the user act on it.

Layout
------
Every measurement is a multiple of the unit ``P`` (14 px), so the whole card
can be scaled by changing one number. The card itself is a 36P x 20P frame
(the same 9:5 ratio as a printed business card). Below it sit four slide-out
menus - Print, Share, Export and Copy - that are tucked behind the card and
slide down when their button is clicked.
"""

from __future__ import annotations

import atexit
import logging
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QMarginsF,
    QPoint,
    QPropertyAnimation,
    QRectF,
    QSize,
    QSizeF,
    Qt,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QPageLayout,
    QPageSize,
    QPainter,
    QPixmap,
)
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QMessageBox,
    QPushButton,
    QWidget,
)

from phone_directory import config
from phone_directory.config import Colors as C
from phone_directory.utils.helpers import digits_only, is_valid_email, plain_tooltip

logger = logging.getLogger(__name__)

#: Base layout unit in pixels.
P = 14

#: Printed card size in millimetres (standard 90 x 50 mm business card).
CARD_MM = (90.0, 50.0)
A4_MM = (210.0, 297.0)
A4_MARGIN_MM = 10.0

#: Resolution multiplier used when exporting the card as an image.
IMAGE_SCALE = 3

#: Placeholder shown for empty fields.
EMPTY = "N/A"


def landline_text(extension: str) -> str:
    """Full landline number for *extension*, or ``"Ext. N"`` without a prefix."""
    if not extension:
        return ""
    if config.LANDLINE_PREFIX:
        return f"{config.LANDLINE_PREFIX}{extension}"
    return f"Ext. {extension}"


class ClickableLabel(QLabel):
    """A ``QLabel`` that emits ``clicked`` when pressed with the left button."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event):  # noqa: N802 (Qt naming)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


_temp_dirs: list[Path] = []


def _private_temp_dir() -> Path:
    """A new temp folder only the current user can enter, removed when the app exits.

    A fixed file name in the shared temp folder could be pre-created by another user
    (as a symlink, for instance) or collide with a second running copy of the app.
    """
    folder = Path(tempfile.mkdtemp(prefix="phone-directory-"))  # created with mode 0700
    _temp_dirs.append(folder)
    return folder


@atexit.register
def _remove_temp_dirs() -> None:
    for folder in _temp_dirs:
        shutil.rmtree(folder, ignore_errors=True)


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

        toggle = _menu_button(self, (rows + 1) * 3 * P, tooltip, icon=icon)
        toggle.setStyleSheet(
            "QPushButton {"
            f" border-bottom-left-radius: {P}px; border-bottom-right-radius: {P}px; "
            "}"
        )
        toggle.clicked.connect(self.toggle)

        # Options are listed top-down in the order they appear when open.
        for row, (text, tip, callback) in enumerate(options):
            button = _menu_button(self, (row + 1) * 3 * P, tip, text=text)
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


def _menu_button(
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


class BusinessCardDialog(QDialog):
    """Frameless, draggable dialog showing one contact as a business card."""

    def __init__(self, data: dict[str, str], parent: QWidget | None = None):
        super().__init__(parent)
        self.data = data
        self.email = data.get("Email", "")
        self.mobile = data.get("Phone", "")
        self._drag_offset: QPoint | None = None

        self.setWindowTitle(f"Business Card - {data.get('Name', '')}")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setStyleSheet(f"""
            #bottomButtons {{
                font-size: {P}px; font-weight: bold; color: white;
                background-color: {C.BUTTON};
            }}
            #bottomButtons:hover {{ background-color: {C.BUTTON_HOVER}; }}
            #bottomButtons:pressed {{ background-color: {C.BUTTON_PRESSED}; }}
            #bottomButtons:focus {{ border: 2px solid white; }}
            QToolTip {{ color: white; background-color: {C.TOOLTIP}; }}
        """)
        self.setFixedSize(38 * P, 32 * P)
        self._center_on_screen()

        # The menus are created before the card so they sit behind it.
        self._create_menus()
        self._create_card()

    # ------------------------------------------------------------------ layout
    def _center_on_screen(self) -> None:
        area = QApplication.primaryScreen().availableGeometry()
        self.move(
            area.x() + (area.width() - self.width()) // 2,
            area.y() + (area.height() - self.height()) // 2,
        )

    def _create_card(self) -> None:
        self.card = QFrame(self)
        self.card.setObjectName("mainCard")
        self.card.setStyleSheet(f"""
            #mainCard {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 white, stop:0.8 white,
                    stop:0.8001 {C.PRIMARY}, stop:1 {C.PRIMARY});
            }}
            QWidget {{ background: transparent; color: {C.PRIMARY}; }}
        """)
        self.card.resize(36 * P, 20 * P)
        self.card.move((self.width() - self.card.width()) // 2, 0)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.card.setGraphicsEffect(shadow)

        white_area = int(self.card.height() * 0.8)

        # Organisation logo on the right of the white area.
        logo = ImageWidget(str(config.LOGO_FILE), self.card)
        logo_width = 10 * P
        if logo.pixmap.isNull():
            logo_height = 4 * P
        else:
            logo_height = round(logo_width * logo.pixmap.height() / logo.pixmap.width())
        logo.setFixedSize(logo_width, logo_height)
        logo.move(self.card.width() - logo_width - P, (white_area - logo_height) // 2)
        text_right_edge = logo.x() - P // 2

        # Close button in the top-right corner.
        close_button = QPushButton("✕", self)
        size = (P // 2) * 3
        close_button.setFixedSize(size, size)
        close_button.setToolTip("Close (Esc)")
        close_button.setAccessibleName("Close")
        close_button.setStyleSheet(f"""
            QPushButton {{
                font-family: "Segoe UI"; background-color: lightgray; color: {C.TEXT_DARK};
                border: none; border-radius: {size // 2}px; font-size: {(P // 3) * 2}px;
            }}
            QPushButton:hover {{ background-color: {C.SURFACE}; }}
        """)
        close_button.move(self.card.x() + self.card.width() - size - P // 2, P // 2)
        close_button.clicked.connect(self.close)

        # Name.
        name_label = QLabel(self.card)
        name_label.move(2 * P, 2 * P)
        fit_text(
            name_label,
            self.data.get("Name") or EMPTY,
            text_right_edge - name_label.x(),
            2 * P,
            P + 2,
            bold=True,
        )

        # Contact rows: icon + text.
        y = name_label.y() + name_label.height() + P
        extension = self.data.get("Number", "")
        rows = [
            (
                "email_icon.png",
                self.email,
                "Send an email",
                self.open_email if is_valid_email(self.email) else None,
            ),
            ("phone_icon.png", self.mobile, "Open a WhatsApp chat", self.open_whatsapp),
            (
                "telephone_icon.png",
                landline_text(extension),
                None,
                None,
            ),
        ]
        for icon_name, text, tooltip, action in rows:
            icon = ImageWidget(config.icon(icon_name), self.card)
            icon.setFixedSize(2 * P, 2 * P)
            icon.move(2 * P, y)

            label = ClickableLabel(self.card)
            label.move(icon.x() + icon.width() + P, y)
            fit_text(label, text or EMPTY, text_right_edge - label.x(), P + P // 2, P - 2)
            label.setMinimumHeight(icon.height())
            if text and action:
                label.setToolTip(tooltip)
                label.setCursor(Qt.CursorShape.PointingHandCursor)
                label.clicked.connect(action)
            y += icon.height() + P

        # Department in the coloured footer strip.
        department = QLabel(self.card)
        department.setStyleSheet("color: white;")
        fit_text(
            department,
            self.data.get("Department") or "",
            self.card.width() - 2 * P,
            P + P // 2,
            P - 2,
        )
        footer_height = self.card.height() - white_area
        department.move(
            (self.card.width() - department.width()) // 2,
            white_area + (footer_height - department.height()) // 2,
        )

    def _create_menus(self) -> None:
        self.print_menu = SlideMenu(
            self,
            2 * P,
            "print_icon.png",
            "Print",
            [
                ("Card", "Print on 9x5 cm card stock", lambda: self.print_card("Card")),
                ("A4", "Print on A4 paper", lambda: self.print_card("A4")),
            ],
        )

        self.share_button = QPushButton(self)
        self.share_button.setIcon(QIcon(config.icon("share_icon.png")))
        self.share_button.setIconSize(QSize(2 * P, 2 * P))
        self.share_button.setFixedSize(7 * P, 5 * P)
        self.share_button.move(11 * P, 18 * P)
        self.share_button.setToolTip("Share (open as image)")
        self.share_button.setAccessibleName("Share")
        self.share_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.share_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {C.BUTTON}; border-radius: {P}px; padding-top: {2 * P}px;
            }}
            QPushButton:hover {{ background-color: {C.BUTTON_HOVER}; }}
            QPushButton:pressed {{ background-color: {C.BUTTON_PRESSED}; }}
        """)
        self.share_button.clicked.connect(self.share_card)

        self.export_menu = SlideMenu(
            self,
            20 * P,
            "export_icon.png",
            "Export",
            [
                ("Card", "Export as a 9x5 cm PDF", lambda: self.export_as_pdf("Card")),
                ("A4", "Export as an A4 PDF", lambda: self.export_as_pdf("A4")),
                ("Image", "Export as a PNG image", self.export_as_image),
            ],
        )

        self.copy_menu = SlideMenu(
            self,
            29 * P,
            "copy_icon.png",
            "Copy",
            [
                ("Card", "Copy the card as an image", self.copy_card_to_clipboard),
                ("Number", "Copy the mobile number", lambda: self._copy_text(self.mobile)),
                ("Email", "Copy the email address", lambda: self._copy_text(self.email)),
            ],
        )

    # ---------------------------------------------------------------- dragging
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._drag_offset = None
        event.accept()

    # ------------------------------------------------------------- rendering
    def card_image(self, scale: int = IMAGE_SCALE) -> QPixmap:
        """Render the card (without its drop shadow) at *scale* x resolution."""
        effect = self.card.graphicsEffect()
        if effect:
            effect.setEnabled(False)
        try:
            pixmap = QPixmap(self.card.size() * scale)
            pixmap.setDevicePixelRatio(scale)
            pixmap.fill(Qt.GlobalColor.transparent)
            self.card.render(pixmap)
        finally:
            if effect:
                effect.setEnabled(True)
        return pixmap

    def _render_to_printer(self, printer: QPrinter, size_type: str) -> None:
        """Draw the card on *printer*: full page for "Card", top-left for "A4"."""
        painter = QPainter()
        if not painter.begin(printer):
            raise RuntimeError("Could not start the print job.")
        try:
            px_per_mm = printer.resolution() / 25.4
            if size_type == "A4":
                x = y = A4_MARGIN_MM * px_per_mm
            else:
                x = y = 0.0
            target = QRectF(x, y, CARD_MM[0] * px_per_mm, CARD_MM[1] * px_per_mm)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(target, self.card_image(scale=6), QRectF())
        finally:
            painter.end()

    @staticmethod
    def _configure_printer(printer: QPrinter, size_type: str) -> None:
        width, height = CARD_MM if size_type == "Card" else A4_MM
        layout = QPageLayout(
            QPageSize(QSizeF(width, height), QPageSize.Unit.Millimeter),
            QPageLayout.Orientation.Portrait,
            QMarginsF(0, 0, 0, 0),
        )
        printer.setPageLayout(layout)
        printer.setFullPage(True)

    # ----------------------------------------------------------------- actions
    def open_email(self) -> None:
        # Only a plain address is passed on: "?bcc=..." would silently add mail headers.
        if not is_valid_email(self.email):
            return
        QDesktopServices.openUrl(QUrl(f"mailto:{self.email}"))
        self.close()

    def open_whatsapp(self) -> None:
        """Open a chat with the mobile number in the WhatsApp app, or on the web."""
        number = digits_only(self.mobile)
        if not number:
            return
        if not QDesktopServices.openUrl(QUrl(f"whatsapp://send?phone={number}")):
            QDesktopServices.openUrl(QUrl(f"https://wa.me/{number}"))
        self.close()

    def print_card(self, size_type: str) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        self._configure_printer(printer, size_type)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(f"Print business card ({size_type})")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._render_to_printer(printer, size_type)
        except Exception as exc:
            logger.exception("Printing failed")
            QMessageBox.critical(self, "Printing Error", f"Could not print the card:\n{exc}")

    def share_card(self) -> None:
        """Save the card as a PNG in a private temp folder and open it with the default app."""
        path = _private_temp_dir() / "business_card.png"
        if not self.card_image().save(str(path), "PNG"):
            QMessageBox.critical(self, "Error", "Could not create the image to share.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.close()

    def _ask_save_path(self, title: str, file_filter: str, suffix: str) -> str | None:
        default_name = f"{self.data.get('Name') or 'business_card'}{suffix}"
        path, _ = QFileDialog.getSaveFileName(self, title, default_name, file_filter)
        if not path:
            return None
        return path if path.lower().endswith(suffix) else path + suffix

    def export_as_image(self) -> None:
        path = self._ask_save_path("Save Image", "PNG Files (*.png)", ".png")
        if path and not self.card_image().save(path, "PNG"):
            QMessageBox.critical(self, "Error", f"Could not save the image to:\n{path}")

    def export_as_pdf(self, size_type: str) -> None:
        path = self._ask_save_path(f"Save PDF ({size_type})", "PDF Files (*.pdf)", ".pdf")
        if not path:
            return
        try:
            self.write_pdf(path, size_type)
        except Exception as exc:
            logger.exception("PDF export failed")
            QMessageBox.critical(self, "Error", f"Could not export the PDF:\n{exc}")

    def write_pdf(self, path: str, size_type: str) -> None:
        """Write the card to *path* as a PDF ("Card" = 9x5 cm page, "A4" = A4 page)."""
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(path)
        self._configure_printer(printer, size_type)
        self._render_to_printer(printer, size_type)

    @staticmethod
    def _copy_text(text: str) -> None:
        if text:
            QGuiApplication.clipboard().setText(text)

    def copy_card_to_clipboard(self) -> None:
        QGuiApplication.clipboard().setPixmap(self.card_image())
