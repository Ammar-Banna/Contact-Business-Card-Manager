# PyInstaller build recipe.  Build with:  pyinstaller phone_directory.spec
# The result is dist/Phone Directory/. The app creates the user's contacts folder on first
# start, from the bundled sample (see docs/BUILDING.md).

import sys
from pathlib import Path

sys.path[:0] = [SPECPATH, str(Path(SPECPATH, "packaging"))]
from licenses import write_licenses  # noqa: E402

from phone_directory import __version__  # noqa: E402

a = Analysis(
    ["main.py"],
    datas=[("assets", "assets"), ("data", "sample")],
    excludes=["tkinter", "matplotlib", "PyQt6.QtWebEngineCore", "PyQt6.QtQml"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Phone Directory",
    icon="assets/branding/icon.ico",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Phone Directory")
bundled = [name for name, *_ in (*a.pure, *a.binaries)]
write_licenses(Path(coll.name), bundled, __version__)
