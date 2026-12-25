from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Property,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import theme


class HairlineRule(QWidget):
    """Crisp 1px horizontal or vertical divider."""

    def __init__(
        self,
        color: str = theme.BORDER_HAIRLINE,
        orientation: str = "h",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._orientation = orientation
        if orientation == "h":
            self.setFixedHeight(1)
        else:
            self.setFixedWidth(1)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), self._color)
        p.end()


class AnimatedProgressBar(QWidget):
    """Ultra-thin flat progress bar with smooth width interpolation."""

    def __init__(
        self,
        height_px: int = 2,
        track_color: str = theme.BORDER_HAIRLINE,
        fill_color: str = theme.ACCENT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._track = QColor(track_color)
        self._fill = QColor(fill_color)
        self._reduce_motion = False
        self.setFixedHeight(height_px)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(theme.MOTION_NORMAL)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def set_colors(self, track_color: str, fill_color: str) -> None:
        self._track = QColor(track_color)
        self._fill = QColor(fill_color)
        self.update()

    def get_value(self) -> float:
        return self._value

    def set_value(self, val: float) -> None:
        clamped = max(0.0, min(1.0, float(val)))
        if abs(clamped - self._value) > 1e-4:
            self._value = clamped
            self.update()

    value = Property(float, get_value, set_value)

    def set_progress(self, val: float, *, animate: bool = True) -> None:
        target = max(0.0, min(1.0, float(val)))
        self._anim.stop()
        if not animate or self._reduce_motion or not self.isVisible():
            self.set_value(target)
            return
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(target)
        self._anim.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect())
        radius = r.height() / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(r, radius, radius)
        if self._value > 0.001:
            fw = max(r.height(), r.width() * self._value)
            p.setBrush(self._fill)
            p.drawRoundedRect(QRectF(0, 0, min(r.width(), fw), r.height()), radius, radius)
        p.end()


class _UnderlineTabButton(QPushButton):
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(theme.make_font(size_px=13, weight=QFontWeightMedium()))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 6px 2px 8px 2px; }")
        self._active = False
        self._update_color()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._update_color()

    def _update_color(self) -> None:
        color = theme.INK_PRIMARY if self._active else theme.INK_MUTED
        hover = theme.INK_PRIMARY
        self.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; padding: 6px 2px 8px 2px; color: {color}; }}"
            f"QPushButton:hover {{ color: {hover}; }}"
        )


def QFontWeightMedium():
    from PySide6.QtGui import QFont
    return QFont.Weight.Medium


class SlidingTabBar(QWidget):
    """Minimal horizontal tabs with a smoothly sliding 2px terracotta underline."""

    tab_changed = Signal(str)

    def __init__(
        self,
        items: list[tuple[str, str]],
        initial_key: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items = items
        self._buttons: dict[str, _UnderlineTabButton] = {}
        self._current_key = initial_key or items[0][0]
        self._reduce_motion = False

        self._line_x = 0.0
        self._line_w = 0.0
        self._anim_x = QPropertyAnimation(self, b"lineX", self)
        self._anim_x.setDuration(theme.MOTION_NORMAL)
        self._anim_x.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_w = QPropertyAnimation(self, b"lineW", self)
        self._anim_w.setDuration(theme.MOTION_NORMAL)
        self._anim_w.setEasingCurve(QEasingCurve.Type.OutCubic)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        for key, label in items:
            btn = _UnderlineTabButton(label, self)
            btn.clicked.connect(lambda _=False, k=key: self.select(k, emit=True))
            self._buttons[key] = btn
            layout.addWidget(btn)
        layout.addStretch(1)

        self._update_active_states()
        QTimer.singleShot(0, lambda: self._sync_indicator(animate=False))

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def current_key(self) -> str:
        return self._current_key

    def select(self, key: str, *, emit: bool = False, animate: bool = True) -> None:
        if key not in self._buttons:
            return
        changed = key != self._current_key
        self._current_key = key
        self._update_active_states()
        self._sync_indicator(animate=animate and not self._reduce_motion)
        if emit and changed:
            self.tab_changed.emit(key)

    def refresh_theme(self) -> None:
        self._update_active_states()
        self.update()

    def _update_active_states(self) -> None:
        for k, btn in self._buttons.items():
            btn.set_active(k == self._current_key)

    def _sync_indicator(self, *, animate: bool) -> None:
        btn = self._buttons.get(self._current_key)
        if btn is None:
            return
        geo = btn.geometry()
        target_x = float(geo.x())
        target_w = float(geo.width())
        self._anim_x.stop()
        self._anim_w.stop()
        if not animate or not self.isVisible() or self._line_w <= 0.1:
            self._line_x = target_x
            self._line_w = target_w
            self.update()
            return
        self._anim_x.setStartValue(self._line_x)
        self._anim_x.setEndValue(target_x)
        self._anim_w.setStartValue(self._line_w)
        self._anim_w.setEndValue(target_w)
        self._anim_x.start()
        self._anim_w.start()

    def get_line_x(self) -> float:
        return self._line_x

    def set_line_x(self, v: float) -> None:
        self._line_x = v
        self.update()

    lineX = Property(float, get_line_x, set_line_x)

    def get_line_w(self) -> float:
        return self._line_w

    def set_line_w(self, v: float) -> None:
        self._line_w = v
        self.update()

    lineW = Property(float, get_line_w, set_line_w)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_indicator(animate=False)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, lambda: self._sync_indicator(animate=False))

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._line_w > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            y = self.height() - 2
            p.drawRoundedRect(QRectF(self._line_x, y, self._line_w, 2.0), 1.0, 1.0)
        p.end()


