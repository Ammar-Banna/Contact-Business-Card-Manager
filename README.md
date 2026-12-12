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
colleague in a keystroke. The directory is a plain **Excel workbook**: anyone can
update it, and the app **reloads automatically** when it is saved. Each contact
opens as a **business card** with your logo that can be printed, exported as PDF or PNG,
copied or shared.

<table>
  <tr>
    <td align="center" width="34%"><img src="docs/screenshots/main-window.png" alt="Main window" width="260"><br><sub><b>Main window</b>, docked to the side of the screen</sub></td>
    <td align="center"><img src="docs/screenshots/business-card.png" alt="Business card" width="480"><br><sub><b>Business card</b></sub><br><br>
    <img src="docs/screenshots/card-actions.png" alt="Card actions" width="480"><br><sub><b>Print · Share · Export · Copy</b> menus</sub></td>
  </tr>
</table>

## 🚀 Features

| | Feature | Details |
|---|---|---|
| 🔎 | **Instant search** | Filter by name or extension as you type, in Arabic or English |
| 📇 | **Digital business card** | Name, e-mail, mobile, extension and department, with your own logo |
| 💬 | **One-click contact** | Click the e-mail to write a message, or the mobile number to open a WhatsApp chat |
| 🖨️ | **Print** | On 9 × 5 cm card stock or on A4 paper, through the system print dialog |
| 📄 | **Export** | PDF (card or A4 size) or high-resolution PNG |
| 📋 | **Copy & share** | Copy the e-mail, the number or the whole card as an image |
| 🔄 | **Live reload** | Edit the Excel file and the list updates within a second (or press <kbd>F5</kbd>) |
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
| <kbd>F5</kbd> | Reload the spreadsheet |

## 📊 Managing contacts

All contacts live in **`data/Phone directory.xlsx`**:

| Name | Number | Email | Phone | Department |
|---|---|---|---|---|
| Aaron James Smith | 8569 | aaron.smith@company.com | +966 54 918 2736 | IT |

`Name`, `Number` and `Email` are required, while `Phone` and `Department` are
optional. Full rules are in [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md).

> The bundled workbook contains **sample data** for demonstration.

### Configuration

| Setting | Where | Default |
|---|---|---|
| Spreadsheet location | `PHONE_DIRECTORY_FILE` environment variable | `data/Phone directory.xlsx` |
| Verbose logging | `PHONE_DIRECTORY_DEBUG=1` | off |
| Logo (splash, header, card) | replace `assets/branding/logo.png` or set `PHONE_DIRECTORY_LOGO` | neutral phone-book logo |
| Landline prefix, colours, window width | `phone_directory/config.py` | `Ext. 1234` |

## 🗂️ Project structure

```
Contact-Business-Card-Manager/
├── main.py                     # Entry point
├── phone_directory/
│   ├── app.py                  # Application setup
│   ├── config.py               # Paths, colours, constants
│   ├── core/
│   │   ├── directory.py        # Load, clean and search contacts (no Qt)
│   │   └── loader_thread.py    # Background loading
│   ├── ui/
│   │   ├── main_window.py      # Search window
│   │   ├── card_dialog.py      # Business card + print/export
│   │   └── styles.py           # Style sheets
│   └── utils/helpers.py
├── tests/                      # Unit and headless UI tests
├── assets/                     # Branding (logo, app icon), icons, font
├── data/                       # The editable Excel database
└── docs/                       # Architecture, data format, build guide
```

How it fits together, with diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🧪 Development

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
pytest
```

Every push runs lint and tests on Python 3.10, 3.12 and 3.13 through GitHub Actions.
See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## 🛠️ Built with

[Python](https://www.python.org/) · [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) ·
[pandas](https://pandas.pydata.org/) · [openpyxl](https://openpyxl.readthedocs.io/)

## 📄 License

Released under the [MIT License](LICENSE).
