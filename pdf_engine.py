from __future__ import annotations

import shutil
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

try:
    import pymupdf as fitz  # PyMuPDF 1.24+ canonical import (avoids fitz deprecation warning)
except ImportError:  # pragma: no cover
    import fitz  # type: ignore[no-redef]
from PySide6.QtCore import QObject, QRunnable, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

import paths

MAX_THUMB_WIDTH = 400
MAX_THUMB_HEIGHT = 540


def validate_pdf(src_path: Path) -> tuple[bool, str, int]:
    """Validate extension, %PDF- magic header, readability, and encryption state."""
    if not src_path.exists() or not src_path.is_file():
        return False, "File could not be found.", 0
    if src_path.suffix.lower() != ".pdf":
        return False, "Only .pdf files can be added to the library.", 0
    try:
        with src_path.open("rb") as fh:
            header = fh.read(1024)
    except OSError:
        return False, "Unable to read the selected file.", 0
    if b"%PDF-" not in header:
        return False, "File does not appear to be a valid PDF document.", 0

    try:
        doc = fitz.open(str(src_path))
    except (fitz.FileDataError, RuntimeError, OSError):
        return False, "This PDF appears corrupted or unreadable.", 0
    try:
        if doc.needs_pass:
            return False, "Encrypted or password-protected PDFs are not supported yet.", 0
        count = doc.page_count
        if count < 1:
            return False, "This PDF contains no pages.", 0
        return True, "", count
    finally:
        doc.close()


def _fitz_pix_to_qimage(pix: fitz.Pixmap, night_invert: bool = False) -> QImage:
    """Convert a fitz RGB/RGBA Pixmap into a detached QImage."""
    if pix.alpha:
        fmt = QImage.Format.Format_RGBA8888
    else:
        fmt = QImage.Format.Format_RGB888
    img = QImage(pix.samples, pix.width, pix.height, pix.stride, fmt).copy()
    if night_invert:
        painter = QPainter(img)
        # Soften harsh inverted black (#000) to warm charcoal and white (#FFF) to muted cream
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.fillRect(img.rect(), QColor(235, 229, 217))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Lighten)
        painter.fillRect(img.rect(), QColor(28, 26, 23))
        painter.end()
    return img


def generate_cover_thumbnail(pdf_path: Path, out_png: Path) -> bool:
    """Render Page 1 of pdf_path cleanly into a cached PNG thumbnail."""
    try:
        doc = fitz.open(str(pdf_path))
    except Exception:
        return False
    try:
        if doc.needs_pass or doc.page_count < 1:
            return False
        page = doc[0]
        rect = page.rect
        if rect.width <= 0 or rect.height <= 0:
            return False
        scale = min(MAX_THUMB_WIDTH / rect.width, MAX_THUMB_HEIGHT / rect.height)
        scale = max(0.2, min(scale, 3.0))
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = out_png.with_suffix(".tmp.png")
        pix.save(str(tmp_path))
        tmp_path.replace(out_png)
        return True
    except Exception:
        return False
    finally:
        doc.close()


def import_pdf_to_managed_storage(src_path: Path) -> tuple[str, str | None, int, int]:
    """Validate and safely copy PDF into data/uploads/ with a cached Page 1 PNG thumbnail.

    Returns (safe_filename, thumbnail_rel_path, page_count, file_size).
    Raises ValueError with a calm human-readable message on invalid files.
    """
    ok, err, page_count = validate_pdf(src_path)
    if not ok:
        raise ValueError(err)

    paths.ensure_runtime_dirs()
    file_id = uuid.uuid4().hex
    safe_name = f"{file_id}.pdf"
    dest_path = paths.uploads_dir() / safe_name
    tmp_dest = dest_path.with_suffix(".pdf.part")
    try:
        shutil.copy2(str(src_path), str(tmp_dest))
        tmp_dest.replace(dest_path)
    except OSError as exc:
        if tmp_dest.exists():
            tmp_dest.unlink(missing_ok=True)
        raise ValueError("Could not copy the PDF into the library folder.") from exc

    file_size = dest_path.stat().st_size
    thumb_name = f"{file_id}.png"
    thumb_dest = paths.thumbs_dir() / thumb_name
    thumb_rel: str | None = None
    if generate_cover_thumbnail(dest_path, thumb_dest):
        thumb_rel = f"thumbs/{thumb_name}"
    return safe_name, thumb_rel, page_count, file_size


