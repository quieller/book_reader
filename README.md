# Folio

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
