# Contributing

Thanks for helping improve **UHB Phone Directory**!

## Development setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

## Before opening a pull request

```bash
ruff check .          # lint
ruff format .         # format
pytest                # tests (UI tests run headless)
```

On Linux without a display, run the tests with `QT_QPA_PLATFORM=offscreen`
(CI does this automatically).

## Guidelines

- Keep spreadsheet logic in `phone_directory/core/directory.py`: it has no Qt
  dependency and is easy to test.
- Put colours and paths in `phone_directory/config.py`, not inline.
- Add a test for every bug fix.
- Record user-visible changes in `CHANGELOG.md`.
