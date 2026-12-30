"""Regressions found by reading every line and trying files from real programs."""

import json
import logging
import os
import subprocess
import sys
import textwrap
import tracemalloc
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtGui import QDesktopServices  # noqa: E402
from PyQt6.QtWidgets import QDialog, QFileDialog, QLabel, QMessageBox  # noqa: E402

import phone_directory  # noqa: E402
from phone_directory import config, i18n, settings  # noqa: E402
from phone_directory.core import data_folder, sources  # noqa: E402
from phone_directory.core.directory import DirectoryError, normalize  # noqa: E402
from phone_directory.core.exporter import export_contacts  # noqa: E402
from phone_directory.core.files import safe_title  # noqa: E402
from phone_directory.core.importer import inspect_files  # noqa: E402
from phone_directory.core.search import SearchIndex  # noqa: E402
from phone_directory.core.sources import SourceInfo, load_all, read_source, read_table  # noqa: E402
from phone_directory.core.text import clean_value, whatsapp_number  # noqa: E402
from phone_directory.ui import card_dialog, dialogs, main_window  # noqa: E402
from phone_directory.ui.card_dialog import BusinessCardDialog  # noqa: E402
from phone_directory.ui.main_window import PhoneDirectoryApp  # noqa: E402
from phone_directory.ui.workers import LoadingThread  # noqa: E402
from tests.test_ui import wait_until  # noqa: E402


def write(path, text, encoding="utf-8"):
    path.write_bytes(text.encode(encoding))
    return path


# ------------------------------------------------------------------- merging
@pytest.mark.parametrize(
    ("rows", "people"),
    [
        (["Ali Hassan,info@x.com,0501111111", "Sara Omar,info@x.com,0502222222"], 2),
        (["Ali Hassan,info@x.com,", "Sara Omar,info@x.com,"], 2),
        (["Ali Hassan,info@x.com,0501111111", "Ali Omar,info@x.com,0502222222"], 2),
        (["Ali,info@x.com,0501111111", "Ali Omar,info@x.com,0502222222"], 2),
        (["Ali Hassan,a@x.com,", "Ali H.,a@x.com,0501111111"], 1),
        (["Ali Hassan,a@x.com,0501111111", "Ali Omar Hassan,a@x.com,+966 50 111 1111"], 1),
        (["أحمد علي,a@x.com,", "احمد علي,a@x.com,"], 1),
        (["Ali,a@x.com,", ",a@x.com,0501111111"], 1),
        (["Ali,,0549182736", "Ali,,+966 54 918 2736"], 1),
        (["Ali,,0549182736", "Sara,,0549182736"], 2),
    ],
)
def test_only_the_same_person_is_merged(tmp_path, rows, people):
    write(tmp_path / "a.csv", "Name,Email,Phone\n" + "\n".join(rows) + "\n")
    assert len(load_all([tmp_path]).df) == people


# ------------------------------------------------------------------- formats
def test_csv_with_a_delimiter_after_every_row_keeps_its_columns(tmp_path):
    path = write(tmp_path / "a.csv", "Name,Email\nAli,ali@x.com,\nSara,sara@x.com,\n")
    table = read_table(path)
    assert list(table.contacts["Name"]) == ["Ali", "Sara"]
    assert list(table.contacts["Email"]) == ["ali@x.com", "sara@x.com"]
    assert table.skipped_lines == []


def test_csv_with_an_unclosed_quote_is_rejected_not_cut_short(tmp_path):
    path = write(tmp_path / "a.csv", 'Name,Email\nAli,a@x.com\n"Sara,s@x.com\nOmar,o@x.com\n')
    with pytest.raises(DirectoryError, match="not a valid CSV"):
        read_source(path)


@pytest.mark.parametrize("text", ["", "\n\n", "Name\n"])
def test_empty_csv_never_crashes(tmp_path, text):
    preview = inspect_files([write(tmp_path / "a.csv", text)], None)
    assert not preview.valid


@pytest.mark.parametrize(
    ("header", "field"),
    [
        *((h, "Email") for h in ("البريد الالكتروني", "البريد الإلكتروني", "الايميل", "إيميل")),
        *((h, "Phone") for h in ("رقم الهاتف", "جوال", "رقم جوال", "الموبايل", "Phone Number")),
        *((h, "Department") for h in ("الادارة", "إدارة", "قسم", "الشركة")),
        *((h, "Number") for h in ("تحويلة", "الرقم", "رقم التحويله")),
    ],
)
def test_common_headers_are_recognised(header, field):
    assert normalize(pd.DataFrame({"الاسم": ["علي"], header: ["12345"]})).loc[0, field] == "12345"


