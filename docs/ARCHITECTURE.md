# Architecture

UHB Phone Directory is a small PyQt6 desktop app. The code is split so that
**data logic has no Qt dependency** and the **UI layer only displays data**.

## Module map

```
phone_directory/
├── __init__.py          # version and app name
├── __main__.py          # python -m phone_directory
├── app.py               # QApplication setup: logging, style, font, main()
├── config.py            # paths, brand colours, constants
├── core/
│   ├── directory.py     # load, clean, validate and search the spreadsheet (no Qt)
│   └── loader_thread.py # QThread that runs directory.load_directory()
├── ui/
│   ├── main_window.py   # splash screen, search box, results list, minimize bar
│   ├── card_dialog.py   # business card, slide-out menus, print/export/share
│   └── styles.py        # Qt style sheets for the main window
└── utils/
    └── helpers.py       # small pure helpers
```

## Startup and data flow

```mermaid
sequenceDiagram
    participant Main as main.py
    participant App as app.py
    participant Win as MainWindow
    participant Thread as LoadingThread
    participant Dir as core/directory.py

    Main->>App: main()
    App->>App: create QApplication, load font, set style
    App->>Win: PhoneDirectoryApp()
    Win->>Win: show splash screen
    Win->>Thread: start()
    Thread->>Dir: load_directory(DATA_FILE)
    Dir-->>Thread: cleaned DataFrame / DirectoryError
    Thread-->>Win: loading_complete(df) / error_occurred(msg)
    Win->>Win: build main UI, fill results list
```

## Live reload

A `QFileSystemWatcher` watches the workbook. Excel saves by *replacing* the
file, which removes it from the watcher, so the path is re-added after each
change. Changes are debounced (800 ms) and loaded on the same background
thread. If a reload fails, the last good data stays on screen and the footer
shows the error.

```mermaid
flowchart LR
    A[Excel file saved] --> B[fileChanged]
    B --> C[re-watch path]
    C --> D[debounce 800 ms]
    D --> E[LoadingThread]
    E -->|ok| F[refresh list<br/>'Reloaded N contacts']
    E -->|error| G[keep old data<br/>'Reload failed: ...']
```

## Business card layout

All card geometry is a multiple of one unit, `P = 14 px`, defined in
`card_dialog.py`. The card is `36P × 20P`, the same 9:5 ratio as a printed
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
