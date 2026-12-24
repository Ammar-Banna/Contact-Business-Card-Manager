"""The side-docked main window: splash screen, search box and results list."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
from PyQt6.QtCore import (
    QEasingCurve,
    QFileSystemWatcher,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
    QUrl,
)
from PyQt6.QtGui import (
    QActionGroup,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPalette,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from phone_directory import config, i18n, settings
from phone_directory.core.directory import contact_at
from phone_directory.core.loader_thread import LoadingThread
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import (
    LoadResult,
    SourceInfo,
    discover,
    is_supported,
)
from phone_directory.i18n import ltr, plural, tr
from phone_directory.ui import styles
from phone_directory.ui.card_dialog import BusinessCardDialog
from phone_directory.ui.dialogs import (
    about_dialog,
    shortcuts_dialog,
    sources_dialog,
)
from phone_directory.ui.transfer import ContactTransfer
from phone_directory.ui.widgets import apply_layout_direction, image_label
from phone_directory.utils.helpers import plain_tooltip

logger = logging.getLogger(__name__)

TITLE_BAR_HEIGHT = 30
ANIMATION_MS = 250  # keep every animation under 300 ms
#: Above this many contacts, typing in the search box waits for a short pause before
#: filtering, and the list shows at most MAX_LIST_ROWS rows (search still covers everyone).
#: Measured: at 200,000 contacts a keystroke took ~110 ms and a full list ~700 ms.
LARGE_DIRECTORY = 20_000
MAX_LIST_ROWS = 20_000
SEARCH_DEBOUNCE_MS = 150
NAME_WIDTH, NUMBER_WIDTH = 240, 78  # list columns; the number fits six digits
LONG_NAME_CHARS = 20  # longer names and numbers get a tooltip, since the columns clip them
LONG_NUMBER_CHARS = 6
RELOAD_DEBOUNCE_MS = 800
STATUS_TIMEOUT_MS = 3000


class PhoneDirectoryApp(QMainWindow):
    """Frameless window docked to the left edge of the screen."""

    def __init__(self):
        super().__init__()
        self.df: pd.DataFrame | None = None
        self.sources: list[SourceInfo] = []
        self.index: SearchIndex | None = None
        self._list_note = ""
        self._reload_message = ""
        self.main_widget: QWidget | None = None
        self.is_minimized = False
        self.original_geometry: QRect | None = None
        self.loading_thread: LoadingThread | None = None
        self.animation: QPropertyAnimation | None = None

        self.setWindowTitle(tr("Phone Directory"))
        self.setWindowIcon(QIcon(str(config.APP_ICON_FILE)))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(f"background-color: {config.Colors.BACKGROUND};")
        self.transfer = ContactTransfer(self, lambda: self.df)
        self.transfer.message.connect(self._notify)
        self.transfer.data_changed.connect(self._on_data_changed)
        self.setAcceptDrops(True)  # drop contact files on the window to import them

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
        splash_title = QLabel(tr("Phone Directory"))
        splash_title.setStyleSheet(styles.SPLASH_TITLE)
        layout.addWidget(splash_title, alignment=Qt.AlignmentFlag.AlignCenter)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedSize(270, 4)
        self.progress_bar.setStyleSheet(styles.PROGRESS_BAR)
        layout.addWidget(self.progress_bar, alignment=Qt.AlignmentFlag.AlignCenter)

        self.splash_message = QLabel()
        self.splash_message.setTextFormat(Qt.TextFormat.PlainText)  # file names are data
        self.splash_message.setWordWrap(True)
        self.splash_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.splash_message.setStyleSheet(styles.SPLASH_MESSAGE)
        layout.addWidget(self.splash_message)

        # The main UI is not built yet, so offer a way out if loading fails.
        QShortcut(QKeySequence("Esc"), self.splash_widget, activated=self.close)

    # ----------------------------------------------------------------- loading
    def _init_file_watcher(self) -> None:
        """Reload automatically when a contact file is saved, added or removed."""
        self.watcher = QFileSystemWatcher(self)
        self._ensure_watched()
        self.reload_timer = QTimer(self, singleShot=True, interval=RELOAD_DEBOUNCE_MS)
        self.reload_timer.timeout.connect(self.load_directory)
        self.watcher.fileChanged.connect(self._on_file_changed)
        self.watcher.directoryChanged.connect(self._on_file_changed)

    def _ensure_watched(self) -> None:
        """Watch every source file and folder. Excel saves by replacing the file, which
        drops it from the watcher, so this runs again after every change."""
        locations = config.source_locations()
        files, _ = discover(locations)
        wanted = {str(p) for p in files} | {str(p) for p in locations if p.is_dir()}
        known = set(self.watcher.files()) | set(self.watcher.directories())
        missing = sorted(wanted - known)
        if missing:
            self.watcher.addPaths(missing)

    def _on_file_changed(self, _path: str) -> None:
        self._ensure_watched()
        self.reload_timer.start()

    def load_directory(self) -> None:
        """(Re)load all contact sources in a background thread."""
        if self.loading_thread is not None and self.loading_thread.isRunning():
            self.reload_timer.start()  # try again once the current load is done
            return
        self._ensure_watched()
        if self.loading_thread is not None:
            self.loading_thread.deleteLater()
        self.loading_thread = LoadingThread(config.source_locations(), self)
        self.loading_thread.progress_updated.connect(self._on_progress)
        self.loading_thread.loading_complete.connect(self._on_loaded)
        self.loading_thread.error_occurred.connect(self._on_load_error)
        self.loading_thread.start()

    def _on_progress(self, value: int) -> None:
        # The progress bar belongs to the splash screen, which is gone on reloads.
        if self.main_widget is None:
            self.progress_bar.setValue(value)

    def _on_loaded(self, result: LoadResult) -> None:
        self.df = result.df
        self.index = result.index
        self.sources = result.sources
        first_load = self.main_widget is None
        if first_load:
            self._init_main_ui()
            self.splash_widget.deleteLater()
            self.setCentralWidget(self.main_widget)
        self.update_tree()
        if first_load:
            self._show_default_status()
        else:
            text = self._reload_message or tr(
                "Reloaded {contacts}", contacts=plural(len(result.df), "contact")
            )
            self.show_status(text, timeout_ms=STATUS_TIMEOUT_MS)
        self._reload_message = ""

    def _on_data_changed(self, message: str) -> None:
        """Files were imported or removed: reload, then show *message*."""
        self._reload_message = message
        self.load_directory()

    def _on_load_error(self, message: str) -> None:
        self._reload_message = ""
        if self.main_widget is None:
            self.splash_message.setText(
                message
                + "\n\n"
                + tr("Drop a contacts file here to import it, or press Esc to close.")
            )
        else:
            # Keep showing the last good data; just report the problem.
            self.show_status(tr("Reload failed: {reason}", reason=message))

    def _status_text(self) -> str:
        if self._list_note:
            return self._list_note
        count = 0 if self.df is None else len(self.df)
        text = plural(count, "contact")
        if len(self.sources) > 1:
            text += f" · {plural(len(self.sources), 'source')}"
        failed = [s for s in self.sources if s.error]
        if failed:
            text += " · " + tr("{count} failed (see \u22ef menu)", count=len(failed))
        return text

    def _show_default_status(self) -> None:
        self.status_label.setText(self._status_text())
        failed = [f"{s.path.name}: {s.error}" for s in self.sources if s.error]
        self.status_label.setToolTip(plain_tooltip("\n".join(failed)) if failed else "")

    def show_status(self, text: str, timeout_ms: int | None = None) -> None:
        """Show *text* in the footer; restore the default text after *timeout_ms*."""
        self.status_label.setText(text)
        if timeout_ms is None:
            self.status_timer.stop()
        else:
            self.status_timer.start(timeout_ms)

    def _notify(self, text: str) -> None:
        """Show a message in the footer, or on the splash screen before the list exists."""
        if self.main_widget is None:
            self.splash_message.setText(text)
        else:
            self.show_status(text, timeout_ms=STATUS_TIMEOUT_MS * 2)

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasUrls() and any(
            u.isLocalFile() and is_supported(Path(u.toLocalFile())) for u in event.mimeData().urls()
        ):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.transfer.import_paths(paths)

    # ----------------------------------------------------------------- main UI
    def _init_main_ui(self) -> None:
        self.main_widget = QWidget()
        main_layout = QVBoxLayout(self.main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self._create_title_bar(main_layout)

        self.content_widget = QWidget()
        content_layout = QVBoxLayout(self.content_widget)
        content_layout.setContentsMargins(15, 8, 15, 12)
        content_layout.setSpacing(8)

        self._create_search_frame(content_layout)
        self._create_results_tree(content_layout)

        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(styles.FOOTER)
        content_layout.addWidget(self.status_label)
        self.status_timer = QTimer(self.main_widget, singleShot=True)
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

        title_text = QLabel(tr("Phone Directory"))
        title_text.setStyleSheet(styles.TITLE_TEXT)
        layout.addWidget(title_text)
        layout.addStretch()

        import_button = QPushButton("+")
        import_button.setAccessibleName(tr("Import contacts"))
        import_button.setFixedSize(34, 22)
        import_button.setToolTip(tr("Import contacts (or drop files on the window)"))
        import_button.setStyleSheet(styles.MINIMIZE_BUTTON)
        import_button.clicked.connect(self.transfer.choose_and_import)
        layout.addWidget(import_button)

        self.menu_button = QPushButton("\u22ef")
        self.menu_button.setAccessibleName(tr("More actions"))
        self.menu_button.setFixedSize(34, 22)
        self.menu_button.setToolTip(tr("More actions"))
        self.menu_button.setStyleSheet(styles.MINIMIZE_BUTTON)
        self.menu_button.clicked.connect(self._open_menu)
        layout.addWidget(self.menu_button)

        self.minimize_button = QPushButton()
        self.minimize_button.setAccessibleName(tr("Minimize"))
        self.minimize_button.setFixedSize(34, 22)
        self._update_minimize_button()
        self.minimize_button.setStyleSheet(styles.MINIMIZE_BUTTON)
        self.minimize_button.clicked.connect(self.toggle_minimized)
        layout.addWidget(self.minimize_button)

        close_button = QPushButton("✕")
        close_button.setAccessibleName(tr("Close"))
        close_button.setFixedSize(34, 22)
        close_button.setToolTip(tr("Close"))
        close_button.setStyleSheet(styles.CLOSE_BUTTON)
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button)

        main_layout.addWidget(self.title_bar)

    def _build_menu(self) -> QMenu:
        """The actions as they apply right now. Shortcuts are shown here, handled elsewhere."""
        menu = QMenu(self)
        menu.setStyleSheet(styles.MENU)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction(tr("Import contacts...") + "\tCtrl+O", self.transfer.choose_and_import)
        undo = menu.addAction(tr("Undo last import"), self.transfer.undo_import)
        if not self.transfer.can_undo:
            undo.setText(tr("Undo last import (none in this session)"))
            undo.setEnabled(False)
        menu.addAction(tr("Export all contacts...") + "\tCtrl+E", self.transfer.choose_and_export)
        menu.addSeparator()
        menu.addAction(tr("Contact sources..."), self._show_sources)
        menu.addAction(tr("Open the contacts folder"), self._open_contacts_folder)
        menu.addAction(tr("Open the error log folder"), self._open_log_folder)
        menu.addSeparator()
        # Named in both languages, so it can be found from the wrong one.
        languages = menu.addMenu("Language · اللغة")
        group = QActionGroup(languages)
        for code, name in i18n.LANGUAGES.items():
            action = languages.addAction(name)
            action.setCheckable(True)
            action.setChecked(code == i18n.language())
            action.triggered.connect(lambda _checked, code=code: self.change_language(code))
            group.addAction(action)
        menu.addSeparator()
        menu.addAction(tr("Keyboard shortcuts") + "\tF1", self._show_shortcuts)
        menu.addAction(tr("About {app}", app=tr("Phone Directory")), self._show_about)
        return menu

    def _open_menu(self) -> None:
        corner = self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft())
        self._build_menu().popup(corner)

    def change_language(self, code: str) -> None:
        """Switch the interface language at once and remember it."""
        if code == i18n.language():
            return
        i18n.set_language(code)
        message = tr("Language: {name}", name=i18n.LANGUAGES[code])
        try:
            settings.save_language(code)
        except OSError:
            logger.warning("The language could not be saved")
            message = tr("The language was changed, but could not be saved for next time.")

        apply_layout_direction()
        self.setWindowTitle(tr("Phone Directory"))
        term = self.search_entry.text()
        self._init_main_ui()
        self.content_widget.setVisible(not self.is_minimized)
        self.setCentralWidget(self.main_widget)  # Qt deletes the previous one
        self.search_entry.setText(term)
        self.update_tree()
        self._on_data_changed(message)  # messages about failed files were in the old language

    def _show_sources(self) -> None:
        sources_dialog(self.sources, self).exec()

    def _show_shortcuts(self) -> None:
        shortcuts_dialog(self).exec()

    def _show_about(self) -> None:
        about_dialog(str(config.log_file().parent), self).exec()

    def _open_contacts_folder(self) -> None:
        folder = config.import_dir() or config.source_locations()[0].parent
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self._notify(tr("The contacts are in {folder}", folder=ltr(str(folder))))

    def _open_log_folder(self) -> None:
        folder = config.log_file().parent
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self._notify(tr("The error log is in {folder}", folder=ltr(str(folder))))

    def _create_search_frame(self, content_layout: QVBoxLayout) -> None:
        search_frame = QFrame()
        search_frame.setStyleSheet(styles.SEARCH_FRAME)

        layout = QHBoxLayout(search_frame)
        layout.setContentsMargins(1, 1, 1, 1)

        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText(tr("Search by name, number or e-mail..."))
        self.search_entry.setFixedSize(290, 35)
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.setAccessibleName(tr("Search contacts"))
        palette = self.search_entry.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(config.Colors.PLACEHOLDER))
        self.search_entry.setPalette(palette)
        self.search_entry.setStyleSheet(styles.SEARCH_INPUT)
        self.search_timer = QTimer(self.main_widget, singleShot=True, interval=SEARCH_DEBOUNCE_MS)
        self.search_timer.timeout.connect(self.update_tree)
        self.search_entry.textChanged.connect(self._on_search_text_changed)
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
        header.resizeSection(0, NAME_WIDTH)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(1, NUMBER_WIDTH)

        self.tree.setAccessibleName(tr("Contacts"))
        self.tree.setStyleSheet(styles.RESULTS_TREE)
        self.tree.itemClicked.connect(self.show_business_card)

        # Page 0: the list. Page 1: a message that says what to do when the list is empty.
        self.results_stack = QStackedWidget()
        self.results_stack.addWidget(self.tree)
        self.results_stack.addWidget(self._create_empty_state())
        content_layout.addWidget(self.results_stack, 1)

    def _create_empty_state(self) -> QWidget:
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
            label.setTextFormat(Qt.TextFormat.PlainText)  # shows the user's own search text
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(style)
            layout.addWidget(label)
        self.clear_search_button = QPushButton(tr("Clear search"))
        self.clear_search_button.setStyleSheet(styles.CLOSE_BUTTON)
        self.clear_search_button.setFixedSize(120, 30)
        self.clear_search_button.clicked.connect(self.search_entry.clear)
        layout.addWidget(self.clear_search_button, alignment=Qt.AlignmentFlag.AlignCenter)
        return page

    def _show_empty_state(self, term: str) -> None:
        if term:
            shown = term if len(term) <= 40 else term[:40] + "..."
            self.empty_title.setText(tr("No results for \u201c{term}\u201d", term=shown))
            self.empty_hint.setText(
                tr("Check the spelling, or try part of a name, an extension or an e-mail.")
            )
        else:
            self.empty_title.setText(tr("No contacts yet"))
            self.empty_hint.setText(
                tr(
                    "Click + (or drop a file on this window) to import contacts from an "
                    "Excel, CSV, vCard or JSON file."
                )
            )
        self.clear_search_button.setVisible(bool(term))
        self.results_stack.setCurrentIndex(1)

    def _setup_shortcuts(self) -> None:
        """Keyboard shortcuts (copy/paste/select-all are built into QLineEdit)."""
        owner = self.main_widget  # rebuilt, with its shortcuts, when the language changes
        QShortcut(QKeySequence.StandardKey.Find, owner, activated=self._focus_search)
        QShortcut(QKeySequence.StandardKey.Refresh, owner, activated=self.load_directory)
        QShortcut(QKeySequence("Esc"), owner, activated=self.search_entry.clear)
        QShortcut(QKeySequence("Ctrl+O"), owner, activated=self.transfer.choose_and_import)
        QShortcut(QKeySequence("Ctrl+E"), owner, activated=self.transfer.choose_and_export)
        QShortcut(QKeySequence("F1"), owner, activated=self._show_shortcuts)
        to_list = QShortcut(QKeySequence("Down"), self.search_entry)
        to_list.setContext(Qt.ShortcutContext.WidgetShortcut)
        to_list.activated.connect(self._focus_list)
        open_shortcut = QShortcut(QKeySequence("Return"), self.tree)
        open_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        open_shortcut.activated.connect(
            lambda: self.tree.currentItem() and self.show_business_card(self.tree.currentItem())
        )

    def _focus_search(self) -> None:
        self.search_entry.setFocus()
        self.search_entry.selectAll()

    def _focus_list(self) -> None:
        if self.tree.topLevelItemCount():
            self.tree.setFocus()
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    # --------------------------------------------------------------- behaviour
    def update_tree(self) -> None:
        """Refill the results list from the current search text."""
        if self.df is None or self.main_widget is None:
            return

        term = self.search_entry.text().strip()
        if self.index is None or self.index.df is not self.df:
            self.index = SearchIndex(self.df)
        found = self.index.search(term)
        results = found.rows

        total = len(results)
        results = results.iloc[:MAX_LIST_ROWS]
        self._list_note = ""
        if total > MAX_LIST_ROWS:
            self._list_note = tr(
                "Showing {shown:,} of {total:,} \u2014 type to narrow",
                shown=MAX_LIST_ROWS,
                total=total,
            )
        elif found.similar:
            self._list_note = tr("No exact match \u2014 showing similar names")

        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        items = []
        for index, name, number in zip(
            results.index, results["Name"], results["Number"], strict=True
        ):
            item = QTreeWidgetItem([name, ltr(number) if number else "–"])
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if len(name) > LONG_NAME_CHARS:
                item.setToolTip(0, plain_tooltip(name))  # the column clips long names
            if len(number) > LONG_NUMBER_CHARS:
                item.setToolTip(1, plain_tooltip(number))
            # Store the row label: extensions are not unique, so they cannot be
            # used to look the contact up again.
            item.setData(0, Qt.ItemDataRole.UserRole, int(index))
            items.append(item)
        self.tree.addTopLevelItems(items)
        self.tree.setUpdatesEnabled(True)
        if items:
            self.results_stack.setCurrentIndex(0)
        else:
            self._show_empty_state(term)
        if not self.status_timer.isActive():  # do not overwrite a timed message
            self._show_default_status()

    def _on_search_text_changed(self) -> None:
        if self.df is not None and len(self.df) > LARGE_DIRECTORY:
            self.search_timer.start()  # wait for a pause in typing
        else:
            self.update_tree()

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
        logger.debug("Opening a contact card (row %s)", index)
        BusinessCardDialog(data, self).exec()

    def closeEvent(self, event):  # noqa: N802
        # Never destroy the worker thread while it is still running.
        if self.loading_thread is not None and self.loading_thread.isRunning():
            self.loading_thread.wait(5000)
        self.transfer.wait()
        super().closeEvent(event)

    # ----------------------------------------------------------- minimize bar
    def toggle_minimized(self) -> None:
        if self.is_minimized:
            self.restore_window()
        else:
            self.minimize_to_bar()

    def _animate_geometry(self, end: QRect, on_finished) -> None:
        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(config.animation_ms(ANIMATION_MS))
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
        self.is_minimized = True
        self._update_minimize_button()

    def _update_minimize_button(self) -> None:
        self.minimize_button.setText("▲" if self.is_minimized else "▼")
        self.minimize_button.setToolTip(
            tr("Restore") if self.is_minimized else tr("Minimize to bar")
        )

    def restore_window(self) -> None:
        """Expand the bar back to the full-height window."""
        if not self.is_minimized or self.original_geometry is None:
            return
        self._animate_geometry(self.original_geometry, self._restore_finished)

    def _restore_finished(self) -> None:
        self.content_widget.show()
        self.is_minimized = False
        self._update_minimize_button()
