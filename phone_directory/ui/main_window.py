"""The side-docked main window: loading screen, search box and contact list."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
from PyQt6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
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
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from phone_directory import config, i18n, settings
from phone_directory.core import data_folder
from phone_directory.core.columns import CONTACT_COLUMNS
from phone_directory.core.directory import contact_at
from phone_directory.core.search import SearchIndex
from phone_directory.core.sources import LoadResult, SourceInfo, is_supported
from phone_directory.i18n import ltr, plural, tr
from phone_directory.ui import styles, title_bar
from phone_directory.ui.card_dialog import BusinessCardDialog
from phone_directory.ui.contact_list import ContactList
from phone_directory.ui.dialogs import (
    about_dialog,
    ask_country_code,
    shortcuts_dialog,
    sources_dialog,
)
from phone_directory.ui.source_watcher import SourceWatcher
from phone_directory.ui.title_bar import TitleBar
from phone_directory.ui.transfer import ContactTransfer
from phone_directory.ui.widgets import apply_language, image_label, plain_tooltip
from phone_directory.ui.workers import LoadingThread

logger = logging.getLogger(__name__)

ANIMATION_MS = 250  # keep every animation under 300 ms
#: Above this many contacts, typing in the search box waits for a short pause before
#: filtering, and the list shows at most MAX_LIST_ROWS rows (search still covers everyone).
#: Measured: at 200,000 contacts a keystroke took ~110 ms and a full list ~700 ms.
LARGE_DIRECTORY = 20_000
MAX_LIST_ROWS = 20_000
SEARCH_DEBOUNCE_MS = 150
STATUS_TIMEOUT_MS = 3000
MAX_TERM_SHOWN = 40


class PhoneDirectoryApp(QMainWindow):
    """Frameless window docked to the left edge of the screen."""

    def __init__(self):
        super().__init__()
        self.df: pd.DataFrame | None = None  # None until the first load is done
        self.sources: list[SourceInfo] = []
        self.index: SearchIndex | None = None
        self.main_widget: QWidget | None = None
        self.loading_thread: LoadingThread | None = None
        self.is_minimized = False
        self._closed = False
        self._full_geometry = QRect()
        self._animation: QPropertyAnimation | None = None
        self._reload_message = ""  # shown when the next reload is done
        self._reload_error = ""  # why the list is out of date
        self._list_note = ""  # about the current search

        self.setWindowTitle(tr("Phone Directory"))
        self.setWindowIcon(QIcon(str(config.APP_ICON_FILE)))
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(f"background-color: {config.Colors.BACKGROUND};")
        self.setAcceptDrops(True)  # drop contact files on the window to import them
        self.setFixedWidth(config.WINDOW_WIDTH)
        area = self._screen_area()
        self.setGeometry(area.x(), area.y(), config.WINDOW_WIDTH, area.height())

        self.transfer = ContactTransfer(self, lambda: self.df)
        self.transfer.message.connect(self._notify)
        self.transfer.data_changed.connect(self._reload_with_message)
        self.watcher = SourceWatcher(self)
        self.watcher.changed.connect(self.load_directory)

        self._show_loading_screen()
        self.load_directory()

    # ---------------------------------------------------------- loading screen
    def _show_loading_screen(self) -> None:
        self.loading_screen = QWidget()
        layout = QVBoxLayout(self.loading_screen)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(tr("Phone Directory"))
        title.setStyleSheet(styles.SPLASH_TITLE)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedSize(270, 4)
        self.progress_bar.setStyleSheet(styles.PROGRESS_BAR)
        for widget in (image_label(str(config.LOGO_FILE), (180, 180)), title, self.progress_bar):
            layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignCenter)

        QShortcut(QKeySequence("Esc"), self.loading_screen, activated=self.close)
        self.setCentralWidget(self.loading_screen)

    def _on_progress(self, value: int) -> None:
        # The progress bar belongs to the loading screen, which is gone on reloads.
        if self.main_widget is None:
            self.progress_bar.setValue(value)

    # ----------------------------------------------------------------- loading
    def load_directory(self) -> None:
        """(Re)load all contact sources in a background thread."""
        if self._closed:
            return
        if self.loading_thread is not None:
            if self.loading_thread.isRunning():
                self.watcher.remind()  # try again once the current load is done
                return
            self.loading_thread.deleteLater()
        self.watcher.refresh()
        self.loading_thread = LoadingThread(config.source_locations(), self)
        self.loading_thread.progress_updated.connect(self._on_progress)
        self.loading_thread.loading_complete.connect(self._on_loaded)
        self.loading_thread.start()

    def _reload_with_message(self, message: str) -> None:
        """Files were imported or removed: reload, then show *message*."""
        self._reload_message = message
        self.load_directory()

    def _on_loaded(self, result: LoadResult) -> None:
        if self._closed:
            return  # building the interface now would keep the program running, unseen
        message, self._reload_message = self._reload_message, ""
        self.sources = result.sources
        if self.main_widget is None:
            self._set_contacts(result)
            self._show_main_ui()
            return
        if result.nothing_readable:
            # Keep showing the last good data; just report the problem.
            self._reload_error = tr("Reload failed: {reason}", reason=result.sources[0].error)
            self.status_timer.stop()
            self._show_default_status()
            return

        selected = self._selected_contact()
        self._set_contacts(result)
        self.update_list()
        self._select_contact(selected)
        contacts = plural(len(result.df), "contact")
        self.show_status(message or tr("Reloaded {contacts}", contacts=contacts))

    def _set_contacts(self, result: LoadResult) -> None:
        self._reload_error = ""
        self.df = result.df
        self.index = result.index or SearchIndex(result.df)

    def _selected_contact(self) -> tuple[str, ...] | None:
        label = self.contact_list.selected()
        if label is None or label not in self.df.index:
            return None
        return tuple(self.df.loc[label, list(CONTACT_COLUMNS)])

    def _select_contact(self, contact: tuple[str, ...] | None) -> None:
        """Select the same person again; row labels change when files do."""
        if contact is None:
            return
        same = (self.df[list(CONTACT_COLUMNS)] == contact).all(axis=1)
        if same.any():
            self.contact_list.select(int(same.idxmax()))

    # ----------------------------------------------------------------- main UI
    def _show_main_ui(self) -> None:
        """Build the main interface, again when the language changes."""
        self.main_widget = QWidget()
        self.title_bar = TitleBar()
        self.title_bar.import_clicked.connect(self.transfer.choose_and_import)
        self.title_bar.menu_clicked.connect(self._open_menu)
        self.title_bar.minimize_clicked.connect(self.toggle_minimized)
        self.title_bar.close_clicked.connect(self.close)
        self.title_bar.show_minimized(self.is_minimized)

        self.contact_list = ContactList()
        self.contact_list.opened.connect(self.show_business_card)
        self.status_label = QLabel()
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(styles.FOOTER)
        self.status_timer = QTimer(self.main_widget, singleShot=True)
        self.status_timer.timeout.connect(self._show_default_status)

        self.content_widget = QWidget()
        content = QVBoxLayout(self.content_widget)
        content.setContentsMargins(15, 8, 15, 12)
        content.setSpacing(8)
        content.addWidget(self._create_search_box())
        content.addWidget(self.contact_list, 1)
        content.addWidget(self.status_label)
        self.content_widget.setVisible(not self.is_minimized)
        self.contact_list.clear_search_clicked.connect(self.search_entry.clear)

        layout = QVBoxLayout(self.main_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.title_bar)
        layout.addWidget(self.content_widget)

        self._add_shortcuts()
        self.setCentralWidget(self.main_widget)  # Qt deletes the previous one
        self.update_list()

    def _create_search_box(self) -> QFrame:
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText(tr("Search by name, number or e-mail..."))
        self.search_entry.setFixedSize(290, 35)
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.setAccessibleName(tr("Search contacts"))
        palette = self.search_entry.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(config.Colors.PLACEHOLDER))
        self.search_entry.setPalette(palette)
        self.search_entry.setStyleSheet(styles.SEARCH_INPUT)
        self.search_entry.textChanged.connect(self._on_search_text_changed)
        self.search_entry.returnPressed.connect(self._open_first_result)
        self.search_timer = QTimer(self.main_widget, singleShot=True, interval=SEARCH_DEBOUNCE_MS)
        self.search_timer.timeout.connect(self.update_list)

        frame = QFrame()
        frame.setStyleSheet(styles.SEARCH_FRAME)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.addWidget(self.search_entry)
        layout.addStretch()
        layout.addWidget(image_label(config.icon("search_icon.png"), (35, 35)))
        return frame

    def _add_shortcuts(self) -> None:
        """Keyboard shortcuts (copy/paste/select-all are built into QLineEdit)."""
        for key, action in (
            (QKeySequence.StandardKey.Find, self._focus_search),
            (QKeySequence.StandardKey.Refresh, self.load_directory),
            ("Esc", self.search_entry.clear),
            ("Ctrl+O", self.transfer.choose_and_import),
            ("Ctrl+E", self.transfer.choose_and_export),
            ("F1", self._show_shortcuts),
        ):
            QShortcut(QKeySequence(key), self.main_widget, activated=action)
        to_list = QShortcut(QKeySequence("Down"), self.search_entry, activated=self._focus_list)
        to_list.setContext(Qt.ShortcutContext.WidgetShortcut)

    # ------------------------------------------------------------------ search
    def _on_search_text_changed(self) -> None:
        if len(self.df) > LARGE_DIRECTORY:
            self.search_timer.start()  # wait for a pause in typing
        else:
            self.update_list()

    def _finish_search(self) -> None:
        """Filter now if that is still waiting, so that a key acts on what was typed."""
        if self.search_timer.isActive():
            self.search_timer.stop()
            self.update_list()

    def _focus_search(self) -> None:
        self.search_entry.setFocus()
        self.search_entry.selectAll()

    def _focus_list(self) -> None:
        self._finish_search()
        self.contact_list.focus_first()

    def _open_first_result(self) -> None:
        self._finish_search()
        self.contact_list.open_first()

    def update_list(self) -> None:
        """Refill the contact list from the current search text."""
        term = self.search_entry.text().strip()
        found = self.index.search(term)
        total = len(found.rows)
        self._list_note = ""
        if total > MAX_LIST_ROWS:
            self._list_note = tr(
                "Showing {shown:,} of {total:,} \u2014 type to narrow",
                shown=MAX_LIST_ROWS,
                total=total,
            )
        elif found.similar:
            self._list_note = tr("No exact match \u2014 showing similar names")

        if total:
            self.contact_list.show_contacts(found.rows.iloc[:MAX_LIST_ROWS])
        elif term:
            self._show_no_results(term)
        else:
            self._show_no_contacts()
        if not self.status_timer.isActive():  # do not overwrite a timed message
            self._show_default_status()

    def _show_no_results(self, term: str) -> None:
        shown = term if len(term) <= MAX_TERM_SHOWN else term[:MAX_TERM_SHOWN] + "..."
        self.contact_list.show_message(
            tr("No results for \u201c{term}\u201d", term=shown),
            tr("Check the spelling, or try part of a name, an extension or an e-mail."),
            can_clear_search=True,
        )

    def _show_no_contacts(self) -> None:
        how_to_import = tr(
            "Click + (or drop a file on this window) to import contacts from an "
            "Excel, CSV, vCard or JSON file."
        )
        errors = [source.error for source in self.sources if source.error]
        if errors:
            title = tr("The contacts could not be read")
            self.contact_list.show_message(title, f"{errors[0]}\n\n{how_to_import}")
        else:
            self.contact_list.show_message(tr("No contacts yet"), how_to_import)

    def show_business_card(self, label: int) -> None:
        """Open the business card of the contact with this row label."""
        logger.debug("Opening a contact card (row %s)", label)
        BusinessCardDialog(contact_at(self.df, label), self).exec()

    # ------------------------------------------------------------------ footer
    def _status_text(self) -> str:
        if self._reload_error or self._list_note:
            return self._reload_error or self._list_note
        text = plural(len(self.df), "contact")
        if len(self.sources) > 1:
            text += f" · {plural(len(self.sources), 'source')}"
        failed = sum(1 for source in self.sources if source.error)
        if failed:
            text += " · " + tr("{count} failed (see \u22ef menu)", count=failed)
        return text

    def _show_default_status(self) -> None:
        self.status_label.setText(self._status_text())
        failed = [f"{s.path.name}: {s.error}" for s in self.sources if s.error]
        self.status_label.setToolTip(plain_tooltip("\n".join(failed)) if failed else "")

    def show_status(self, text: str, timeout_ms: int = STATUS_TIMEOUT_MS) -> None:
        """Show *text* in the footer for a while."""
        self.status_label.setText(text)
        self.status_timer.start(timeout_ms)

    def _notify(self, text: str) -> None:
        if self.main_widget is not None:
            self.show_status(text, STATUS_TIMEOUT_MS * 2)

    # -------------------------------------------------------------------- menu
    def _open_menu(self) -> None:
        self._build_menu().popup(self.title_bar.menu_position())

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
        if data_folder.sample_files():
            menu.addAction(tr("Remove the sample contacts"), self.transfer.remove_sample)
        menu.addSeparator()
        menu.addAction(tr("Contact sources..."), self._show_sources)
        menu.addAction(tr("Open the contacts folder"), self._open_contacts_folder)
        menu.addAction(tr("Open the error log folder"), self._open_log_folder)
        menu.addSeparator()
        self._add_language_menu(menu)
        menu.addAction(tr("Country code for WhatsApp..."), lambda: ask_country_code(self))
        menu.addSeparator()
        menu.addAction(tr("Keyboard shortcuts") + "\tF1", self._show_shortcuts)
        menu.addAction(tr("About {app}", app=tr("Phone Directory")), self._show_about)
        return menu

    def _add_language_menu(self, menu: QMenu) -> None:
        # Named in both languages, so it can be found from the wrong one.
        languages = menu.addMenu("Language · اللغة")
        group = QActionGroup(languages)
        for code, name in i18n.LANGUAGES.items():
            action = languages.addAction(name)
            action.setCheckable(True)
            action.setChecked(code == i18n.language())
            action.triggered.connect(lambda _checked, code=code: self.change_language(code))
            group.addAction(action)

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

        apply_language()
        self.setWindowTitle(tr("Phone Directory"))
        term = self.search_entry.text()
        self._show_main_ui()
        self.search_entry.setText(term)
        self._reload_with_message(message)  # errors about files were in the old language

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

    # ----------------------------------------------------------- window events
    def dragEnterEvent(self, event):  # noqa: N802
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if any(map(is_supported, paths)):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.transfer.import_paths(paths)

    def closeEvent(self, event):  # noqa: N802
        # A thread that is destroyed while it runs crashes the program, so let it finish.
        self._closed = True
        self.hide()
        if self.loading_thread is not None:
            self.loading_thread.requestInterruption()
            self.loading_thread.wait()
        self.transfer.wait()
        super().closeEvent(event)

    # ----------------------------------------------------------- minimize bar
    @staticmethod
    def _screen_area() -> QRect:
        return QApplication.primaryScreen().availableGeometry()

    def toggle_minimized(self) -> None:
        """Collapse the window into a thin bar at the bottom of the screen, or expand it."""
        if self._animation and self._animation.state() == QAbstractAnimation.State.Running:
            return  # a second click would remember a half-way position as the full one
        if self.is_minimized:
            self._animate_to(self._full_geometry)
            return
        self._full_geometry = self.geometry()
        self.content_widget.hide()
        self.setMinimumHeight(title_bar.HEIGHT)
        bar = self._screen_area()
        bar.setTop(bar.bottom() + 1 - title_bar.HEIGHT)
        bar.setWidth(config.WINDOW_WIDTH)
        self._animate_to(bar)

    def _animate_to(self, geometry: QRect) -> None:
        self._animation = QPropertyAnimation(self, b"geometry", self)
        self._animation.setDuration(config.animation_ms(ANIMATION_MS))
        self._animation.setStartValue(self.geometry())
        self._animation.setEndValue(geometry)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.finished.connect(self._minimize_toggled)
        self._animation.start()

    def _minimize_toggled(self) -> None:
        self.is_minimized = not self.is_minimized
        self.content_widget.setVisible(not self.is_minimized)
        self.title_bar.show_minimized(self.is_minimized)