class QuietSegmentedSwitch(QWidget):
    """Restrained typographic toggle group (e.g. 12w | 26w | 1y or Minutes | Pages)."""

    changed = Signal(str)

    def __init__(
        self,
        options: list[tuple[str, str]],
        initial_key: str | None = None,
        *,
        font_px: int = 12,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = options
        self._current = initial_key or options[0][0]
        self._buttons: dict[str, QPushButton] = {}
        self._ink = theme.INK_PRIMARY
        self._muted = theme.INK_MUTED
        self._active_bg = theme.BG_SURFACE_ALT
        self._border = theme.BORDER_HAIRLINE
        self._font_px = font_px

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(1)

        for key, label in options:
            btn = QPushButton(label, self)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setFont(theme.make_font(size_px=font_px, weight=QFontWeightMedium(), tabular=True))
            btn.clicked.connect(lambda _=False, k=key: self.select(k, emit=True))
            self._buttons[key] = btn
            layout.addWidget(btn)

        self._refresh_styles()

    def current_key(self) -> str:
        return self._current

    def set_palette_colors(self, *, ink: str, muted: str, active_bg: str, border: str) -> None:
        self._ink = ink
        self._muted = muted
        self._active_bg = active_bg
        self._border = border
        self._refresh_styles()

    def select(self, key: str, *, emit: bool = False) -> None:
        if key not in self._buttons:
            return
        changed = key != self._current
        self._current = key
        self._refresh_styles()
        if emit and changed:
            self.changed.emit(key)

    def refresh_theme(self) -> None:
        self._ink = theme.INK_PRIMARY
        self._muted = theme.INK_MUTED
        self._active_bg = theme.BG_SURFACE_ALT
        self._border = theme.BORDER_HAIRLINE
        self._refresh_styles()

    def _refresh_styles(self) -> None:
        for key, btn in self._buttons.items():
            if key == self._current:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {self._active_bg}; color: {self._ink}; "
                    f"border: 1px solid {self._border}; border-radius: 3px; padding: 3px 8px; "
                    f"font-size: {self._font_px}px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {self._muted}; "
                    f"border: 1px solid transparent; border-radius: 3px; padding: 3px 8px; "
                    f"font-size: {self._font_px}px; }}"
                    f"QPushButton:hover {{ color: {self._ink}; }}"
                )


class AnchoredPopover(QWidget):
    """Lightweight frameless popover anchored next to a control (never harsh dialogs)."""

    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 10)

        self.card = QFrame(self)
        self.card.setObjectName("PopoverCard")
        self.card.setStyleSheet(
            f"#PopoverCard {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 5px; }}"
        )
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(14)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(30, 28, 25, 28))
        self.card.setGraphicsEffect(shadow)

        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(12, 10, 12, 10)
        self.body.setSpacing(8)
        outer.addWidget(self.card)

    def show_below(self, anchor: QWidget, align_right: bool = True) -> None:
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(0, anchor.height()))
        x = pos.x() + anchor.width() - self.width() + 8 if align_right else pos.x() - 8
        y = pos.y() - 2
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = max(avail.left() + 4, min(x, avail.right() - self.width() - 4))
            if y + self.height() > avail.bottom() - 4:
                above_pos = anchor.mapToGlobal(QPoint(0, 0))
                y = max(avail.top() + 4, above_pos.y() - self.height() + 4)
        self.move(x, y)
        self.show()

    def closeEvent(self, event) -> None:  # noqa: N802
        super().closeEvent(event)
        self.closed.emit()


