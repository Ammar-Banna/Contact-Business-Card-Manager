"""Import preview, all-or-nothing copying, undo, export and safe upgrades."""

import errno
import os
import signal
import subprocess
import sys
import textwrap
import time

import pandas as pd
import pytest

from phone_directory import config
from phone_directory.core import data_folder, importer
from phone_directory.core.columns import CONTACT_COLUMNS
from phone_directory.core.directory import DirectoryError, normalize
from phone_directory.core.exporter import export_contacts
from phone_directory.core.importer import import_files, inspect_files
from phone_directory.core.sources import discover, load_all, read_source


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------- preview
def test_preview_counts_new_and_known_contacts_and_lists_problems(tmp_path):
    existing = normalize(pd.DataFrame({"Name": ["Ali"], "Email": ["ali@x.com"]}))
    path = write(
        tmp_path / "team.csv",
        "Name,Email\nAli,ali@x.com\nSara,not-an-email\nOmar,\nBad,b@x.com,extra\nNew,n@x.com\n",
    )
    preview = inspect_files([path], existing)
    assert (preview.count, preview.new) == (4, 3)
    issues = "\n".join(preview.files[0].issues)
    assert "Line 5: skipped" in issues
    assert "Sara" in issues and "not a valid e-mail" in issues
    assert "Omar: no extension, e-mail or phone" in issues
    assert len(preview.files[0].issues) == 3


def test_damaged_file_gets_a_plain_explanation(tmp_path):
    good = tmp_path / "good.xlsx"
    pd.DataFrame({"Name": ["A"]}).to_excel(good, index=False)
    raw = bytearray(good.read_bytes())
    raw[200:900] = os.urandom(700)
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(raw)
    (tmp_path / "cut.xlsx").write_bytes(good.read_bytes()[:1500])
    preview = inspect_files([bad, tmp_path / "cut.xlsx"], None)
    assert not preview.valid
    for file in preview.rejected:
        assert file.path.name in file.error
        assert "Error" not in file.error and "Traceback" not in file.error


# ------------------------------------------------------------------- copying
def test_failed_copy_rolls_everything_back(tmp_path, monkeypatch):
    dest = tmp_path / "data"
    dest.mkdir()
    write(dest / "mine.csv", "Name\nKeep\n")
    files = [write(tmp_path / f"{n}.csv", "Name\nA\n") for n in "abc"]
    real, calls = importer.shutil.copyfileobj, []

    def full_disk(source, target):
        calls.append(1)
        if len(calls) == 3:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(source, target)

    monkeypatch.setattr(importer.shutil, "copyfileobj", full_disk)
    with pytest.raises(DirectoryError, match="Nothing was imported"):
        import_files(files, dest)
    assert [p.name for p in dest.iterdir()] == ["mine.csv"]


@pytest.mark.skipif(sys.platform == "win32", reason="uses SIGKILL")
def test_power_cut_during_a_copy_leaves_no_partial_contacts(tmp_path):
    dest = tmp_path / "data"
    dest.mkdir()
    write(dest / "mine.csv", "Name\nKeep\n")
    source = write(tmp_path / "big.csv", "Name\n" + "Someone\n" * 1000)
    script = f"""
        import time
        from pathlib import Path
        from phone_directory.core import importer
        def slow(source, target):
            target.write(source.read(500)); target.flush()
            print("half", flush=True); time.sleep(60)
        importer.shutil.copyfileobj = slow
        importer.import_files([Path({str(source)!r})], Path({str(dest)!r}))
    """
    process = subprocess.Popen(
        [sys.executable, "-c", textwrap.dedent(script)], stdout=subprocess.PIPE, text=True
    )
    assert process.stdout.readline().strip() == "half"
    process.send_signal(signal.SIGKILL)
    process.wait()
    process.stdout.close()

    assert len(list(dest.iterdir())) == 2  # the leftover is there...
    assert [p.name for p in discover([dest])[0]] == ["mine.csv"]  # ...but never read
    import_files([source], dest)  # and the next import cleans it up
    assert sorted(p.name for p in dest.iterdir()) == ["big.csv", "mine.csv"]


