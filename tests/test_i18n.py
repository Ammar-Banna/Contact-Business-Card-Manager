"""Arabic and English interface: complete translations, plural forms, live switching."""

import ast
import json
import re
import string
from pathlib import Path

import pytest

from phone_directory import config, i18n, settings
from phone_directory.i18n import ARABIC, plural, tr
from phone_directory.ui import transfer

PACKAGE = Path(i18n.__file__).parent


def translated_texts() -> set[str]:
    """Every literal passed to ``tr()`` in the source code."""
    found = {transfer.IMPORT_FAILED, transfer.EXPORT_FAILED}
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                if isinstance(node.args[0], ast.Constant):
                    found.add(node.args[0].value)
    return found


def test_every_text_is_translated_and_none_is_unused():
    texts = translated_texts()
    assert texts - set(ARABIC) == set(), "missing Arabic"
    assert set(ARABIC) - texts == set(), "unused Arabic"


def fields(text):
    return sorted((name, spec) for _, name, spec, _ in string.Formatter().parse(text) if name)


@pytest.mark.parametrize("english", sorted(ARABIC))
def test_translation_keeps_placeholders_and_is_arabic(english):
    assert fields(ARABIC[english]) == fields(english)
    assert re.search("[\u0600-\u06ff]", ARABIC[english])


@pytest.mark.parametrize(
    ("n", "arabic"),
    [
        (0, "0 جهة اتصال"),
        (1, "جهة اتصال واحدة"),
        (2, "جهتي اتصال"),
        (3, "3 جهات اتصال"),
        (10, "10 جهات اتصال"),
        (11, "11 جهة اتصال"),
        (100, "100 جهة اتصال"),
        (103, "103 جهات اتصال"),
        (2000, "2,000 جهة اتصال"),
    ],
)
def test_plural_forms(n, arabic):
    assert plural(n, "contact") == f"{n:,} contact" + ("" if n == 1 else "s")
    i18n.set_language("ar")
    assert plural(n, "contact") == arabic


def test_inserted_text_cannot_reorder_arabic():
    i18n.set_language("ar")
    assert "\u2068team (2).csv\u2069" in tr("File not found: {file}", file="team (2).csv")
    assert i18n.ltr("+966 5") == "\u2066+966 5\u2069"
    assert i18n.ltr("8569") == "8569"


def test_language_is_remembered_and_bad_settings_are_ignored():
    path = config.state_dir() / "settings.json"
    assert settings.saved_language() is None
    settings.save_language("ar")
    assert settings.saved_language() == "ar"
    path.write_text(json.dumps({"language": "ar", "future": 1}))
    settings.save_language("en")  # settings of other versions survive
    assert json.loads(path.read_text()) == {"language": "en", "future": 1}
    for broken in ("{cut", "[]", '{"language": 5}', "\x00\xff"):
        path.write_text(broken, encoding="latin-1")
        assert settings.saved_language() is None
    i18n.set_language("xx")
    assert i18n.language() == "en"


def test_first_start_follows_the_system_then_the_user(qapp, monkeypatch):
    from phone_directory import app as app_module

    class System:
        @staticmethod
        def uiLanguages():  # noqa: N802
            return ["ar-SA", "en-US"]

    monkeypatch.setattr(app_module.QLocale, "system", staticmethod(lambda: System))
    app_module.choose_language()
    assert i18n.language() == "ar"
    settings.save_language("en")
    app_module.choose_language()
    assert i18n.language() == "en"


@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    from phone_directory.ui.main_window import PhoneDirectoryApp
    from tests.test_ui import wait_until

    (tmp_path / "p.csv").write_text("Name,Number\nAli,12\nSara,+966 5\n", encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    win = PhoneDirectoryApp()
    wait_until(lambda: win.df is not None)
    yield win
    win.close()


def pick_language(window, name):
    menu = window._build_menu()
    submenu = next(a.menu() for a in menu.actions() if a.menu())
    assert "Language" in submenu.title() and "اللغة" in submenu.title()
    action = next(a for a in submenu.actions() if a.text() == name)
    assert not action.isChecked()
    action.trigger()


def settle(window):
    from tests.test_ui import wait_until

    wait_until(lambda: window.loading_thread.isFinished() and not window._reload_message)


def visible_texts(widget):
    from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton

    for w in widget.findChildren(QLabel) + widget.findChildren(QPushButton):
        yield from (w.text(), w.accessibleName(), w.toolTip())
    for w in widget.findChildren(QLineEdit):
        yield w.placeholderText()


ENGLISH_WORD = re.compile(r"[A-Za-z]{2,}")
ALLOWED = {"Esc", "Excel", "CSV", "vCard", "JSON", "PDF", "PNG", "bad", "json", "p", "Ali", "Sara"}


def test_switching_to_arabic_and_back_at_runtime(window, qapp):
    from PyQt6.QtCore import QCoreApplication, QEvent, Qt
    from PyQt6.QtGui import QShortcut

    window.search_entry.setText("ali")
    pick_language(window, "العربية")
    assert settings.saved_language() == "ar"
    assert qapp.layoutDirection() == Qt.LayoutDirection.RightToLeft
    assert window.search_entry.text() == "ali" and window.contact_list.tree.topLevelItemCount() == 1
    settle(window)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    english = {
        word
        for text in visible_texts(window)
        for word in ENGLISH_WORD.findall(text)
        if word not in ALLOWED
    }
    assert english == set()
    assert "تعذرت" in window._status_text()
    failed = next(s for s in window.sources if s.error)
    assert "ليس ملف JSON" in failed.error  # reloaded, so stored errors are Arabic too

    keys = [s.key().toString() for s in window.findChildren(QShortcut)]
    assert len(keys) == len(set(keys))  # a doubled shortcut would stop working

    pick_language(window, "English")
    settle(window)
    assert qapp.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert "failed" in window._status_text()


def test_switching_while_collapsed_stays_collapsed(window):
    window.is_minimized = True
    window.change_language("ar")
    assert window.content_widget.isHidden()
    assert window.title_bar.minimize_button.text() == "▲"
    settle(window)


def test_unsaved_language_still_switches(window, monkeypatch):
    def fail(_code):
        raise OSError("read-only")

    monkeypatch.setattr(settings, "save_language", fail)
    window.change_language("ar")
    settle(window)
    assert "تعذر حفظها" in window.status_label.text()


def test_card_and_dialogs_are_arabic(qapp, tmp_path):
    from PyQt6.QtCore import Qt

    from phone_directory.core.importer import inspect_files
    from phone_directory.ui.card_dialog import BusinessCardDialog
    from phone_directory.ui.dialogs import (
        SOURCE_CODE_URL,
        ImportDialog,
        about_dialog,
        shortcuts_dialog,
    )

    i18n.set_language("ar")
    path = tmp_path / "p.csv"
    path.write_text("Name,Email\nAli,bad\nSara,\n", encoding="utf-8")
    card = BusinessCardDialog({"Name": "علي", "Number": "12", "Phone": "+966 5"})
    assert card.card.layoutDirection() == Qt.LayoutDirection.LeftToRight  # +966 stays in order
    names = {"Ctrl", "Enter", "home", "x", "csv", "PyQt", "GNU", "GPL"}
    for widget in (
        card,
        ImportDialog(inspect_files([path], None)),
        shortcuts_dialog(None),
        about_dialog("x", None),
    ):
        text = "\n".join(visible_texts(widget)).replace(SOURCE_CODE_URL, "")
        assert set(ENGLISH_WORD.findall(text)) <= ALLOWED | names
