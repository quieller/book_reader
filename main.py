from __future__ import annotations

import base64
import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import (
    QByteArray,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    Qt,
    QThreadPool,
)
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QMainWindow,
    QStackedWidget,
)

import activity_tracker
import db
import paths
import pdf_engine
import theme
from widgets.common import DropOverlay, ToastStrip
from widgets.library_view import LibraryView
from widgets.reader_view import ReaderView


class MainWindow(QMainWindow):
    def __init__(self, database: db.Database) -> None:
        super().__init__()
        self._db = database
        self._pool = QThreadPool.globalInstance()
        self._import_queue: deque[Path] = deque()
        self._importing_busy = False
        self._active_workers: set[object] = set()
        self._reduce_motion = self._db.get_bool_setting("reduce_motion", False)

        self.setWindowTitle("Folio")
        self.setMinimumSize(780, 560)
        self.setAcceptDrops(True)
        self.setWindowIcon(theme.svg_icon("book", theme.ACCENT, 32))

        self._tracker = activity_tracker.ActivityTracker(self._db, self)
        self._tracker.log_flushed.connect(self._on_log_flushed)

        self._stack = QStackedWidget(self)
        self.setCentralWidget(self._stack)

        self._library = LibraryView(self._db, self._stack)
        self._reader = ReaderView(self._db, self._stack)
        self._stack.addWidget(self._library)
        self._stack.addWidget(self._reader)

        self._drop_overlay = DropOverlay(self)
        self._drop_overlay.set_reduce_motion(self._reduce_motion)

        self._toast = ToastStrip(self)
        self._toast.set_reduce_motion(self._reduce_motion)

        # Wire signals
        self._library.open_document.connect(self.open_reader)
        self._library.import_files_requested.connect(self._enqueue_imports)
        self._library.import_confirmed.connect(self._confirm_import)
        self._library.import_banner.cancelled.connect(self._cancel_current_import)
        self._library.rename_requested.connect(self._rename_document)
        self._library.switch_type_requested.connect(self._switch_document_type)
        self._library.reset_progress_requested.connect(self._reset_progress)
        self._library.delete_requested.connect(self._delete_document)
        self._library.reduce_motion_changed.connect(self._on_reduce_motion_changed)
        self._library.dark_mode_changed.connect(self._on_dark_mode_changed)
        self._library.reset_log_requested.connect(self._reset_reading_log)

        self._reader.back_requested.connect(self.show_library)
        self._reader.switch_document_requested.connect(self.open_reader)
        self._reader.current_page_changed.connect(self._tracker.set_current_page)
        self._reader.user_activity.connect(self._tracker.notify_user_input)
        self._reader.toast_requested.connect(lambda msg, err: self._toast.show_message(msg, is_error=err))

        self._fade_anim: QPropertyAnimation | None = None
        self._restore_geometry()

    # ------------------------------------------------------------------
    # Window Geometry Persistence & Focus Tracking
    # ------------------------------------------------------------------
    def _restore_geometry(self) -> None:
        raw = self._db.get_setting("window_geometry", "")
        if raw:
            try:
                data = base64.b64decode(raw.encode("ascii"))
                self.restoreGeometry(QByteArray(data))
            except Exception:
                self.resize(1180, 780)
        else:
            self.resize(1180, 780)
        if self._db.get_bool_setting("window_maximized", False):
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def _save_geometry(self) -> None:
        is_max = bool(self.windowState() & Qt.WindowState.WindowMaximized)
        self._db.set_setting("window_maximized", "1" if is_max else "0")
        if not is_max:
            encoded = base64.b64encode(bytes(self.saveGeometry())).decode("ascii")
            self._db.set_setting("window_geometry", encoded)

    def changeEvent(self, event) -> None:  # noqa: N802
        etype = event.type()
        if etype in (QEvent.Type.ActivationChange, QEvent.Type.WindowStateChange):
            is_active = self.isActiveWindow() and not self.isMinimized()
            self._tracker.set_window_active(is_active)
            if not is_active:
                self._reader.save_position_now()
        super().changeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._reader.save_position_now()
        self._tracker.shutdown()
        self._save_geometry()
        self._reader.close_session()
        super().closeEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._drop_overlay.setGeometry(self.rect())
        self._toast.reposition()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self._stack.currentWidget() is self._library:
            if self._library.clear_heatmap_pin():
                event.accept()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # View Switching (Subtle Fade)
    # ------------------------------------------------------------------
    def _fade_to(self, widget) -> None:
        if self._stack.currentWidget() is widget:
            return
        if self._fade_anim is not None:
            self._fade_anim.stop()
        self._stack.setCurrentWidget(widget)
        if self._reduce_motion:
            widget.setGraphicsEffect(None)
            return
        eff = QGraphicsOpacityEffect(widget)
        eff.setOpacity(0.15)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(theme.MOTION_FAST)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(0.15)
        anim.setEndValue(1.0)
        anim.finished.connect(lambda w=widget: w.setGraphicsEffect(None))
        anim.start()
        self._fade_anim = anim

    def open_reader(self, doc_id: int) -> None:
        self._tracker.stop_document()
        if not self._reader.open_document(doc_id):
            return
        doc = self._db.get_document(doc_id)
        if doc is not None:
            self._tracker.start_document(
                doc_id=doc_id,
                title=doc.get("title", "Untitled"),
                category=doc.get("category", "book"),
                page_number=int(doc.get("current_page") or 1),
            )
            self._tracker.set_window_active(self.isActiveWindow() and not self.isMinimized())
        self._fade_to(self._reader)

    def show_library(self) -> None:
        self._reader.close_session()
        self._tracker.stop_document()
        self._library.refresh_all(animate=False)
        self._fade_to(self._library)

    # ------------------------------------------------------------------
    # Drag-and-Drop PDF Import (Anywhere on Window)
    # ------------------------------------------------------------------
    def _extract_pdf_paths(self, mime) -> list[Path]:
        if not mime.hasUrls():
            return []
        result: list[Path] = []
        for url in mime.urls():
            if url.isLocalFile():
                p = Path(url.toLocalFile())
                result.append(p)
        return result

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        local_paths = self._extract_pdf_paths(event.mimeData())
        if local_paths:
            event.acceptProposedAction()
            self._drop_overlay.setGeometry(self.rect())
            self._drop_overlay.set_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._drop_overlay.set_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self._drop_overlay.set_active(False)
        local_paths = self._extract_pdf_paths(event.mimeData())
        if not local_paths:
            event.ignore()
            return
        event.acceptProposedAction()
        pdf_paths = [str(p) for p in local_paths if p.suffix.lower() == ".pdf"]
        non_pdf_count = len(local_paths) - len(pdf_paths)
        if not pdf_paths:
            self._toast.show_message("Only .pdf files can be added to the library.", is_error=True)
            return
        if non_pdf_count > 0:
            self._toast.show_message(f"Skipped {non_pdf_count} non-PDF item(s).", is_error=True)
        if self._stack.currentWidget() is self._reader:
            self.show_library()
        self._enqueue_imports(pdf_paths)

    def _enqueue_imports(self, path_strs: list[str]) -> None:
        for s in path_strs:
            p = Path(s)
            if p.exists() and p.is_file():
                self._import_queue.append(p)
        if not self._importing_busy:
            self._show_next_import_prompt()

    def _show_next_import_prompt(self) -> None:
        if not self._import_queue:
            self._library.import_banner.hide()
            return
        next_path = self._import_queue[0]
        total = len(self._import_queue)
        q_label = f"1 of {total}" if total > 1 else ""
        suggested = next_path.stem.replace("_", " ").strip() or "Untitled"
        self._library.import_banner.load_file(str(next_path), suggested, q_label)

    def _confirm_import(self, src_path_str: str, title: str, category: str) -> None:
        if self._importing_busy:
            return
        self._importing_busy = True
        worker = pdf_engine.ImportPdfWorker(Path(src_path_str), title, category)
        self._active_workers.add(worker)
        worker.signals.succeeded.connect(lambda payload, w=worker: self._on_import_succeeded(payload, w))
        worker.signals.failed.connect(lambda name, err, w=worker: self._on_import_failed(name, err, w))
        self._pool.start(worker)

    def _on_import_succeeded(self, payload: dict, worker: object) -> None:
        self._active_workers.discard(worker)
        self._importing_busy = False
        if self._import_queue:
            self._import_queue.popleft()
        self._db.add_document(
            title=payload["title"],
            filename=payload["filename"],
            thumbnail_path=payload["thumbnail_path"],
            category=payload["category"],
            page_count=payload["page_count"],
            file_size=payload["file_size"],
        )
        self._library.refresh_shelf(animate=False)
        self._toast.show_message(f'Added "{payload["title"]}"')
        self._show_next_import_prompt()

    def _on_import_failed(self, src_name: str, error_msg: str, worker: object) -> None:
        self._active_workers.discard(worker)
        self._importing_busy = False
        self._library.import_banner.show_error(f"{src_name}: {error_msg}")
        self._toast.show_message(error_msg, is_error=True)

    def _cancel_current_import(self) -> None:
        if self._importing_busy:
            return
        if self._import_queue:
            self._import_queue.popleft()
        self._show_next_import_prompt()

    # ------------------------------------------------------------------
    # Library Item Actions
    # ------------------------------------------------------------------
    def _rename_document(self, doc_id: int, new_title: str) -> None:
        self._db.rename_document(doc_id, new_title)
        doc = self._db.get_document(doc_id)
        if doc is not None:
            self._tracker.update_document_meta(doc_id, doc["title"], doc["category"])
        self._library.refresh_all(animate=False)

    def _switch_document_type(self, doc_id: int, category: str) -> None:
        self._db.set_document_category(doc_id, category)
        doc = self._db.get_document(doc_id)
        if doc is not None:
            self._tracker.update_document_meta(doc_id, doc["title"], doc["category"])
        self._library.refresh_all(animate=False)
        label = "Module" if category == "module" else "Book"
        self._toast.show_message(f"Switched to {label}")

    def _reset_progress(self, doc_id: int) -> None:
        self._db.reset_document_progress(doc_id)
        self._library.refresh_all(animate=False)
        self._toast.show_message("Progress reset (Reading Log kept)")

    def _delete_document(self, doc_id: int) -> None:
        deleted = self._db.delete_document(doc_id)
        if deleted is not None:
            fpath = paths.resolve_upload(deleted["filename"])
            fpath.unlink(missing_ok=True)
            tpath = paths.resolve_thumb(deleted.get("thumbnail_path"))
            if tpath is not None:
                tpath.unlink(missing_ok=True)
        self._library.refresh_all(animate=False)
        self._toast.show_message("Removed from shelf (log history kept)")

    def _on_dark_mode_changed(self, dark: bool) -> None:
        self._db.set_setting("app_theme", "dark" if dark else "light")
        theme.set_dark_mode(dark)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_app_qss())
        self._library.refresh_theme()
        self._drop_overlay.update()

    def _on_reduce_motion_changed(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._reader.set_reduce_motion(reduce)
        self._drop_overlay.set_reduce_motion(reduce)
        self._toast.set_reduce_motion(reduce)

    def _reset_reading_log(self) -> None:
        self._db.reset_reading_log()
        self._library.reading_log.refresh(animate=False)
        self._toast.show_message("Reading Log cleared")

    def _on_log_flushed(self) -> None:
        if self._stack.currentWidget() is self._library:
            self._library.reading_log.refresh(animate=False)


def main() -> int:
    # Enable smooth HiDPI rounding on Windows displays (125%, 150%, 200%)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Folio")
    app.setOrganizationName("FolioReader")

    paths.ensure_runtime_dirs()
    theme.load_fonts()

    database = db.Database()
    saved_theme = database.get_setting("app_theme", "light")
    theme.set_dark_mode(saved_theme == "dark")
    app.setStyleSheet(theme.build_app_qss())

    window = MainWindow(database)
    window.show()
    rc = app.exec()
    database.close()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
