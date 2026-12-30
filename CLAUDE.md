# Project notes

PyQt6 desktop phone directory. Read-only viewer: contact files are the source of truth.

- Check: `ruff check . && ruff format --check . && QT_QPA_PLATFORM=offscreen pytest`
- `phone_directory/core/` must not import Qt widgets; UI goes in `phone_directory/ui/`.
- Design decisions: `docs/ARCHITECTURE.md`. Record user-visible changes in `CHANGELOG.md`.

## Lessons (add one line whenever a mistake repeats)

- Contact data is untrusted: every label that shows it needs `PlainText`, tooltips `plain_tooltip`.
- Never log names, numbers, e-mails or parser messages (they can quote file contents).
- Wrapped `QLabel`s break size hints; check new dialogs with a screenshot, not only tests.
- User-visible text goes through `tr()` with its Arabic in `i18n.py`; check new screens in both.
- List columns clip silently: re-check widths after any font change.
- On Windows an open file cannot be replaced: read files whole and close them at once.
- `packaging/test_installer.ps1` tests the real installer in CI; extend it with `installer.iss`.
- Results of threads and timers can arrive after the window closed: check `_closed` first.
- Release builds must not contain a `data` folder; it would overwrite the user's contacts.
