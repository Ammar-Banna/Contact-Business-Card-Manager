"""The side-docked main window: splash screen, search box and results list."""

from __future__ import annotations

import logging

import pandas as pd
from PyQt6.QtCore import (
    QEasingCurve,
    QFileSystemWatcher,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phone_directory import __app_name__, config
from phone_directory.core.directory import contact_at, filter_contacts
from phone_directory.core.loader_thread import LoadingThread
from phone_directory.ui import styles
from phone_directory.ui.card_dialog import BusinessCardDialog

logger = logging.getLogger(__name__)

TITLE_BAR_HEIGHT = 30
ANIMATION_MS = 300
RELOAD_DEBOUNCE_MS = 800
STATUS_TIMEOUT_MS = 3000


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


class PhoneDirectoryApp(QMainWindow):
    """Frameless window docked to the left edge of the screen."""

    def __init__(self):
        super().__init__()
        self.df: pd.DataFrame | None = None
        self.main_widget: QWidget | None = None
        self.is_minimized = False
        self.original_geometry: QRect | None = None
        self.loading_thread: LoadingThread | None = None
        self.animation: QPropertyAnimation | None = None

        self.setWindowTitle(__app_name__)
        self.setWindowIcon(QIcon(str(config.APP_ICON_FILE)))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(f"background-color: {config.Colors.BACKGROUND};")

        self.screen_area = QApplication.primaryScreen().availableGeometry()
        self.setFixedWidth(config.WINDOW_WIDTH)
        area = self.screen_area
        self.setGeometry(area.x(), area.y(), config.WINDOW_WIDTH, area.height())

        self._init_splash_screen()
        self._init_file_watcher()
        self.load_directory()

    # ------------------------------------------------------------------ splash
    def _init_splash_screen(self) -> None:
        self.splash_widget = QWidget()
        self.setCentralWidget(self.splash_widget)

        layout = QVBoxLayout(self.splash_widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(
            image_label(str(config.LOGO_FILE), (180, 180)),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        splash_title = QLabel(__app_name__)
        splash_title.setStyleSheet(styles.SPLASH_TITLE)
        layout.addWidget(splash_title, alignment=Qt.AlignmentFlag.AlignCenter)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedSize(270, 4)
        self.progress_bar.setStyleSheet(styles.PROGRESS_BAR)
        layout.addWidget(self.progress_bar, alignment=Qt.AlignmentFlag.AlignCenter)

        self.splash_message = QLabel()
        self.splash_message.setWordWrap(True)
        self.splash_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.splash_message.setStyleSheet(styles.SPLASH_MESSAGE)
        layout.addWidget(self.splash_message)

        # The main UI is not built yet, so offer a way out if loading fails.
        QShortcut(QKeySequence("Esc"), self.splash_widget, activated=self.close)

    # ----------------------------------------------------------------- loading
    def _init_file_watcher(self) -> None:
        """Reload automatically when the spreadsheet is saved."""
        self.watcher = QFileSystemWatcher(self)
        self._ensure_watched()
        self.reload_timer = QTimer(self, singleShot=True, interval=RELOAD_DEBOUNCE_MS)
        self.reload_timer.timeout.connect(self.load_directory)
        self.watcher.fileChanged.connect(self._on_file_changed)

    def _ensure_watched(self) -> None:
        # Excel saves by replacing the file, which drops it from the watcher.
        path = str(config.DATA_FILE)
        if path not in self.watcher.files() and config.DATA_FILE.exists():
            self.watcher.addPath(path)

    def _on_file_changed(self, _path: str) -> None:
        self._ensure_watched()
        self.reload_timer.start()

    def load_directory(self) -> None:
        """(Re)load the spreadsheet in a background thread."""
        if self.loading_thread is not None and self.loading_thread.isRunning():
            self.reload_timer.start()  # try again once the current load is done
            return
        self._ensure_watched()
        if self.loading_thread is not None:
            self.loading_thread.deleteLater()
        self.loading_thread = LoadingThread(config.DATA_FILE, self)
        self.loading_thread.progress_updated.connect(self._on_progress)
        self.loading_thread.loading_complete.connect(self._on_loaded)
        self.loading_thread.error_occurred.connect(self._on_load_error)
        self.loading_thread.start()

    def _on_progress(self, value: int) -> None:
        # The progress bar belongs to the splash screen, which is gone on reloads.
        if self.main_widget is None:
            self.progress_bar.setValue(value)

    def _on_loaded(self, df: pd.DataFrame) -> None:
        self.df = df
        if self.main_widget is None:
            self._init_main_ui()
            self.splash_widget.deleteLater()
            self.setCentralWidget(self.main_widget)
        else:
            self.show_status(f"Reloaded {len(df)} contacts", timeout_ms=STATUS_TIMEOUT_MS)
            self.update_tree()
            return
        self.update_tree()
        self._show_default_status()

    def _on_load_error(self, message: str) -> None:
        if self.main_widget is None:
            self.splash_message.setText(f"{message}\n\nPress Esc to close.")
        else:
            # Keep showing the last good data; just report the problem.
            self.show_status(f"Reload failed: {message}")

    def _show_default_status(self) -> None:
        count = 0 if self.df is None else len(self.df)
        self.status_label.setText(f"{count} contacts")

    def show_status(self, text: str, timeout_ms: int | None = None) -> None:
        """Show *text* in the footer; restore the default text after *timeout_ms*."""
        self.status_label.setText(text)
        if timeout_ms is None:
            self.status_timer.stop()
        else:
            self.status_timer.start(timeout_ms)

    # ----------------------------------------------------------------- main UI
    def _init_main_ui(self) -> None:
        self.main_widget = QWidget()
        main_layout = QVBoxLayout(self.main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self._create_title_bar(main_layout)

        self.content_widget = QWidget()
        content_layout = QVBoxLayout(self.content_widget)
        content_layout.setContentsMargins(15, 15, 15, 15)

        content_layout.addWidget(
            image_label(str(config.LOGO_FILE), (90, 90)),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        title_label = QLabel(__app_name__)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet(styles.TITLE_BANNER)
        content_layout.addWidget(title_label)

        self._create_search_frame(content_layout)
        self._create_results_tree(content_layout)

        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(styles.FOOTER)
        content_layout.addWidget(self.status_label)
        self.status_timer = QTimer(self, singleShot=True)
        self.status_timer.timeout.connect(self._show_default_status)

        main_layout.addWidget(self.content_widget)
        self._setup_shortcuts()

    def _create_title_bar(self, main_layout: QVBoxLayout) -> None:
        self.title_bar = QFrame()
        self.title_bar.setFixedHeight(TITLE_BAR_HEIGHT)
        self.title_bar.setStyleSheet(f"background-color: {config.Colors.BACKGROUND};")

        layout = QHBoxLayout(self.title_bar)
        layout.setContentsMargins(10, 5, 5, 5)

        layout.addWidget(image_label(str(config.BRANDING_DIR / "icon.png"), (21, 21)))
        layout.addStretch()

        title_text = QLabel(__app_name__)
        title_text.setStyleSheet(styles.TITLE_TEXT)
        layout.addWidget(title_text)
        layout.addStretch()

        self.minimize_button = QPushButton("▼")
        self.minimize_button.setFixedSize(30, 20)
        self.minimize_button.setToolTip("Minimize to bar")
        self.minimize_button.setStyleSheet(styles.MINIMIZE_BUTTON)
        self.minimize_button.clicked.connect(self.toggle_minimized)
        layout.addWidget(self.minimize_button)

        close_button = QPushButton("✕")
        close_button.setFixedSize(30, 20)
        close_button.setToolTip("Close")
        close_button.setStyleSheet(styles.CLOSE_BUTTON)
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button)

        main_layout.addWidget(self.title_bar)

    def _create_search_frame(self, content_layout: QVBoxLayout) -> None:
        search_frame = QFrame()
        search_frame.setStyleSheet(styles.SEARCH_FRAME)

        layout = QHBoxLayout(search_frame)
        layout.setContentsMargins(1, 1, 1, 1)

        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText("Search by name or number...")
        self.search_entry.setFixedSize(290, 35)
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.setStyleSheet(styles.SEARCH_INPUT)
        self.search_entry.textChanged.connect(self.update_tree)
        self.search_entry.returnPressed.connect(self._open_first_result)
        layout.addWidget(self.search_entry)
        layout.addStretch()

        layout.addWidget(image_label(config.icon("search_icon.png"), (35, 35)))
        content_layout.addWidget(search_frame)

    def _create_results_tree(self, content_layout: QVBoxLayout) -> None:
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)

        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 260)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(1, 50)

        self.tree.setStyleSheet(styles.RESULTS_TREE)
        self.tree.itemClicked.connect(self.show_business_card)
        content_layout.addWidget(self.tree, 1)

    def _setup_shortcuts(self) -> None:
        """Keyboard shortcuts (copy/paste/select-all are built into QLineEdit)."""
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._focus_search)
        QShortcut(QKeySequence.StandardKey.Refresh, self, activated=self.load_directory)
        QShortcut(QKeySequence("Esc"), self, activated=self.search_entry.clear)
        open_shortcut = QShortcut(QKeySequence("Return"), self.tree)
        open_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        open_shortcut.activated.connect(
            lambda: self.tree.currentItem() and self.show_business_card(self.tree.currentItem())
        )

    def _focus_search(self) -> None:
        self.search_entry.setFocus()
        self.search_entry.selectAll()

    # --------------------------------------------------------------- behaviour
    def update_tree(self) -> None:
        """Refill the results list from the current search text."""
        if self.df is None or self.main_widget is None:
            return

        results = filter_contacts(self.df, self.search_entry.text())

        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        items = []
        for index, name, number in zip(
            results.index, results["Name"], results["Number"], strict=True
        ):
            item = QTreeWidgetItem([name, number])
            # Store the row label: extensions are not unique, so they cannot be
            # used to look the contact up again.
            item.setData(0, Qt.ItemDataRole.UserRole, int(index))
            items.append(item)
        self.tree.addTopLevelItems(items)
        self.tree.setUpdatesEnabled(True)

    def _open_first_result(self) -> None:
        if self.tree.topLevelItemCount():
            self.show_business_card(self.tree.topLevelItem(0))

    def show_business_card(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        """Open the business card for the clicked contact."""
        if self.df is None:
            return
        index = item.data(0, Qt.ItemDataRole.UserRole)
        try:
            data = contact_at(self.df, index)
        except KeyError:
            # The directory was reloaded between filling the list and the click.
            logger.warning("Row %s no longer exists; refreshing the list", index)
            self.update_tree()
            return
        logger.debug("Opening card for %s", data.get("Name"))
        BusinessCardDialog(data, self).exec()

    def closeEvent(self, event):  # noqa: N802
        # Never destroy the worker thread while it is still running.
        if self.loading_thread is not None and self.loading_thread.isRunning():
            self.loading_thread.wait(5000)
        super().closeEvent(event)

    # ----------------------------------------------------------- minimize bar
    def toggle_minimized(self) -> None:
        if self.is_minimized:
            self.restore_window()
        else:
            self.minimize_to_bar()

    def _animate_geometry(self, end: QRect, on_finished) -> None:
        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(ANIMATION_MS)
        self.animation.setStartValue(self.geometry())
        self.animation.setEndValue(end)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(on_finished)
        self.animation.start()

    def minimize_to_bar(self) -> None:
        """Collapse the window into a thin bar at the bottom of the screen."""
        if self.is_minimized or self.main_widget is None:
            return
        self.original_geometry = self.geometry()
        self.content_widget.hide()
        self.setMinimumHeight(TITLE_BAR_HEIGHT)
        area = self.screen_area
        end = QRect(
            area.x(),
            area.y() + area.height() - TITLE_BAR_HEIGHT,
            config.WINDOW_WIDTH,
            TITLE_BAR_HEIGHT,
        )
        self._animate_geometry(end, self._minimize_finished)

    def _minimize_finished(self) -> None:
        self.minimize_button.setText("▲")
        self.minimize_button.setToolTip("Restore")
        self.is_minimized = True

    def restore_window(self) -> None:
        """Expand the bar back to the full-height window."""
        if not self.is_minimized or self.original_geometry is None:
            return
        self._animate_geometry(self.original_geometry, self._restore_finished)

    def _restore_finished(self) -> None:
        self.content_widget.show()
        self.minimize_button.setText("▼")
        self.minimize_button.setToolTip("Minimize to bar")
        self.is_minimized = False
