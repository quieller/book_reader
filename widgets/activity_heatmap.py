from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    Property,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

import db
import theme
from widgets.common import QuietSegmentedSwitch

_DAY_LABELS = {0: "Mon", 2: "Wed", 4: "Fri"}
_MIN_TOOLTIPS = {
    0: "0 min",
    1: "1–14 min",
    2: "15–29 min",
    3: "30–59 min",
    4: "60+ min",
}
_PAGE_TOOLTIPS = {
    0: "0 pages",
    1: "1–9 pages",
    2: "10–24 pages",
    3: "25–49 pages",
    4: "50+ pages",
}


def _format_tooltip_date(date_str: str) -> str:
    try:
        d = date.fromisoformat(date_str)
        return d.strftime("%b %d, %Y").replace(" 0", " ")
    except ValueError:
        return date_str


def _format_cell_tooltip(cell: db.DaySummary) -> str:
    label_date = _format_tooltip_date(cell.date_str)
    if cell.active_seconds <= 0 and cell.pages_read <= 0:
        return f"{label_date} — No reading logged"
    mins = cell.active_seconds // 60
    if cell.active_seconds > 0 and mins == 0:
        min_part = "<1 min"
    else:
        min_part = f"{mins} min"
    page_part = "1 page" if cell.pages_read == 1 else f"{cell.pages_read} pages"
    return f"{label_date} — {min_part} · {page_part}"


