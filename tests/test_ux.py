"""Usability and accessibility checks, including edge-case data."""

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtWidgets import QLabel, QPushButton  # noqa: E402

from phone_directory import config  # noqa: E402
from phone_directory.config import Colors as C  # noqa: E402
from phone_directory.core.search import SearchIndex  # noqa: E402
from phone_directory.ui.card_dialog import BusinessCardDialog  # noqa: E402
from tests.test_ui import wait_for  # noqa: E402


# ---------------------------------------------------------------- contrast
def luminance(hex_color: str) -> float:
    channels = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize(
    ("name", "foreground", "background", "minimum"),
    [
        ("footer text", C.MUTED_TEXT, C.SURFACE_LIGHT, 4.5),
        ("minimize button", C.MUTED_TEXT, C.SURFACE_BUTTON, 4.5),
        ("search placeholder", C.PLACEHOLDER, "#ffffff", 4.5),
        ("title text", C.TEXT_DARK, C.BACKGROUND, 4.5),
        ("list text", C.TEXT_DARK, "#ffffff", 4.5),
        ("list selected", "#ffffff", C.PRIMARY, 4.5),
        ("card text", C.PRIMARY, "#ffffff", 4.5),
        ("card footer", "#ffffff", C.PRIMARY, 4.5),
        ("menu button", "#ffffff", C.BUTTON, 4.5),
        ("menu button hover", "#ffffff", C.BUTTON_HOVER, 4.5),
        ("close hover", "#ffffff", C.PRIMARY_HOVER, 4.5),
        ("card close glyph", C.TEXT_DARK, "#d3d3d3", 4.5),
        ("tooltip", "#ffffff", C.TOOLTIP, 4.5),
        ("scrollbar handle", C.MUTED, "#ffffff", 3.0),
    ],
)
def test_color_contrast_meets_wcag_aa(name, foreground, background, minimum):
    assert contrast(foreground, background) >= minimum, name


# ------------------------------------------------------------- empty states
@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    from phone_directory.ui.main_window import PhoneDirectoryApp

    data = tmp_path / "data"
    data.mkdir()
    (data / "p.csv").write_text(
        "Name,Email\nAli,ali@x.com\n" + "Z" * 80 + ",long@x.com\n", encoding="utf-8"
    )
    monkeypatch.setattr(config, "DATA_DIR", data)
    win = PhoneDirectoryApp()
    wait_for(win.loading_thread)
    qapp.processEvents()
    yield win
    win.close()


def test_no_results_explains_and_offers_a_way_out(window):
    window.search_entry.setText("zzzz-nobody")
    assert window.contact_list.currentIndex() == 1
    assert "zzzz-nobody" in window.contact_list.empty_title.text()
    assert not window.contact_list.clear_search_button.isHidden()
    window.contact_list.clear_search_button.click()
    assert window.contact_list.currentIndex() == 0
    assert window.contact_list.tree.topLevelItemCount() == 2


def test_hostile_search_text_is_shown_literally(window):
    from PyQt6.QtCore import Qt

    window.search_entry.setText("<b>x</b>")
    assert window.contact_list.empty_title.textFormat() == Qt.TextFormat.PlainText


def test_empty_directory_tells_the_user_how_to_import(window):
    import pandas as pd

    window.index = SearchIndex(
        pd.DataFrame(columns=["Name", "Number", "Email", "Phone", "Department"])
    )
    window.update_list()
    assert window.contact_list.currentIndex() == 1
    assert "No contacts yet" in window.contact_list.empty_title.text()
    assert "import" in window.contact_list.empty_hint.text().lower()
    assert window.contact_list.clear_search_button.isHidden()


def test_long_names_get_a_tooltip_with_the_full_name(window):
    items = [
        window.contact_list.tree.topLevelItem(i)
        for i in range(window.contact_list.tree.topLevelItemCount())
    ]
    by_name = {i.text(0): i for i in items}
    assert by_name["Ali"].toolTip(0) == ""
    assert "Z" * 80 in by_name["Z" * 80].toolTip(0)