# -------------------------------------------------------------------- export
TRICKY = pd.DataFrame(
    {
        "Name": ["=HYPERLINK(1)", "@sum", "محمد علي", 'Ali, "Q"', "-Dash"],
        "Number": ["0012", "", "7", "8", "9"],
        "Email": ["a@x.com", "b@x.com", "c@x.com", "d@x.com", "e@x.com"],
        "Phone": ["+966 54 918 2736", "0549182736", "", "", ""],
        "Department": ["IT", "", "قسم", "", ""],
    }
)


def test_backup_can_really_be_restored(tmp_path):
    """Export, then read the export as the only source: nothing may be lost or changed."""
    original = load_all([write(tmp_path / "t.csv", TRICKY.to_csv(index=False))]).df
    backup = tmp_path / "backup.xlsx"
    assert export_contacts(original, backup) == 5
    restored = load_all([backup]).df
    columns = list(CONTACT_COLUMNS)
    pd.testing.assert_frame_equal(restored[columns], original[columns])


def test_export_never_writes_formulas(tmp_path):
    from openpyxl import load_workbook

    df = normalize(TRICKY)
    export_contacts(df, tmp_path / "x.xlsx")
    sheet = load_workbook(tmp_path / "x.xlsx").active
    assert {cell.data_type for row in sheet.iter_rows() for cell in row} <= {"s", "inlineStr", "n"}
    assert sheet["A2"].data_type in ("s", "inlineStr")

    export_contacts(df, tmp_path / "x.csv")
    text = (tmp_path / "x.csv").read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in text and "'@sum" in text and "'-Dash" in text
    assert "+966 54 918 2736" in text and "'+966" not in text
    assert len(read_source(tmp_path / "x.csv")) == 5


def test_failed_export_keeps_the_previous_file(tmp_path, monkeypatch):
    target = write(tmp_path / "x.csv", "old")
    df = normalize(TRICKY)

    def locked(*_):
        raise PermissionError(errno.EACCES, "denied")

    monkeypatch.setattr("phone_directory.core.files.os.replace", locked)
    with pytest.raises(DirectoryError, match="Close it if it is open"):
        export_contacts(df, target)
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["x.csv"]


# ------------------------------------------------------------------- upgrades
@pytest.fixture
def packaged(tmp_path, monkeypatch):
    """A packaged build in ``program`` with its sample, and an empty user folder."""
    program = tmp_path / "program"
    (program / "_internal" / "sample").mkdir(parents=True)
    write(program / "_internal" / "sample" / "Phone directory.csv", "Name\nSample\n")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(program / "Phone Directory.exe"))
    monkeypatch.setattr(config, "RESOURCE_ROOT", program / "_internal")
    user = tmp_path / "user"
    user.mkdir()
    monkeypatch.setattr(config, "state_dir", lambda: user)
    monkeypatch.setattr(config, "DATA_DIR", config._data_dir())
    return program


def test_running_from_source_never_creates_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    data_folder.prepare()
    assert not (tmp_path / "data").exists()


def test_installed_copy_uses_the_user_folder_and_keeps_edits(packaged, tmp_path):
    assert config.DATA_DIR == tmp_path / "user" / "data"
    data_folder.prepare()
    mine = write(config.DATA_DIR / "Phone directory.csv", "Name\nMine\n")
    data_folder.prepare()  # a newer version starts
    assert "Mine" in mine.read_text()
    assert not (packaged / "data").exists()


def test_portable_copy_stays_in_its_own_folder(packaged):
    write(packaged / "portable.txt", "")
    assert config._data_dir() == packaged / "data"


def test_contacts_beside_the_program_move_to_the_user_folder(packaged):
    old = packaged / "data"
    old.mkdir()
    write(old / "mine.csv", "Name\nMine\n")
    data_folder.prepare()
    assert [p.name for p in config.DATA_DIR.iterdir()] == ["mine.csv"]  # and no sample
    assert not old.exists()
    assert (packaged / "data (moved to AppData)" / "mine.csv").exists()