class HeatmapGridWidget(QWidget):
    """Custom QPainter 7-row contribution heatmap (Mon–Sun x N weeks)."""

    date_selected = Signal(str)  # emits date_str or "" when cleared

    LABEL_LEFT = 32
    LABEL_TOP = 20
    PAD_RIGHT = 6
    PAD_BOTTOM = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self._cells: list[db.DaySummary] = []
        self._weeks: int = 26
        self._metric: str = "minutes"
        self._cell_size: int = 13
        self._gap: int = theme.HEATMAP_CELL_GAP
        self._radius: int = theme.HEATMAP_CELL_RADIUS

        self._hover_idx: int = -1
        self._selected_date: str = ""
        self._reveal: float = 1.0
        self._reduce_motion: bool = False

        self._reveal_anim = QPropertyAnimation(self, b"reveal", self)
        self._reveal_anim.setDuration(theme.MOTION_SLOW)
        self._reveal_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._update_size()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def set_available_width(self, avail_w: int) -> None:
        usable = max(120, avail_w - self.LABEL_LEFT - self.PAD_RIGHT)
        raw = (usable - (self._weeks - 1) * self._gap) // max(1, self._weeks)
        # Keep cells nicely crisp across 12w/26w/1y; allow scrolling if narrow
        self._cell_size = max(10, min(17, raw))
        self._update_size()
        self.update()

    def set_data(self, payload: dict[str, Any], *, animate: bool = True) -> None:
        self._cells = payload["cells"]
        self._weeks = int(payload["weeks"])
        self._metric = str(payload["metric"])
        self._hover_idx = -1
        self._update_size()
        if animate and not self._reduce_motion and self.isVisible():
            self._reveal_anim.stop()
            self._reveal_anim.setStartValue(0.15)
            self._reveal_anim.setEndValue(1.0)
            self._reveal_anim.start()
        else:
            self._reveal = 1.0
            self.update()

    def clear_selection(self) -> None:
        if self._selected_date:
            self._selected_date = ""
            self.update()
            self.date_selected.emit("")

    def selected_date(self) -> str:
        return self._selected_date

    def get_reveal(self) -> float:
        return self._reveal

    def set_reveal(self, v: float) -> None:
        self._reveal = v
        self.update()

    reveal = Property(float, get_reveal, set_reveal)

    def _update_size(self) -> None:
        step = self._cell_size + self._gap
        grid_w = self._weeks * step - self._gap
        grid_h = 7 * step - self._gap
        self.setFixedSize(
            self.LABEL_LEFT + grid_w + self.PAD_RIGHT,
            self.LABEL_TOP + grid_h + self.PAD_BOTTOM,
        )

    def _cell_rect(self, col: int, row: int) -> QRectF:
        step = self._cell_size + self._gap
        x = self.LABEL_LEFT + col * step
        y = self.LABEL_TOP + row * step
        return QRectF(x, y, self._cell_size, self._cell_size)

    def _index_at(self, pos: QPointF) -> int:
        step = self._cell_size + self._gap
        lx = pos.x() - self.LABEL_LEFT
        ly = pos.y() - self.LABEL_TOP
        if lx < 0 or ly < 0:
            return -1
        col = int(lx // step)
        row = int(ly // step)
        if col < 0 or col >= self._weeks or row < 0 or row >= 7:
            return -1
        # Exclude gap region
        if (lx - col * step) > self._cell_size or (ly - row * step) > self._cell_size:
            return -1
        idx = col * 7 + row
        if idx >= len(self._cells) or self._cells[idx].level < 0:
            return -1
        return idx

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        idx = self._index_at(event.position())
        if idx != self._hover_idx:
            self._hover_idx = idx
            if idx >= 0:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                QToolTip.showText(event.globalPosition().toPoint(), _format_cell_tooltip(self._cells[idx]), self)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
                QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_idx != -1:
            self._hover_idx = -1
            QToolTip.hideText()
            self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at(event.position())
            if idx >= 0:
                clicked = self._cells[idx].date_str
                if clicked == self._selected_date:
                    self._selected_date = ""
                else:
                    self._selected_date = clicked
                self.update()
                self.date_selected.emit(self._selected_date)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        label_font = theme.make_font(size_px=10, tabular=True)
        p.setFont(label_font)
        fm = QFontMetrics(label_font)

        # Month labels along top (above first column entering a new month)
        p.setPen(QColor(theme.INK_SUBTLE))
        step = self._cell_size + self._gap
        last_month = -1
        last_label_x = -100
        for col in range(self._weeks):
            idx = col * 7
            if idx >= len(self._cells):
                break
            try:
                d = date.fromisoformat(self._cells[idx].date_str)
            except ValueError:
                continue
            if d.month != last_month:
                # Skip a tiny partial opening month if column 1 starts a new month
                if col == 0 and self._weeks > 1 and 7 < len(self._cells):
                    try:
                        next_m = date.fromisoformat(self._cells[7].date_str).month
                        if next_m != d.month:
                            last_month = d.month
                            continue
                    except ValueError:
                        pass
                x = self.LABEL_LEFT + col * step
                if x - last_label_x >= 28:
                    p.drawText(int(x), self.LABEL_TOP - 7, d.strftime("%b"))
                    last_label_x = x
                    last_month = d.month

        # Mon / Wed / Fri micro-labels on the left
        for row, lbl in _DAY_LABELS.items():
            r = self._cell_rect(0, row)
            y = int(r.center().y() + fm.ascent() / 2.0 - 1)
            p.drawText(0, y, lbl)

        # Contribution squares
        for idx, cell in enumerate(self._cells):
            if cell.level < 0:
                continue
            col = idx // 7
            row = idx % 7
            r = self._cell_rect(col, row)

            base_hex = theme.HEATMAP_LEVELS[max(0, min(4, cell.level))]
            fill = QColor(base_hex)
            if self._reveal < 0.999:
                # Subtle left-to-right staggered alpha reveal
                wave = (col / max(1, self._weeks - 1)) * 0.45
                local_alpha = max(0.0, min(1.0, (self._reveal - wave) / 0.55))
                if cell.level > 0:
                    fill.setAlphaF(0.2 + 0.8 * local_alpha)
                else:
                    fill.setAlphaF(0.4 + 0.6 * local_alpha)

            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(r, self._radius, self._radius)

            # Subtle inner edge on empty Level 0 cells
            if cell.level == 0:
                p.setPen(QPen(theme.HEATMAP_EMPTY_BORDER, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)

        # Crisp 1px ink ring on hovered or selected cell
        if self._selected_date:
            for idx, cell in enumerate(self._cells):
                if cell.date_str == self._selected_date:
                    r = self._cell_rect(idx // 7, idx % 7)
                    p.setPen(QPen(QColor(theme.INK_PRIMARY), 1.25))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(r.adjusted(-0.5, -0.5, 0.5, 0.5), self._radius + 0.5, self._radius + 0.5)
                    break

        if self._hover_idx >= 0 and self._hover_idx < len(self._cells):
            cell = self._cells[self._hover_idx]
            if cell.date_str != self._selected_date:
                r = self._cell_rect(self._hover_idx // 7, self._hover_idx % 7)
                p.setPen(QPen(QColor(theme.INK_PRIMARY), 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)

        p.end()


class _LegendSwatches(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._metric = "minutes"
        self.setMouseTracking(True)
        self._size = 11
        self._gap = 3
        self.setFixedSize(5 * (self._size + self._gap) - self._gap, self._size)

    def set_metric(self, metric: str) -> None:
        self._metric = metric

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        idx = int(event.position().x() // (self._size + self._gap))
        if 0 <= idx <= 4:
            tips = _PAGE_TOOLTIPS if self._metric == "pages" else _MIN_TOOLTIPS
            QToolTip.showText(event.globalPosition().toPoint(), tips[idx], self)
        super().mouseMoveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for lvl, hex_col in enumerate(theme.HEATMAP_LEVELS):
            r = QRectF(lvl * (self._size + self._gap), 0, self._size, self._size)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(hex_col))
            p.drawRoundedRect(r, 2.0, 2.0)
            if lvl == 0:
                p.setPen(QPen(theme.HEATMAP_EMPTY_BORDER, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 2.0, 2.0)
        p.end()


class ReadingLogSection(QWidget):
    """Calm inline Reading Log tracker placed below the shelf grid."""

    range_changed = Signal(str)
    metric_changed = Signal(str)

    def __init__(self, database: db.Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = database
        self._reduce_motion = False

        saved_range = self._db.get_setting("heatmap_range", "26w")
        if saved_range not in ("12w", "26w", "1y"):
            saved_range = "26w"
        saved_metric = self._db.get_setting("heatmap_metric", "minutes")
        if saved_metric not in ("minutes", "pages"):
            saved_metric = "minutes"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 18, 0, 12)
        root.setSpacing(8)

        # Header row: heading + inline stats (left) | range + metric controls (right)
        header = QHBoxLayout()
        header.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(14)

        heading = QLabel("Reading Log", self)
        heading.setFont(theme.make_font(serif=True, size_px=16, weight=QFont.Weight.Medium))
        heading.setStyleSheet(f"color: {theme.INK_PRIMARY};")
        title_row.addWidget(heading)

        self._stats_lbl = QLabel("", self)
        self._stats_lbl.setFont(theme.make_font(size_px=12, tabular=True))
        self._stats_lbl.setStyleSheet(f"color: {theme.INK_MUTED};")
        title_row.addWidget(self._stats_lbl)
        title_row.addStretch(1)
        left_col.addLayout(title_row)
        header.addLayout(left_col, 1)

        controls = QHBoxLayout()
        controls.setSpacing(10)

        self._range_switch = QuietSegmentedSwitch(
            [("12w", "12w"), ("26w", "26w"), ("1y", "1y")],
            initial_key=saved_range,
            font_px=11,
            parent=self,
        )
        self._range_switch.changed.connect(self._on_range_changed)
        controls.addWidget(self._range_switch)

        sep = QFrame(self)
        sep.setFixedSize(1, 14)
        sep.setStyleSheet(f"background: {theme.BORDER_HAIRLINE};")
        controls.addWidget(sep)

        self._metric_switch = QuietSegmentedSwitch(
            [("minutes", "Minutes"), ("pages", "Pages")],
            initial_key=saved_metric,
            font_px=11,
            parent=self,
        )
        self._metric_switch.changed.connect(self._on_metric_changed)
        controls.addWidget(self._metric_switch)

        header.addLayout(controls)
        root.addLayout(header)

        # Scrollable wrapper (only scrolls horizontally when window is narrow)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(False)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)

        self._grid = HeatmapGridWidget(self._scroll)
        self._grid.date_selected.connect(self._on_date_selected)
        self._scroll.setWidget(self._grid)
        self._scroll.setFixedHeight(self._grid.height() + 4)
        root.addWidget(self._scroll)

        # Legend row aligned cleanly at bottom-right (detail strip on left when pinned)
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        self._detail_strip = QLabel("", self)
        self._detail_strip.setFont(theme.make_font(size_px=12, tabular=True))
        self._detail_strip.setStyleSheet(f"color: {theme.INK_MUTED}; padding-top: 2px; background: transparent;")
        self._detail_strip.setWordWrap(True)
        self._detail_effect = QGraphicsOpacityEffect(self._detail_strip)
        self._detail_effect.setOpacity(0.0)
        self._detail_strip.setGraphicsEffect(self._detail_effect)
        self._detail_anim = QPropertyAnimation(self._detail_effect, b"opacity", self)
        self._detail_anim.setDuration(theme.MOTION_FAST)
        self._detail_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._detail_anim.finished.connect(self._hide_detail_if_empty)
        self._detail_strip.hide()
        bottom_row.addWidget(self._detail_strip, 1)

        bottom_row.addStretch(1)

        legend_wrap = QHBoxLayout()
        legend_wrap.setSpacing(6)
        less_lbl = QLabel("Less", self)
        less_lbl.setFont(theme.make_font(size_px=10))
        less_lbl.setStyleSheet(f"color: {theme.INK_SUBTLE}; background: transparent;")
        legend_wrap.addWidget(less_lbl)

        self._legend = _LegendSwatches(self)
        self._legend.set_metric(saved_metric)
        legend_wrap.addWidget(self._legend)

        more_lbl = QLabel("More", self)
        more_lbl.setFont(theme.make_font(size_px=10))
        more_lbl.setStyleSheet(f"color: {theme.INK_SUBTLE}; background: transparent;")
        legend_wrap.addWidget(more_lbl)

        bottom_row.addLayout(legend_wrap, 0)
        root.addLayout(bottom_row)

        self.refresh(animate=False)

    def refresh_theme(self) -> None:
        self._range_switch.refresh_theme()
        self._metric_switch.refresh_theme()
        self._stats_lbl.setStyleSheet(f"color: {theme.INK_MUTED}; background: transparent;")
        self._detail_strip.setStyleSheet(f"color: {theme.INK_MUTED}; padding-top: 2px; background: transparent;")
        self._grid.update()
        self._legend.update()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._grid.set_reduce_motion(reduce)

    def clear_pinned_day(self) -> bool:
        if self._grid.selected_date():
            self._grid.clear_selection()
            return True
        return False

    def _weeks_for_range(self, key: str) -> int:
        if key == "12w":
            return 12
        if key == "1y":
            return 52
        return 26

    def refresh(self, *, animate: bool = False) -> None:
        rng = self._range_switch.current_key()
        metric = self._metric_switch.current_key()
        weeks = self._weeks_for_range(rng)
        payload = self._db.get_heatmap_data(weeks=weeks, metric=metric)
        self._grid.set_available_width(max(320, self.width() - 4))
        self._grid.set_data(payload, animate=animate)
        self._scroll.setFixedHeight(self._grid.height() + 10)
        self._legend.set_metric(metric)

        if metric == "pages":
            total_txt = f"{payload['total_pages']} p."
        else:
            total_txt = db.format_duration(payload["total_seconds"])
        self._stats_lbl.setText(
            f"Active days: {payload['active_days']}  ·  "
            f"Current streak: {payload['current_streak']}d  ·  "
            f"Longest: {payload['longest_streak']}d  ·  "
            f"Total: {total_txt}"
        )

        # Keep pinned detail strip accurate if log updated/reset
        if self._grid.selected_date():
            self._on_date_selected(self._grid.selected_date(), animate=False)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._grid.set_available_width(max(320, self.width() - 4))
        self._scroll.setFixedHeight(self._grid.height() + 10)

    def _on_range_changed(self, key: str) -> None:
        self._db.set_setting("heatmap_range", key)
        self.refresh(animate=True)
        self.range_changed.emit(key)

    def _on_metric_changed(self, key: str) -> None:
        self._db.set_setting("heatmap_metric", key)
        self.refresh(animate=True)
        self.metric_changed.emit(key)

    def _on_date_selected(self, date_str: str, *, animate: bool = True) -> None:
        self._detail_anim.stop()
        if not date_str:
            if not animate or self._reduce_motion:
                self._detail_effect.setOpacity(0.0)
                self._detail_strip.hide()
            else:
                self._detail_anim.setStartValue(self._detail_effect.opacity())
                self._detail_anim.setEndValue(0.0)
                self._detail_anim.start()
            return

        rows = self._db.get_day_details(date_str)
        pretty_date = _format_tooltip_date(date_str)
        if not rows:
            text = f"{pretty_date} — No reading logged."
        else:
            parts: list[str] = []
            for r in rows:
                title = r["title"]
                if r.get("is_deleted"):
                    title = f"{title} (removed)"
                dur = db.format_duration(int(r["active_seconds"] or 0))
                pgs = int(r["pages_read"] or 0)
                if pgs > 0:
                    parts.append(f"{title} ({dur} · {pgs} p.)")
                else:
                    parts.append(f"{title} ({dur})")
            text = f"{pretty_date} — " + "  ·  ".join(parts)

        self._detail_strip.setText(text)
        self._detail_strip.show()
        if not animate or self._reduce_motion:
            self._detail_effect.setOpacity(1.0)
        else:
            self._detail_anim.setStartValue(self._detail_effect.opacity())
            self._detail_anim.setEndValue(1.0)
            self._detail_anim.start()

    def _hide_detail_if_empty(self) -> None:
        if not self._grid.selected_date() and self._detail_effect.opacity() <= 0.01:
            self._detail_strip.hide()
