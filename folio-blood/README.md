# Folio · Blood edition

Open **Folio.html** in recent Microsoft Edge or Chrome. Everything is embedded, including fonts, the rendering engine and the Blood WebAssembly module. No server, installation or account is needed.

Use **Import PDF** or drop PDFs on the library. Choose Book or Module. Use the three-dot menu to rename, change category or remove an item. Removing a book preserves your activity history. New libraries are empty. Upgrading removes only the built-in books from older versions and their attached notes. Imported PDFs and activity history stay in place.

### Storage

Keep the file in a stable location and use one window and one browser profile. Imported copies, cover images, notes, resume positions and history use IndexedDB. Preferences use localStorage. Browser storage is separate from the HTML file. Clearing it, switching browsers, moving the app or using private browsing can make the library unavailable. Keep your originals backed up. This release does not migrate the Python application's SQLite database. Reimport your PDFs to start a new library.

### Reader keys

| Key | Action |
| --- | --- |
| Left / Right or K / J | Previous / next page |
| Ctrl+F or / | Find text in this PDF |
| Ctrl+C | Copy selected text |
| B | Save or edit the bookmark for this page |
| Ctrl+K or S | Switch PDF |
| F | Cycle column, full width and whole page |
| + / − or Ctrl+wheel | Zoom |
| Esc | Close a panel or go back to the library |

Tap the moon in the library or reader to switch to Night mode. White PDF pages turn black with softer light text, including when scrolling and turning pages. This filter also changes image colors. Tap the sun to restore original colors. Reading settings offer Paper, White, and Night, plus continuous and single-page layouts. Search requires embedded text. Scanned pages have no OCR, and password-protected documents are unsupported. Mixed-size pages in continuous mode use estimated heights until rendered.

The log records focused reading. A page counts once per PDF per local day after three active seconds. Activity pauses after two minutes without input, or when the window loses focus. Sixty seconds qualifies a day for a streak. Week starts on Monday.

### Source and rebuild

This is an independent browser implementation of [Folio](https://github.com/quieller/book_reader), with a layout inspired by [Streak](https://github.com/InlitX/streak). The Blood code in `core/reader.blood` handles collection ordering, filtering, progress, calendar aggregation, idle and dwell timing, page changes, zoom, sizing and bookmark positioning. The JavaScript host in `ui/` connects it to PDF.js, the DOM, and browser storage. Dependency notices are in `licenses/`.

Use Blood 0.0.28 with a WebAssembly-capable Clang and wasm-ld, plus Node.js and npm. If needed set BLOOD_CC and BLOOD_WASM_LD to the tool executables. From this folder in PowerShell run

```powershell
Set-Location core
blood check
blood lint
blood test --engine vm
blood build . --cdylib --target wasm32-unknown-unknown -o ../folio.wasm
Set-Location ..
node test.mjs
npm ci --ignore-scripts
node build.mjs
```

To regenerate the HTML from the included compiled module, only the last two commands are needed. Internet access is needed to download the npm build dependencies. Running the prebuilt file works offline.

### Android

Folio.apk is a debug-signed Android build for API 26 and later. Use a current Android System WebView. The Java host serves the embedded reader locally and handles system insets, Back and the PDF picker. No Internet or broad storage permission is requested. Library data is local to the app and is removed if you clear app data or uninstall. Keep the original PDFs.

To package the included Folio.html on Windows, run ./android/build.ps1 from this folder with PowerShell 7, Android SDK platform android-37.0, Build Tools 36.0.0, Android Studio JBR and a standard Android debug keystore. The script accepts -Sdk, -Java, -Key and -Destination paths. Updates require the same signing key. The signing key is not distributed.

### Windows x64

Run **Folio.exe** on Windows 10 or 11 with .NET Framework 4.8 and [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). The unsigned executable contains the offline reader and the WebView2 loader. Its library is stored in `%LOCALAPPDATA%\FolioBlood\Profile`. The Windows, browser and Android builds keep independent libraries.

In PowerShell 7, run `./windows/build.ps1` from this folder. The build uses the .NET Framework C# compiler and verifies the pinned WebView2 SDK package from NuGet. Pass `-Sdk` with an extracted SDK directory to build offline. Run `Folio.exe --self-test` to check the empty shelf and theme switch in a temporary profile. A successful test exits with code 0.

### Design

Folio uses a deep teal and amber palette, a serif shelf, a compact weekly summary and bottom navigation on small screens. The spring curves and page transitions adapt the timing of [Streak](https://github.com/InlitX/streak) to browser animations. The interface respects reduced motion settings.
