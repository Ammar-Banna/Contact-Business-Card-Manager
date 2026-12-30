# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.2.1] - 2026-12-30

### Added
- The sample contacts can be removed: while importing your first file, or from the **⋯** menu.
- **⋯ → Country code for WhatsApp**, asked once when a number is written without it (`05...`).
- Search also looks at the department, and finds a phone number with or without its country code.
- The import preview lists columns that are not used and counts repeated rows separately.
- Licence notice in the Windows downloads and under **⋯ → About**: they contain PyQt6 and are
  distributed under the GNU GPL v3. The source code stays under the MIT License.
- Many more column names, in Arabic (with any spelling) and from Outlook.

### Fixed
- Different people sharing one e-mail address, such as `info@`, were merged into one.
- CSV files with a delimiter at the end of every row had their columns shifted.
- A CSV file with a quote that is never closed was cut short without a word; it is now rejected.
- vCard: long Arabic names were cut, and iPhone files gave the office number instead of the mobile.
- Outlook: the office phone was used even when there was a mobile number.
- An empty contacts folder, or files that could not be read, left the program stuck on the loading
  screen; it now opens and explains what to do. Contacts of deleted files leave the list.
- Closing the program while it was loading crashed it.
- Clicking minimize twice quickly left the window small.
- <kbd>Enter</kbd> right after typing opened the wrong contact in very large directories.
- A failed reload is reported until it is solved, and a reload keeps the selected contact.
- A long list of sources was taller than the screen, and a shortened e-mail address could not be
  read in full.
- A file that is not permitted to be opened was described as damaged.
- Standard buttons such as *Cancel* are Arabic in the Arabic interface.

### Security
- Small files built to use gigabytes of memory are read safely: only the columns that are needed
  are kept.
- More invisible direction characters are removed. One odd character made Excel export fail.
- Reader errors, which can quote contact data, no longer reach the debug log.

### Changed
- Code reorganised into smaller modules; see `docs/ARCHITECTURE.md`.

## [1.2.0] - 2026-12-24

### Added
- Windows installer (`Setup.exe`) with shortcuts and removal from Windows settings, beside a
  portable zip. Removing the program asks before deleting contacts.
- **⋯ → Open the contacts folder**.
- Arabic interface, right-to-left, switchable from the **⋯** menu without a restart.
- Import preview with new/known counts and the rows to check, all-or-nothing copying, and
  *Undo last import*.
- Export of the whole directory to Excel or CSV.
- Search that tolerates Arabic spelling variants, accents, word order and typos.
- **⋯** menu: sources and their errors, error log folder, shortcuts (<kbd>F1</kbd>), version.
- **Multiple sources**: Excel, CSV, vCard and JSON, merged and de-duplicated; import with the
  **+** button or drag and drop; `PHONE_DIRECTORY_SOURCES`, `PHONE_DIRECTORY_MAX_MB`.
- Protection against hostile files (XML/zip bombs, size and row limits) and hostile text
  (rich-text and mail-header injection, bidi characters, predictable temp files).
- Reliability: retries while a file is mid-save, rotating log file, crash handler,
  single instance per user, loading continues when one source fails.
- Accessibility: focus outlines, accessible names, WCAG AA contrast, empty-state page,
  `PHONE_DIRECTORY_REDUCE_MOTION`.
- Search debounce and a 20,000-row list cap; tested up to 300,000 contacts.
- CI on Windows and macOS, dependency audit, Dependabot, tag-triggered Windows release build.
- `SECURITY.md`, `docs/VERIFICATION.md`.

### Fixed
- Unpacking a new release over an old one replaced the user's contact file.
- Some four-digit extensions were cut off in the list.
- Importing froze the window, and importing with `PHONE_DIRECTORY_SOURCES` set could copy files
  to a folder that is not read.
- Broken CSV lines were skipped without telling anyone.

### Changed
- The installed version keeps contacts in the user's AppData; ones found beside the program are
  moved there on first start.
- Removed the large logo and title banner from the main window; the list starts higher.
- Error messages no longer show technical details.
- The app font is now **Tajawal** (SIL OFL, regular and bold), replacing a font with an unclear licence.
- Only `Name` is required now; column names are matched by alias (English/Arabic).
- `card_dialog.py` split into `widgets.py`, `card_output.py` and the dialog (no behaviour change).
- Logo reduced from several MB to 70 KB.

## [1.1.0] - 2026-12-12

### Fixed
- **Wrong card for shared extensions**: clicking a contact whose extension is shared
  with someone else opened the *first* person with that extension. Each row now
  remembers its own record.
- Empty spreadsheet cells crashed the business card (`NaN` passed to `QLabel.setText`);
  they are now shown as `N/A`.
- Numeric columns containing blanks displayed extensions as `1234.0`.
- Assets and data were loaded with paths relative to the *current* directory, so the
  app failed when started from anywhere but the project folder.
- Missing images were never detected (`QPixmap` does not raise); they now fall back
  gracefully and are logged.
- Long names and e-mail addresses overlapped the logo; text now shrinks to fit and
  is elided as a last resort.
- Exported and printed cards were blurry; they are now rendered at high resolution.
- The **A4 PDF export** placed the card flush against the page corner; it now uses
  the same 1 cm margin as printing.
- **WhatsApp** opened the desktop app without the contact's chat; it now opens the
  chat directly (`whatsapp://`, falling back to `wa.me`).
- **Print** sent the job straight to the default printer; a print dialog is now shown.
- `QApplication.processEvents()` was called from the worker thread (not thread-safe).
- The minimized bar ignored the taskbar position and used a width (350 px) different
  from the window (370 px).
- `search_icon.png` was actually a WebP file; converted to a real PNG.

### Added
- **Live reload**: the directory reloads automatically when the Excel file is saved
  (or on <kbd>F5</kbd>). A broken save keeps the last good data and reports the error.
- Keyboard shortcuts: <kbd>Ctrl</kbd>+<kbd>F</kbd> focus search, <kbd>Enter</kbd> open
  card, <kbd>Esc</kbd> clear search / close card.
- `PHONE_DIRECTORY_FILE` environment variable to point at another workbook, and
  `PHONE_DIRECTORY_DEBUG=1` for verbose logs.
- Test suite (data layer + headless UI tests) and GitHub Actions CI.
- PyInstaller spec (`phone_directory.spec`) for building a Windows executable.
- Documentation: architecture, data format, building, contributing.

### Changed
- **Rebranded as a generic, reusable "Phone Directory"**: all organisation-specific
  names, logos and texts were removed. A neutral logo ships in `assets/branding/`
  and can be replaced (or set with `PHONE_DIRECTORY_LOGO`).
- The landline prefix is now optional (`LANDLINE_PREFIX`); without it the card
  shows `Ext. 1234`. The footer shows the number of contacts.
- Licensed under the MIT License.
- The sample workbook was rebuilt from its data alone: hidden hyperlinks and file
  metadata were removed, and it now has a styled, filterable header row.
- Package renamed from `src` to `phone_directory`; data logic moved into a Qt-free
  `core/directory.py` module.
- Colours, paths and constants centralised in `config.py`; style sheets in `ui/styles.py`.
- PDF export now uses Qt's own PDF writer; the `reportlab` dependency was removed.

### Removed
- Committed `__pycache__` files and the Windows `desktop.ini`.

## [1.0.0]

- Initial release.