@pytest.mark.parametrize("header", ["اسم", "الأسم", "الإسم", "الاسم الثلاثي", "Employee Name"])
def test_common_name_headers_are_recognised(header):
    assert normalize(pd.DataFrame({header: ["علي"]})).loc[0, "Name"] == "علي"


def test_unused_columns_are_mentioned_before_importing(tmp_path):
    path = write(tmp_path / "a.csv", "Name,Email,Shoe size,Empty\nAli,a@x.com,43,\n")
    assert inspect_files([path], None).files[0].issues == ["Columns that are not used: Shoe size"]


def test_outlook_export(tmp_path):
    text = (
        "First Name,Last Name,Company,Department,Business Phone,Mobile Phone,E-mail Address\n"
        "Ali,Hassan,ACME,IT,0111,,a@x.com\nSara,Omar,ACME,,0112,0500,s@x.com\n"
    )
    df = read_source(write(tmp_path / "o.csv", text))
    assert list(df["Phone"]) == ["0111", "0500"]  # the mobile if there is one
    assert list(df["Department"]) == ["IT", "ACME"]


def vcard(tmp_path, *lines):
    text = "\r\n".join(["BEGIN:VCARD", *lines, "END:VCARD", ""])
    return read_source(write(tmp_path / "c.vcf", text)).loc[0]


def test_vcard_long_arabic_name_is_complete(tmp_path):
    name = "عبدالرحمن محمد عبدالله"
    quoted = "".join(f"={byte:02X}" for byte in name.encode())
    pieces = [quoted[i : i + 72] for i in range(0, len(quoted), 72)]
    prefix = "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:"
    assert vcard(tmp_path, prefix + "=\r\n".join(pieces))["Name"] == name


@pytest.mark.parametrize(
    "mobile",
    [
        "TEL;type=CELL;type=VOICE;type=pref:+966500",
        "TEL;CELL;PREF:+966500",
        'TEL;TYPE="voice,cell";VALUE=uri:tel:+966500',
        "item1.TEL;TYPE=cell:+966500",
    ],
)
def test_vcard_prefers_the_mobile_number(tmp_path, mobile):
    assert vcard(tmp_path, "FN:Ali", "TEL;TYPE=WORK:011", mobile)["Phone"] == "+966500"


def test_vcard_escapes_and_unknown_charset(tmp_path):
    card = vcard(
        tmp_path,
        "N;ENCODING=QUOTED-PRINTABLE;CHARSET=NOPE:Has=73an;Ali",
        r"ORG:Smith\; Sons\, Ltd;R\\D",
    )
    assert card["Name"] == "Ali Hassan"
    assert card["Department"] == r"R\D"


def test_vcard_file_without_cards_says_so(tmp_path):
    preview = inspect_files([write(tmp_path / "a.vcf", "hello")], None)
    assert "contains no contacts" in preview.files[0].error


def test_json_numbers_have_no_decimals(tmp_path):
    path = write(tmp_path / "a.json", '[{"name": "Ali", "ext": 1234.0}, {"name": "Sara"}]')
    assert list(read_source(path)["Number"]) == ["1234", ""]


def test_excel_values(tmp_path):
    from openpyxl import Workbook

    book = Workbook()
    for row in (
        ["Name", "Number", "Phone"],
        ["Ali", 12, 966549182736],
        ["nan", 7.0, "#N/A"],
        [None, None, None],
    ):
        book.active.append(row)
    book.save(tmp_path / "a.xlsx")
    rows = read_source(tmp_path / "a.xlsx")[["Name", "Number", "Phone"]].to_numpy().tolist()
    assert rows == [["Ali", "12", "966549182736"], ["nan", "7", ""]]


def test_a_forbidden_file_is_not_called_damaged(tmp_path, monkeypatch):
    def deny(_path):
        raise PermissionError(13, "denied")

    monkeypatch.setitem(sources.READERS, ".csv", deny)
    with pytest.raises(DirectoryError, match="access was denied"):
        read_source(write(tmp_path / "a.csv", "Name\nAli\n"))