# ---------------------------------------------------------------------------
# Bounded LRU Pixmap Cache
# ---------------------------------------------------------------------------
class LRUPixmapCache:
    """Bounded LRU cache tracking both entry count and approximate pixel bytes."""

    def __init__(self, max_bytes: int = 96 * 1024 * 1024, max_items: int = 28) -> None:
        self._max_bytes = max_bytes
        self._max_items = max_items
        self._bytes = 0
        self._data: OrderedDict[tuple, tuple[QPixmap, int]] = OrderedDict()

    def get(self, key: tuple) -> QPixmap | None:
        item = self._data.get(key)
        if item is None:
            return None
        self._data.move_to_end(key)
        return item[0]

    def put(self, key: tuple, pixmap: QPixmap) -> None:
        size_bytes = max(1, pixmap.width() * pixmap.height() * 4)
        if key in self._data:
            _, old_bytes = self._data.pop(key)
            self._bytes -= old_bytes
        self._data[key] = (pixmap, size_bytes)
        self._bytes += size_bytes
        while len(self._data) > self._max_items or (self._bytes > self._max_bytes and len(self._data) > 1):
            _, (_, evicted_bytes) = self._data.popitem(last=False)
            self._bytes -= evicted_bytes

    def clear(self) -> None:
        self._data.clear()
        self._bytes = 0

    def __len__(self) -> int:
        return len(self._data)


# ---------------------------------------------------------------------------
# Word Bounding Boxes for Text Selection & Copying
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class WordBox:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block_no: int
    line_no: int
    word_no: int


# ---------------------------------------------------------------------------
# Active PDF Session (Thread-Safe Wrapper Around fitz.Document)
# ---------------------------------------------------------------------------
class PdfSession:
    def __init__(self, doc_id: int, pdf_path: Path, generation: int = 1) -> None:
        self.doc_id = doc_id
        self.pdf_path = Path(pdf_path)
        self.generation = generation
        self._lock = threading.RLock()
        self._closed = False
        self._doc = fitz.open(str(self.pdf_path))
        if self._doc.needs_pass:
            self._doc.close()
            raise ValueError("Encrypted or password-protected PDFs are not supported yet.")
        self.page_count = max(1, self._doc.page_count)
        self.page_sizes: list[tuple[float, float]] = []
        for i in range(self.page_count):
            r = self._doc[i].rect
            w = float(r.width) if r.width > 1 else 612.0
            h = float(r.height) if r.height > 1 else 792.0
            self.page_sizes.append((w, h))
        raw_toc = self._doc.get_toc(simple=True) or []
        self.toc: list[tuple[int, str, int]] = [
            (int(lvl), str(title).strip(), max(1, min(self.page_count, int(page))))
            for lvl, title, page in raw_toc
            if str(title).strip()
        ]
        self._word_cache: OrderedDict[int, list[WordBox]] = OrderedDict()

    @property
    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                try:
                    self._doc.close()
                except Exception:
                    pass
                self._word_cache.clear()

    def page_size_pt(self, page_number: int) -> tuple[float, float]:
        idx = max(0, min(self.page_count - 1, page_number - 1))
        return self.page_sizes[idx]

    def render_page_image(
        self,
        page_number: int,
        scale: float,
        *,
        night_invert: bool = False,
        cancel_check: Callable[[], bool] | None = None,
    ) -> QImage | None:
        if cancel_check and cancel_check():
            return None
        with self._lock:
            if self._closed or (cancel_check and cancel_check()):
                return None
            idx = page_number - 1
            if idx < 0 or idx >= self.page_count:
                return None
            page = self._doc[idx]
            clamped_scale = max(0.15, min(scale, 5.0))
            mat = fitz.Matrix(clamped_scale, clamped_scale)
            pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
            if night_invert:
                pix.invert_irect(pix.irect)
        if cancel_check and cancel_check():
            return None
        return _fitz_pix_to_qimage(pix, night_invert=night_invert)

    def get_page_words(self, page_number: int) -> list[WordBox]:
        with self._lock:
            if self._closed:
                return []
            if page_number in self._word_cache:
                self._word_cache.move_to_end(page_number)
                return self._word_cache[page_number]
            idx = page_number - 1
            if idx < 0 or idx >= self.page_count:
                return []
            raw_words = self._doc[idx].get_text("words") or []
            words = [
                WordBox(
                    float(w[0]),
                    float(w[1]),
                    float(w[2]),
                    float(w[3]),
                    str(w[4]),
                    int(w[5]),
                    int(w[6]),
                    int(w[7]),
                )
                for w in raw_words
            ]
            # Sort in reading order (block, line, word)
            words.sort(key=lambda wb: (wb.block_no, wb.line_no, wb.word_no))
            self._word_cache[page_number] = words
            while len(self._word_cache) > 16:
                self._word_cache.popitem(last=False)
            return words

    def search_all(
        self,
        query: str,
        cancel_check: Callable[[], bool] | None = None,
    ) -> list[tuple[int, tuple[float, float, float, float]]]:
        """Return list of (page_number_1idx, (x0, y0, x1, y1)) match rects in PDF points."""
        clean = query.strip()
        if not clean:
            return []
        hits: list[tuple[int, tuple[float, float, float, float]]] = []
        for idx in range(self.page_count):
            if cancel_check and cancel_check():
                return []
            with self._lock:
                if self._closed:
                    return []
                rects = self._doc[idx].search_for(clean, quads=False)
                for r in rects:
                    hits.append((idx + 1, (float(r.x0), float(r.y0), float(r.x1), float(r.y1))))
        return hits


