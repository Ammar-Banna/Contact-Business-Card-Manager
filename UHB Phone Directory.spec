# PyInstaller build recipe.  Build with:  pyinstaller "UHB Phone Directory.spec"
# The result is dist/UHB Phone Directory/. Copy the `data` folder next to the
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
    name="UHB Phone Directory",
    icon="assets/icons/icon.ico",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="UHB Phone Directory")
