from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QThreadPool,
    QTimer,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QIntValidator,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import db
import paths
import pdf_engine
import theme
from widgets.common import show_text_popover
from widgets.drawers import LeftReaderDrawer, RightQuickSwitcher, ScrimOverlay

PAGE_GAP = 16.0
PAD_TOP = 62.0
PAD_BOTTOM = 58.0
BOOK_COLUMN_MAX_W = 780.0


class _BookmarkRibbon(QWidget):
    """Slim physical bookmark pennant pinned quietly in the top-right corner."""

    toggled = Signal()
    note_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Bookmark page (b)  ·  Right-click for note")
        self._active = False
        self._hovered = False
        self._drop = 0.0
        self._theme = theme.get_reader_theme("paper")
        self._reduce_motion = False

        self._anim = QPropertyAnimation(self, b"drop", self)
        self._anim.setDuration(theme.MOTION_FAST)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def set_theme(self, rt: theme.ReaderTheme) -> None:
        self._theme = rt
        self.update()

    def set_active(self, active: bool, *, animate: bool = True) -> None:
        if self._active == active and not animate:
            return
        self._active = active
        target = 4.0 if active else 0.0
        self._anim.stop()
        if not animate or self._reduce_motion:
            self.set_drop(target)
        else:
            self._anim.setStartValue(self._drop)
            self._anim.setEndValue(target)
            self._anim.start()
        self.update()

    def get_drop(self) -> float:
        return self._drop

    def set_drop(self, v: float) -> None:
        self._drop = v
        self.update()

    drop = Property(float, get_drop, set_drop)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggled.emit()
        elif event.button() == Qt.MouseButton.RightButton:
            self.note_requested.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        top = 0.0
        h = 26.0 + self._drop
        x0 = 4.0
        w = 18.0
        xm = x0 + w / 2.0
        notch = 5.5

        path = QPainterPath()
        path.moveTo(x0, top)
        path.lineTo(x0 + w, top)
        path.lineTo(x0 + w, top + h)
        path.lineTo(xm, top + h - notch)
        path.lineTo(x0, top + h)
        path.closeSubpath()

        if self._active:
            p.setBrush(QColor(self._theme.accent))
            p.setPen(QPen(QColor(self._theme.accent), 1.0))
        else:
            alpha = 185 if self._hovered else 110
            bg = QColor(self._theme.chrome_bg)
            bg.setAlpha(alpha)
            p.setBrush(bg)
            pen_col = QColor(self._theme.ink if self._hovered else self._theme.muted)
            pen_col.setAlpha(180 if self._hovered else 105)
            p.setPen(QPen(pen_col, 1.1))
        p.drawPath(path)
        p.end()


class _InteractiveScrubBar(QWidget):
    """Thin bottom hairline progress bar allowing click-to-jump."""

    seek_ratio = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(14)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._value = 0.0
        self._track = QColor(theme.BORDER_HAIRLINE)
        self._fill = QColor(theme.ACCENT)
        self._hovered = False

    def set_colors(self, track: str, fill: str) -> None:
        self._track = QColor(track)
        self._fill = QColor(fill)
        self.update()

    def set_value(self, v: float) -> None:
        clamped = max(0.0, min(1.0, v))
        if abs(clamped - self._value) > 1e-4:
            self._value = clamped
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.width() > 0:
            ratio = max(0.0, min(1.0, event.position().x() / self.width()))
            self.seek_ratio.emit(ratio)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = 3.0 if self._hovered else 2.0
        y = (self.height() - h) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(QRectF(0, y, self.width(), h), h / 2.0, h / 2.0)
        if self._value > 0.001:
            fw = max(h, self.width() * self._value)
            p.setBrush(self._fill)
            p.drawRoundedRect(QRectF(0, y, min(self.width(), fw), h), h / 2.0, h / 2.0)
        p.end()


