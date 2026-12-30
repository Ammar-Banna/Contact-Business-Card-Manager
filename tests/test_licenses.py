"""The packaged program contains PyQt6, so it must carry the GPL notice and licence texts."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("PyQt6")

SCRIPT = Path(__file__).parent.parent / "packaging" / "licenses.py"
spec = importlib.util.spec_from_file_location("licenses", SCRIPT)
licenses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(licenses)


@pytest.fixture(autouse=True)
def without_pyinstaller(monkeypatch):
    """It is only installed where the program is built."""
    find = licenses.metadata.distribution
    monkeypatch.setattr(
        licenses.metadata, "distribution", lambda n: find("PyQt6" if n == "pyinstaller" else n)
    )


def test_notice_and_texts_are_written(tmp_path):
    modules = ["PyQt6.QtCore", "PyQt6/Qt6/lib/libQt6Core.so.6", "pandas._libs.lib", "json"]
    licenses.write_licenses(tmp_path, modules, "9.8.7")
    notice = (tmp_path / "LICENSE.txt").read_text(encoding="utf-8-sig")
    assert "GNU General" in notice and "tree/v9.8.7" in notice and "{" not in notice
    assert "pandas" in notice and "openpyxl" not in notice  # only what is bundled
    texts = tmp_path / "licenses"
    assert "TERMS AND CONDITIONS" in (texts / "PyQt6.txt").read_text(encoding="utf-8")
    assert "LESSER" in (texts / "PyQt6-Qt6.txt").read_text(encoding="utf-8")
    assert (texts / "Python.txt").stat().st_size > 1000
    assert (texts / "pandas.txt").exists() and (texts / "Tajawal font.txt").exists()


def test_a_missing_licence_stops_the_build(tmp_path, monkeypatch):
    monkeypatch.setattr(licenses, "_license_files", lambda _package: [])
    with pytest.raises(RuntimeError, match="No licence text"):
        licenses.write_licenses(tmp_path, ["PyQt6.QtCore"], "1.0")