def test_an_unreadable_folder_is_reported(tmp_path, monkeypatch):
    def deny(_self):
        raise PermissionError(13, "denied")

    monkeypatch.setattr(Path, "iterdir", deny)
    assert "access was denied" in load_all([tmp_path]).failed[0].error


# ------------------------------------------------------------- hostile files
def sparse_json(path):
    path.write_text(json.dumps([{"name": "a", f"k{i}": 1} for i in range(4000)]))


def sparse_csv(path):
    path.write_text("Name" + ",c" * 4000 + "\n" + "x\n" * 4000)


def sparse_xlsx(path):
    from openpyxl import Workbook

    book = Workbook()
    book.active["A1"], book.active["XFD4000"] = "Name", "x"
    book.save(path)


@pytest.mark.parametrize("make", [sparse_json, sparse_csv, sparse_xlsx])
def test_small_files_cannot_take_much_memory(tmp_path, make):
    path = tmp_path / f"a.{make.__name__.split('_')[1]}"
    make(path)
    tracemalloc.start()
    read_source(path)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 30 * 1024 * 1024


def test_reader_errors_never_reach_the_log(tmp_path, monkeypatch, caplog):
    def fail(_path):
        raise ValueError("Secret Person")

    monkeypatch.setitem(sources.READERS, ".csv", fail)
    with caplog.at_level(logging.DEBUG), pytest.raises(DirectoryError):
        read_source(write(tmp_path / "a.csv", "Name\nSecret Person\n"))
    assert "ValueError" in caplog.text and "Secret" not in caplog.text


def test_invisible_characters_are_removed():
    assert clean_value("a\u2066b\u2069\u200f\u200ec\ufeff\uffff\ud800") == "abc"
    assert clean_value("می\u200cخواهم") == "می\u200cخواهم"  # the joiner is part of Persian


@pytest.mark.parametrize("suffix", [".xlsx", ".csv"])
def test_odd_characters_cannot_break_an_export(tmp_path, suffix):
    df = normalize(pd.DataFrame({"Name": ["A\uffff\ud800"]}))
    assert export_contacts(df, tmp_path / f"a{suffix}") == 1


# ------------------------------------------------------- phone and WhatsApp
@pytest.mark.parametrize("stored", ["+966 54 918 2736", "0549182736", "00966549182736"])
@pytest.mark.parametrize(
    "typed", ["0549182736", "549182736", "+966 54 918 2736", "00966549182736", "٠٥٤٩١٨٢٧٣٦"]
)
def test_a_number_is_found_however_it_is_written(stored, typed):
    df = normalize(pd.DataFrame({"Name": ["Ali", "Sara"], "Phone": [stored, "0501111111"]}))
    assert list(SearchIndex(df).search(typed).rows["Name"]) == ["Ali"]


def test_search_by_department():
    df = normalize(pd.DataFrame({"Name": ["Ali", "Sara"], "Department": ["Finance", "Sales"]}))
    assert list(SearchIndex(df).search("ali finance").rows["Name"]) == ["Ali"]


@pytest.mark.parametrize(
    ("phone", "code", "number"),
    [
        ("+966 54 918 2736", "", "966549182736"),
        ("00966549182736", "", "966549182736"),
        ("٠٠٩٦٦٥٤٩١٨٢٧٣٦", "", "966549182736"),
        ("0549182736", "966", "966549182736"),
        ("549182736", "966", "966549182736"),  # Excel dropped the zero
        ("0549182736", "", None),
        ("", "966", None),
    ],
)
def test_whatsapp_number(phone, code, number):
    assert whatsapp_number(phone, code) == number


def test_whatsapp_asks_for_the_country_code_once(qapp, monkeypatch):
    urls, asked = [], []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: urls.append(u.toString()) or True)

    def answer(*_args, **_kwargs):
        asked.append(1)
        return "+966", True

    monkeypatch.setattr(dialogs.QInputDialog, "getText", answer)
    for _ in range(2):
        BusinessCardDialog({"Name": "Ali", "Phone": "0549182736"}).open_whatsapp()
    assert urls == ["whatsapp://send?phone=966549182736"] * 2
    assert asked == [1] and settings.country_code() == "966"


def test_whatsapp_does_nothing_when_the_question_is_cancelled(qapp, monkeypatch):
    urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: urls.append(u) or True)
    monkeypatch.setattr(card_dialog, "ask_country_code", lambda _parent: "")
    BusinessCardDialog({"Name": "Ali", "Phone": "0549182736"}).open_whatsapp()
    assert urls == []