class _PdfCanvas(QWidget):
    """Custom painted viewport-aware PDF canvas with lazy HiDPI rendering,
    search highlights, and selectable/copyable text."""

    center_clicked = Signal()
    user_activity = Signal()
    copied_text = Signal(int)  # char count
    ctrl_wheel_zoom = Signal(int)  # delta steps (+1 / -1)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._session: pdf_engine.PdfSession | None = None
        self._theme = theme.get_reader_theme("paper")
        self._night_invert = False
        self._layouts: list[tuple[int, QRectF, float]] = []  # (page_num_1idx, rect, scale)
        self._cache: pdf_engine.LRUPixmapCache = pdf_engine.LRUPixmapCache()
        self._in_flight: set[tuple] = set()
        self._live_signals: dict[tuple, object] = {}
        self._generation = 0
        self._active_dpr = 1.0
        self._active_scale_tag = ""

        # Search highlights
        self._search_hits: list[tuple[int, tuple[float, float, float, float]]] = []
        self._search_by_page: dict[int, list[tuple[int, tuple[float, float, float, float]]]] = {}
        self._active_hit_idx: int = -1

        # Text selection (single page word range)
        self._press_pos: QPointF | None = None
        self._dragging_selection = False
        self._sel_page: int | None = None
        self._sel_start_idx: int | None = None
        self._sel_end_idx: int | None = None

    def set_theme(self, rt: theme.ReaderTheme) -> None:
        self._theme = rt
        self.update()

    def set_night_invert(self, invert: bool) -> None:
        if self._night_invert != invert:
            self._night_invert = invert
            self._in_flight.clear()
            self.update()

    def bind(
        self,
        session: pdf_engine.PdfSession | None,
        generation: int,
        cache: pdf_engine.LRUPixmapCache,
        night_invert: bool,
    ) -> None:
        self._session = session
        self._generation = generation
        self._cache = cache
        self._night_invert = night_invert
        self._in_flight.clear()
        self._search_hits = []
        self._search_by_page = {}
        self._active_hit_idx = -1
        self.clear_selection()
        self.update()

    def set_layouts(
        self,
        layouts: list[tuple[int, QRectF, float]],
        canvas_w: int,
        canvas_h: int,
        dpr: float,
        scale_tag: str,
    ) -> None:
        self._layouts = layouts
        self._active_dpr = dpr
        self._active_scale_tag = scale_tag
        self.setFixedSize(max(1, canvas_w), max(1, canvas_h))
        self.update()

    def set_search_results(
        self,
        hits: list[tuple[int, tuple[float, float, float, float]]],
        active_idx: int,
    ) -> None:
        self._search_hits = hits
        self._active_hit_idx = active_idx
        by_page: dict[int, list[tuple[int, tuple[float, float, float, float]]]] = {}
        for idx, (pno, rect) in enumerate(hits):
            by_page.setdefault(pno, []).append((idx, rect))
        self._search_by_page = by_page
        self.update()

    def set_active_search_index(self, idx: int) -> None:
        self._active_hit_idx = idx
        self.update()

    def clear_selection(self) -> bool:
        had = self._sel_page is not None
        self._sel_page = None
        self._sel_start_idx = None
        self._sel_end_idx = None
        self._dragging_selection = False
        if had:
            self.update()
        return had

    def has_selection(self) -> bool:
        return self._sel_page is not None and self._sel_start_idx is not None and self._sel_end_idx is not None

    def copy_selection(self) -> bool:
        if not self.has_selection() or self._session is None:
            return False
        assert self._sel_page is not None and self._sel_start_idx is not None and self._sel_end_idx is not None
        words = self._session.get_page_words(self._sel_page)
        lo = max(0, min(self._sel_start_idx, self._sel_end_idx))
        hi = min(len(words) - 1, max(self._sel_start_idx, self._sel_end_idx))
        if hi < lo:
            return False
        selected = words[lo : hi + 1]
        parts: list[str] = []
        prev_block, prev_line = selected[0].block_no, selected[0].line_no
        for i, wb in enumerate(selected):
            if i > 0:
                if wb.block_no != prev_block:
                    parts.append("\n\n")
                elif wb.line_no != prev_line:
                    parts.append("\n")
                else:
                    parts.append(" ")
            parts.append(wb.text)
            prev_block, prev_line = wb.block_no, wb.line_no
        text = "".join(parts)
        if text:
            QGuiApplication.clipboard().setText(text)
            self.copied_text.emit(len(text))
            return True
        return False

    def _layout_at(self, pt: QPointF) -> tuple[int, QRectF, float] | None:
        for entry in self._layouts:
            if entry[1].contains(pt):
                return entry
        return None

    def _word_index_at(self, page_num: int, rect: QRectF, scale: float, pos: QPointF) -> int | None:
        if self._session is None or scale <= 0:
            return None
        words = self._session.get_page_words(page_num)
        if not words:
            return None
        px = (pos.x() - rect.left()) / scale
        py = (pos.y() - rect.top()) / scale
        for idx, wb in enumerate(words):
            if (wb.x0 - 2) <= px <= (wb.x1 + 2) and (wb.y0 - 2) <= py <= (wb.y1 + 2):
                return idx
        # Nearest word on same horizontal line for smooth drag selection
        best_idx = None
        best_dist = 1e12
        for idx, wb in enumerate(words):
            dy = max(0.0, wb.y0 - py, py - wb.y1)
            dx = max(0.0, wb.x0 - px, px - wb.x1)
            dist = dy * 12.0 + dx
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        return best_idx if best_dist < 180.0 else None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.user_activity.emit()
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
            self._dragging_selection = False
            hit = self._layout_at(event.position())
            if hit is not None:
                pno, rect, scale = hit
                widx = self._word_index_at(pno, rect, scale, event.position())
                if widx is not None:
                    self._sel_page = pno
                    self._sel_start_idx = widx
                    self._sel_end_idx = widx
                else:
                    self.clear_selection()
            else:
                self.clear_selection()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.user_activity.emit()
        if event.buttons() & Qt.MouseButton.LeftButton and self._press_pos is not None:
            if (event.position() - self._press_pos).manhattanLength() >= 4.0:
                self._dragging_selection = True
                if self._sel_page is not None and self._sel_start_idx is not None:
                    for pno, rect, scale in self._layouts:
                        if pno == self._sel_page:
                            widx = self._word_index_at(pno, rect, scale, event.position())
                            if widx is not None and widx != self._sel_end_idx:
                                self._sel_end_idx = widx
                                self.update()
                            break
        else:
            # Show I-beam gently when hovering over page text area
            hit = self._layout_at(event.position())
            if hit is not None and self._session is not None:
                pno, rect, scale = hit
                words = self._session.get_page_words(pno)
                px = (event.position().x() - rect.left()) / max(0.01, scale)
                py = (event.position().y() - rect.top()) / max(0.01, scale)
                over_word = any(wb.x0 <= px <= wb.x1 and wb.y0 <= py <= wb.y1 for wb in words)
                self.setCursor(Qt.CursorShape.IBeamCursor if over_word else Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._dragging_selection:
                self.clear_selection()
                self.center_clicked.emit()
            self._press_pos = None
            self._dragging_selection = False
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                self.ctrl_wheel_zoom.emit(1 if delta > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def _cache_key(self, page_num: int, scale: float) -> tuple:
        dpr = self._active_dpr
        render_scale = self._safe_render_scale(page_num, scale, dpr)
        return (self._generation, page_num, round(render_scale, 3), self._night_invert)

    def _safe_render_scale(self, page_num: int, logical_scale: float, dpr: float) -> float:
        target = logical_scale * dpr
        if self._session is None:
            return target
        w_pt, h_pt = self._session.page_size_pt(page_num)
        max_dim = max(w_pt * target, h_pt * target)
        if max_dim > 4200.0:
            target *= 4200.0 / max_dim
        return max(0.2, min(target, 5.0))

    def cache_has_or_request(
        self,
        page_num: int,
        logical_scale: float,
        pool: QThreadPool,
        on_finished,
    ) -> QPixmap | None:
        if self._session is None or self._session.is_closed:
            return None
        key = self._cache_key(page_num, logical_scale)
        pm = self._cache.get(key)
        if pm is not None:
            return pm
        if key in self._in_flight:
            return None
        self._in_flight.add(key)
        gen = self._generation
        invert = self._night_invert
        render_scale = self._safe_render_scale(page_num, logical_scale, self._active_dpr)
        tag = f"{self._active_scale_tag}:{int(invert)}"
        worker = pdf_engine.PageRenderWorker(
            session=self._session,
            generation=gen,
            page_number=page_num,
            scale=render_scale,
            night_invert=invert,
            key_tag=tag,
            cancel_check=lambda g=gen, t=tag: g != self._generation or t != f"{self._active_scale_tag}:{int(self._night_invert)}",
        )
        self._live_signals[key] = worker.signals
        worker.signals.finished.connect(
            lambda g, pno, kt, img, k=key: on_finished(g, pno, kt, img, k)
        )
        pool.start(worker)
        return None

    def mark_render_done(self, key: tuple) -> None:
        self._in_flight.discard(key)
        self._live_signals.pop(key, None)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        p.fillRect(self.rect(), QColor(self._theme.surround))
        if self._session is None:
            p.end()
            return

        clip_rect = QRectF(event.rect()).adjusted(-40, -40, 40, 40)
        sheet_bg = QColor("#1C1A17" if self._night_invert else "#FFFFFF")
        border_col = QColor(self._theme.chrome_border)
        shadow_col = QColor(0, 0, 0, self._theme.shadow_alpha)

        for pno, rect, scale in self._layouts:
            if not rect.intersects(clip_rect):
                continue

            # Soft paper sheet elevation
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(shadow_col)
            p.drawRect(rect.adjusted(0, 2, 0, 3))

            # Placeholder / sheet base
            p.fillRect(rect, sheet_bg)

            key = self._cache_key(pno, scale)
            pm = self._cache.get(key)
            if pm is not None and not pm.isNull():
                p.drawPixmap(rect.toRect(), pm)
            else:
                # Subtle page number placeholder while rendering
                p.setFont(theme.make_font(size_px=12, tabular=True))
                p.setPen(QColor(self._theme.subtle))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{pno}")

            # Search match highlights
            page_hits = self._search_by_page.get(pno)
            if page_hits:
                for hit_idx, (x0, y0, x1, y1) in page_hits:
                    hr = QRectF(
                        rect.left() + x0 * scale,
                        rect.top() + y0 * scale,
                        (x1 - x0) * scale,
                        (y1 - y0) * scale,
                    )
                    if hit_idx == self._active_hit_idx:
                        p.setBrush(QColor(154, 67, 41, 108))
                        p.setPen(QPen(QColor(self._theme.accent), 1.0))
                    else:
                        p.setBrush(QColor(208, 150, 127, 88))
                        p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(hr.adjusted(-1, -1, 1, 1), 1.5, 1.5)

            # Selected text highlight
            if self._sel_page == pno and self._sel_start_idx is not None and self._sel_end_idx is not None:
                words = self._session.get_page_words(pno)
                lo = max(0, min(self._sel_start_idx, self._sel_end_idx))
                hi = min(len(words) - 1, max(self._sel_start_idx, self._sel_end_idx))
                sel_col = QColor(200, 109, 79, 82) if self._theme.key == "night" else QColor(154, 67, 41, 58)
                p.setBrush(sel_col)
                p.setPen(Qt.PenStyle.NoPen)
                for wb in words[lo : hi + 1]:
                    wr = QRectF(
                        rect.left() + wb.x0 * scale,
                        rect.top() + wb.y0 * scale,
                        (wb.x1 - wb.x0) * scale,
                        (wb.y1 - wb.y0) * scale,
                    )
                    p.drawRect(wr.adjusted(-0.5, -0.5, 0.5, 0.5))

            # Crisp 1px sheet border
            p.setPen(QPen(border_col, 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

        p.end()


class ReaderView(QWidget):
    """Full native PDF Reader View with exact resume, themes, search, bookmarks,
    left outline drawer, right Quick Switcher, and auto-hiding chrome."""

    back_requested = Signal()
    switch_document_requested = Signal(int)
    current_page_changed = Signal(int)
    user_activity = Signal()
    toast_requested = Signal(str, bool)  # message, is_error

    TOP_BAR_H = 46
    BOTTOM_BAR_H = 38

    def __init__(self, database: db.Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = database
        self._reduce_motion = self._db.get_bool_setting("reduce_motion", False)
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(min(4, max(2, os.cpu_count() or 2)))

        self._doc: dict[str, Any] | None = None
        self._session: pdf_engine.PdfSession | None = None
        self._generation = 0
        self._cache = pdf_engine.LRUPixmapCache(max_bytes=96 * 1024 * 1024, max_items=28)

        self._current_page = 1
        self._scroll_ratio = 0.0
        self._zoom = 1.0
        self._fit_mode = "fit_column"  # 'fit_column' | 'fit_width' | 'fit_page'
        self._view_mode = "continuous"  # 'continuous' | 'single'
        self._theme_key = "paper"
        self._night_invert = False
        self._theme = theme.get_reader_theme("paper")

        self._restoring = False
        self._pending_restore: tuple[int, float] | None = None
        self._layouts: list[tuple[int, QRectF, float]] = []
        self._chrome_visible = True
        self._chrome_pinned = False
        self._active_drawer: str | None = None  # 'left' | 'right' | None

        self._search_hits: list[tuple[int, tuple[float, float, float, float]]] = []
        self._search_idx = -1
        self._search_gen = 0
        self._search_signals: dict[int, object] = {}

        # Smooth j/k scroll animation
        self._smooth_scroll_anim: QPropertyAnimation | None = None

        # Root layout holds scroll area cleanly (chrome bars & drawers float on top)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(False)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas = _PdfCanvas(self._scroll)
        self._scroll.setWidget(self._canvas)
        root.addWidget(self._scroll)

        self._scroll.verticalScrollBar().valueChanged.connect(self._on_scrolled)
        self._scroll.horizontalScrollBar().valueChanged.connect(lambda _v: self._notify_activity())
        self._canvas.center_clicked.connect(self._on_canvas_center_click)
        self._canvas.user_activity.connect(self._notify_activity)
        self._canvas.copied_text.connect(lambda _n: self.toast_requested.emit("Copied to clipboard", False))
        self._canvas.ctrl_wheel_zoom.connect(self._step_zoom)

        # Install event filter for mouse tracking & activity detection
        self._scroll.viewport().setMouseTracking(True)
        self._scroll.viewport().installEventFilter(self)
        self._canvas.installEventFilter(self)

        # Build floating Top Bar, Search Strip, Bottom Bar, Bookmark Ribbon, Scrim & Drawers
        self._build_top_bar()
        self._build_search_bar()
        self._build_bottom_bar()

        self._ribbon = _BookmarkRibbon(self)
        self._ribbon.set_reduce_motion(self._reduce_motion)
        self._ribbon.toggled.connect(self.toggle_bookmark)
        self._ribbon.note_requested.connect(self._edit_current_bookmark_note)

        self._scrim = ScrimOverlay(self)
        self._scrim.set_reduce_motion(self._reduce_motion)
        self._scrim.clicked.connect(self.close_drawers)

        self._left_drawer = LeftReaderDrawer(self)
        self._left_drawer.jump_to_page.connect(lambda p: self.go_to_page(p, close_drawer=True))
        self._left_drawer.bookmark_note_updated.connect(self._on_bookmark_note_updated)
        self._left_drawer.bookmark_deleted.connect(self._on_bookmark_deleted)
        self._left_drawer.close_requested.connect(self.close_drawers)
        self._left_drawer.hide()

        self._right_drawer = RightQuickSwitcher(self)
        self._right_drawer.switch_document.connect(self._on_quick_switch)
        self._right_drawer.close_requested.connect(self.close_drawers)
        self._right_drawer.hide()

        # Timers
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self.save_position_now)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(24)
        self._render_timer.timeout.connect(self._ensure_visible_pages_rendered)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(220)
        self._search_timer.timeout.connect(self._run_search)

        self._chrome_idle_timer = QTimer(self)
        self._chrome_idle_timer.setSingleShot(True)
        self._chrome_idle_timer.setInterval(2800)
        self._chrome_idle_timer.timeout.connect(self._auto_hide_chrome)

        self._bar_anim_group: QParallelAnimationGroup | None = None
        self._drawer_anim: QPropertyAnimation | None = None

        self._apply_theme()

    # ------------------------------------------------------------------
    # Floating Chrome Builders
    # ------------------------------------------------------------------
    def _build_top_bar(self) -> None:
        self._top_bar = QFrame(self)
        self._top_bar.setObjectName("ReaderTopBar")
        self._top_bar.setFixedHeight(self.TOP_BAR_H)
        self._top_eff = QGraphicsOpacityEffect(self._top_bar)
        self._top_eff.setOpacity(1.0)
        self._top_bar.setGraphicsEffect(self._top_eff)

        row = QHBoxLayout(self._top_bar)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(6)

        self._back_btn = QPushButton("Library", self._top_bar)
        self._back_btn.setProperty("variant", "ghost")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setFont(theme.make_font(size_px=12, weight=QFont.Weight.Medium))
        self._back_btn.clicked.connect(self.back_requested.emit)
        row.addWidget(self._back_btn)

        self._left_btn = self._icon_btn("Outline, bookmarks & pages", self._top_bar)
        self._left_btn.clicked.connect(self.toggle_left_drawer)
        row.addWidget(self._left_btn)

        row.addSpacing(4)
        self._title_lbl = QLabel("", self._top_bar)
        self._title_lbl.setFont(theme.make_font(serif=True, size_px=14, weight=QFont.Weight.Medium))
        self._title_lbl.setMinimumWidth(80)
        row.addWidget(self._title_lbl, 1)

        # View mode toggle
        self._view_btn = self._icon_btn("Toggle Continuous / Single Page", self._top_bar)
        self._view_btn.clicked.connect(self._toggle_view_mode)
        row.addWidget(self._view_btn)

        # Zoom / fit controls
        self._zoom_out_btn = self._icon_btn("Zoom out", self._top_bar)
        self._zoom_out_btn.clicked.connect(lambda: self._step_zoom(-1))
        row.addWidget(self._zoom_out_btn)

        self._zoom_lbl = QPushButton("100%", self._top_bar)
        self._zoom_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_lbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._zoom_lbl.setFont(theme.make_font(size_px=11, tabular=True))
        self._zoom_lbl.setToolTip("Click to cycle fit mode (Column / Width / Page)")
        self._zoom_lbl.clicked.connect(self._cycle_fit_mode)
        row.addWidget(self._zoom_lbl)

        self._zoom_in_btn = self._icon_btn("Zoom in", self._top_bar)
        self._zoom_in_btn.clicked.connect(lambda: self._step_zoom(1))
        row.addWidget(self._zoom_in_btn)

        row.addSpacing(6)

        # Theme buttons (Paper | White | Night) + Invert toggle
        self._theme_btns: dict[str, QPushButton] = {}
        for key, label in (("paper", "Paper"), ("white", "White"), ("night", "Night")):
            tb = QPushButton(label, self._top_bar)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tb.setFont(theme.make_font(size_px=11))
            tb.clicked.connect(lambda _=False, k=key: self._set_theme(k))
            self._theme_btns[key] = tb
            row.addWidget(tb)

        self._invert_btn = self._icon_btn("Invert PDF pages for night reading", self._top_bar)
        self._invert_btn.clicked.connect(self._toggle_night_invert)
        row.addWidget(self._invert_btn)

        row.addSpacing(4)

        self._search_btn = self._icon_btn("Find in document (Ctrl+F)", self._top_bar)
        self._search_btn.clicked.connect(self.open_search)
        row.addWidget(self._search_btn)

        self._switcher_btn = self._icon_btn("Quick Switcher (s)", self._top_bar)
        self._switcher_btn.clicked.connect(self.toggle_quick_switcher)
        row.addWidget(self._switcher_btn)

        self._top_bar.installEventFilter(self)

    def _build_search_bar(self) -> None:
        self._search_bar = QFrame(self)
        self._search_bar.setObjectName("ReaderSearchBar")
        self._search_bar.setFixedSize(332, 38)
        row = QHBoxLayout(self._search_bar)
        row.setContentsMargins(10, 4, 6, 4)
        row.setSpacing(4)

        self._search_input = QLineEdit(self._search_bar)
        self._search_input.setPlaceholderText("Find in document…")
        self._search_input.setFont(theme.make_font(size_px=12))
        self._search_input.textChanged.connect(self._on_search_text_changed)
        self._search_input.returnPressed.connect(lambda: self._step_search(1))
        row.addWidget(self._search_input, 1)

        self._search_count_lbl = QLabel("", self._search_bar)
        self._search_count_lbl.setFont(theme.make_font(size_px=11, tabular=True))
        self._search_count_lbl.setMinimumWidth(42)
        self._search_count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self._search_count_lbl)

        self._search_prev_btn = self._icon_btn("Previous match", self._search_bar, size=24)
        self._search_prev_btn.clicked.connect(lambda: self._step_search(-1))
        row.addWidget(self._search_prev_btn)

        self._search_next_btn = self._icon_btn("Next match", self._search_bar, size=24)
        self._search_next_btn.clicked.connect(lambda: self._step_search(1))
        row.addWidget(self._search_next_btn)

        self._search_close_btn = self._icon_btn("Close search (Esc)", self._search_bar, size=24)
        self._search_close_btn.clicked.connect(self.close_search)
        row.addWidget(self._search_close_btn)

        self._search_bar.hide()

    def _build_bottom_bar(self) -> None:
        self._bottom_bar = QFrame(self)
        self._bottom_bar.setObjectName("ReaderBottomBar")
        self._bottom_bar.setFixedHeight(self.BOTTOM_BAR_H)
        self._bot_eff = QGraphicsOpacityEffect(self._bottom_bar)
        self._bot_eff.setOpacity(1.0)
        self._bottom_bar.setGraphicsEffect(self._bot_eff)

        row = QHBoxLayout(self._bottom_bar)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(10)

        self._prev_page_btn = self._icon_btn("Previous page", self._bottom_bar, size=24)
        self._prev_page_btn.clicked.connect(lambda: self.go_to_page(self._current_page - 1))
        row.addWidget(self._prev_page_btn)

        self._page_prefix_lbl = QLabel("p.", self._bottom_bar)
        self._page_prefix_lbl.setFont(theme.make_font(size_px=12))
        row.addWidget(self._page_prefix_lbl)

        self._page_input = QLineEdit("1", self._bottom_bar)
        self._page_input.setFixedWidth(48)
        self._page_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_input.setFont(theme.make_font(size_px=12, tabular=True))
        self._page_input.setValidator(QIntValidator(1, 99999, self._page_input))
        self._page_input.returnPressed.connect(self._on_page_input_submitted)
        row.addWidget(self._page_input)

        self._page_total_lbl = QLabel("/ 1", self._bottom_bar)
        self._page_total_lbl.setFont(theme.make_font(size_px=12, tabular=True))
        row.addWidget(self._page_total_lbl)

        self._next_page_btn = self._icon_btn("Next page", self._bottom_bar, size=24)
        self._next_page_btn.clicked.connect(lambda: self.go_to_page(self._current_page + 1))
        row.addWidget(self._next_page_btn)

        self._scrub = _InteractiveScrubBar(self._bottom_bar)
        self._scrub.seek_ratio.connect(self._on_scrub_seek)
        row.addWidget(self._scrub, 1)

        self._pct_lbl = QLabel("0%", self._bottom_bar)
        self._pct_lbl.setFont(theme.make_font(size_px=11, tabular=True))
        self._pct_lbl.setMinimumWidth(34)
        self._pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self._pct_lbl)

        self._note_btn = QPushButton("Note", self._bottom_bar)
        self._note_btn.setProperty("variant", "ghost")
        self._note_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._note_btn.setFont(theme.make_font(size_px=11))
        self._note_btn.clicked.connect(self._edit_current_bookmark_note)
        self._note_btn.hide()
        row.addWidget(self._note_btn)

        self._bottom_bar.installEventFilter(self)

    def _icon_btn(self, tooltip: str, parent: QWidget, size: int = 28) -> QPushButton:
        btn = QPushButton(parent)
        btn.setProperty("variant", "icon")
        btn.setFixedSize(size, size)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setToolTip(tooltip)
        return btn

    # ------------------------------------------------------------------
    # Document Open / Close / State Persistence
    # ------------------------------------------------------------------
    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._ribbon.set_reduce_motion(reduce)
        self._scrim.set_reduce_motion(reduce)

    def active_doc_id(self) -> int | None:
        return int(self._doc["id"]) if self._doc is not None else None

    def open_document(self, doc_id: int) -> bool:
        self.save_position_now()
        self.close_drawers(animate=False)
        self.close_search()

        doc = self._db.get_document(doc_id)
        if doc is None:
            self.toast_requested.emit("Document record not found.", True)
            return False
        pdf_path = paths.resolve_upload(doc["filename"])
        if not pdf_path.exists():
            self.toast_requested.emit("Managed PDF file is missing from data/uploads/.", True)
            return False

        # Close previous session cleanly
        old_session = self._session
        self._generation += 1
        try:
            session = pdf_engine.PdfSession(doc_id, pdf_path, generation=self._generation)
        except Exception as exc:
            self.toast_requested.emit(f"Could not open PDF: {exc}", True)
            return False
        if old_session is not None:
            old_session.close()

        self._session = session
        self._doc = doc
        self._cache.clear()

        # Sync page count if needed
        if int(doc.get("page_count") or 0) != session.page_count:
            self._db.update_document_state(doc_id, page_count=session.page_count)
            doc["page_count"] = session.page_count

        # Load per-document saved preferences (Book vs Module defaults were saved on import)
        self._current_page = max(1, min(session.page_count, int(doc.get("current_page") or 1)))
        self._scroll_ratio = max(0.0, min(1.0, float(doc.get("scroll_ratio") or 0.0)))
        self._zoom = max(0.25, min(3.5, float(doc.get("zoom") or 1.0)))
        self._fit_mode = doc.get("fit_mode") or ("fit_width" if doc.get("category") == "module" else "fit_column")
        if self._fit_mode not in ("fit_column", "fit_width", "fit_page"):
            self._fit_mode = "fit_column"
        self._view_mode = doc.get("view_mode") or "continuous"
        if self._view_mode not in ("continuous", "single"):
            self._view_mode = "continuous"
        self._theme_key = doc.get("theme") or ("white" if doc.get("category") == "module" else "paper")
        self._night_invert = bool(doc.get("night_invert"))

        now_iso = db.utc_now_iso()
        self._db.update_document_state(doc_id, last_opened_at=now_iso)
        doc["last_opened_at"] = now_iso

        self._title_lbl.setText(doc.get("title", "Untitled"))
        self._page_total_lbl.setText(f"/ {session.page_count}")
        self._page_input.setValidator(QIntValidator(1, session.page_count, self._page_input))
        self._page_input.setText(str(self._current_page))

        self._canvas.bind(session, self._generation, self._cache, self._night_invert)
        self._left_drawer.bind_session(
            doc_id,
            session,
            self._db.list_bookmarks(doc_id),
            self._current_page,
            self._night_invert,
        )
        self._right_drawer.populate(self._db.list_documents(sort_by="recent"), exclude_doc_id=doc_id)

        self._apply_theme()
        self._update_zoom_label()
        self._update_bookmark_ui(animate=False)

        self._pending_restore = (self._current_page, self._scroll_ratio)
        self._rebuild_layout(preserve_anchor=False)
        self._position_overlays()
        self.set_chrome_visible(True, animate=False)
        self._chrome_idle_timer.start()

        # Defer scroll restoration until ReaderView is visible and Qt finalizes viewport size
        if self.isVisible():
            QTimer.singleShot(0, self._apply_pending_restore)
        self._canvas.setFocus()
        return True

    def close_session(self) -> None:
        self.save_position_now()
        self._save_timer.stop()
        self._render_timer.stop()
        self._search_timer.stop()
        self._chrome_idle_timer.stop()
        self.close_drawers(animate=False)
        self.close_search()
        self._generation += 1
        self._cache.clear()
        self._canvas.bind(None, self._generation, self._cache, False)
        if self._session is not None:
            self._session.close()
            self._session = None
        self._doc = None

    def save_position_now(self) -> None:
        self._save_timer.stop()
        if self._doc is None or self._session is None:
            return
        page, ratio = self._capture_position()
        self._current_page = page
        self._scroll_ratio = ratio
        self._db.update_document_state(
            int(self._doc["id"]),
            current_page=page,
            scroll_ratio=ratio,
            zoom=self._zoom,
            fit_mode=self._fit_mode,
            view_mode=self._view_mode,
            theme=self._theme_key,
            night_invert=self._night_invert,
        )

    def _schedule_save(self) -> None:
        self._save_timer.start()

    def _notify_activity(self) -> None:
        self.user_activity.emit()

    # ------------------------------------------------------------------
    # Theme Styling
    # ------------------------------------------------------------------
    def _apply_theme(self) -> None:
        rt = theme.get_reader_theme(self._theme_key)
        self._theme = rt
        self._scroll.setStyleSheet(
            f"QScrollArea {{ background: {rt.surround}; border: none; }}"
            + theme.build_reader_scrollbar_qss(rt)
        )
        self._canvas.set_theme(rt)
        self._canvas.set_night_invert(self._night_invert)
        self._ribbon.set_theme(rt)
        self._left_drawer.apply_theme(rt)
        self._right_drawer.apply_theme(rt)
        if self._doc is not None:
            self._right_drawer.populate(self._db.list_documents(sort_by="recent"), exclude_doc_id=int(self._doc["id"]))

        hover_bg = "rgba(234,229,220,0.09)" if rt.key == "night" else "rgba(30,28,25,0.06)"
        bar_style = (
            f"QFrame#ReaderTopBar {{ background: {rt.chrome_bg}; border-bottom: 1px solid {rt.chrome_border}; }}"
            f"QFrame#ReaderBottomBar {{ background: {rt.chrome_bg}; border-top: 1px solid {rt.chrome_border}; }}"
            f"QFrame#ReaderSearchBar {{ background: {rt.chrome_bg}; border: 1px solid {rt.chrome_border}; border-radius: 4px; }}"
            f"QLabel {{ color: {rt.ink}; background: transparent; }}"
            f"QPushButton {{ color: {rt.ink}; background: transparent; border: none; border-radius: 3px; }}"
            f"QPushButton:hover {{ background: {hover_bg}; }}"
            f"QLineEdit {{ background: {rt.surface}; color: {rt.ink}; border: 1px solid {rt.chrome_border}; "
            f"border-radius: 3px; padding: 2px 6px; }}"
        )
        self._top_bar.setStyleSheet(bar_style)
        self._bottom_bar.setStyleSheet(bar_style)
        self._search_bar.setStyleSheet(bar_style)

        self._title_lbl.setStyleSheet(f"color: {rt.ink};")
        self._page_prefix_lbl.setStyleSheet(f"color: {rt.muted};")
        self._page_total_lbl.setStyleSheet(f"color: {rt.muted};")
        self._pct_lbl.setStyleSheet(f"color: {rt.muted};")
        self._search_count_lbl.setStyleSheet(f"color: {rt.muted};")
        self._back_btn.setIcon(theme.svg_icon("arrow_left", rt.ink, 14))
        self._back_btn.setStyleSheet(f"color: {rt.ink}; padding: 4px 8px;")
        self._left_btn.setIcon(theme.svg_icon("sidebar_left", rt.muted, 15))
        self._view_btn.setIcon(
            theme.svg_icon("continuous" if self._view_mode == "continuous" else "single_page", rt.muted, 15)
        )
        self._zoom_out_btn.setIcon(theme.svg_icon("minus", rt.muted, 14))
        self._zoom_in_btn.setIcon(theme.svg_icon("plus", rt.muted, 14))
        self._zoom_lbl.setStyleSheet(f"color: {rt.muted}; padding: 3px 6px; border-radius: 3px;")
        self._search_btn.setIcon(theme.svg_icon("search", rt.muted, 15))
        self._switcher_btn.setIcon(theme.svg_icon("switcher", rt.muted, 15))
        self._prev_page_btn.setIcon(theme.svg_icon("chevron_left", rt.muted, 14))
        self._next_page_btn.setIcon(theme.svg_icon("chevron_right", rt.muted, 14))
        self._search_prev_btn.setIcon(theme.svg_icon("chevron_up", rt.muted, 13))
        self._search_next_btn.setIcon(theme.svg_icon("chevron_down", rt.muted, 13))
        self._search_close_btn.setIcon(theme.svg_icon("close", rt.muted, 13))
        self._note_btn.setStyleSheet(f"color: {rt.accent}; padding: 2px 6px;")

        inv_color = rt.accent if self._night_invert else rt.muted
        self._invert_btn.setIcon(theme.svg_icon("invert", inv_color, 14))
        self._scrub.set_colors(rt.chrome_border, rt.accent)

        for key, btn in self._theme_btns.items():
            if key == self._theme_key:
                btn.setStyleSheet(
                    f"QPushButton {{ color: {rt.accent}; background: {hover_bg}; "
                    f"padding: 3px 7px; border-radius: 3px; font-weight: 500; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ color: {rt.muted}; background: transparent; "
                    f"padding: 3px 7px; border-radius: 3px; }}"
                    f"QPushButton:hover {{ color: {rt.ink}; background: {hover_bg}; }}"
                )

    def _set_theme(self, key: str) -> None:
        if key not in theme.READER_THEMES:
            return
        self._theme_key = key
        # Leaving Night disables invert automatically only if user didn't want inverted bright paper?
        # Keep toggle explicit so user is always in control; just default-off when switching away from Night.
        if key != "night" and self._night_invert:
            self._night_invert = False
            self._left_drawer.set_night_invert(False)
        self._apply_theme()
        self._render_timer.start()
        self._schedule_save()

    def _toggle_night_invert(self) -> None:
        self._night_invert = not self._night_invert
        self._left_drawer.set_night_invert(self._night_invert)
        self._apply_theme()
        self._render_timer.start()
        self._schedule_save()

    # ------------------------------------------------------------------
    # Deterministic Page Layout & Exact Scroll-Ratio Restoration
    # ------------------------------------------------------------------
    def _compute_base_scale(self, page_num: int, vp_w: float, vp_h: float) -> float:
        assert self._session is not None
        w_pt, h_pt = self._session.page_size_pt(page_num)
        if self._fit_mode == "fit_width":
            target_w = max(260.0, vp_w - 48.0)
            return target_w / max(1.0, w_pt)
        if self._fit_mode == "fit_page":
            target_w = max(260.0, vp_w - 64.0)
            target_h = max(240.0, vp_h - (PAD_TOP + PAD_BOTTOM))
            return min(target_w / max(1.0, w_pt), target_h / max(1.0, h_pt))
        # fit_column (default for books): centered comfortable reading column
        target_w = max(260.0, min(BOOK_COLUMN_MAX_W, vp_w - 84.0))
        return target_w / max(1.0, w_pt)

    def _rebuild_layout(self, *, preserve_anchor: bool = True) -> None:
        if self._session is None:
            return
        vp_w = max(320.0, float(self._scroll.viewport().width()))
        vp_h = max(260.0, float(self._scroll.viewport().height()))
        anchor = self._capture_position() if preserve_anchor else None

        layouts: list[tuple[int, QRectF, float]] = []
        max_w = vp_w
        if self._view_mode == "single":
            pno = max(1, min(self._session.page_count, self._current_page))
            w_pt, h_pt = self._session.page_size_pt(pno)
            scale = self._compute_base_scale(pno, vp_w, vp_h) * self._zoom
            pw = w_pt * scale
            ph = h_pt * scale
            canvas_w = int(round(max(vp_w, pw + 48.0)))
            canvas_h = int(round(max(vp_h, ph + PAD_TOP + PAD_BOTTOM)))
            x = (canvas_w - pw) / 2.0
            y = max(PAD_TOP, (canvas_h - ph) / 2.0)
            layouts.append((pno, QRectF(x, y, pw, ph), scale))
        else:
            # First pass computes scaled heights and widest page
            dims: list[tuple[int, float, float, float]] = []
            for pno in range(1, self._session.page_count + 1):
                w_pt, h_pt = self._session.page_size_pt(pno)
                scale = self._compute_base_scale(pno, vp_w, vp_h) * self._zoom
                pw = w_pt * scale
                ph = h_pt * scale
                dims.append((pno, pw, ph, scale))
                if pw + 48.0 > max_w:
                    max_w = pw + 48.0
            canvas_w = int(round(max_w))
            y = PAD_TOP
            for pno, pw, ph, scale in dims:
                x = (canvas_w - pw) / 2.0
                layouts.append((pno, QRectF(x, y, pw, ph), scale))
                y += ph + PAGE_GAP
            canvas_h = int(round(y - PAGE_GAP + PAD_BOTTOM))

        dpr = max(1.0, float(self.devicePixelRatioF()))
        scale_tag = f"{self._fit_mode}:{round(self._zoom, 3)}:{round(dpr, 2)}:{int(vp_w)}:{self._view_mode}"
        self._canvas.set_layouts(layouts, canvas_w, canvas_h, dpr, scale_tag)
        self._layouts = layouts

        if anchor is not None:
            self._restore_position_now(anchor[0], anchor[1])
        self._render_timer.start()

    def _capture_position(self) -> tuple[int, float]:
        if not self._layouts:
            return (self._current_page, self._scroll_ratio)
        vbar = self._scroll.verticalScrollBar()
        vy = float(vbar.value())
        max_v = float(vbar.maximum())

        if self._view_mode == "single":
            pno, rect, _ = self._layouts[0]
            vp_h = float(self._scroll.viewport().height())
            if rect.height() <= vp_h or max_v <= 0:
                return (pno, 0.0)
            ratio = (vy - rect.top()) / max(1.0, rect.height())
            return (pno, max(0.0, min(1.0, ratio)))

        if max_v > 0 and vy >= max_v - 1.0:
            last_pno = self._layouts[-1][0]
            return (last_pno, 1.0)

        for pno, rect, _ in self._layouts:
            if rect.bottom() >= vy + 18.0:
                if vy <= rect.top():
                    return (pno, 0.0)
                ratio = (vy - rect.top()) / max(1.0, rect.height())
                return (pno, max(0.0, min(1.0, ratio)))

        return (self._layouts[-1][0], 1.0)

    def _restore_position_now(self, target_page: int, scroll_ratio: float) -> None:
        if not self._layouts:
            return
        vbar = self._scroll.verticalScrollBar()
        vp_h = max(1, self._scroll.viewport().height())
        expected_max = max(0, self._canvas.height() - vp_h)
        if vbar.maximum() != expected_max:
            # Ensure QScrollArea's vertical range reflects the new canvas height immediately
            vbar.setRange(0, expected_max)
        self._restoring = True
        try:
            target_ratio = max(0.0, min(1.0, scroll_ratio))
            for pno, rect, _ in self._layouts:
                if pno == target_page:
                    if target_ratio <= 0.0005:
                        vy = 0 if target_page == 1 else max(0, int(round(rect.top() - 16.0)))
                    else:
                        vy = int(round(rect.top() + target_ratio * rect.height()))
                    vbar.setValue(max(0, min(expected_max, vy)))
                    self._current_page = target_page
                    self._scroll_ratio = target_ratio
                    break
        finally:
            self._restoring = False
        self._update_page_ui()

    def _apply_pending_restore(self) -> None:
        if self._pending_restore is None or self._session is None:
            return
        if not self.isVisible() or self._scroll.viewport().width() < 80 or self._scroll.viewport().height() < 80:
            return
        page, ratio = self._pending_restore
        self._pending_restore = None
        self._rebuild_layout(preserve_anchor=False)
        self._restore_position_now(page, ratio)
        self._ensure_visible_pages_rendered()

    # ------------------------------------------------------------------
    # Viewport-Aware Lazy Rendering
    # ------------------------------------------------------------------
    def _ensure_visible_pages_rendered(self) -> None:
        if self._session is None or not self._layouts:
            return
        vp = self._scroll.viewport()
        top_y = float(self._scroll.verticalScrollBar().value())
        bot_y = top_y + float(vp.height())

        visible_indices: list[int] = []
        for idx, (_pno, rect, _scale) in enumerate(self._layouts):
            if rect.bottom() >= top_y and rect.top() <= bot_y:
                visible_indices.append(idx)

        if not visible_indices:
            first_i, last_i = 0, min(len(self._layouts) - 1, 1)
        else:
            first_i = max(0, visible_indices[0] - 2)
            last_i = min(len(self._layouts) - 1, visible_indices[-1] + 2)

        for idx in range(first_i, last_i + 1):
            pno, _rect, scale = self._layouts[idx]
            self._canvas.cache_has_or_request(pno, scale, self._pool, self._on_page_rendered)

        # In single-page mode, gently preload ±1 adjacent page into cache
        if self._view_mode == "single" and self._layouts:
            cur_pno, _rect, cur_scale = self._layouts[0]
            for neighbor in (cur_pno - 1, cur_pno + 1):
                if 1 <= neighbor <= self._session.page_count:
                    self._canvas.cache_has_or_request(neighbor, cur_scale, self._pool, self._on_page_rendered)

    def _on_page_rendered(self, gen: int, pno: int, key_tag: str, img: QImage, key: tuple) -> None:
        self._canvas.mark_render_done(key)
        if gen != self._generation or self._session is None:
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(dpr)
        self._cache.put(key, pm)
        self._canvas.update()

    # ------------------------------------------------------------------
    # Navigation, Zoom & View Modes
    # ------------------------------------------------------------------
    def _on_scrolled(self, _value: int) -> None:
        if self._restoring or self._session is None:
            return
        self._notify_activity()
        prev_page = self._current_page
        page, ratio = self._capture_position()
        self._current_page = page
        self._scroll_ratio = ratio
        self._update_page_ui()
        if page != prev_page:
            self._update_bookmark_ui(animate=False)
            self._left_drawer.set_current_page(page)
            self.current_page_changed.emit(page)
        self._render_timer.start()
        self._schedule_save()

    def _update_page_ui(self) -> None:
        if self._session is None:
            return
        if not self._page_input.hasFocus():
            self._page_input.setText(str(self._current_page))
        prog = db.compute_progress(
            {
                "last_opened_at": "1",
                "page_count": self._session.page_count,
                "current_page": self._current_page,
                "scroll_ratio": self._scroll_ratio,
            }
        )
        self._scrub.set_value(prog)
        self._pct_lbl.setText(f"{int(round(prog * 100))}%")

    def _update_zoom_label(self) -> None:
        fit_short = {"fit_column": "Col", "fit_width": "Wid", "fit_page": "Pg"}.get(self._fit_mode, "")
        pct = int(round(self._zoom * 100))
        self._zoom_lbl.setText(f"{pct}%" if abs(self._zoom - 1.0) > 0.01 else f"{pct}% {fit_short}")

    def go_to_page(self, page_number: int, *, close_drawer: bool = False) -> None:
        if self._session is None:
            return
        target = max(1, min(self._session.page_count, int(page_number)))
        self._notify_activity()
        self._current_page = target
        self._scroll_ratio = 0.0
        if self._view_mode == "single":
            self._rebuild_layout(preserve_anchor=False)
            self._restore_position_now(target, 0.0)
        else:
            self._restore_position_now(target, 0.0)
        self._update_bookmark_ui(animate=False)
        self._left_drawer.set_current_page(target)
        self.current_page_changed.emit(target)
        self._render_timer.start()
        self._schedule_save()
        if close_drawer:
            self.close_drawers()

    def _on_page_input_submitted(self) -> None:
        if self._session is None:
            return
        try:
            num = int(self._page_input.text().strip())
        except ValueError:
            self._page_input.setText(str(self._current_page))
            return
        self.go_to_page(num)
        self._canvas.setFocus()

    def _on_scrub_seek(self, ratio: float) -> None:
        if self._session is None:
            return
        target = max(1, min(self._session.page_count, int(ratio * self._session.page_count) + 1))
        self.go_to_page(target)

    def _step_zoom(self, direction: int) -> None:
        steps = [0.5, 0.67, 0.75, 0.85, 1.0, 1.15, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]
        cur = self._zoom
        if direction > 0:
            nxt = next((s for s in steps if s > cur + 0.02), steps[-1])
        else:
            nxt = next((s for s in reversed(steps) if s < cur - 0.02), steps[0])
        self._zoom = nxt
        self._update_zoom_label()
        self._rebuild_layout(preserve_anchor=True)
        self._schedule_save()

    def _cycle_fit_mode(self) -> None:
        order = ("fit_column", "fit_width", "fit_page")
        idx = order.index(self._fit_mode) if self._fit_mode in order else 0
        self._fit_mode = order[(idx + 1) % len(order)]
        self._zoom = 1.0
        self._update_zoom_label()
        self._rebuild_layout(preserve_anchor=True)
        self._schedule_save()

    def _toggle_view_mode(self) -> None:
        anchor = self._capture_position()
        self._view_mode = "single" if self._view_mode == "continuous" else "continuous"
        self._current_page = anchor[0]
        self._apply_theme()
        self._rebuild_layout(preserve_anchor=False)
        self._restore_position_now(anchor[0], anchor[1] if self._view_mode == "continuous" else 0.0)
        self._schedule_save()

    def _smooth_scroll_by(self, dy: int) -> None:
        vbar = self._scroll.verticalScrollBar()
        target = max(0, min(vbar.maximum(), vbar.value() + dy))
        if self._reduce_motion:
            vbar.setValue(target)
            return
        if self._smooth_scroll_anim is not None:
            self._smooth_scroll_anim.stop()
        anim = QPropertyAnimation(vbar, b"value", self)
        anim.setDuration(140)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(vbar.value())
        anim.setEndValue(target)
        anim.start()
        self._smooth_scroll_anim = anim

    # ------------------------------------------------------------------
    # Bookmarks
    # ------------------------------------------------------------------
    def _update_bookmark_ui(self, *, animate: bool = False) -> None:
        if self._doc is None:
            return
        bm = self._db.get_bookmark(int(self._doc["id"]), self._current_page)
        active = bm is not None
        self._ribbon.set_active(active, animate=animate)
        self._note_btn.setVisible(active)
        if active:
            note = str(bm.get("note") or "")
            self._note_btn.setText("Edit note" if note else "Add note")

    def toggle_bookmark(self) -> None:
        if self._doc is None:
            return
        doc_id = int(self._doc["id"])
        added = self._db.toggle_bookmark(doc_id, self._current_page)
        self._update_bookmark_ui(animate=True)
        self._left_drawer.set_bookmarks(self._db.list_bookmarks(doc_id))
        self.toast_requested.emit(
            f"Bookmarked page {self._current_page}" if added else f"Removed bookmark on page {self._current_page}",
            False,
        )

    def _edit_current_bookmark_note(self) -> None:
        if self._doc is None:
            return
        doc_id = int(self._doc["id"])
        bm = self._db.get_bookmark(doc_id, self._current_page)
        if bm is None:
            self._db.toggle_bookmark(doc_id, self._current_page)
            self._update_bookmark_ui(animate=True)
            bm = self._db.get_bookmark(doc_id, self._current_page)
        initial = str(bm.get("note") or "") if bm else ""
        show_text_popover(
            self._ribbon,
            label=f"Bookmark note · page {self._current_page}",
            initial_text=initial,
            placeholder="Optional one-line note",
            allow_empty=True,
            on_submit=lambda txt: self._on_bookmark_note_updated(self._current_page, txt),
        )

    def _on_bookmark_note_updated(self, page_number: int, note: str) -> None:
        if self._doc is None:
            return
        doc_id = int(self._doc["id"])
        self._db.update_bookmark_note(doc_id, page_number, note)
        self._left_drawer.set_bookmarks(self._db.list_bookmarks(doc_id))
        self._update_bookmark_ui(animate=False)

    def _on_bookmark_deleted(self, bookmark_id: int, _page_number: int) -> None:
        if self._doc is None:
            return
        self._db.delete_bookmark(bookmark_id)
        self._left_drawer.set_bookmarks(self._db.list_bookmarks(int(self._doc["id"])))
        self._update_bookmark_ui(animate=False)

    # ------------------------------------------------------------------
    # Search (Ctrl+F / '/')
    # ------------------------------------------------------------------
    def open_search(self) -> None:
        self._search_bar.show()
        self._position_overlays()
        self.set_chrome_visible(True, animate=True)
        self._chrome_idle_timer.stop()
        self._search_input.selectAll()
        self._search_input.setFocus()

    def close_search(self) -> None:
        if not self._search_bar.isVisible():
            return
        self._search_gen += 1
        self._search_timer.stop()
        self._search_bar.hide()
        self._search_hits = []
        self._search_idx = -1
        self._search_count_lbl.setText("")
        self._canvas.set_search_results([], -1)
        self._canvas.setFocus()
        self._chrome_idle_timer.start()

    def _on_search_text_changed(self, _text: str) -> None:
        self._search_timer.start()

    def _run_search(self) -> None:
        if self._session is None:
            return
        query = self._search_input.text().strip()
        self._search_gen += 1
        sgen = self._search_gen
        if not query:
            self._search_hits = []
            self._search_idx = -1
            self._search_count_lbl.setText("")
            self._canvas.set_search_results([], -1)
            return
        self._search_count_lbl.setText("…")
        worker = pdf_engine.SearchWorker(
            session=self._session,
            generation=sgen,
            query=query,
            cancel_check=lambda g=sgen: g != self._search_gen or self._session is None,
        )
        self._search_signals[sgen] = worker.signals
        worker.signals.finished.connect(self._on_search_finished)
        self._pool.start(worker)

    def _on_search_finished(self, sgen: int, _query: str, hits: list) -> None:
        self._search_signals.pop(sgen, None)
        if sgen != self._search_gen:
            return
        self._search_hits = hits
        if not hits:
            self._search_idx = -1
            self._search_count_lbl.setText("0 / 0")
            self._canvas.set_search_results([], -1)
            return
        # Jump to first hit on or after current page
        first = next((i for i, (pno, _) in enumerate(hits) if pno >= self._current_page), 0)
        self._search_idx = first
        self._search_count_lbl.setText(f"{first + 1} / {len(hits)}")
        self._canvas.set_search_results(hits, first)
        self._scroll_to_hit(first)

    def _step_search(self, delta: int) -> None:
        if not self._search_hits:
            return
        self._search_idx = (self._search_idx + delta) % len(self._search_hits)
        self._search_count_lbl.setText(f"{self._search_idx + 1} / {len(self._search_hits)}")
        self._canvas.set_active_search_index(self._search_idx)
        self._scroll_to_hit(self._search_idx)

    def _scroll_to_hit(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._search_hits):
            return
        pno, (_x0, y0, _x1, _y1) = self._search_hits[idx]
        if self._view_mode == "single" and pno != self._current_page:
            self.go_to_page(pno)
        for lpno, rect, scale in self._layouts:
            if lpno == pno:
                hit_y = rect.top() + y0 * scale
                vp_h = self._scroll.viewport().height()
                vbar = self._scroll.verticalScrollBar()
                vbar.setValue(max(0, min(vbar.maximum(), int(round(hit_y - vp_h * 0.35)))))
                break

    # ------------------------------------------------------------------
    # Slide-Over Drawers
    # ------------------------------------------------------------------
    def toggle_left_drawer(self) -> None:
        if self._active_drawer == "left":
            self.close_drawers()
        else:
            self._open_drawer("left")

    def toggle_quick_switcher(self) -> None:
        if self._active_drawer == "right":
            self.close_drawers()
        else:
            if self._doc is not None:
                self._right_drawer.populate(self._db.list_documents(sort_by="recent"), exclude_doc_id=int(self._doc["id"]))
            self._open_drawer("right")

    def _open_drawer(self, side: str) -> None:
        self._active_drawer = side
        self.set_chrome_visible(True, animate=True)
        self._chrome_idle_timer.stop()
        self._scrim.setGeometry(self.rect())
        self._scrim.raise_()
        self._scrim.set_active(True)

        if side == "left":
            self._right_drawer.hide()
            self._left_drawer.setFixedHeight(self.height())
            self._left_drawer.raise_()
            self._left_drawer.show()
            self._left_drawer.on_opened()
            self._slide_widget(self._left_drawer, -self._left_drawer.width(), 0)
        else:
            self._left_drawer.hide()
            self._right_drawer.setFixedHeight(self.height())
            self._right_drawer.raise_()
            self._right_drawer.show()
            self._slide_widget(self._right_drawer, self.width(), self.width() - self._right_drawer.width())

    def close_drawers(self, *, animate: bool = True) -> None:
        if self._active_drawer is None:
            self._left_drawer.hide()
            self._right_drawer.hide()
            self._scrim.set_active(False)
            return
        side = self._active_drawer
        self._active_drawer = None
        self._scrim.set_active(False)

        if side == "left":
            if not animate or self._reduce_motion:
                self._left_drawer.hide()
            else:
                self._slide_widget(
                    self._left_drawer,
                    self._left_drawer.x(),
                    -self._left_drawer.width(),
                    hide_on_done=True,
                )
        else:
            if not animate or self._reduce_motion:
                self._right_drawer.hide()
            else:
                self._slide_widget(
                    self._right_drawer,
                    self._right_drawer.x(),
                    self.width(),
                    hide_on_done=True,
                )
        self._chrome_idle_timer.start()

    def _slide_widget(self, widget: QWidget, start_x: int, end_x: int, *, hide_on_done: bool = False) -> None:
        if self._drawer_anim is not None:
            self._drawer_anim.stop()
        if self._reduce_motion:
            widget.move(end_x, 0)
            if hide_on_done:
                widget.hide()
            return
        widget.move(start_x, 0)
        anim = QPropertyAnimation(widget, b"pos", self)
        anim.setDuration(theme.MOTION_NORMAL)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(QPoint(start_x, 0))
        anim.setEndValue(QPoint(end_x, 0))
        if hide_on_done:
            anim.finished.connect(lambda w=widget: w.hide() if self._active_drawer is None else None)
        anim.start()
        self._drawer_anim = anim

    def _on_quick_switch(self, target_doc_id: int) -> None:
        self.close_drawers(animate=False)
        self.switch_document_requested.emit(target_doc_id)

    # ------------------------------------------------------------------
    # Auto-Hiding Chrome
    # ------------------------------------------------------------------
    def _on_canvas_center_click(self) -> None:
        if self._active_drawer is not None:
            self.close_drawers()
            return
        if self._search_bar.isVisible():
            return
        self.set_chrome_visible(not self._chrome_visible, animate=True)
        if self._chrome_visible:
            self._chrome_idle_timer.start()

    def set_chrome_visible(self, visible: bool, *, animate: bool = True) -> None:
        self._chrome_visible = visible
        top_target_y = 0 if visible else -6
        bot_target_y = self.height() - self.BOTTOM_BAR_H + (0 if visible else 6)
        alpha_target = 1.0 if visible else 0.0

        if self._bar_anim_group is not None:
            self._bar_anim_group.stop()

        if visible:
            self._top_bar.show()
            self._bottom_bar.show()
            self._top_bar.raise_()
            self._bottom_bar.raise_()
            self._ribbon.raise_()
            if self._search_bar.isVisible():
                self._search_bar.raise_()

        if not animate or self._reduce_motion:
            self._top_bar.move(0, top_target_y)
            self._bottom_bar.move(0, bot_target_y)
            self._ribbon.move(self.width() - self._ribbon.width() - 18, self.TOP_BAR_H if visible else 0)
            self._top_eff.setOpacity(alpha_target)
            self._bot_eff.setOpacity(alpha_target)
            if not visible:
                self._top_bar.hide()
                self._bottom_bar.hide()
            return

        group = QParallelAnimationGroup(self)
        for widget, eff, ty in (
            (self._top_bar, self._top_eff, top_target_y),
            (self._bottom_bar, self._bot_eff, bot_target_y),
        ):
            pa = QPropertyAnimation(widget, b"pos", group)
            pa.setDuration(theme.MOTION_FAST)
            pa.setEasingCurve(QEasingCurve.Type.OutCubic)
            pa.setStartValue(widget.pos())
            pa.setEndValue(QPoint(0, ty))
            oa = QPropertyAnimation(eff, b"opacity", group)
            oa.setDuration(theme.MOTION_FAST)
            oa.setEasingCurve(QEasingCurve.Type.OutCubic)
            oa.setStartValue(eff.opacity())
            oa.setEndValue(alpha_target)
            group.addAnimation(pa)
            group.addAnimation(oa)

        rx = self.width() - self._ribbon.width() - 18
        rib_anim = QPropertyAnimation(self._ribbon, b"pos", group)
        rib_anim.setDuration(theme.MOTION_FAST)
        rib_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        rib_anim.setStartValue(self._ribbon.pos())
        rib_anim.setEndValue(QPoint(rx, self.TOP_BAR_H if visible else 0))
        group.addAnimation(rib_anim)

        def _after() -> None:
            if not self._chrome_visible:
                self._top_bar.hide()
                self._bottom_bar.hide()

        group.finished.connect(_after)
        group.start()
        self._bar_anim_group = group

    def _auto_hide_chrome(self) -> None:
        if self._active_drawer is not None or self._search_bar.isVisible() or self._page_input.hasFocus():
            return
        local_pos = self.mapFromGlobal(self.cursor().pos())
        if self.rect().contains(local_pos):
            if local_pos.y() <= self.TOP_BAR_H + 10 or local_pos.y() >= self.height() - self.BOTTOM_BAR_H - 10:
                self._chrome_idle_timer.start()
                return
        self.set_chrome_visible(False, animate=True)

    # ------------------------------------------------------------------
    # Event Handling & Keyboard Shortcuts
    # ------------------------------------------------------------------
    def _position_overlays(self) -> None:
        w, h = self.width(), self.height()
        self._top_bar.setFixedWidth(w)
        self._bottom_bar.setFixedWidth(w)
        if self._chrome_visible:
            self._top_bar.move(0, 0)
            self._bottom_bar.move(0, h - self.BOTTOM_BAR_H)
        self._search_bar.move(max(12, w - self._search_bar.width() - 56), self.TOP_BAR_H + 8)
        self._ribbon.move(w - self._ribbon.width() - 18, self.TOP_BAR_H if self._chrome_visible else 0)
        self._ribbon.raise_()
        self._scrim.setGeometry(self.rect())
        if self._active_drawer == "left":
            self._left_drawer.setFixedHeight(h)
            self._left_drawer.move(0, 0)
        elif self._active_drawer == "right":
            self._right_drawer.setFixedHeight(h)
            self._right_drawer.move(w - self._right_drawer.width(), 0)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        etype = event.type()
        if etype in (QEvent.Type.MouseMove, QEvent.Type.Wheel, QEvent.Type.KeyPress):
            self._notify_activity()
        if etype == QEvent.Type.KeyPress and obj in (self._canvas, self._scroll.viewport()):
            if self._handle_reader_key(event):
                return True
        if etype == QEvent.Type.MouseMove and obj in (self._canvas, self._scroll.viewport()):
            local_pt = self.mapFromGlobal(event.globalPosition().toPoint())
            y = local_pt.y()
            if y <= self.TOP_BAR_H + 8 or y >= self.height() - self.BOTTOM_BAR_H - 8:
                if not self._chrome_visible:
                    self.set_chrome_visible(True, animate=True)
                self._chrome_idle_timer.start()
            elif self._chrome_visible and not self._search_bar.isVisible() and self._active_drawer is None:
                self._chrome_idle_timer.start()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._position_overlays()
        if self._session is not None:
            if self._pending_restore is not None:
                self._apply_pending_restore()
            else:
                self._rebuild_layout(preserve_anchor=True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._position_overlays()
        if self._pending_restore is not None:
            QTimer.singleShot(0, self._apply_pending_restore)

    def _handle_reader_key(self, event) -> bool:
        key = event.key()
        mods = event.modifiers()

        focused = QGuiApplication.focusObject()
        in_text_input = isinstance(focused, QLineEdit)

        if key == Qt.Key.Key_Escape:
            if self._search_bar.isVisible():
                self.close_search()
            elif self._active_drawer is not None:
                self.close_drawers()
            elif self._canvas.clear_selection():
                pass
            else:
                self.back_requested.emit()
            event.accept()
            return True

        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_F:
            self.open_search()
            event.accept()
            return True

        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_C:
            if self._canvas.copy_selection():
                event.accept()
                return True

        if in_text_input:
            return False

        if key == Qt.Key.Key_Slash:
            self.open_search()
        elif key == Qt.Key.Key_F:
            self.set_chrome_visible(not self._chrome_visible, animate=True)
            if self._chrome_visible:
                self._chrome_idle_timer.start()
        elif key == Qt.Key.Key_B:
            self.toggle_bookmark()
        elif key == Qt.Key.Key_S:
            self.toggle_quick_switcher()
        elif key == Qt.Key.Key_J:
            if self._view_mode == "single":
                self.go_to_page(self._current_page + 1)
            else:
                self._smooth_scroll_by(140)
        elif key == Qt.Key.Key_K:
            if self._view_mode == "single":
                self.go_to_page(self._current_page - 1)
            else:
                self._smooth_scroll_by(-140)
        elif key == Qt.Key.Key_Left:
            if self._view_mode == "single":
                self.go_to_page(self._current_page - 1)
            else:
                return False
        elif key == Qt.Key.Key_Right:
            if self._view_mode == "single":
                self.go_to_page(self._current_page + 1)
            else:
                return False
        elif key in (Qt.Key.Key_PageDown, Qt.Key.Key_Space):
            if self._view_mode == "single":
                self.go_to_page(self._current_page + 1)
            else:
                self._smooth_scroll_by(int(self._scroll.viewport().height() * 0.85))
        elif key == Qt.Key.Key_PageUp:
            if self._view_mode == "single":
                self.go_to_page(self._current_page - 1)
            else:
                self._smooth_scroll_by(-int(self._scroll.viewport().height() * 0.85))
        elif key == Qt.Key.Key_Home:
            self.go_to_page(1)
        elif key == Qt.Key.Key_End and self._session is not None:
            self.go_to_page(self._session.page_count)
        else:
            return False
        event.accept()
        return True

    def keyPressEvent(self, event) -> None:  # noqa: N802
        self._notify_activity()
        if not self._handle_reader_key(event):
            super().keyPressEvent(event)
