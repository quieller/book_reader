from __future__ import annotations

import os
import subprocess
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    Qt,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import db
import paths
import theme
from widgets.common import AnimatedProgressBar, show_confirm_popover, show_text_popover


def _draw_cover_art(
    p: QPainter,
    rect: QRectF,
    pixmap: QPixmap | None,
    title: str,
    *,
    radius: float = 3.5,
    hovered: bool = False,
) -> None:
    """Paint a crisp PDF cover thumbnail with a subtle bound-spine edge hint."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # Subtle paper contact shadow (no murky glow)
    shadow_alpha = 34 if hovered else 18
    shadow_offset = 4.0 if hovered else 2.0
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(30, 28, 25, shadow_alpha))
    p.drawRoundedRect(rect.adjusted(1, shadow_offset, 1, shadow_offset), radius, radius)

    # Clip cover inside crisp rounded rect
    clip = QPainterPath()
    clip.addRoundedRect(rect, radius, radius)
    p.setClipPath(clip)

    if pixmap is not None and not pixmap.isNull():
        p.fillRect(rect, QColor("#FFFFFF"))
        p.drawPixmap(rect.toRect(), pixmap)
    else:
        # Clean typographic fallback only if thumbnail failed to generate
        p.fillRect(rect, QColor("#EFECE4"))
        p.setPen(QColor(theme.INK_MUTED))
        p.setFont(theme.make_font(serif=True, size_px=12))
        p.drawText(
            rect.adjusted(10, 14, -10, -14),
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            title,
        )

    # Faint left-edge tint/crevice hinting at a physical spine
    spine_w = min(10.0, rect.width() * 0.08)
    grad = QLinearGradient(rect.left(), 0, rect.left() + spine_w, 0)
    grad.setColorAt(0.0, QColor(30, 28, 25, 36))
    grad.setColorAt(0.32, QColor(30, 28, 25, 10))
    grad.setColorAt(0.55, QColor(255, 255, 255, 18))
    grad.setColorAt(1.0, QColor(30, 28, 25, 0))
    p.fillRect(QRectF(rect.left(), rect.top(), spine_w, rect.height()), grad)

    p.restore()

    # Crisp 1px cover hairline border
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if theme.is_dark_mode():
        border_col = QColor("#5A5248") if hovered else QColor("#3E3832")
    else:
        border_col = QColor("#B9AF9F") if hovered else QColor("#D5CEC1")
    p.setPen(QPen(border_col, 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    p.restore()


def load_cover_pixmap(doc: dict[str, Any]) -> QPixmap | None:
    tpath = paths.resolve_thumb(doc.get("thumbnail_path"))
    if tpath is not None and tpath.exists():
        pm = QPixmap(str(tpath))
        if not pm.isNull():
            return pm
    return None


def fit_rect_bottom_aligned(src_w: float, src_h: float, slot: QRectF) -> QRectF:
    """Fit (src_w, src_h) inside slot preserving aspect ratio, resting on bottom edge."""
    if src_w <= 0 or src_h <= 0:
        src_w, src_h = 3.0, 4.0
    scale = min(slot.width() / src_w, slot.height() / src_h)
    w = src_w * scale
    h = src_h * scale
    x = slot.left() + (slot.width() - w) / 2.0
    y = slot.bottom() - h
    return QRectF(x, y, w, h)


def open_in_explorer(file_path: paths.Path) -> None:
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(file_path)])
    else:
        subprocess.Popen(["xdg-open", str(file_path.parent)])


class CoverCard(QWidget):
    """Quiet physical-book cover item resting on an invisible shelf baseline."""

    open_requested = Signal(int)
    rename_requested = Signal(int, str)
    switch_type_requested = Signal(int, str)
    reset_progress_requested = Signal(int)
    delete_requested = Signal(int)

    CARD_WIDTH = 178
    COVER_SLOT_H = 224
    CARD_HEIGHT = 294

    def __init__(self, doc: dict[str, Any], *, reduce_motion: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._doc = doc
        self._pixmap = load_cover_pixmap(doc)
        self._reduce_motion = reduce_motion
        self._hovered = False
        self._lift = 0.0
        self._cover_rect = QRectF()

        self.setFixedSize(self.CARD_WIDTH, self.CARD_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self._lift_anim = QPropertyAnimation(self, b"lift", self)
        self._lift_anim.setDuration(theme.MOTION_FAST)
        self._lift_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # Quiet overflow menu button anchored near top-right corner of cover on hover
        self._more_btn = QPushButton(self)
        self._more_btn.setFixedSize(26, 26)
        self._more_btn.setIcon(theme.svg_icon("more", theme.INK_PRIMARY, 14))
        self._more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._more_btn.setToolTip("Options")
        bg = "rgba(33, 30, 27, 238)" if theme.is_dark_mode() else "rgba(253, 252, 249, 238)"
        self._more_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; "
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 4px; padding: 0; }}"
            f"QPushButton:hover {{ background: {theme.BG_SURFACE}; border-color: {theme.INK_MUTED}; }}"
        )
        self._more_btn.clicked.connect(self._open_menu)
        self._more_btn.hide()

        self._compute_cover_rect()

    def doc_id(self) -> int:
        return int(self._doc["id"])

    def update_doc(self, doc: dict[str, Any], *, reduce_motion: bool = False) -> None:
        old_thumb = self._doc.get("thumbnail_path")
        self._doc = doc
        self._reduce_motion = reduce_motion
        if old_thumb != doc.get("thumbnail_path") or self._pixmap is None:
            self._pixmap = load_cover_pixmap(doc)
        self._compute_cover_rect()
        self.update()

    def refresh_theme(self) -> None:
        self._more_btn.setIcon(theme.svg_icon("more", theme.INK_PRIMARY, 14))
        bg = "rgba(33, 30, 27, 238)" if theme.is_dark_mode() else "rgba(253, 252, 249, 238)"
        self._more_btn.setStyleSheet(
            f"QPushButton {{ background: {bg}; "
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 4px; padding: 0; }}"
            f"QPushButton:hover {{ background: {theme.BG_SURFACE}; border-color: {theme.INK_MUTED}; }}"
        )
        self.update()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def get_lift(self) -> float:
        return self._lift

    def set_lift(self, val: float) -> None:
        self._lift = val
        self._position_more_button()
        self.update()

    lift = Property(float, get_lift, set_lift)

    def _compute_cover_rect(self) -> None:
        slot = QRectF(8, 8, self.CARD_WIDTH - 16, self.COVER_SLOT_H - 8)
        if self._pixmap is not None and not self._pixmap.isNull():
            pw, ph = float(self._pixmap.width()), float(self._pixmap.height())
        else:
            pw, ph = (4.0, 3.0) if self._doc.get("category") == "module" else (2.0, 3.0)
        self._cover_rect = fit_rect_bottom_aligned(pw, ph, slot)
        self._position_more_button()

    def _position_more_button(self) -> None:
        if self._cover_rect.isEmpty():
            return
        bx = int(self._cover_rect.right() - 26 - 6)
        by = int(self._cover_rect.top() - self._lift + 6)
        self._more_btn.move(bx, by)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._more_btn.show()
        self._more_btn.raise_()
        self._animate_lift(3.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._more_btn.hide()
        self._animate_lift(0.0)
        super().leaveEvent(event)

    def _animate_lift(self, target: float) -> None:
        self._lift_anim.stop()
        if self._reduce_motion:
            self.set_lift(target)
            return
        self._lift_anim.setStartValue(self._lift)
        self._lift_anim.setEndValue(target)
        self._lift_anim.start()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_requested.emit(self.doc_id())
        elif event.button() == Qt.MouseButton.RightButton:
            self._open_menu()
        super().mouseReleaseEvent(event)

    def _open_menu(self) -> None:
        menu = QMenu(self)
        act_rename = menu.addAction(theme.svg_icon("edit", theme.INK_MUTED, 14), "Rename")
        current_cat = self._doc.get("category", "book")
        next_cat = "module" if current_cat == "book" else "book"
        next_label = "Switch to Module" if current_cat == "book" else "Switch to Book"
        act_switch = menu.addAction(theme.svg_icon("swap", theme.INK_MUTED, 14), next_label)
        act_reset = menu.addAction(theme.svg_icon("reset", theme.INK_MUTED, 14), "Reset progress")
        act_explorer = menu.addAction(theme.svg_icon("folder", theme.INK_MUTED, 14), "Show in Explorer")
        menu.addSeparator()
        act_delete = menu.addAction(theme.svg_icon("trash", theme.DANGER, 14), "Delete")

        anchor_pt = self._more_btn.mapToGlobal(self._more_btn.rect().bottomRight())
        chosen = menu.exec(anchor_pt)
        if chosen is None:
            return
        if chosen == act_rename:
            show_text_popover(
                self._more_btn,
                label="Rename title",
                initial_text=self._doc.get("title", ""),
                confirm_text="Save",
                on_submit=lambda text: self.rename_requested.emit(self.doc_id(), text),
            )
        elif chosen == act_switch:
            self.switch_type_requested.emit(self.doc_id(), next_cat)
        elif chosen == act_reset:
            show_confirm_popover(
                self._more_btn,
                message="Reset reading progress?",
                subtext="Returns this item to page 1. Past reading log squares stay intact.",
                confirm_text="Reset",
                danger=False,
                on_confirm=lambda: self.reset_progress_requested.emit(self.doc_id()),
            )
        elif chosen == act_explorer:
            fpath = paths.resolve_upload(self._doc["filename"])
            if fpath.exists():
                open_in_explorer(fpath)
        elif chosen == act_delete:
            show_confirm_popover(
                self._more_btn,
                message=f'Remove "{self._doc.get("title", "this item")}"?',
                subtext="Deletes the managed PDF copy. Past Reading Log squares are preserved.",
                confirm_text="Delete",
                danger=True,
                on_confirm=lambda: self.delete_requested.emit(self.doc_id()),
            )

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Cover resting on baseline with subtle hover lift
        cover_r = self._cover_rect.translated(0.0, -self._lift)
        _draw_cover_art(
            p,
            cover_r,
            self._pixmap,
            self._doc.get("title", "Untitled"),
            hovered=self._hovered,
        )

        # 2. Title (serif, up to 2 lines cleanly)
        text_left = 8
        text_w = self.CARD_WIDTH - 16
        title_top = self.COVER_SLOT_H + 10
        title_font = theme.make_font(serif=True, size_px=13, weight=QFont.Weight.Medium)
        p.setFont(title_font)
        p.setPen(QColor(theme.INK_PRIMARY))

        title = self._doc.get("title", "Untitled")
        fm = QFontMetrics(title_font)
        line_h = fm.lineSpacing()
        words = title.split()
        lines: list[str] = []
        current = ""
        for w in words:
            trial = w if not current else f"{current} {w}"
            if fm.horizontalAdvance(trial) <= text_w:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = w
                if len(lines) == 1:
                    break
        if len(lines) < 2 and current:
            lines.append(current)
        if len(lines) == 2:
            # Ensure second line elides gracefully if truncated
            joined = " ".join(lines)
            if len(joined) < len(title):
                lines[1] = fm.elidedText(lines[1] + " …", Qt.TextElideMode.ElideRight, text_w)
            else:
                lines[1] = fm.elidedText(lines[1], Qt.TextElideMode.ElideRight, text_w)
        elif len(lines) == 1:
            lines[0] = fm.elidedText(lines[0], Qt.TextElideMode.ElideRight, text_w)

        y = title_top + fm.ascent()
        for ln in lines[:2]:
            p.drawText(text_left, y, ln)
            y += line_h

        # 3. Quiet metadata line (typographic only, tabular numerals)
        meta_y = title_top + min(2, max(1, len(lines))) * line_h + 4
        meta_font = theme.make_font(size_px=11, tabular=True)
        p.setFont(meta_font)
        p.setPen(QColor(theme.INK_MUTED))

        cat_label = "Module" if self._doc.get("category") == "module" else "Book"
        page_count = max(1, int(self._doc.get("page_count") or 1))
        opened = bool(self._doc.get("last_opened_at"))
        if opened:
            cur_page = max(1, min(page_count, int(self._doc.get("current_page") or 1)))
            meta = f"{cat_label}  ·  p. {cur_page} / {page_count}"
        else:
            meta = f"{cat_label}  ·  {page_count} p."
        meta_fm = QFontMetrics(meta_font)
        p.drawText(text_left, meta_y + meta_fm.ascent(), meta)

        # 4. Thin terracotta progress hairline (only once opened)
        if opened:
            prog = db.compute_progress(self._doc)
            bar_y = meta_y + meta_fm.height() + 5
            bar_rect = QRectF(text_left, bar_y, text_w, 2.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.BORDER_HAIRLINE))
            p.drawRoundedRect(bar_rect, 1.0, 1.0)
            if prog > 0.002:
                p.setBrush(QColor(theme.ACCENT))
                p.drawRoundedRect(QRectF(text_left, bar_y, max(4.0, text_w * prog), 2.0), 1.0, 1.0)

        p.end()


class _MiniCoverThumb(QWidget):
    def __init__(self, width: int = 56, height: int = 76, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(width, height)
        self._pixmap: QPixmap | None = None
        self._title = ""

    def set_doc(self, doc: dict[str, Any]) -> None:
        self._pixmap = load_cover_pixmap(doc)
        self._title = doc.get("title", "")
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        slot = QRectF(1, 1, self.width() - 2, self.height() - 4)
        if self._pixmap is not None and not self._pixmap.isNull():
            r = fit_rect_bottom_aligned(self._pixmap.width(), self._pixmap.height(), slot)
        else:
            r = fit_rect_bottom_aligned(2.0, 3.0, slot)
        _draw_cover_art(p, r, self._pixmap, self._title, radius=2.5)
        p.end()


class ContinueReadingStrip(QFrame):
    """Quiet top strip showing the most recently opened PDF (hidden if none opened yet)."""

    resume_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ContinueStrip")
        self.setStyleSheet(
            f"#ContinueStrip {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_HAIRLINE}; border-radius: 5px; }}"
            f"#ContinueStrip:hover {{ border-color: {theme.BORDER_STRONG}; }}"
        )
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._doc_id: int | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 18, 12)
        row.setSpacing(16)

        self._thumb = _MiniCoverThumb(56, 74, self)
        row.addWidget(self._thumb, 0, Qt.AlignmentFlag.AlignVCenter)

        mid = QVBoxLayout()
        mid.setSpacing(4)

        kicker = QLabel("CONTINUE READING", self)
        kicker.setFont(theme.make_font(size_px=10, weight=QFont.Weight.DemiBold, letter_spacing=1.1))
        kicker.setStyleSheet(f"color: {theme.INK_SUBTLE}; background: transparent;")
        mid.addWidget(kicker)

        self._title_lbl = QLabel("", self)
        self._title_lbl.setFont(theme.make_font(serif=True, size_px=17, weight=QFont.Weight.Medium))
        self._title_lbl.setStyleSheet(f"color: {theme.INK_PRIMARY}; background: transparent;")
        mid.addWidget(self._title_lbl)

        self._meta_lbl = QLabel("", self)
        self._meta_lbl.setFont(theme.make_font(size_px=12, tabular=True))
        self._meta_lbl.setStyleSheet(f"color: {theme.INK_MUTED}; background: transparent;")
        mid.addWidget(self._meta_lbl)

        self._bar = AnimatedProgressBar(height_px=2, parent=self)
        self._bar.setFixedWidth(260)
        mid.addWidget(self._bar)
        row.addLayout(mid, 0)
        row.addStretch(1)

        self._resume_btn = QPushButton("Resume", self)
        self._resume_btn.setProperty("variant", "outline")
        self._resume_btn.setFixedWidth(88)
        self._resume_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._resume_btn.setFont(theme.make_font(size_px=12, weight=QFont.Weight.Medium))
        self._resume_btn.clicked.connect(self._emit_resume)
        row.addWidget(self._resume_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.hide()

    def refresh_theme(self) -> None:
        self.setStyleSheet(
            f"#ContinueStrip {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_HAIRLINE}; border-radius: 5px; }}"
            f"#ContinueStrip:hover {{ border-color: {theme.BORDER_STRONG}; }}"
        )
        self._title_lbl.setStyleSheet(f"color: {theme.INK_PRIMARY}; background: transparent;")
        self._meta_lbl.setStyleSheet(f"color: {theme.INK_MUTED}; background: transparent;")
        self._bar.set_colors(theme.BORDER_HAIRLINE, theme.ACCENT)
        self._thumb.update()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._bar.set_reduce_motion(reduce)

    def update_doc(self, doc: dict[str, Any] | None) -> None:
        if doc is None or not doc.get("last_opened_at"):
            self._doc_id = None
            self.hide()
            return
        self._doc_id = int(doc["id"])
        self._thumb.set_doc(doc)
        self._title_lbl.setText(doc.get("title", "Untitled"))
        cat_label = "Module" if doc.get("category") == "module" else "Book"
        page_count = max(1, int(doc.get("page_count") or 1))
        cur_page = max(1, min(page_count, int(doc.get("current_page") or 1)))
        rel = db.format_relative_time(doc.get("last_opened_at"))
        self._meta_lbl.setText(f"{cat_label}  ·  p. {cur_page} / {page_count}  ·  {rel}")
        self._bar.set_progress(db.compute_progress(doc), animate=True)
        self.show()

    def _emit_resume(self) -> None:
        if self._doc_id is not None:
            self.resume_requested.emit(self._doc_id)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._emit_resume()
        super().mouseReleaseEvent(event)
