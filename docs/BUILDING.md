# Building a standalone executable

The repository includes a PyInstaller recipe: `phone_directory.spec`.

```bash
pip install -r requirements.txt pyinstaller
pyinstaller phone_directory.spec
```

The app is created in `dist/Phone Directory/`. On its first start it creates an editable `data`
folder next to the executable, filled with the bundled sample:

```
Phone Directory/
├── Phone Directory.exe
├── _internal/            # Python runtime, Qt, assets and the sample (bundled)
└── data/                 # created on first start; users keep their files here
```

**Do not ship a `data` folder.** Because the download has none, unpacking a new version over an old
one updates the program and leaves the user's contacts alone. Unpack it somewhere the user can
write to (not `Program Files`).

Build on the operating system you are targeting: a Windows `.exe` must be
built on Windows.

## Automatic releases

Pushing a tag such as `v1.2.0` runs `.github/workflows/release.yml`: it runs the tests, builds the
Windows app with PyInstaller, zips it and attaches the zip to a
GitHub release.
