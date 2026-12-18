<div align="center">

<img src="assets/branding/logo.png" alt="Phone Directory logo" width="120">

# Phone Directory

**A fast desktop phone directory that turns every contact into a printable digital business card.**

[![CI](https://github.com/Ammar-Banna/Contact-Business-Card-Manager/actions/workflows/ci.yml/badge.svg)](https://github.com/Ammar-Banna/Contact-Business-Card-Manager/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

[English](README.md) · [العربية](README.ar.md)

</div>

---

## ✨ Overview

Phone Directory docks to the side of the screen and lets your team find any
colleague in a keystroke. Contacts come from plain files, **Excel, CSV, vCard or JSON**,
from one place or several, and are merged into a single list. Anyone can update the files and
the app **reloads automatically** when they are saved. Each contact
opens as a **business card** with your logo that can be printed, exported as PDF or PNG,
copied or shared.

<table>
  <tr>
    <td align="center" width="34%"><img src="docs/screenshots/main-window.png" alt="Main window" width="260"><br><sub><b>Main window</b>, docked to the side of the screen</sub><br><br><img src="docs/screenshots/empty-state.png" alt="No results" width="260"><br><sub><b>Friendly empty state</b></sub></td>
    <td align="center"><img src="docs/screenshots/business-card.png" alt="Business card" width="480"><br><sub><b>Business card</b></sub><br><br>
    <img src="docs/screenshots/card-actions.png" alt="Card actions" width="480"><br><sub><b>Print · Share · Export · Copy</b> menus</sub></td>
  </tr>
</table>

## 🚀 Features

| | Feature | Details |
|---|---|---|
| 🔎 | **Instant search** | Filter by name, extension or e-mail as you type, in Arabic or English |
| 📇 | **Digital business card** | Name, e-mail, mobile, extension and department, with your own logo |
| 💬 | **One-click contact** | Click the e-mail to write a message, or the mobile number to open a WhatsApp chat |
| 🖨️ | **Print** | On 9 × 5 cm card stock or on A4 paper, through the system print dialog |
| 📄 | **Export** | PDF (card or A4 size) or high-resolution PNG |
| 📋 | **Copy & share** | Copy the e-mail, the number or the whole card as an image |
| 📥 | **Many sources** | Excel, CSV, vCard (.vcf) and JSON, merged and de-duplicated; import with the **+** button or by dropping files on the window |
| 🔄 | **Live reload** | Edit a source file and the list updates within a second (or press <kbd>F5</kbd>) |
| 🛡️ | **Safe with hostile files** | Oversized, zip-bomb and XML-bomb files are rejected; contact text can never inject markup or e-mail headers |
| ♿ | **Accessible** | Keyboard focus outlines, screen-reader names, WCAG AA contrast, `PHONE_DIRECTORY_REDUCE_MOTION` |
| 🧯 | **Reliable** | Retries when a file is mid-save, keeps the last good data, rotating log file, one instance per user, handles 200,000+ contacts |
| 🧲 | **Side-docked window** | Always on top; collapses into a slim bar at the bottom of the screen |

## ⚡ Quick start

**Requirements:** Python 3.10 or newer.

```bash
git clone https://github.com/Ammar-Banna/Contact-Business-Card-Manager.git
cd Contact-Business-Card-Manager

python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

> 💡 To build a standalone Windows `.exe`, see [docs/BUILDING.md](docs/BUILDING.md).

## ⌨️ Keyboard shortcuts

| Shortcut | Action |
|---|---|
| <kbd>Ctrl</kbd> + <kbd>F</kbd> | Focus the search box |
| <kbd>Enter</kbd> (in search) | Open the first result |
| <kbd>Enter</kbd> (in list) | Open the selected contact |
| <kbd>Esc</kbd> | Clear the search / close the card |
| <kbd>F5</kbd> | Reload all sources |

## 📊 Managing contacts

Put contact files in the **`data/`** folder (or point the app elsewhere, see below).
Every supported file there is read and merged into one list:

| Format | Extensions | Notes |
|---|---|---|
| Excel | `.xlsx` `.xlsm` | First worksheet; read whole in one go so saving in Excel never collides with a reload |
| CSV | `.csv` `.tsv` | UTF-8, UTF-16 or Windows-1256; delimiter detected automatically |
| vCard | `.vcf` | Google, Outlook, iOS and Android exports (many contacts per file) |
| JSON | `.json` | A list of contacts, or `{"contacts": [...]}` |

Column names are matched flexibly (English or Arabic, `First name` + `Last name`, `Mobile`,
`E-mail`...). Only `Name` is required. If the same person appears in several files the first
source wins and blanks are filled from the others. Details: [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md).

**Import** a file with the **+** button or by dragging it onto the window; it is validated and
copied into `data/` without ever overwriting an existing file.

> The bundled workbook contains **sample data** for demonstration.

### Configuration

| Setting | Where | Default |
|---|---|---|
| Sources (files and/or folders) | `PHONE_DIRECTORY_SOURCES`, separated by `;` on Windows / `:` elsewhere | the `data/` folder |
| Single file (older setting) | `PHONE_DIRECTORY_FILE` | - |
| Largest file accepted | `PHONE_DIRECTORY_MAX_MB` | 50 |
| Verbose logging | `PHONE_DIRECTORY_DEBUG=1` (never logs names, numbers or e-mails) | off |
| Allow several windows | `PHONE_DIRECTORY_ALLOW_MULTIPLE=1` | one per user |
| Reduce animations | `PHONE_DIRECTORY_REDUCE_MOTION=1` | off |
| Logo (splash, header, card) | replace `assets/branding/logo.png` or set `PHONE_DIRECTORY_LOGO` | neutral phone-book logo |
| Landline prefix, colours, window width | `phone_directory/config.py` | `Ext. 1234` |

The log file is `%LOCALAPPDATA%\phone-directory\logs` on Windows,
`~/Library/Application Support/phone-directory/logs` on macOS and
`~/.local/state/phone-directory/logs` on Linux.

## 🗂️ Project structure

```
Contact-Business-Card-Manager/
├── main.py                     # Entry point
├── phone_directory/
│   ├── app.py                  # Application setup, logging, crash handling, single instance
│   ├── config.py               # Paths, colours, environment settings
│   ├── core/                   # No Qt in here
│   │   ├── directory.py        # Clean, merge, de-duplicate and search contacts
│   │   ├── importer.py         # Validate and copy imported files
│   │   ├── loader_thread.py    # Background loading with retries
│   │   └── sources/            # Excel, CSV, vCard and JSON readers
│   ├── ui/
│   │   ├── main_window.py      # Search window
│   │   ├── card_dialog.py      # Business card dialog
│   │   ├── card_output.py      # Print, PDF and image rendering
│   │   ├── widgets.py          # Shared widgets
│   │   └── styles.py           # Style sheets
│   └── utils/helpers.py
├── tests/                      # Unit, security, reliability and headless UI tests
├── assets/                     # Branding (logo, app icon), icons, font
├── data/                       # Your contact files
└── docs/                       # Architecture, data format, security, verification, build guide
```

How it fits together, with diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🧪 Development

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest
```

Every push runs lint and tests on Linux (Python 3.10, 3.12, 3.13), Windows and macOS, plus a
dependency vulnerability audit. Pushing a `v*` tag builds a Windows release.
See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [docs/VERIFICATION.md](docs/VERIFICATION.md) and [CHANGELOG.md](CHANGELOG.md).

## 🛠️ Built with

[Python](https://www.python.org/) · [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) ·
[pandas](https://pandas.pydata.org/) · [openpyxl](https://openpyxl.readthedocs.io/) · [defusedxml](https://github.com/tiran/defusedxml)

## 📄 License

Released under the [MIT License](LICENSE). The bundled [Tajawal](https://fonts.google.com/specimen/Tajawal)
font is licensed under the SIL Open Font License ([assets/fonts/OFL.txt](assets/fonts/OFL.txt)).
