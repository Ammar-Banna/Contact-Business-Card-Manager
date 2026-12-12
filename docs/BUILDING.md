# Building a standalone executable

The repository includes a PyInstaller recipe: `UHB Phone Directory.spec`.

```bash
pip install -r requirements.txt pyinstaller
pyinstaller "UHB Phone Directory.spec"
```

The app is created in `dist/UHB Phone Directory/`. **Copy the `data` folder
next to the executable**:

```
dist/UHB Phone Directory/
├── UHB Phone Directory.exe
├── _internal/            # Python runtime, Qt and assets (bundled)
└── data/
    └── Phone directory.xlsx   ← users edit this file
```

The spreadsheet is deliberately **not** bundled inside the executable, so it
stays editable after distribution. `config.py` looks for `data/` next to the
executable when the app is frozen.

Build on the operating system you are targeting: a Windows `.exe` must be
built on Windows.
