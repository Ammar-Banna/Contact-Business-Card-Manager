# Building the Windows downloads

On Windows, with Python 3.10+ and [Inno Setup](https://jrsoftware.org/isinfo.php) 6.4 or newer:

```powershell
pip install -r requirements.txt pyinstaller
./packaging/build.ps1
```

This creates in `dist/release/`:

- `Phone-Directory-x.y.z-Setup.exe`, from `packaging/installer.iss`;
- `Phone-Directory-x.y.z-portable.zip`, the same program plus `portable.txt`.

`pyinstaller phone_directory.spec` alone also works on Linux and macOS and produces
`dist/Phone Directory/`; there is no installer for those systems.

## Where contacts are kept

| Build | Contacts folder |
|---|---|
| From source | `data/` in the project |
| Installed | the user's `%LOCALAPPDATA%\phone-directory\data` |
| Portable (`portable.txt` beside the program) | `data/` beside the program |

The folder is created on first start from the bundled sample. **Never ship a `data` folder**, and
never list one in `installer.iss`: an update would replace the user's contacts.

## Licences

The source code is MIT, but a build contains PyQt6 (GPL v3), so the build as a whole is distributed
under the GPL v3. `packaging/licenses.py` puts the notice (`LICENSE.txt`) and the licence text of
every bundled package beside the program, and stops the build if one is missing. Keep the tag of
every published version: the notice points to it for the source code.

## Publishing a release

1. Set `__version__` in `phone_directory/__init__.py` and update `CHANGELOG.md`.
2. Push a matching tag, such as `v1.2.0`, or create it on GitHub under **Releases → Draft a new
   release → Choose a tag**, then **Publish**. The files are added about ten minutes later.

`.github/workflows/release.yml` builds both files and runs `packaging/test_installer.ps1`, which
installs, updates, runs and removes the real installer. It publishes the release only if all of
that passes. The same checks, without publishing, run on every push that changes the program.