# ---------------------------------------------------------------------------
# Background QRunnable Workers
# ---------------------------------------------------------------------------
class _ImportSignals(QObject):
    succeeded = Signal(dict)  # payload: src_path, filename, thumb_path, page_count, file_size, suggested_title, category
    failed = Signal(str, str)  # src_name, error_message


class ImportPdfWorker(QRunnable):
    def __init__(self, src_path: Path, title: str, category: str) -> None:
        super().__init__()
        self.src_path = Path(src_path)
        self.title = title
        self.category = category
        self.signals = _ImportSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            safe_name, thumb_rel, page_count, file_size = import_pdf_to_managed_storage(self.src_path)
            self.signals.succeeded.emit(
                {
                    "title": self.title.strip() or self.src_path.stem,
                    "filename": safe_name,
                    "thumbnail_path": thumb_rel,
                    "category": self.category,
                    "page_count": page_count,
                    "file_size": file_size,
                }
            )
        except ValueError as exc:
            self.signals.failed.emit(self.src_path.name, str(exc))
        except Exception:
            self.signals.failed.emit(self.src_path.name, "Unexpected error while importing PDF.")


class _RenderSignals(QObject):
    finished = Signal(int, int, str, object)  # generation, page_number, key_tag, QImage


class PageRenderWorker(QRunnable):
    def __init__(
        self,
        session: PdfSession,
        generation: int,
        page_number: int,
        scale: float,
        night_invert: bool,
        key_tag: str,
        cancel_check: Callable[[], bool],
    ) -> None:
        super().__init__()
        self.session = session
        self.generation = generation
        self.page_number = page_number
        self.scale = scale
        self.night_invert = night_invert
        self.key_tag = key_tag
        self.cancel_check = cancel_check
        self.signals = _RenderSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        if self.cancel_check() or self.session.is_closed:
            return
        img = self.session.render_page_image(
            self.page_number,
            self.scale,
            night_invert=self.night_invert,
            cancel_check=self.cancel_check,
        )
        if img is not None and not self.cancel_check():
            self.signals.finished.emit(self.generation, self.page_number, self.key_tag, img)


class _SearchSignals(QObject):
    finished = Signal(int, str, object)  # generation, query, list[(page_number, rect)]


class SearchWorker(QRunnable):
    def __init__(
        self,
        session: PdfSession,
        generation: int,
        query: str,
        cancel_check: Callable[[], bool],
    ) -> None:
        super().__init__()
        self.session = session
        self.generation = generation
        self.query = query
        self.cancel_check = cancel_check
        self.signals = _SearchSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        if self.cancel_check() or self.session.is_closed:
            return
        hits = self.session.search_all(self.query, cancel_check=self.cancel_check)
        if not self.cancel_check():
            self.signals.finished.emit(self.generation, self.query, hits)


class _ThumbRegenSignals(QObject):
    finished = Signal(int, str)  # doc_id, thumb_rel


class RegenerateThumbWorker(QRunnable):
    def __init__(self, doc_id: int, pdf_path: Path, thumb_name: str) -> None:
        super().__init__()
        self.doc_id = doc_id
        self.pdf_path = Path(pdf_path)
        self.thumb_name = thumb_name
        self.signals = _ThumbRegenSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        out = paths.thumbs_dir() / self.thumb_name
        if generate_cover_thumbnail(self.pdf_path, out):
            self.signals.finished.emit(self.doc_id, f"thumbs/{self.thumb_name}")