# ------------------------------------------------------------- business card
def test_shortened_email_is_complete_in_the_tooltip(qapp):
    email = "a.really.very.long.email.address.that.never.ends.at.all@some-department.example.com"
    card = BusinessCardDialog({"Name": "A", "Email": email})
    tips = [w.toolTip() for w in card.findChildren(QLabel) if "…" in w.text()]
    assert len(tips) == 1 and email in tips[0] and "Send an email" in tips[0]


def test_suggested_file_name_is_valid_on_windows(qapp, monkeypatch):
    names = []
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda _p, _t, name, _f: names.append(name) or ("", "")
    )
    BusinessCardDialog({"Name": 'Sales A/B: "x"?'}).export_as_image()
    assert names == ["Sales A-B_ _x__.png"]
    assert len(safe_title("n" * 256)) == 100


# -------------------------------------------------------------------- window
@pytest.fixture
def data(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setattr(config, "DATA_DIR", folder)
    return folder


@pytest.fixture
def open_window(qapp, data, monkeypatch):
    """Open the main window, and close it even if the test fails: a running thread that is
    destroyed would end the whole test run."""
    monkeypatch.setattr(LoadingThread, "RETRY_DELAY_SECONDS", 0.01)
    windows = []

    def open_it():
        windows.append(PhoneDirectoryApp())
        wait_until(lambda: windows[-1].df is not None)
        return windows[-1]

    yield open_it
    for window in windows:
        window.close()


def reload_until(window, condition):
    """Reload, and wait for the outcome. The file watcher may start a load at the same time."""
    window.load_directory()
    wait_until(condition)


def names(window):
    tree = window.contact_list.tree
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


def test_empty_folder_offers_to_import(open_window, data):
    window = open_window()
    assert window.contact_list.empty_title.text() == "No contacts yet"
    window.show()
    assert window.title_bar.menu_button.isVisible()


def test_deleted_contacts_disappear(open_window, data):
    file = write(data / "a.csv", "Name\nAli\n")
    window = open_window()
    assert names(window) == ["Ali"]
    file.unlink()
    reload_until(window, lambda: names(window) == [])
    assert window.df.empty


def test_reload_error_stays_until_it_is_solved(open_window, data):
    file = write(data / "a.csv", "Name\nAli\nSara\n")
    window = open_window()
    write(file, "Nothing\n1\n")
    reload_until(window, lambda: window._reload_error)
    window.search_entry.setText("ali")
    assert names(window) == ["Ali"]  # the last good data
    assert window.status_label.text().startswith("Reload failed")
    assert window.sources[0].error  # for the list of sources
    write(file, "Name\nOmar\n")
    window.search_entry.clear()
    reload_until(window, lambda: names(window) == ["Omar"])
    assert "failed" not in window._status_text()


def test_reload_keeps_the_selection(open_window, data):
    write(data / "a.csv", "Name\nBob\nCarl\n")
    window = open_window()
    window.contact_list.select(1)
    write(data / "b.csv", "Name\nAdam\n")
    reload_until(window, lambda: names(window) == ["Adam", "Bob", "Carl"])
    assert window.contact_list.tree.currentItem().text(0) == "Carl"


def test_enter_opens_what_was_typed_in_a_large_directory(open_window, data, monkeypatch):
    write(data / "a.csv", "Name\nAli\nZed\n")
    window = open_window()
    monkeypatch.setattr(main_window, "LARGE_DIRECTORY", 1)
    opened = []
    monkeypatch.setattr(BusinessCardDialog, "exec", lambda card: opened.append(card.data["Name"]))
    window.search_entry.setText("zed")
    window.search_entry.returnPressed.emit()  # before the pause in typing
    assert opened == ["Zed"]


def test_impatient_clicks_do_not_shrink_the_window(open_window, data):
    from PyQt6.QtTest import QTest

    window = open_window()
    window.show()
    full = window.geometry()
    window.toggle_minimized()
    QTest.qWait(80)
    window.toggle_minimized()  # ignored: still moving
    wait_until(lambda: window.is_minimized)
    assert window.height() == 30
    window.toggle_minimized()
    wait_until(lambda: not window.is_minimized)
    assert window.geometry() == full


def test_blank_sources_setting_means_the_default(monkeypatch):
    monkeypatch.setenv("PHONE_DIRECTORY_SOURCES", f" {os.pathsep} ")
    assert config.source_locations() == [config.DATA_DIR]


def test_closing_during_a_long_load_does_not_crash(tmp_path):
    script = """
        import sys, time
        from PyQt6.QtCore import QTimer
        from phone_directory import app
        from phone_directory.ui import main_window, workers
        load = workers.load_all
        workers.load_all = lambda locations: (time.sleep(4), load(locations))[1]
        show = main_window.PhoneDirectoryApp.show
        main_window.PhoneDirectoryApp.show = lambda w: (show(w), QTimer.singleShot(100, w.close))
        sys.exit(app.main())
    """
    home = {name: str(tmp_path) for name in ("HOME", "LOCALAPPDATA", "XDG_STATE_HOME")}
    root = Path(phone_directory.__file__).parent.parent
    done = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script)],
        env={**os.environ, **home, "QT_QPA_PLATFORM": "offscreen"},
        cwd=root,
        timeout=30,
    )
    assert done.returncode == 0


