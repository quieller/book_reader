from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import db
import pdf_engine
import theme
from widgets.common import HairlineRule, QuietSegmentedSwitch, show_text_popover
from widgets.cover_card import _draw_cover_art, fit_rect_bottom_aligned, load_cover_pixmap


class ScrimOverlay(QWidget):
    """Soft dimming overlay behind slide-over drawers."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reduce_motion = False
        self._showing = False
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(theme.MOTION_FAST)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._after_anim)
        self.hide()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def set_active(self, active: bool) -> None:
        if active == self._showing:
            return
        self._showing = active
        self._anim.stop()
        if active:
            self.show()
            if self._reduce_motion:
                self._effect.setOpacity(1.0)
            else:
                self._anim.setStartValue(self._effect.opacity())
                self._anim.setEndValue(1.0)
                self._anim.start()
        else:
            if self._reduce_motion:
                self._effect.setOpacity(0.0)
                self.hide()
            else:
                self._anim.setStartValue(self._effect.opacity())
                self._anim.setEndValue(0.0)
                self._anim.start()

    def _after_anim(self) -> None:
        if not self._showing:
            self.hide()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(20, 18, 15, 68))
        p.end()


class _LazyThumbItem(QWidget):
    clicked = Signal(int)

    def __init__(self, page_number: int, aspect: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.page_number = page_number
        self._aspect = max(0.45, min(2.2, aspect))
        self._pixmap: QPixmap | None = None
        self._active = False
        self._theme = theme.get_reader_theme("paper")
        thumb_w = 128
        thumb_h = int(round(max(68, min(195, thumb_w / self._aspect))))
        self.thumb_w = thumb_w
        self.thumb_h = thumb_h
        self.setFixedSize(236, thumb_h + 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_theme(self, rt: theme.ReaderTheme) -> None:
        self._theme = rt
        self.update()

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_pixmap(self, pm: QPixmap | None) -> None:
        self._pixmap = pm
        self.update()

    def has_pixmap(self) -> bool:
        return self._pixmap is not None and not self._pixmap.isNull()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.page_number)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        x = (self.width() - self.thumb_w) / 2.0
        y = 4.0
        r = QRectF(x, y, self.thumb_w, self.thumb_h)

        p.fillRect(r, QColor("#282622" if self._theme.key == "night" else "#FFFFFF"))
        if self._pixmap is not None and not self._pixmap.isNull():
            p.drawPixmap(r.toRect(), self._pixmap)

        border_col = QColor(self._theme.accent) if self._active else QColor(self._theme.chrome_border)
        p.setPen(QPen(border_col, 1.8 if self._active else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))

        p.setFont(theme.make_font(size_px=11, tabular=True, weight=QFont.Weight.DemiBold if self._active else QFont.Weight.Normal))
        p.setPen(QColor(self._theme.accent if self._active else self._theme.muted))
        p.drawText(QRectF(0, r.bottom() + 4, self.width(), 16), Qt.AlignmentFlag.AlignCenter, str(self.page_number))
        p.end()


class LeftReaderDrawer(QFrame):
    """Collapsible left slide-over drawer: Contents | Bookmarks | Thumbnails."""

    jump_to_page = Signal(int)
    bookmark_note_updated = Signal(int, str)
    bookmark_deleted = Signal(int, int)  # bookmark_id, page_number
    close_requested = Signal()

    WIDTH = 286

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(self.WIDTH)
        self._theme = theme.get_reader_theme("paper")
        self._session: pdf_engine.PdfSession | None = None
        self._doc_id: int | None = None
        self._night_invert = False
        self._generation = 0
        self._thumb_cache = pdf_engine.LRUPixmapCache(max_bytes=16 * 1024 * 1024, max_items=80)
        self._thumb_in_flight: set[tuple[int, int, bool]] = set()
        self._live_signals: dict[tuple[int, int, bool], object] = {}
        self._thumb_items: dict[int, _LazyThumbItem] = {}
        self._current_page = 1
        self._pool = QThreadPool.globalInstance()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        top = QHBoxLayout()
        top.setContentsMargins(12, 10, 8, 8)
        top.setSpacing(6)
        self._tabs = QuietSegmentedSwitch(
            [("toc", "Contents"), ("bookmarks", "Bookmarks"), ("thumbs", "Pages")],
            initial_key="toc",
            font_px=11,
            parent=self,
        )
        self._tabs.changed.connect(self._on_tab_changed)
        top.addWidget(self._tabs)
        top.addStretch(1)

        self._close_btn = QPushButton(self)
        self._close_btn.setProperty("variant", "icon")
        self._close_btn.setFixedSize(26, 26)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_requested.emit)
        top.addWidget(self._close_btn)
        root.addLayout(top)

        self._rule = HairlineRule(self._theme.chrome_border, "h", self)
        root.addWidget(self._rule)

        self._stack = QStackedWidget(self)
        root.addWidget(self._stack, 1)

        # Tab 0: Contents (TOC)
        toc_wrap = QWidget(self)
        toc_l = QVBoxLayout(toc_wrap)
        toc_l.setContentsMargins(8, 8, 8, 8)
        self._toc_list = QListWidget(toc_wrap)
        self._toc_list.setFrameShape(QFrame.Shape.NoFrame)
        self._toc_list.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toc_list.itemClicked.connect(self._on_toc_clicked)
        toc_l.addWidget(self._toc_list)
        self._toc_empty = QLabel("No table of contents embedded.", toc_wrap)
        self._toc_empty.setFont(theme.make_font(serif=True, size_px=13, italic=True))
        self._toc_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toc_empty.setWordWrap(True)
        self._toc_empty.hide()
        toc_l.addWidget(self._toc_empty)
        self._stack.addWidget(toc_wrap)

        # Tab 1: Bookmarks
        bm_wrap = QWidget(self)
        bm_l = QVBoxLayout(bm_wrap)
        bm_l.setContentsMargins(8, 8, 8, 8)
        self._bm_scroll = QScrollArea(bm_wrap)
        self._bm_scroll.setWidgetResizable(True)
        self._bm_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._bm_inner = QWidget()
        self._bm_inner_layout = QVBoxLayout(self._bm_inner)
        self._bm_inner_layout.setContentsMargins(2, 2, 2, 2)
        self._bm_inner_layout.setSpacing(6)
        self._bm_inner_layout.addStretch(1)
        self._bm_scroll.setWidget(self._bm_inner)
        bm_l.addWidget(self._bm_scroll)
        self._bm_empty = QLabel("No bookmarks yet.\nPress b to mark the current page.", bm_wrap)
        self._bm_empty.setFont(theme.make_font(serif=True, size_px=13, italic=True))
        self._bm_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._bm_empty.setWordWrap(True)
        bm_l.addWidget(self._bm_empty)
        self._stack.addWidget(bm_wrap)

        # Tab 2: Thumbnails
        self._thumb_scroll = QScrollArea(self)
        self._thumb_scroll.setWidgetResizable(True)
        self._thumb_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._thumb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._thumb_scroll.verticalScrollBar().valueChanged.connect(self._schedule_visible_thumbs)
        self._thumb_container = QWidget()
        self._thumb_layout = QVBoxLayout(self._thumb_container)
        self._thumb_layout.setContentsMargins(16, 12, 16, 12)
        self._thumb_layout.setSpacing(10)
        self._thumb_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._thumb_scroll.setWidget(self._thumb_container)
        self._stack.addWidget(self._thumb_scroll)

        self._thumb_timer = QTimer(self)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.setInterval(40)
        self._thumb_timer.timeout.connect(self._render_visible_thumbs)

        self.apply_theme(self._theme)

    def apply_theme(self, rt: theme.ReaderTheme) -> None:
        self._theme = rt
        self.setStyleSheet(
            f"LeftReaderDrawer {{ background: {rt.chrome_bg}; "
            f"border-right: 1px solid {rt.chrome_border}; }}"
            + theme.build_reader_scrollbar_qss(rt)
        )
        self._rule.set_color(rt.chrome_border)
        self._close_btn.setIcon(theme.svg_icon("close", rt.muted, 14))
        active_bg = "#2B2824" if rt.key == "night" else theme.BG_SURFACE_ALT
        self._tabs.set_palette_colors(ink=rt.ink, muted=rt.muted, active_bg=active_bg, border=rt.chrome_border)

        hover_bg = "#2B2824" if rt.key == "night" else "#EFECE4"
        self._toc_list.setStyleSheet(
            f"QListWidget {{ background: transparent; color: {rt.ink}; outline: none; }}"
            f"QListWidget::item {{ padding: 6px 8px; border-radius: 3px; font-size: 12px; }}"
            f"QListWidget::item:hover {{ background: {hover_bg}; }}"
            f"QListWidget::item:selected {{ background: {hover_bg}; color: {rt.accent}; }}"
        )
        self._toc_empty.setStyleSheet(f"color: {rt.muted}; padding: 24px 12px;")
        self._bm_empty.setStyleSheet(f"color: {rt.muted}; padding: 24px 12px;")
        for item in self._thumb_items.values():
            item.set_theme(rt)

    def bind_session(
        self,
        doc_id: int,
        session: pdf_engine.PdfSession,
        bookmarks: list[dict[str, Any]],
        current_page: int,
        night_invert: bool,
    ) -> None:
        self._generation += 1
        self._doc_id = doc_id
        self._session = session
        self._night_invert = night_invert
        self._current_page = current_page
        self._thumb_cache.clear()
        self._thumb_in_flight.clear()

        # Populate TOC
        self._toc_list.clear()
        if session.toc:
            self._toc_empty.hide()
            self._toc_list.show()
            for lvl, title, page in session.toc:
                indent = "  " * max(0, min(4, lvl - 1))
                text = f"{indent}{title}  —  {page}"
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, page)
                item.setFont(theme.make_font(size_px=12 if lvl <= 1 else 11, tabular=True))
                self._toc_list.addItem(item)
        else:
            self._toc_list.hide()
            self._toc_empty.show()

        # Populate Bookmarks
        self.set_bookmarks(bookmarks)

        # Build lightweight lazy thumbnail placeholders
        for old in self._thumb_items.values():
            old.hide()
            old.setParent(None)
            old.deleteLater()
        self._thumb_items.clear()
        while self._thumb_layout.count():
            self._thumb_layout.takeAt(0)
        for pno in range(1, session.page_count + 1):
            w_pt, h_pt = session.page_size_pt(pno)
            widget = _LazyThumbItem(pno, w_pt / max(1.0, h_pt), self._thumb_container)
            widget.set_theme(self._theme)
            widget.set_active(pno == current_page)
            widget.clicked.connect(self.jump_to_page.emit)
            self._thumb_layout.addWidget(widget)
            self._thumb_items[pno] = widget
        self._thumb_layout.addStretch(1)

        if self._stack.currentIndex() == 2:
            self._schedule_visible_thumbs()

    def set_night_invert(self, invert: bool) -> None:
        if self._night_invert != invert:
            self._night_invert = invert
            for item in self._thumb_items.values():
                item.set_pixmap(None)
            self._thumb_in_flight.clear()
            if self._stack.currentIndex() == 2:
                self._schedule_visible_thumbs()

    def set_current_page(self, page_number: int) -> None:
        if page_number == self._current_page:
            return
        old = self._thumb_items.get(self._current_page)
        if old is not None:
            old.set_active(False)
        self._current_page = page_number
        new = self._thumb_items.get(page_number)
        if new is not None:
            new.set_active(True)

    def set_bookmarks(self, bookmarks: list[dict[str, Any]]) -> None:
        while self._bm_inner_layout.count() > 0:
            item = self._bm_inner_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not bookmarks:
            self._bm_scroll.hide()
            self._bm_empty.show()
            return

        self._bm_empty.hide()
        self._bm_scroll.show()
        for bm in bookmarks:
            row = QFrame(self._bm_inner)
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setStyleSheet(
                f"QFrame {{ background: transparent; border-bottom: 1px solid {self._theme.chrome_border}; }}"
            )
            rl = QVBoxLayout(row)
            rl.setContentsMargins(6, 7, 4, 7)
            rl.setSpacing(3)

            top = QHBoxLayout()
            top.setSpacing(4)
            pno = int(bm["page_number"])
            bm_id = int(bm["id"])
            note = str(bm.get("note") or "")

            jump_btn = QPushButton(f"Page {pno}", row)
            jump_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            jump_btn.setFont(theme.make_font(size_px=12, weight=QFont.Weight.Medium, tabular=True))
            jump_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; color: {self._theme.ink}; "
                f"text-align: left; padding: 1px 0; }}"
                f"QPushButton:hover {{ color: {self._theme.accent}; }}"
            )
            jump_btn.clicked.connect(lambda _=False, p=pno: self.jump_to_page.emit(p))
            top.addWidget(jump_btn, 1)

            edit_btn = QPushButton(row)
            edit_btn.setFixedSize(22, 22)
            edit_btn.setIcon(theme.svg_icon("edit", self._theme.muted, 12))
            edit_btn.setToolTip("Edit note")
            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            edit_btn.clicked.connect(
                lambda _=False, b=edit_btn, p=pno, n=note: show_text_popover(
                    b,
                    label=f"Note for page {p}",
                    initial_text=n,
                    placeholder="Optional one-line note",
                    allow_empty=True,
                    on_submit=lambda txt, pg=p: self.bookmark_note_updated.emit(pg, txt),
                )
            )
            top.addWidget(edit_btn)

            del_btn = QPushButton(row)
            del_btn.setFixedSize(22, 22)
            del_btn.setIcon(theme.svg_icon("close", self._theme.muted, 12))
            del_btn.setToolTip("Remove bookmark")
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.clicked.connect(lambda _=False, bid=bm_id, p=pno: self.bookmark_deleted.emit(bid, p))
            top.addWidget(del_btn)

            rl.addLayout(top)
            if note:
                n_lbl = QLabel(note, row)
                n_lbl.setWordWrap(True)
                n_lbl.setFont(theme.make_font(size_px=11))
                n_lbl.setStyleSheet(f"color: {self._theme.muted}; border: none;")
                rl.addWidget(n_lbl)

            self._bm_inner_layout.addWidget(row)
        self._bm_inner_layout.addStretch(1)

    def _on_tab_changed(self, key: str) -> None:
        idx = {"toc": 0, "bookmarks": 1, "thumbs": 2}.get(key, 0)
        self._stack.setCurrentIndex(idx)
        if idx == 2:
            self._schedule_visible_thumbs()

    def _on_toc_clicked(self, item: QListWidgetItem) -> None:
        page = item.data(Qt.ItemDataRole.UserRole)
        if page is not None:
            self.jump_to_page.emit(int(page))

    def on_opened(self) -> None:
        if self._stack.currentIndex() == 2:
            self._schedule_visible_thumbs()

    def _schedule_visible_thumbs(self) -> None:
        self._thumb_timer.start()

    def _render_visible_thumbs(self) -> None:
        if self._session is None or self._session.is_closed or self._stack.currentIndex() != 2:
            return
        vp = self._thumb_scroll.viewport()
        top_y = self._thumb_scroll.verticalScrollBar().value() - 220
        bot_y = top_y + vp.height() + 440
        gen = self._generation
        invert = self._night_invert

        for pno, widget in self._thumb_items.items():
            wy = widget.y()
            if wy + widget.height() < top_y or wy > bot_y:
                continue
            key = (gen, pno, invert)
            cached = self._thumb_cache.get(key)
            if cached is not None:
                widget.set_pixmap(cached)
                continue
            if widget.has_pixmap() or key in self._thumb_in_flight:
                continue
            w_pt, _ = self._session.page_size_pt(pno)
            dpr = max(1.0, self.devicePixelRatioF())
            scale = max(0.12, min(0.8, (widget.thumb_w * dpr) / max(1.0, w_pt)))
            self._thumb_in_flight.add(key)
            worker = pdf_engine.PageRenderWorker(
                session=self._session,
                generation=gen,
                page_number=pno,
                scale=scale,
                night_invert=invert,
                key_tag=f"thumb:{int(invert)}",
                cancel_check=lambda g=gen: g != self._generation or self._session is None,
            )
            self._live_signals[key] = worker.signals
            worker.signals.finished.connect(self._on_thumb_rendered)
            self._pool.start(worker)

    def _on_thumb_rendered(self, gen: int, pno: int, key_tag: str, img: QImage) -> None:
        invert = key_tag.endswith(":1")
        key = (gen, pno, invert)
        self._thumb_in_flight.discard(key)
        self._live_signals.pop(key, None)
        if gen != self._generation or invert != self._night_invert:
            return
        pm = QPixmap.fromImage(img)
        self._thumb_cache.put(key, pm)
        widget = self._thumb_items.get(pno)
        if widget is not None:
            widget.set_pixmap(pm)


class _SwitcherRow(QWidget):
    clicked = Signal(int)

    def __init__(self, doc: dict[str, Any], rt: theme.ReaderTheme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._doc = doc
        self._theme = rt
        self._pixmap = load_cover_pixmap(doc)
        self._hovered = False
        self.setFixedHeight(68)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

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
            self.clicked.emit(int(self._doc["id"]))
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._hovered:
            bg = QColor("#2B2824") if self._theme.key == "night" else QColor("#EFECE4")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(self.rect().adjusted(4, 2, -4, -2), 4, 4)

        slot = QRectF(10, 8, 38, 50)
        if self._pixmap is not None and not self._pixmap.isNull():
            r = fit_rect_bottom_aligned(self._pixmap.width(), self._pixmap.height(), slot)
        else:
            r = fit_rect_bottom_aligned(2.0, 3.0, slot)
        _draw_cover_art(p, r, self._pixmap, self._doc.get("title", ""), radius=2.0)

        text_x = 58
        text_w = self.width() - text_x - 14
        tfont = theme.make_font(serif=True, size_px=13, weight=QFont.Weight.Medium)
        p.setFont(tfont)
        p.setPen(QColor(self._theme.ink))
        title = p.fontMetrics().elidedText(self._doc.get("title", "Untitled"), Qt.TextElideMode.ElideRight, text_w)
        p.drawText(text_x, 26, title)

        mfont = theme.make_font(size_px=11, tabular=True)
        p.setFont(mfont)
        p.setPen(QColor(self._theme.muted))
        cat = "Module" if self._doc.get("category") == "module" else "Book"
        pc = max(1, int(self._doc.get("page_count") or 1))
        if self._doc.get("last_opened_at"):
            cp = max(1, min(pc, int(self._doc.get("current_page") or 1)))
            meta = f"{cat}  ·  p. {cp} / {pc}"
        else:
            meta = f"{cat}  ·  {pc} p."
        p.drawText(text_x, 42, meta)

        # Thin progress bar
        if self._doc.get("last_opened_at"):
            prog = db.compute_progress(self._doc)
            bar_r = QRectF(text_x, 49, text_w, 2.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self._theme.chrome_border))
            p.drawRoundedRect(bar_r, 1.0, 1.0)
            if prog > 0.002:
                p.setBrush(QColor(self._theme.accent))
                p.drawRoundedRect(QRectF(text_x, 49, max(4.0, text_w * prog), 2.0), 1.0, 1.0)
        p.end()


class RightQuickSwitcher(QFrame):
    """Slim right-side slide-over drawer listing other imported PDFs for instant switching."""

    switch_document = Signal(int)
    close_requested = Signal()

    WIDTH = 300

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(self.WIDTH)
        self._theme = theme.get_reader_theme("paper")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(16, 12, 10, 10)
        self._heading = QLabel("Quick Switch", self)
        self._heading.setFont(theme.make_font(serif=True, size_px=15, weight=QFont.Weight.Medium))
        top.addWidget(self._heading)
        top.addStretch(1)

        self._close_btn = QPushButton(self)
        self._close_btn.setProperty("variant", "icon")
        self._close_btn.setFixedSize(26, 26)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_requested.emit)
        top.addWidget(self._close_btn)
        root.addLayout(top)

        self._rule = HairlineRule(self._theme.chrome_border, "h", self)
        root.addWidget(self._rule)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._inner = QWidget()
        self._inner_layout = QVBoxLayout(self._inner)
        self._inner_layout.setContentsMargins(4, 8, 4, 12)
        self._inner_layout.setSpacing(2)
        self._inner_layout.addStretch(1)
        self._scroll.setWidget(self._inner)
        root.addWidget(self._scroll, 1)

        self._empty_lbl = QLabel("No other PDFs on your shelf yet.", self)
        self._empty_lbl.setFont(theme.make_font(serif=True, size_px=13, italic=True))
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_lbl.hide()
        root.addWidget(self._empty_lbl, 1)

        self.apply_theme(self._theme)

    def apply_theme(self, rt: theme.ReaderTheme) -> None:
        self._theme = rt
        self.setStyleSheet(
            f"RightQuickSwitcher {{ background: {rt.chrome_bg}; "
            f"border-left: 1px solid {rt.chrome_border}; }}"
            + theme.build_reader_scrollbar_qss(rt)
        )
        self._heading.setStyleSheet(f"color: {rt.ink};")
        self._rule.set_color(rt.chrome_border)
        self._close_btn.setIcon(theme.svg_icon("close", rt.muted, 14))
        self._empty_lbl.setStyleSheet(f"color: {rt.muted}; padding: 24px;")

    def populate(self, docs: list[dict[str, Any]], exclude_doc_id: int) -> None:
        while self._inner_layout.count() > 0:
            item = self._inner_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        others = [d for d in docs if int(d["id"]) != exclude_doc_id]
        if not others:
            self._scroll.hide()
            self._empty_lbl.show()
            return

        self._empty_lbl.hide()
        self._scroll.show()
        for doc in others:
            row = _SwitcherRow(doc, self._theme, self._inner)
            row.clicked.connect(self.switch_document.emit)
            self._inner_layout.addWidget(row)
        self._inner_layout.addStretch(1)
