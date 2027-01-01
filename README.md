# Folio

## Blood edition · 1.2

Read PDFs offline, resume from the last page, bookmark passages and track reading time. Choose a build below. Each device keeps its own library. New shelves start empty. Select the moon in the library or reader for black PDF pages and softer text.

| Platform | Download | Requirements |
| --- | --- | --- |
| Windows PC | [Folio.exe](https://github.com/quieller/book_reader/raw/refs/heads/main/folio-blood/downloads/Folio.exe) | Windows 10 or 11 x64 with WebView2. Unsigned portable build. |
| Android | [Folio.apk](https://github.com/quieller/book_reader/raw/refs/heads/main/folio-blood/downloads/Folio.apk) | Android 8+ with a current System WebView. Debug-signed build. |
| Browser | [Folio.html](https://github.com/quieller/book_reader/raw/refs/heads/main/folio-blood/Folio.html) | Save locally and open with Edge or Chrome. |

[Source and build instructions](folio-blood/README.md) · [SHA-256 checksums](folio-blood/SHA256SUMS.txt)

![Folio reading in Night mode](folio-blood/preview.png)

## Original Windows edition

A lightweight native Windows desktop PDF reader for books and lecture modules, built with Python, PySide6 (`PySide6-Essentials`), PyMuPDF, and SQLite.

## Features
- **Library / Shelf**: Page 1 cover thumbnails cached on import, `Continue Reading` strip, `All` / `Books` / `Modules` tabs, title filter, sort options, and drag-and-drop PDF import into managed `data/uploads/` storage.
- **Honest Reading Log**: Custom `QPainter` GitHub-style activity heatmap with `12w` / `26w` / `1y` ranges, `Minutes` / `Pages` metrics, 120s idle cutoff, 3s page-dwell deduplication, `>= 60s` active-day threshold, and preserved history when deleting PDFs.
- **Reader View**: Exact `scroll_ratio` resume across zoom/fit/HiDPI changes, `Continuous Scroll` / `Single Page` modes, `Paper` / `White` / `Night` themes (with optional page inversion), bookmarks with notes, outline/bookmarks/thumbnails drawer, Quick Switcher, in-document search (`Ctrl+F` or `/`), and text selection/copy (`Ctrl+C`).
- **Dark Mode**: Warm editorial dark theme toggle in the library header (persisted in SQLite).

## Setup & Run (from source)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Build Windows Executable
```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean book_reader.spec
# Output: dist\Folio\Folio.exe
```

## Optional Local Fonts
Drop `Newsreader` and/or `DM Sans` `.ttf`/`.otf` files into `assets/fonts/`. When empty, Folio falls back to `Georgia` and `Segoe UI`.
