# Building a standalone executable

The repository includes a PyInstaller recipe: `phone_directory.spec`.

```bash
pip install -r requirements.txt pyinstaller
pyinstaller phone_directory.spec
```

The app is created in `dist/Phone Directory/`. **Copy the `data` folder
next to the executable**:

```
dist/Phone Directory/
├── Phone Directory.exe
├── _internal/            # Python runtime, Qt and assets (bundled)
└── data/
    └── Phone directory.xlsx   ← users edit this file (CSV, vCard and JSON files work too)
```

The spreadsheet is deliberately **not** bundled inside the executable, so it
stays editable after distribution. `config.py` looks for `data/` next to the
executable when the app is frozen.

Build on the operating system you are targeting: a Windows `.exe` must be
built on Windows.

## Automatic releases

Pushing a tag such as `v1.2.0` runs `.github/workflows/release.yml`: it runs the tests, builds the
Windows app with PyInstaller, zips it together with the `data` folder and attaches the zip to a
GitHub release.
