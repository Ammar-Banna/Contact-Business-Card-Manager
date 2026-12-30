"""Reliability: retries, error handling, single instance and a 'worst day' stress run."""

import logging
import os
import shutil
import sys
import time

import pandas as pd
import pytest

pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtCore import QEventLoop, QTimer  # noqa: E402

from phone_directory import app as app_module  # noqa: E402
from phone_directory import config  # noqa: E402
from phone_directory.core.sources import LoadResult, SourceInfo  # noqa: E402
from phone_directory.ui import workers  # noqa: E402
from phone_directory.ui.workers import LoadingThread  # noqa: E402
from tests.test_ui import wait_for  # noqa: E402


def run_thread(thread):
    results = []
    thread.loading_complete.connect(results.append)
    thread.start()
    wait_for(thread)
    assert len(results) == 1
    return results[0]


@pytest.fixture
def fast_retries(monkeypatch):
    monkeypatch.setattr(LoadingThread, "RETRY_DELAY_SECONDS", 0)


def outcomes(monkeypatch, *results):
    """Make each attempt to load return the next result; the last one repeats."""
    calls = []

    def load(_locations):
        calls.append(1)
        return results[min(len(calls), len(results)) - 1]

    monkeypatch.setattr(workers, "load_all", load)
    return calls


GOOD = LoadResult(pd.DataFrame({"Name": ["A"]}), [SourceInfo(config.DATA_DIR, 1)])
BROKEN = LoadResult(pd.DataFrame({"Name": []}), [SourceInfo(config.DATA_DIR, error="broken")])
MISSING = LoadResult(pd.DataFrame({"Name": []}))  # Excel is replacing the only file


def test_transient_failure_is_retried_and_succeeds(qapp, monkeypatch, fast_retries):
    calls = outcomes(monkeypatch, BROKEN, MISSING, GOOD)
    assert run_thread(LoadingThread([config.DATA_DIR])) is GOOD
    assert len(calls) == 3


def test_persistent_failure_reports_after_all_retries(qapp, monkeypatch, fast_retries):
    calls = outcomes(monkeypatch, BROKEN)
    assert run_thread(LoadingThread([config.DATA_DIR])) is BROKEN
    assert len(calls) == LoadingThread.RETRIES + 1


def test_unexpected_exception_is_reported_not_raised(qapp, monkeypatch, fast_retries):
    monkeypatch.setattr(workers, "load_all", lambda _l: 1 / 0)
    result = run_thread(LoadingThread([config.DATA_DIR]))
    assert result.nothing_readable and "unexpected went wrong" in result.failed[0].error


def test_exception_hook_logs_and_does_not_abort(qapp, monkeypatch, caplog):
    shown = []
    monkeypatch.setattr(app_module, "_show_error_dialog", lambda: shown.append(1))
    with caplog.at_level(logging.CRITICAL):
        try:
            raise ValueError("boom in a slot")
        except ValueError:
            app_module.handle_exception(*sys.exc_info())
    assert "boom in a slot" in caplog.text
    assert shown == [1]


def test_exception_in_a_qt_slot_no_longer_kills_the_process(qapp, monkeypatch):
    """Without sys.excepthook PyQt6 calls abort() when a slot raises."""
    from PyQt6.QtCore import QObject, pyqtSignal

    seen = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: seen.append(args[1]))

    class Emitter(QObject):
        fired = pyqtSignal()

    emitter = Emitter()
    emitter.fired.connect(lambda: 1 / 0)
    emitter.fired.emit()
    assert isinstance(seen[0], ZeroDivisionError)


def test_rotating_log_file_is_created(tmp_path):
    target = tmp_path / "logs" / "app.log"
    app_module.configure_logging(target)
    logging.getLogger("phone_directory.test").info("hello log")
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert "hello log" in target.read_text(encoding="utf-8")
    app_module.configure_logging(tmp_path / "other.log")  # restore a clean handler set


def test_single_instance_lock(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "state_dir", lambda: tmp_path)
    first = app_module.acquire_instance_lock()
    assert first is not None
    assert app_module.acquire_instance_lock() is None  # a second copy is refused
    first.unlock()
    again = app_module.acquire_instance_lock()
    assert again is not None
    again.unlock()


# --------------------------------------------------------------- worst-day run
def replace_like_excel(source, target):
    """Replace *target* the way Excel saves. Windows refuses while a reader has the file
    open, and Excel simply retries, so the test writer does the same."""
    for _ in range(200):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.01)
    os.replace(source, target)


def test_worst_day_file_replaced_100_times_while_the_user_clicks(qapp, monkeypatch, tmp_path):
    """Rapid saves from another program + constant reloads + opening cards must not crash,
    deadlock or leak worker threads, and the list must end up showing the last save."""
    from phone_directory.ui.card_dialog import BusinessCardDialog
    from phone_directory.ui.main_window import PhoneDirectoryApp

    data = tmp_path / "data"
    data.mkdir()
    sheet = data / "people.xlsx"
    shutil.copy(config.DATA_DIR / "Phone directory.xlsx", sheet)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(BusinessCardDialog, "exec", lambda self: 0)
    monkeypatch.setattr(LoadingThread, "RETRY_DELAY_SECONDS", 0.01)

    window = PhoneDirectoryApp()
    wait_for(window.loading_thread)
    qapp.processEvents()
    base = pd.read_excel(sheet)

    for i in range(100):
        tmp = data / "~$tmp.xlsx.new"
        base.head(5 + i % 7).to_excel(tmp, index=False)
        replace_like_excel(tmp, sheet)
        window.load_directory()  # hammer reloads on top of the watcher's own
        qapp.processEvents()
        if i % 10 == 0 and window.contact_list.tree.topLevelItemCount():
            window.contact_list.open_first()
        if i % 25 == 0:
            window.search_entry.setText("a" if i % 50 == 0 else "")

    final = base.head(5 + 99 % 7)
    loop = QEventLoop()
    QTimer.singleShot(3000, loop.quit)
    loop.exec()
    wait_for(window.loading_thread)
    window.search_entry.setText("")
    qapp.processEvents()
    assert window.contact_list.tree.topLevelItemCount() == len(final)
    window.close()
    assert not window.loading_thread.isRunning()