def test_closing_while_a_file_is_checked_opens_no_dialog(open_window, data, tmp_path, monkeypatch):
    from PyQt6.QtTest import QTest

    window = open_window()
    shown = []
    monkeypatch.setattr(window.transfer, "confirm", lambda _p: shown.append(1) or False)
    window.transfer.import_paths([str(write(tmp_path / "a.csv", "Name\nAli\n"))])
    window.close()
    QTest.qWait(100)
    assert shown == [] and not window.isVisible()


# ------------------------------------------------------------------- dialogs
def test_long_list_of_sources_fits_on_the_screen(qapp):
    dialog = dialogs.sources_dialog([SourceInfo(Path(f"{i}.csv"), 5) for i in range(80)], None)
    assert dialog.height() < qapp.primaryScreen().availableGeometry().height()


def test_repeated_rows_are_not_called_known(tmp_path):
    path = write(tmp_path / "a.csv", "Name,Email\nAli,a@x.com\nAli,a@x.com\nSara,s@x.com\n")
    preview = inspect_files([path], normalize(pd.DataFrame({"Name": ["S"], "Email": ["s@x.com"]})))
    assert (preview.new, preview.known, preview.repeated) == (1, 1, 1)


def test_standard_buttons_are_arabic(qapp):
    from phone_directory.ui.widgets import apply_language

    i18n.set_language("ar")
    apply_language()
    box = QMessageBox(QMessageBox.Icon.Information, "", "", QMessageBox.StandardButton.Cancel)
    assert "ألغ" in box.buttons()[0].text()


# -------------------------------------------------------------------- sample
@pytest.fixture
def installed(tmp_path, monkeypatch, data):
    """A packaged program whose contacts folder holds the unedited sample."""
    bundle = tmp_path / "bundle"
    (bundle / "sample").mkdir(parents=True)
    for folder in (bundle / "sample", data):
        write(folder / "sample.csv", "Name\nSample Person\n")
    monkeypatch.setattr(config, "RESOURCE_ROOT", bundle)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    return data


def test_an_import_replaces_the_sample(open_window, installed, tmp_path, monkeypatch):
    window = open_window()
    monkeypatch.setattr(dialogs.ImportDialog, "exec", lambda _d: QDialog.DialogCode.Accepted)
    window.transfer.import_paths([str(write(tmp_path / "mine.csv", "Name\nAli\n"))])
    wait_until(lambda: names(window) == ["Ali"])
    assert not (installed / "sample.csv").exists()


def test_the_sample_can_be_removed_from_the_menu(open_window, installed):
    window = open_window()
    remove = "Remove the sample contacts"
    next(a for a in window._build_menu().actions() if a.text() == remove).trigger()
    wait_until(lambda: names(window) == [])
    assert remove not in [a.text() for a in window._build_menu().actions()]


def test_an_edited_sample_belongs_to_the_user(installed):
    write(installed / "sample.csv", "Name\nMine\n")
    assert data_folder.sample_files() == []
    assert data_folder.remove_sample()
    assert (installed / "sample.csv").exists()


def test_the_repository_sample_is_never_offered_for_removal():
    assert data_folder.sample_files() == []


# ---------------------------------------------------------------------- code
def test_core_does_not_import_qt():
    core = Path(phone_directory.__file__).parent / "core"
    assert [p.name for p in core.rglob("*.py") if "PyQt6" in p.read_text(encoding="utf-8")] == []
