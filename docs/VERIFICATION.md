# Verification

How the app was checked, and the limits that were measured. Numbers come from one Linux
container (offscreen Qt) and will differ on other machines.

## Automated

```bash
ruff check . && ruff format --check .
QT_QPA_PLATFORM=offscreen pytest
```

293 tests: data layer, every source format, UI, security (written to fail before the fixes),
reliability and accessibility (WCAG contrast guards, accessible names).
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

## Refactoring proof

Splitting the card dialog into modules changed no behaviour: card images, window grabs, widget
geometry and printed/PDF output were identical pixel for pixel before and after.

## Not tested

- The Windows release build on a real Windows machine beyond CI tests.
- Printing on physical printers.
- Screen readers (names are set, but not heard with NVDA/VoiceOver).
