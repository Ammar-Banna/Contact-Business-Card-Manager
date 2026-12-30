"""Security regression tests: each one was written to fail before its fix."""

import logging
import os
import stat
from pathlib import Path

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QDesktopServices  # noqa: E402
from PyQt6.QtWidgets import QLabel  # noqa: E402

from phone_directory.ui.card_dialog import BusinessCardDialog  # noqa: E402
from tests.test_ui import wait_for  # noqa: E402

HOSTILE = {
    "Name": "<img src='http://evil.example/x.png'><b>Mallory</b>",
    "Number": "1",
    "Email": "<a href='http://evil.example'>click</a>@x.com",
    "Phone": "<i>+966</i>",
    "Department": "<h1>Dept</h1>",
}


def captured_urls(monkeypatch):
    urls = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda url: urls.append(url.toString()) or True
    )
    return urls


def test_cell_text_is_never_interpreted_as_html(qapp):
    dialog = BusinessCardDialog(HOSTILE)
    labels = [w for w in dialog.card.findChildren(QLabel) if w.text()]
    assert labels
    for label in labels:
        assert label.textFormat() == Qt.TextFormat.PlainText, label.text()
    dialog.close()


def test_main_window_messages_are_plain_text(qapp):
    from phone_directory.ui.main_window import PhoneDirectoryApp

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    contacts = window.contact_list
    for label in (window.status_label, contacts.empty_title, contacts.empty_hint):
        assert label.textFormat() == Qt.TextFormat.PlainText
    window.close()


@pytest.mark.parametrize(
    "email",
    [
        "a@b.com?bcc=evil@x.com",
        "a@b.com&cc=evil@x.com",
        "a b@x.com",
        "a@b.com\nBcc: evil@x.com",
        "a@b.com\n",
        "<script>@x.com",
        "no-at-sign",
        "",
    ],
)
def test_mailto_refuses_unsafe_addresses(qapp, monkeypatch, email):
    urls = captured_urls(monkeypatch)
    dialog = BusinessCardDialog({"Name": "A", "Email": email})
    dialog.open_email()
    assert urls == []
    dialog.close()


def test_mailto_opens_a_valid_address(qapp, monkeypatch):
    urls = captured_urls(monkeypatch)
    dialog = BusinessCardDialog({"Name": "A", "Email": "ali.hassan@corp.example.com"})
    dialog.open_email()
    assert urls == ["mailto:ali.hassan@corp.example.com"]


def test_share_uses_an_unpredictable_private_location(qapp, monkeypatch):
    urls = captured_urls(monkeypatch)
    paths = []
    for _ in range(2):
        dialog = BusinessCardDialog({"Name": "A", "Email": "a@x.com"})
        dialog.share_card()
        paths.append(Path(QDesktopServices_to_path(urls[-1])))
    assert paths[0] != paths[1]
    assert all(p.name != "business_card_share.png" for p in paths)
    assert all(p.exists() for p in paths)
    if os.name == "posix":
        for p in paths:
            assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def QDesktopServices_to_path(url: str) -> str:  # noqa: N802
    from PyQt6.QtCore import QUrl

    return QUrl(url).toLocalFile()


def test_contact_names_are_not_written_to_the_log(qapp, monkeypatch, tmp_path, caplog):
    from phone_directory import config
    from phone_directory.ui.main_window import PhoneDirectoryApp

    data = tmp_path / "data"
    data.mkdir()
    (data / "people.csv").write_text("Name,Email\nSecret Person,secret@x.com\n", encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(BusinessCardDialog, "exec", lambda self: 0)

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    with caplog.at_level(logging.DEBUG):
        window.contact_list.open_first()
    assert "Secret Person" not in caplog.text
    assert "secret@x.com" not in caplog.text
    window.close()


def test_tooltips_cannot_inject_markup():
    from phone_directory.ui.widgets import plain_tooltip

    assert "<img" not in plain_tooltip("<img src=x>")
    assert plain_tooltip("a & b").startswith("<p>")