def test_icon_only_buttons_have_accessible_names(window):
    names = {b.accessibleName() for b in window.findChildren(QPushButton)}
    assert {"Import contacts", "Minimize", "Close"} <= names
    assert window.search_entry.accessibleName() == "Search contacts"


def test_every_card_button_has_an_accessible_name(qapp):
    dialog = BusinessCardDialog({"Name": "A", "Email": "a@x.com"})
    unnamed = [b for b in dialog.findChildren(QPushButton) if not b.accessibleName()]
    assert unnamed == []
    dialog.close()


# --------------------------------------------------------------- edge data
LONG_ARABIC = "عبدالرحمن بن محمد بن عبدالله بن سليمان الراشد القحطاني العتيبي الدوسري"


@pytest.mark.parametrize(
    "contact",
    [
        {"Name": LONG_ARABIC, "Email": "a@x.com", "Phone": "+966 50 111 2222", "Department": "قسم"},
        {
            "Name": "N" * 256,
            "Email": "e" * 200 + "@x.com",
            "Phone": "9" * 60,
            "Department": "D" * 256,
        },
        {"Name": "", "Email": "", "Phone": "", "Department": "", "Number": ""},
        {"Name": "Ünïcödé Ñame 日本語 😀", "Email": "u@x.com", "Number": "12"},
    ],
    ids=["long-arabic", "max-length", "all-empty", "unicode"],
)
def test_card_never_overflows_with_extreme_data(qapp, contact):
    dialog = BusinessCardDialog(contact)
    right_limit = dialog.card.width()
    for label in dialog.card.findChildren(QLabel):
        if label.text():
            assert label.geometry().right() <= right_limit, label.text()
    assert not dialog.card_image().isNull()
    dialog.close()


# ------------------------------------------------------------------ motion
def test_reduced_motion_disables_animation(monkeypatch):
    assert config.animation_ms(250) == 250
    monkeypatch.setenv("PHONE_DIRECTORY_REDUCE_MOTION", "1")
    assert config.animation_ms(250) == 0


def test_animations_stay_under_300ms():
    from phone_directory.ui import main_window

    assert main_window.ANIMATION_MS < 300


# ------------------------------------------------------------ large directories
def test_small_directories_filter_instantly(window):
    window.search_entry.setText("ali")
    assert window.contact_list.tree.topLevelItemCount() == 1  # no waiting, no debounce


def test_large_directories_wait_for_a_pause_in_typing(window, monkeypatch):
    from PyQt6.QtCore import QEventLoop, QTimer

    from phone_directory.ui import main_window

    monkeypatch.setattr(main_window, "LARGE_DIRECTORY", 1)
    window.search_entry.setText("ali")
    assert window.contact_list.tree.topLevelItemCount() == 2  # not filtered yet
    loop = QEventLoop()
    QTimer.singleShot(main_window.SEARCH_DEBOUNCE_MS + 150, loop.quit)
    loop.exec()
    assert window.contact_list.tree.topLevelItemCount() == 1


def test_huge_lists_are_capped_and_say_so(window, monkeypatch):
    from phone_directory.ui import main_window

    monkeypatch.setattr(main_window, "MAX_LIST_ROWS", 1)
    window.update_list()
    assert window.contact_list.tree.topLevelItemCount() == 1
    assert "Showing 1 of 2" in window.status_label.text()
    window.search_entry.setText("ali")  # narrowing below the cap removes the note
    assert window.contact_list.tree.topLevelItemCount() == 1
    assert "Showing" not in window.status_label.text()
    assert window.status_label.text().startswith("2 contacts")


def test_every_sample_extension_is_shown_in_full(qapp):
    """Regression: some four-digit extensions were cut to "46..."."""
    from PyQt6.QtGui import QFont, QFontMetrics

    from phone_directory.ui.contact_list import NUMBER_WIDTH

    font = QFont(qapp.font())
    font.setPixelSize(18)  # styles.RESULTS_TREE
    padding = 16
    assert QFontMetrics(font).horizontalAdvance("444444") + padding <= NUMBER_WIDTH
