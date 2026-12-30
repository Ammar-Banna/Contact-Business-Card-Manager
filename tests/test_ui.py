"""Headless smoke tests for the Qt widgets."""

import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402

from phone_directory.ui.card_dialog import BusinessCardDialog  # noqa: E402

CONTACT = {
    "Name": "Samantha Rose Perez",
    "Number": "5803",
    "Email": "samantha.perez@company.com",
    "Phone": "+966 54 849 3027",
    "Department": "Sales",
}


def wait_for(thread, timeout_ms=10000):
    loop = QEventLoop()
    thread.finished.connect(loop.quit)
    QTimer.singleShot(timeout_ms, loop.quit)
    if thread.isRunning():
        loop.exec()


def wait_until(condition, timeout_ms=10000):
    """Run the event loop until *condition* holds."""
    from PyQt6.QtTest import QTest

    for _ in range(timeout_ms // 10):
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("timed out")


def test_main_window_loads_and_searches(qapp):
    from phone_directory.ui.main_window import PhoneDirectoryApp

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()

    assert window.contact_list.tree.topLevelItemCount() == len(window.df) > 0

    window.search_entry.setText("5803")
    names = [
        window.contact_list.tree.topLevelItem(i).text(0)
        for i in range(window.contact_list.tree.topLevelItemCount())
    ]
    assert names == ["Richard John Snyder", "Samantha Rose Perez"]

    # Each row keeps its own index, so duplicates open the right card.
    second = window.contact_list.tree.topLevelItem(1).data(0, Qt.ItemDataRole.UserRole)
    assert window.df.loc[second, "Name"] == "Samantha Rose Perez"
    window.close()


def test_missing_file_shows_error(qapp, monkeypatch, tmp_path):
    from phone_directory.ui.main_window import PhoneDirectoryApp

    monkeypatch.setenv("PHONE_DIRECTORY_SOURCES", str(tmp_path / "missing.xlsx"))
    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    assert "could not be read" in window.contact_list.empty_title.text()
    assert "File not found" in window.contact_list.empty_hint.text()
    assert not window.title_bar.isHidden()  # with its close, import and menu buttons
    window.close()


def test_card_handles_empty_fields(qapp):
    dialog = BusinessCardDialog({"Name": "No Details", "Number": "", "Email": "", "Phone": ""})
    assert not dialog.card_image().isNull()
    dialog.close()


def test_long_text_is_shrunk_to_fit(qapp):
    long = dict(CONTACT, Email="a.really.very.long.email.address@some-department.example.com")
    dialog = BusinessCardDialog(long)
    from PyQt6.QtWidgets import QLabel

    labels = [w for w in dialog.card.findChildren(QLabel) if w.text()]
    assert all(w.geometry().right() <= dialog.card.width() for w in labels)
    dialog.close()


def test_card_exports(qapp, tmp_path):
    dialog = BusinessCardDialog(CONTACT)
    image = dialog.card_image()
    assert image.width() == dialog.card.width() * 3

    for size in ("Card", "A4"):
        out = tmp_path / f"{size}.pdf"
        dialog.write_pdf(str(out), size)
        assert out.read_bytes().startswith(b"%PDF")
    dialog.close()


def test_slide_menu_toggles(qapp):
    dialog = BusinessCardDialog(CONTACT)
    menu = dialog.export_menu
    assert not menu.is_open
    menu.toggle()
    assert menu.is_open
    dialog.close()


def test_reload_after_file_changes(qapp, monkeypatch, tmp_path):
    """Regression: reloading used to crash on the deleted splash progress bar."""
    import shutil

    import pandas as pd

    from phone_directory import config
    from phone_directory.ui.main_window import PhoneDirectoryApp

    path = tmp_path / "directory.xlsx"
    shutil.copy(config.DATA_DIR / "Phone directory.xlsx", path)
    monkeypatch.setenv("PHONE_DIRECTORY_SOURCES", str(path))

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()

    pd.read_excel(path).head(3).to_excel(path, index=False)
    window.load_directory()
    wait_for(window.loading_thread)
    qapp.processEvents()
    assert window.contact_list.tree.topLevelItemCount() == 3

    path.write_bytes(b"not a workbook")
    window.load_directory()
    wait_for(window.loading_thread)
    qapp.processEvents()
    assert window.contact_list.tree.topLevelItemCount() == 3  # last good data is kept
    assert window.status_label.text().startswith("Reload failed")
    window.close()


def test_landline_text(monkeypatch):
    from phone_directory import config
    from phone_directory.ui.card_dialog import landline_text

    monkeypatch.setattr(config, "LANDLINE_PREFIX", "")
    assert landline_text("5803") == "Ext. 5803"
    assert landline_text("") == ""
    monkeypatch.setattr(config, "LANDLINE_PREFIX", "+1 555 010 ")
    assert landline_text("5803") == "+1 555 010 5803"


def test_import_adds_a_second_source_and_reloads(qapp, monkeypatch, tmp_path):
    from phone_directory import config
    from phone_directory.ui.main_window import PhoneDirectoryApp

    data = tmp_path / "data"
    data.mkdir()
    (data / "first.csv").write_text("Name,Email\nAli,ali@x.com\n", encoding="utf-8")
    incoming = tmp_path / "incoming.vcf"
    incoming.write_text("BEGIN:VCARD\nFN:Sara\nEMAIL:sara@x.com\nEND:VCARD\n", encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", data)

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    assert window.contact_list.tree.topLevelItemCount() == 1

    monkeypatch.setattr(window.transfer, "confirm", lambda preview: True)
    window.transfer.import_paths([str(incoming)])
    wait_until(lambda: not window.transfer.busy and len(window.df) == 2)
    qapp.processEvents()
    assert window.contact_list.tree.topLevelItemCount() == 2
    assert "2 sources" in window._status_text()
    assert (data / "incoming.vcf").exists()
    window.close()


def test_rejected_import_reports_and_changes_nothing(qapp, monkeypatch, tmp_path):
    from phone_directory import config
    from phone_directory.ui.main_window import PhoneDirectoryApp

    data = tmp_path / "data"
    data.mkdir()
    (data / "first.csv").write_text("Name,Email\nAli,ali@x.com\n", encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", data)

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    window.transfer.import_paths([str(bad)])
    wait_until(lambda: not window.transfer.busy)
    assert window.status_label.text().startswith("Import failed")
    assert [p.name for p in data.iterdir()] == ["first.csv"]
    window.close()