def show_confirm_popover(
    anchor: QWidget,
    *,
    message: str,
    confirm_text: str,
    on_confirm: Callable[[], None],
    danger: bool = True,
    subtext: str = "",
) -> AnchoredPopover:
    pop = AnchoredPopover(anchor.window())
    pop.card.setMaximumWidth(280)

    msg = QLabel(message, pop.card)
    msg.setWordWrap(True)
    msg.setFont(theme.make_font(size_px=13, weight=QFontWeightMedium()))
    msg.setStyleSheet(f"color: {theme.INK_PRIMARY};")
    pop.body.addWidget(msg)

    if subtext:
        sub = QLabel(subtext, pop.card)
        sub.setWordWrap(True)
        sub.setFont(theme.make_font(size_px=11))
        sub.setStyleSheet(f"color: {theme.INK_MUTED};")
        pop.body.addWidget(sub)

    row = QHBoxLayout()
    row.setSpacing(6)
    row.addStretch(1)
    cancel_btn = QPushButton("Cancel", pop.card)
    cancel_btn.setProperty("variant", "ghost")
    cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel_btn.clicked.connect(pop.close)

    ok_btn = QPushButton(confirm_text, pop.card)
    ok_btn.setProperty("variant", "danger" if danger else "primary")
    ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)

    def _do_confirm() -> None:
        pop.close()
        on_confirm()

    ok_btn.clicked.connect(_do_confirm)
    row.addWidget(cancel_btn)
    row.addWidget(ok_btn)
    pop.body.addLayout(row)
    pop.show_below(anchor, align_right=True)
    return pop


def show_text_popover(
    anchor: QWidget,
    *,
    label: str,
    initial_text: str,
    confirm_text: str = "Save",
    placeholder: str = "",
    on_submit: Callable[[str], None],
    allow_empty: bool = False,
) -> AnchoredPopover:
    pop = AnchoredPopover(anchor.window())
    pop.card.setMinimumWidth(260)

    lbl = QLabel(label, pop.card)
    lbl.setFont(theme.make_font(size_px=12, weight=QFontWeightMedium()))
    lbl.setStyleSheet(f"color: {theme.INK_MUTED};")
    pop.body.addWidget(lbl)

    edit = QLineEdit(initial_text, pop.card)
    edit.setPlaceholderText(placeholder)
    edit.setFont(theme.make_font(size_px=13))
    edit.selectAll()
    pop.body.addWidget(edit)

    row = QHBoxLayout()
    row.setSpacing(6)
    row.addStretch(1)
    cancel_btn = QPushButton("Cancel", pop.card)
    cancel_btn.setProperty("variant", "ghost")
    cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel_btn.clicked.connect(pop.close)

    ok_btn = QPushButton(confirm_text, pop.card)
    ok_btn.setProperty("variant", "primary")
    ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)

    def _submit() -> None:
        text = edit.text().strip()
        if not text and not allow_empty:
            edit.setFocus()
            return
        pop.close()
        on_submit(text)

    ok_btn.clicked.connect(_submit)
    edit.returnPressed.connect(_submit)
    row.addWidget(cancel_btn)
    row.addWidget(ok_btn)
    pop.body.addLayout(row)

    pop.show_below(anchor, align_right=True)
    QTimer.singleShot(0, edit.setFocus)
    return pop


class DropOverlay(QWidget):
    """Quiet dashed paper border fading in when dragging a PDF over the window."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._reduce_motion = False
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(theme.MOTION_FAST)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_done)
        self._showing = False
        self.hide()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def set_active(self, active: bool) -> None:
        if active == self._showing:
            return
        self._showing = active
        self._anim.stop()
        if active:
            self.raise_()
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

    def _on_anim_done(self) -> None:
        if not self._showing:
            self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = QColor(24, 22, 20, 232) if theme.is_dark_mode() else QColor(245, 242, 235, 232)
        p.fillRect(self.rect(), bg)
        margin = 20
        r = QRectF(margin, margin, self.width() - margin * 2, self.height() - margin * 2)
        pen = QPen(QColor(theme.ACCENT), 1.5, Qt.PenStyle.DashLine)
        pen.setDashPattern([6, 5])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 6, 6)

        p.setPen(QColor(theme.INK_PRIMARY))
        p.setFont(theme.make_font(serif=True, size_px=20))
        p.drawText(r.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, "Drop PDF to add to library")

        p.setPen(QColor(theme.INK_MUTED))
        p.setFont(theme.make_font(size_px=12))
        p.drawText(r.adjusted(0, 34, 0, 34), Qt.AlignmentFlag.AlignCenter, "Copied safely into your local shelf")
        p.end()


class ToastStrip(QFrame):
    """Subtle transient status message shown at bottom-center."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ToastStrip")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._reduce_motion = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 7, 14, 7)
        self._label = QLabel("", self)
        self._label.setFont(theme.make_font(size_px=12))
        layout.addWidget(self._label)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(theme.MOTION_FAST)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self._on_anim_done)
        self._target = 0.0

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

        self.hide()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce

    def show_message(self, text: str, *, is_error: bool = False, duration_ms: int = 3200) -> None:
        border = theme.DANGER if is_error else theme.BORDER_STRONG
        ink = theme.DANGER if is_error else theme.INK_PRIMARY
        self.setStyleSheet(
            f"#ToastStrip {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {border}; border-radius: 4px; }}"
        )
        self._label.setStyleSheet(f"color: {ink};")
        self._label.setText(text)
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.show()

        self._hide_timer.stop()
        self._target = 1.0
        self._anim.stop()
        if self._reduce_motion:
            self._effect.setOpacity(1.0)
        else:
            self._anim.setStartValue(self._effect.opacity())
            self._anim.setEndValue(1.0)
            self._anim.start()
        self._hide_timer.start(duration_ms)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 24
        self.move(max(12, x), max(12, y))

    def _fade_out(self) -> None:
        self._target = 0.0
        self._anim.stop()
        if self._reduce_motion:
            self._effect.setOpacity(0.0)
            self.hide()
        else:
            self._anim.setStartValue(self._effect.opacity())
            self._anim.setEndValue(0.0)
            self._anim.start()

    def _on_anim_done(self) -> None:
        if self._target <= 0.01:
            self.hide()


