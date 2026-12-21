"""Turning the business card into pixels: images, PDFs, printing and sharing."""

from __future__ import annotations

import atexit
import shutil
import tempfile
from pathlib import Path

from PyQt6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PyQt6.QtGui import QPageLayout, QPageSize, QPainter, QPixmap
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import QWidget

#: Printed card size in millimetres (standard 90 x 50 mm business card).
CARD_MM = (90.0, 50.0)
A4_MM = (210.0, 297.0)
A4_MARGIN_MM = 10.0

#: Resolution multiplier used when exporting the card as an image.
IMAGE_SCALE = 3

_temp_dirs: list[Path] = []


def private_temp_dir() -> Path:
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


def render_card_image(card: QWidget, scale: int = IMAGE_SCALE) -> QPixmap:
    """Render *card* (without its drop shadow) at *scale* x resolution."""
    effect = card.graphicsEffect()
    if effect:
        effect.setEnabled(False)
    try:
        pixmap = QPixmap(card.size() * scale)
        pixmap.setDevicePixelRatio(scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        card.render(pixmap)
    finally:
        if effect:
            effect.setEnabled(True)
    return pixmap


def configure_printer(printer: QPrinter, size_type: str) -> None:
    """Set the page to a 90 x 50 mm card ("Card") or to A4, with no margins."""
    width, height = CARD_MM if size_type == "Card" else A4_MM
    layout = QPageLayout(
        QPageSize(QSizeF(width, height), QPageSize.Unit.Millimeter),
        QPageLayout.Orientation.Portrait,
        QMarginsF(0, 0, 0, 0),
    )
    printer.setPageLayout(layout)
    printer.setFullPage(True)


def render_to_printer(card: QWidget, printer: QPrinter, size_type: str) -> None:
    """Draw *card* on *printer*: full page for "Card", top-left with a margin for "A4"."""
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
        painter.drawPixmap(target, render_card_image(card, scale=6), QRectF())
    finally:
        painter.end()


def write_card_pdf(card: QWidget, path: str, size_type: str) -> None:
    """Write *card* to *path* as a PDF ("Card" = 9x5 cm page, "A4" = A4 page)."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(path)
    configure_printer(printer, size_type)
    render_to_printer(card, printer, size_type)
