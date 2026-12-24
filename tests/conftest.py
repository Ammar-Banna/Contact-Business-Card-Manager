"""Shared fixtures. GUI tests run headless through Qt's offscreen platform."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def qapp():
    """A single QApplication for the whole test session."""
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from phone_directory.app import create_application

    return QApplication.instance() or create_application([])


@pytest.fixture(autouse=True)
def isolated_user(monkeypatch, tmp_path_factory):
    """English interface, and never touch the developer's own settings or log."""
    from phone_directory import config, i18n

    folder = tmp_path_factory.mktemp("state")
    monkeypatch.setattr(config, "state_dir", lambda: folder)
    i18n.set_language("en")
    yield
    if i18n.is_rtl():
        i18n.set_language("en")
        from PyQt6.QtWidgets import QApplication

        if QApplication.instance():
            from phone_directory.ui.widgets import apply_layout_direction

            apply_layout_direction()
