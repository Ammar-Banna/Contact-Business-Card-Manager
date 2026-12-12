# PyInstaller build recipe.  Build with:  pyinstaller phone_directory.spec
# The result is dist/Phone Directory/. Copy the `data` folder next to the
# executable so users can keep editing the spreadsheet (see docs/BUILDING.md).

a = Analysis(
    ["main.py"],
    datas=[("assets", "assets")],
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
