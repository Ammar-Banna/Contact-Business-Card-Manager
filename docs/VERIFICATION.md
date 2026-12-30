# Verification

How the app was checked, and the limits that were measured. Numbers come from one Linux
container (offscreen Qt) and will differ on other machines.

## Automated

```bash
ruff check . && ruff format --check .
QT_QPA_PLATFORM=offscreen pytest
```

410 tests: data layer, every source format, UI, security (written to fail before the fixes),
reliability and accessibility (WCAG contrast guards, accessible names).
`tests/test_audit.py` holds one test for each fault found in the line-by-line review for 1.2.1.
CI runs them on Linux (3 Python versions), Windows and macOS, plus `pip-audit`.

## Load limits measured

| Scenario | Result |
|---|---|
| Startup, 1 file | about 0.6 s |
| Filter 50,000 contacts | about 30 ms per keystroke (200,000: about 105 ms, once after a typing pause) |
| Show full list, 50,000 / 200,000 | 55 ms / 67 ms (list is capped at 20,000 rows) |
| Load and merge Excel + CSV with 50% overlap, 75,000 rows | 2.8 s |
| Same, 300,000 rows | 11.2 s |
| Peak memory | 249 MB at 75,000 rows, 603 MB at 300,000 rows |
| File replaced 500 times while a card is opened every 5th time | no exception, no thread or memory growth (129 to 149 MB), final list correct |

Measured with 1.2.0. In 1.2.1 loading takes up to 10% longer (200,000 rows of CSV: 4.3 s instead of
3.9 s), a search 21 ms instead of 17 ms, and the sample data gives an identical list.

## Failure drills (1.2.0)

| Drill | Result |
|---|---|
| Process killed (SIGKILL) halfway through an import copy | partial file is never read; next import removes it |
| Disk full on the third of three files | the first two copies are removed, existing data untouched |
| Damaged and truncated workbooks imported | rejected with a plain explanation |
| Export, then load the export as the only source | identical contacts |
| New build unpacked over an old one with edited data (frozen Linux build) | user data kept |
| About 25% of one CPU core, 5,000 contacts | ready in 2.1 s; keystroke 43 ms median, 139 ms worst |

Search index, one core: 200,000 contacts built in 0.5 s, 20 to 40 ms per search, 89 ms with typo
matching. Import preview of 5,000 contacts 0.13 s, 200,000 contacts 5 s; Excel export 0.3 s and 9 s.

## Installer (GitHub Actions, Windows)

`packaging/test_installer.ps1` runs the real files before every release:

| Check | Expected |
|---|---|
| Install | Program Files, desktop and Start menu shortcuts, one entry in Windows settings |
| Update, twice | edited contacts and settings identical by hash, old program files gone |
| Contacts beside the program | moved to AppData on first start, original kept |
| Setup while the program runs | refuses, program undisturbed |
| Standard user without administrator rights | cannot write to Program Files, program works |
| Remove silently, or answer *Keep* | contacts identical by hash |
| Remove and answer *Delete* | contacts folder gone |
| Portable zip, and unpacking over it | contacts stay beside the program |

## Refactoring proof

Splitting the card dialog into modules changed no behaviour: card images, window grabs, widget
geometry and printed/PDF output were identical pixel for pixel before and after.

## Not tested

- The installer on a personal computer. It was only run on GitHub's Windows Server machines, so
  the SmartScreen warning, antivirus programs, the administrator prompt with a second person's
  password, and Windows 10/11 Home were not seen.
- Updating from an earlier published version: none exists. The update test uses the same program
  labelled 1.1.0.
- Printing on physical printers.
- Screen readers (names are set, but not heard with NVDA/VoiceOver).
