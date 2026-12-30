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

import logging

from PyQt6.QtCore import (
    QPoint,
    QSize,
    Qt,
    QUrl,
)
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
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

from phone_directory import config, settings
from phone_directory.config import Colors as C
from phone_directory.core.files import safe_title
from phone_directory.core.text import digits_only, is_valid_email, whatsapp_number
from phone_directory.i18n import tr
from phone_directory.ui.card_output import (
    IMAGE_SCALE,
    configure_printer,
    private_temp_dir,
    render_card_image,
    render_to_printer,
    write_card_pdf,
)
from phone_directory.ui.dialogs import ask_country_code
from phone_directory.ui.widgets import (
    ClickableLabel,
    ImageWidget,
    P,
    SlideMenu,
    fit_text,
    plain_tooltip,
)

logger = logging.getLogger(__name__)


def landline_text(extension: str) -> str:
    """Full landline number for *extension*, or ``"Ext. N"`` without a prefix."""
    if not extension:
        return ""
    if config.LANDLINE_PREFIX:
        return f"{config.LANDLINE_PREFIX}{extension}"
    return tr("Ext. {number}", number=extension)


class BusinessCardDialog(QDialog):
    """Frameless, draggable dialog showing one contact as a business card."""

    def __init__(self, data: dict[str, str], parent: QWidget | None = None):
        super().__init__(parent)
        self.data = data
        self.email = data.get("Email", "")
        self.mobile = data.get("Phone", "")
        self._drag_offset: QPoint | None = None

        self.setWindowTitle(tr("Business card: {name}", name=data.get("Name", "")))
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
        # The card looks the same in every language, and phone numbers must not be reordered.
        self.card.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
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
        close_button.setToolTip(tr("Close (Esc)"))
        close_button.setAccessibleName(tr("Close"))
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
            self.data.get("Name") or tr("N/A"),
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
                tr("Send an email"),
                self.open_email if is_valid_email(self.email) else None,
            ),
            ("phone_icon.png", self.mobile, tr("Open a WhatsApp chat"), self.open_whatsapp),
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
            fit_text(label, text or tr("N/A"), text_right_edge - label.x(), P + P // 2, P - 2)
            label.setMinimumHeight(icon.height())
            if text and action:
                shortened = label.text() != text
                label.setToolTip(plain_tooltip(f"{text}\n{tooltip}") if shortened else tooltip)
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
            tr("Print"),
            [
                (tr("Card"), tr("Print on 9x5 cm card stock"), lambda: self.print_card("Card")),
                ("A4", tr("Print on A4 paper"), lambda: self.print_card("A4")),
            ],
        )

        self.share_button = QPushButton(self)
        self.share_button.setIcon(QIcon(config.icon("share_icon.png")))
        self.share_button.setIconSize(QSize(2 * P, 2 * P))
        self.share_button.setFixedSize(7 * P, 5 * P)
        self.share_button.move(11 * P, 18 * P)
        self.share_button.setToolTip(tr("Share (open as image)"))
        self.share_button.setAccessibleName(tr("Share"))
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
            tr("Export"),
            [
                (tr("Card"), tr("Export as a 9x5 cm PDF"), lambda: self.export_as_pdf("Card")),
                ("A4", tr("Export as an A4 PDF"), lambda: self.export_as_pdf("A4")),
                (tr("Image"), tr("Export as a PNG image"), self.export_as_image),
            ],
        )

        self.copy_menu = SlideMenu(
            self,
            29 * P,
            "copy_icon.png",
            tr("Copy"),
            [
                (tr("Card"), tr("Copy the card as an image"), self.copy_card_to_clipboard),
                (tr("Number"), tr("Copy the mobile number"), lambda: self._copy_text(self.mobile)),
                (tr("Email"), tr("Copy the email address"), lambda: self._copy_text(self.email)),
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
        return render_card_image(self.card, scale)

    # ----------------------------------------------------------------- actions
    def open_email(self) -> None:
        # Only a plain address is passed on: "?bcc=..." would silently add mail headers.
        if not is_valid_email(self.email):
            return
        QDesktopServices.openUrl(QUrl(f"mailto:{self.email}"))
        self.close()

    def open_whatsapp(self) -> None:
        """Open a chat with the mobile number in the WhatsApp app, or on the web."""
        if not digits_only(self.mobile):
            return
        number = whatsapp_number(self.mobile, settings.country_code())
        if number is None:  # a local number
            number = whatsapp_number(self.mobile, ask_country_code(self))
        if number is None:
            return
        if not QDesktopServices.openUrl(QUrl(f"whatsapp://send?phone={number}")):
            QDesktopServices.openUrl(QUrl(f"https://wa.me/{number}"))
        self.close()

    def print_card(self, size_type: str) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        configure_printer(printer, size_type)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(tr("Print business card"))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            render_to_printer(self.card, printer, size_type)
        except Exception:
            logger.exception("Printing failed")
            QMessageBox.critical(
                self,
                tr("Print"),
                tr(
                    "Could not print the card. Check that the printer is on and connected, "
                    "then try again."
                ),
            )

    def share_card(self) -> None:
        """Save the card as a PNG in a private temp folder and open it with the default app."""
        path = private_temp_dir() / "business_card.png"
        if not self.card_image().save(str(path), "PNG"):
            QMessageBox.critical(self, tr("Share"), tr("Could not create the image to share."))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.close()

    def _ask_save_path(self, title: str, file_filter: str, suffix: str) -> str | None:
        default_name = safe_title(self.data.get("Name") or "business_card") + suffix
        path, _ = QFileDialog.getSaveFileName(self, title, default_name, file_filter)
        if not path:
            return None
        return path if path.lower().endswith(suffix) else path + suffix

    def export_as_image(self) -> None:
        path = self._ask_save_path(tr("Save image"), "PNG (*.png)", ".png")
        if path and not self.card_image().save(path, "PNG"):
            QMessageBox.critical(
                self, tr("Save image"), tr("Could not save the image. Choose another folder.")
            )

    def export_as_pdf(self, size_type: str) -> None:
        path = self._ask_save_path(tr("Save PDF"), "PDF (*.pdf)", ".pdf")
        if not path:
            return
        try:
            self.write_pdf(path, size_type)
        except Exception:
            logger.exception("PDF export failed")
            QMessageBox.critical(
                self,
                tr("Save PDF"),
                tr(
                    "Could not save the PDF. Close it if it is open in another program, or choose "
                    "another folder."
                ),
            )

    def write_pdf(self, path: str, size_type: str) -> None:
        """Write the card to *path* as a PDF ("Card" = 9x5 cm page, "A4" = A4 page)."""
        write_card_pdf(self.card, path, size_type)

    @staticmethod
    def _copy_text(text: str) -> None:
        if text:
            QGuiApplication.clipboard().setText(text)

    def copy_card_to_clipboard(self) -> None:
        QGuiApplication.clipboard().setPixmap(self.card_image())