def test_move_works_when_the_program_folder_is_read_only(packaged, monkeypatch):
    old = packaged / "data"
    old.mkdir()
    write(old / "mine.csv", "Name\nMine\n")
    rename = type(old).rename

    def deny(self, target):
        if self == old:
            raise PermissionError(errno.EACCES, "denied")
        return rename(self, target)

    monkeypatch.setattr(type(old), "rename", deny)
    data_folder.prepare()
    assert (config.DATA_DIR / "mine.csv").exists() and (old / "mine.csv").exists()


def test_existing_user_contacts_win_over_ones_beside_the_program(packaged):
    config.DATA_DIR.mkdir()
    write(config.DATA_DIR / "current.csv", "Name\nNew\n")
    (packaged / "data").mkdir()
    write(packaged / "data" / "old.csv", "Name\nOld\n")
    data_folder.prepare()
    assert [p.name for p in config.DATA_DIR.iterdir()] == ["current.csv"]
    assert (packaged / "data" / "old.csv").exists()


def test_interrupted_move_starts_again(packaged):
    old = packaged / "data"
    old.mkdir()
    write(old / "a.csv", "Name\nA\n")
    write(old / "b.csv", "Name\nB\n")
    partial = config.DATA_DIR.with_name("data.partial")
    partial.mkdir()
    write(partial / "a.csv", "Na")
    data_folder.prepare()
    assert (config.DATA_DIR / "a.csv").read_text() == "Name\nA\n"
    assert (config.DATA_DIR / "b.csv").exists() and not partial.exists()


def test_import_folder_is_always_one_that_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    assert config.import_dir() == tmp_path / "data"
    file = write(tmp_path / "one.csv", "Name\nA\n")
    monkeypatch.setenv("PHONE_DIRECTORY_SOURCES", str(file))
    assert config.import_dir() is None
    monkeypatch.setenv("PHONE_DIRECTORY_SOURCES", os.pathsep.join([str(file), str(tmp_path)]))
    assert config.import_dir() == tmp_path


# ------------------------------------------------------------------------ UI
@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    from phone_directory.ui.main_window import PhoneDirectoryApp
    from tests.test_ui import wait_until

    data = tmp_path / "data"
    data.mkdir()
    write(data / "p.csv", "Name,Email\nAli Hassan,ali@x.com\nMohammed,m@x.com\n")
    monkeypatch.setattr(config, "DATA_DIR", data)
    win = PhoneDirectoryApp()
    wait_until(lambda: win.df is not None)
    yield win
    win.close()


def settle(window):
    from tests.test_ui import wait_until

    wait_until(lambda: not window.transfer.busy and not window.loading_thread.isRunning())


def test_import_then_undo(window, monkeypatch, tmp_path):
    from PyQt6.QtCore import QThread

    from tests.test_ui import wait_until

    seen, trashed = [], []

    def confirm(preview):
        seen.append((preview.new, QThread.currentThread() == window.thread()))
        return True

    def trash(path):
        trashed.append(path.name)
        path.unlink()
        return True

    monkeypatch.setattr(window.transfer, "confirm", confirm)
    monkeypatch.setattr(window.transfer, "_trash", trash)
    assert not window.transfer.can_undo
    window.transfer.import_paths([str(write(tmp_path / "new.csv", "Name,Email\nSara,s@x.com\n"))])
    wait_until(lambda: len(window.df) == 3)
    assert seen == [(1, True)]  # asked once, on the GUI thread
    assert window.status_label.text() == "Imported 1 contact"

    window.transfer.undo_import()
    wait_until(lambda: len(window.df) == 2)
    assert trashed == ["new.csv"]
    assert not window.transfer.can_undo