class ImportPromptBanner(QFrame):
    """Compact inline prompt shown on PDF import (no modal dialog)."""

    confirmed = Signal(str, str, str)  # src_path, title, category
    cancelled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ImportPrompt")
        self.setStyleSheet(
            f"#ImportPrompt {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 5px; }}"
        )
        self._src_path = ""
        self._queue_info = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)

        lbl = QLabel("Add to shelf", self)
        lbl.setFont(theme.make_font(serif=True, size_px=14, weight=QFontWeightMedium()))
        lbl.setStyleSheet(f"color: {theme.INK_PRIMARY};")
        top.addWidget(lbl)

        self._queue_lbl = QLabel("", self)
        self._queue_lbl.setFont(theme.make_font(size_px=11, tabular=True))
        self._queue_lbl.setStyleSheet(f"color: {theme.INK_SUBTLE};")
        top.addWidget(self._queue_lbl)

        top.addStretch(1)

        self._type_switch = QuietSegmentedSwitch(
            [("book", "Book"), ("module", "Module")],
            initial_key="book",
            font_px=12,
            parent=self,
        )
        top.addWidget(self._type_switch)
        outer.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)

        self._title_edit = QLineEdit(self)
        self._title_edit.setFont(theme.make_font(size_px=13))
        self._title_edit.setPlaceholderText("Display title")
        self._title_edit.returnPressed.connect(self._on_confirm)
        row.addWidget(self._title_edit, 1)

        self._cancel_btn = QPushButton("Cancel", self)
        self._cancel_btn.setProperty("variant", "ghost")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.clicked.connect(self.cancelled.emit)
        row.addWidget(self._cancel_btn)

        self._add_btn = QPushButton("Add", self)
        self._add_btn.setProperty("variant", "primary")
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.clicked.connect(self._on_confirm)
        row.addWidget(self._add_btn)
        outer.addLayout(row)

        self._error_lbl = QLabel("", self)
        self._error_lbl.setFont(theme.make_font(size_px=11))
        self._error_lbl.setStyleSheet(f"color: {theme.DANGER};")
        self._error_lbl.hide()
        outer.addWidget(self._error_lbl)

        self.hide()

    def refresh_theme(self) -> None:
        self.setStyleSheet(
            f"#ImportPrompt {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_STRONG}; border-radius: 5px; }}"
        )
        self._type_switch.refresh_theme()
        self._queue_lbl.setStyleSheet(f"color: {theme.INK_SUBTLE};")
        self._error_lbl.setStyleSheet(f"color: {theme.DANGER};")

    def load_file(self, src_path: str, suggested_title: str, queue_label: str = "") -> None:
        self._src_path = src_path
        self._queue_lbl.setText(queue_label)
        self._queue_lbl.setVisible(bool(queue_label))
        self._title_edit.setText(suggested_title)
        self._type_switch.select("book", emit=False)
        self._error_lbl.hide()
        self.set_busy(False)
        self.show()
        self._title_edit.selectAll()
        QTimer.singleShot(0, self._title_edit.setFocus)

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        self._error_lbl.setText(message)
        self._error_lbl.show()

    def set_busy(self, busy: bool) -> None:
        self._add_btn.setEnabled(not busy)
        self._cancel_btn.setEnabled(not busy)
        self._title_edit.setEnabled(not busy)
        self._add_btn.setText("Adding..." if busy else "Add")

    def _on_confirm(self) -> None:
        title = self._title_edit.text().strip()
        if not title:
            self._title_edit.setFocus()
            return
        self.set_busy(True)
        self.confirmed.emit(self._src_path, title, self._type_switch.current_key())
