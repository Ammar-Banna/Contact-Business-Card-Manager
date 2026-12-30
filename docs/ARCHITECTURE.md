# Architecture

Phone Directory is a small PyQt6 desktop app. The code is split so that
**data logic has no Qt dependency** and the **UI layer only displays data**.

## Module map

```
phone_directory/
├── app.py               # QApplication, logging, crash hook, single-instance lock
├── config.py            # paths, colours, environment settings
├── i18n.py              # tr(), plural forms and the Arabic text (no Qt)
├── settings.py          # settings.json in the per-user folder
├── core/                # no Qt
│   ├── text.py          # clean and compare text: names, e-mails, phone numbers
│   ├── columns.py       # recognise columns by their English or Arabic headers
│   ├── directory.py     # validate, merge, de-duplicate
│   ├── search.py        # spelling-tolerant search over a prebuilt index
│   ├── importer.py      # inspect files, then copy all or nothing
│   ├── exporter.py      # write the merged list to xlsx/csv
│   ├── files.py         # atomic writes: temp file, fsync, rename
│   ├── data_folder.py   # first start of a packaged build; removing the sample
│   └── sources/         # one reader per format + discovery and limits
├── ui/
│   ├── main_window.py   # connects the parts: loading, search, footer, menu, minimize
│   ├── title_bar.py     # title and window buttons
│   ├── contact_list.py  # the list, and the message shown when it is empty
│   ├── source_watcher.py # notices changed files
│   ├── workers.py       # QThreads: LoadingThread (with retries), TaskThread
│   ├── card_dialog.py   # business card layout and actions
│   ├── card_output.py   # render to image, print, PDF
│   ├── transfer.py      # ContactTransfer: import, undo, export on a TaskThread
│   ├── dialogs.py       # import preview, sources, shortcuts, about
│   ├── widgets.py       # SlideMenu, ImageWidget, ClickableLabel, helpers
│   └── styles.py        # style sheets
```

Rule: `core/` never imports Qt, so it can be tested and reused without a display. A test checks it.

## Startup and data flow

```mermaid
sequenceDiagram
    participant App as app.py
    participant Win as MainWindow
    participant Thread as LoadingThread
    participant Src as core/sources
    participant Dir as core/directory.py

    App->>App: logging, crash hook, single-instance lock
    App->>Win: PhoneDirectoryApp()
    Win->>Thread: start(locations)
    Thread->>Src: load_all(locations)
    Src->>Dir: normalize each file
    Dir->>Dir: merge_contacts (de-duplicate, sort)
    Thread-->>Win: loading_complete(LoadResult)
    Win->>Win: fill list, update status
```

## Live reload

A `QFileSystemWatcher` watches every source file and the data folder. Excel saves by *replacing*
the file, so paths are re-added after each change. Changes are debounced (800 ms). A file caught
mid-save is retried twice. If everything fails the last good data stays on screen and the footer
shows the error until a load succeeds.

Loading never raises: `LoadResult.sources` holds the error of each file. The window opens even if
nothing could be read, so that importing and the menu are always within reach. Closing waits for
running threads, and results that arrive afterwards are ignored.

```mermaid
flowchart LR
    A[File saved or added] --> B[fileChanged / directoryChanged]
    B --> C[re-watch paths]
    C --> D[debounce 800 ms]
    D --> E[LoadingThread, retries]
    E -->|ok| F[refresh list]
    E -->|error| G[keep old data, show error]
```

## Reading a file

A reader only turns a file into rows. `table_from_rows` keeps the recognised columns and never
stores the others, because a file of a few kilobytes can claim millions of them. Skipped lines and
unused columns are returned with the contacts (`RawTable`), so the import preview and the real load
use the same single pass.

## Languages

English is the source text: `tr("Imported {contacts}", contacts=...)`. The Arabic is in one
dictionary, `ARABIC`, and a test fails if a text is missing or unused. File names and other
inserted text are wrapped in Unicode isolates so they cannot reorder the Arabic around them.

Changing the language rebuilds the main window and reloads the sources, because error messages are
stored as text. The business card keeps its left-to-right layout in both languages.

## Why there is no database

The app never edits contacts: the files are the only source of truth, and editing them in Excel is
the point. A database would add a second copy to keep in sync, schema migrations and backups, while
search already takes milliseconds. Reconsider if contacts ever become editable inside the app.

## Scale

Search runs 150 ms after the last keystroke, and the list shows at most 20,000 rows with a
"type to narrow" note. Measured limits are in [VERIFICATION.md](VERIFICATION.md).

## Business card layout

All card geometry is a multiple of one unit, `P = 14 px`, defined in
`widgets.py`. The card is `36P × 20P`, the same 9:5 ratio as a printed
90 × 50 mm card, so the on-screen card maps 1:1 onto the printed one.

The four action menus (`SlideMenu`) are created *before* the card, so they sit
behind it. When closed, only the bottom toggle button shows below the card;
clicking it animates the panel down to reveal the options.

## Rendering for print and export

`BusinessCardDialog.card_image(scale)` renders the card into a pixmap with a
device-pixel-ratio of `scale` (the drop shadow is switched off while
rendering). Logos and icons use `ImageWidget`, which scales from the original
image on every paint, so they stay sharp at any resolution. PDF export and
printing both go through `QPrinter`, so a PDF looks exactly like a print.

| Output | Page | Card placement |
|---|---|---|
| Print / PDF **Card** | 90 × 50 mm | fills the page |
| Print / PDF **A4** | 210 × 297 mm | 90 × 50 mm, 10 mm from top-left |
| **Image** / Copy / Share | — | PNG at 3× screen resolution |