def test_undo_refuses_when_the_copy_was_edited(window, monkeypatch, tmp_path):
    from tests.test_ui import wait_until

    monkeypatch.setattr(window.transfer, "confirm", lambda p: True)
    window.transfer.import_paths([str(write(tmp_path / "new.csv", "Name,Email\nSara,s@x.com\n"))])
    wait_until(lambda: len(window.df) == 3)
    copy = write(config.DATA_DIR / "new.csv", "Name,Email\nSara,s@x.com\nEdited,e@x.com\n")
    window.transfer.undo_import()
    assert copy.exists()
    assert "edited" in window.status_label.text()


def test_cancelled_import_changes_nothing(window, monkeypatch, tmp_path):
    monkeypatch.setattr(window.transfer, "confirm", lambda p: False)
    window.transfer.import_paths([str(write(tmp_path / "new.csv", "Name\nSara\n"))])
    settle(window)
    assert [p.name for p in config.DATA_DIR.iterdir()] == ["p.csv"]


def test_window_stays_responsive_while_importing(window, monkeypatch, tmp_path):
    from PyQt6.QtTest import QTest

    from phone_directory.ui import transfer

    def slow(*_):
        time.sleep(0.4)
        raise DirectoryError("stop")

    monkeypatch.setattr(transfer, "inspect_files", slow)
    started = time.perf_counter()
    window.transfer.import_paths(["x.csv"])
    assert time.perf_counter() - started < 0.2
    window.transfer.import_paths(["y.csv"])  # a second request does not start twice
    assert "wait" in window.status_label.text()
    settle(window)
    QTest.qWait(10)
    assert window.status_label.text() == "Import failed: stop"


def test_export_from_the_window(window, tmp_path):
    window.transfer.export_to(tmp_path / "all.xlsx")
    settle(window)
    assert "Exported 2 contacts to all.xlsx" in window.status_label.text()
    window.transfer.export_to(config.DATA_DIR / "all.xlsx")
    assert "another folder" in window.status_label.text()
    assert not (config.DATA_DIR / "all.xlsx").exists()


def test_import_dialog_names_the_action(qapp, tmp_path):
    from PyQt6.QtWidgets import QPushButton

    from phone_directory.ui.dialogs import ImportDialog

    path = write(tmp_path / "t.csv", "Name,Email\nA,a@x.com\nB,bad\n")
    dialog = ImportDialog(inspect_files([path], None))
    assert [b.text() for b in dialog.findChildren(QPushButton) if b.isDefault()] == [
        "Import 2 contacts"
    ]
    assert dialog.issues.count() == 1


def test_menu_header_and_keyboard(window, qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLabel

    # The big logo and title banner are gone: the search box is at the top.
    titles = [w for w in window.main_widget.findChildren(QLabel) if w.text() == "Phone Directory"]
    assert len(titles) == 1 and titles[0].parent() is window.title_bar
    window.show()
    qapp.processEvents()
    assert window.search_entry.mapTo(window, window.search_entry.rect().topLeft()).y() < 70

    menu = window._build_menu()
    undo = next(a for a in menu.actions() if a.text().startswith("Undo"))
    assert not undo.isEnabled() and "none" in undo.text()

    window.activateWindow()
    window.search_entry.setFocus()
    QTest.keyClick(window.search_entry, Qt.Key.Key_Down)
    assert window.contact_list.tree.currentItem() is window.contact_list.tree.topLevelItem(0)


def test_similar_names_are_announced(window):
    window.search_entry.setText("mohamed")
    assert window.contact_list.tree.topLevelItemCount() == 1
    assert "similar names" in window.status_label.text()
    window.search_entry.setText("ali")
    assert "similar" not in window.status_label.text()


def test_sources_dialog_puts_problems_first(qapp, tmp_path):
    from PyQt6.QtWidgets import QLabel

    from phone_directory.ui.dialogs import sources_dialog

    write(tmp_path / "a.csv", "Name\nA\n")
    write(tmp_path / "b.json", "{nope")
    dialog = sources_dialog(load_all([tmp_path]).sources, None)
    texts = [w.text() for w in dialog.findChildren(QLabel)]
    assert texts.index("b.json") < texts.index("a.csv")
    assert "1 contact" in texts
