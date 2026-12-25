# Folio Android — Handoff Notes

## Project Location & Toolchain
- Android project root: `android/` (inside `C:\Users\Ezecquiel\OneDrive\Desktop\TEMPORARY\book_reader\android`)
- Installed tools detected:
  - Android Studio: `C:\Program Files\Android\Android Studio` (`AI-262.10968.63.2623.17261753`)
  - JBR (Java 25): `C:\Program Files\Android\Android Studio\jbr` (OpenJDK `25.0.4.1`)
  - Android SDK: `C:\Users\Ezecquiel\AppData\Local\Android\Sdk`
  - SDK platform installed: `android-37.0`
  - Build tools installed: `36.0.0`
  - ADB: `C:\Users\Ezecquiel\AppData\Local\Android\Sdk\platform-tools\adb.exe`
- Gradle config (copied from Android Studio's official `empty-activity-compose/gradle/9.0` template):
  - Gradle wrapper: `9.1.0` (supports Java 25)
  - AGP: `9.0.1` (built-in Kotlin; no `org.jetbrains.kotlin.android` plugin)
  - Kotlin / Compose Compiler: `2.3.20`
  - Compose BOM: `2026.03.01`, `compileSdk = 37`, `targetSdk = 37`, `minSdk = 24`
  - `local.properties` points `sdk.dir` to `C:\Users\Ezecquiel\AppData\Local\Android\Sdk`

## Implemented Files
- `gradle/libs.versions.toml`, `settings.gradle.kts`, `build.gradle.kts`, `gradle.properties`, `app/build.gradle.kts`
- `app/src/main/AndroidManifest.xml` (LAUNCHER + `ACTION_VIEW` for `application/pdf`)
- `app/src/main/res/` (adaptive launcher icon, dark window background, strings, themes)
- `data/FolioDatabase.kt` (SQLite schema matching desktop: `documents`, `bookmarks`, `reading_sessions`, `read_pages`, `settings`, streaks, `ON DELETE SET NULL` + snapshots, `java.util.Calendar` for API 24 compatibility)
- `pdf/PdfEngine.kt` (`%PDF-` validation, managed copy to `filesDir/uploads/`, Page 1 cover PNG to `filesDir/thumbs/`, `PdfSession` wrapping `android.graphics.pdf.PdfRenderer` with mutex + bounded `LruCache`)
- `data/ActivityTracker.kt` (120s idle cutoff, 3s dwell unique-page dedupe, 20s + lifecycle flushes, midnight rollover)
- `ui/theme/FolioTheme.kt` (Light Paper & Warm Dark palettes, terracotta 5-step heatmap ramps, reader palettes)
- `ui/components/FolioIcons.kt` (minimal inline `Canvas` vector icons)
- `ui/components/ReadingLogSection.kt` (custom Compose `Canvas` heatmap, `12w`/`26w`/`1y`, `Min`/`Pages`, tap-to-pin day strip, `Less -> More` legend)
- `ui/LibraryScreen.kt` (Continue Reading strip, `All`/`Books`/`Modules` tabs, filter, sort, cover grid, overflow actions, inline import prompt, dark mode Sun/Moon toggle, Reset Reading Log)
- `ui/ReaderScreen.kt` (exact `scroll_ratio` restore, 300ms debounced save + dispose save, Continuous/Single Page modes, pinch-to-zoom, Paper/White/Night + warm color-matrix page invert, bookmark ribbon + note, page jump + scrubber, Left Drawer, Right Quick Switcher)
- `MainActivity.kt` (lifecycle hooks, `ACTION_OPEN_DOCUMENT` picker, `ACTION_VIEW` handler, edge-to-edge system bars, dark mode default `"dark"`)

## Next Command to Run (Build APK)
```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
Set-Location "C:\Users\Ezecquiel\OneDrive\Desktop\TEMPORARY\book_reader\android"
.\gradlew.bat assembleDebug
# Expected output: android\app\build\outputs\apk\debug\app-debug.apk
```
Note: If `gradlew.bat` downloads `gradle-9.1.0-bin.zip` slowly over single stream, pre-download it in parallel using Python into `%USERPROFILE%\.gradle\wrapper\dists\gradle-9.1.0-bin\<hash>\`.
