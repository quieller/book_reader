from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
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
import theme
from widgets.activity_heatmap import ReadingLogSection
from widgets.common import (
    AnchoredPopover,
    HairlineRule,
    ImportPromptBanner,
    SlidingTabBar,
    show_confirm_popover,
)
from widgets.cover_card import ContinueReadingStrip, CoverCard


class _QuietEmptyDropZone(QWidget):
    """Calm empty state with one quiet line and subtle dashed drop zone."""

    browse_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(210)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hovered = False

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
            self.browse_clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        bg = QColor("#211E1B" if self._hovered else "#1B1917") if theme.is_dark_mode() else (
            QColor("#FBF9F4") if self._hovered else QColor(253, 252, 249, 130)
        )
        p.setBrush(bg)
        pen = QPen(QColor(theme.BORDER_STRONG if self._hovered else theme.BORDER_HAIRLINE), 1.0, Qt.PenStyle.DashLine)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.drawRoundedRect(r, 5, 5)

        p.setPen(QColor(theme.INK_PRIMARY))
        p.setFont(theme.make_font(serif=True, size_px=16))
        p.drawText(r.adjusted(0, -14, 0, -14), Qt.AlignmentFlag.AlignCenter, "Drop a PDF here to begin your shelf")

        p.setPen(QColor(theme.INK_MUTED))
        p.setFont(theme.make_font(size_px=12))
        p.drawText(
            r.adjusted(0, 18, 0, 18),
            Qt.AlignmentFlag.AlignCenter,
            "or click to choose a file from disk",
        )
        p.end()


class _ResponsiveShelfGrid(QWidget):
    """Places CoverCard widgets cleanly across responsive horizontal rows."""

    H_GAP = 26
    V_GAP = 24

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: list[CoverCard] = []
        self._active_anims: list[QPropertyAnimation] = []
        self.setMinimumHeight(120)

    def set_cards(self, cards: list[CoverCard], *, animate_stagger: bool = False) -> None:
        for anim in self._active_anims:
            anim.stop()
        self._active_anims.clear()

        for old in self._cards:
            old.hide()
            old.deleteLater()
        self._cards = cards

        for card in self._cards:
            card.setParent(self)
            card.show()

        self.relayout()

        if animate_stagger and self._cards:
            # Subtle staggered fade-in capped <= 350ms total
            total_budget = 340
            per_card_dur = 180
            max_delay = max(0, total_budget - per_card_dur)
            count = len(self._cards)
            for idx, card in enumerate(self._cards):
                eff = QGraphicsOpacityEffect(card)
                eff.setOpacity(0.0)
                card.setGraphicsEffect(eff)
                delay = 0 if count <= 1 else int((min(idx, 12) / min(count - 1, 12)) * max_delay)
                anim = QPropertyAnimation(eff, b"opacity", self)
                anim.setDuration(per_card_dur)
                anim.setStartValue(0.0)
                anim.setEndValue(1.0)
                anim.setEasingCurve(QEasingCurve.Type.OutCubic)

                def _clear_effect(c: CoverCard = card) -> None:
                    # Detach effect after animation so hover lifts stay razor sharp
                    if c is not None:
                        c.setGraphicsEffect(None)

                anim.finished.connect(_clear_effect)
                self._active_anims.append(anim)
                if delay > 0:
                    QTimer.singleShot(delay, anim.start)
                else:
                    anim.start()

    def cards(self) -> list[CoverCard]:
        return self._cards

    def relayout(self) -> None:
        avail_w = max(CoverCard.CARD_WIDTH, self.width())
        step_x = CoverCard.CARD_WIDTH + self.H_GAP
        cols = max(1, (avail_w + self.H_GAP) // step_x)
        if not self._cards:
            self.setFixedHeight(0)
            return
        rows = (len(self._cards) + cols - 1) // cols
        for idx, card in enumerate(self._cards):
            r = idx // cols
            c = idx % cols
            x = c * step_x
            y = r * (CoverCard.CARD_HEIGHT + self.V_GAP)
            card.move(x, y)
        total_h = rows * CoverCard.CARD_HEIGHT + (rows - 1) * self.V_GAP
        self.setFixedHeight(total_h)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.relayout()


class _ChevronComboBox(QComboBox):
    """Quiet borderless QComboBox with a crisp inline SVG chevron."""

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pm = theme.svg_pixmap("chevron_down", theme.INK_MUTED, 12, self.devicePixelRatioF())
        x = self.width() - 16
        y = (self.height() - 12) // 2
        p.drawPixmap(QRectF(x, y, 12, 12), pm, QRectF(0, 0, pm.width(), pm.height()))
        p.end()


class LibraryView(QWidget):
    """Home Library / Shelf View + calm Reading Log below a 1px hairline rule."""

    open_document = Signal(int)
    import_files_requested = Signal(list)  # list[str] paths
    import_confirmed = Signal(str, str, str)  # src_path, title, category
    rename_requested = Signal(int, str)
    switch_type_requested = Signal(int, str)
    reset_progress_requested = Signal(int)
    delete_requested = Signal(int)
    reduce_motion_changed = Signal(bool)
    dark_mode_changed = Signal(bool)
    reset_log_requested = Signal()

    def __init__(self, database: db.Database, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = database
        self._reduce_motion = self._db.get_bool_setting("reduce_motion", False)
        self._initial_load = True

        self._saved_tab = self._db.get_setting("last_tab", "all")
        if self._saved_tab not in ("all", "book", "module"):
            self._saved_tab = "all"
        self._saved_sort = self._db.get_setting("last_sort", "recent")
        if self._saved_sort not in ("recent", "title", "progress", "added"):
            self._saved_sort = "recent"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(f"QScrollArea {{ background: {theme.BG_SHELF}; border: none; }}")
        outer.addWidget(self._scroll)

        self._canvas = QWidget()
        self._canvas.setObjectName("ShelfCanvas")
        self._canvas.setStyleSheet(f"#ShelfCanvas {{ background: {theme.BG_SHELF}; }}")
        self._scroll.setWidget(self._canvas)
        canvas = self._canvas

        center_row = QHBoxLayout(canvas)
        center_row.setContentsMargins(28, 22, 28, 36)
        center_row.setSpacing(0)
        center_row.addStretch(1)

        self._container = QWidget(canvas)
        self._container.setMaximumWidth(theme.SHELF_MAX_WIDTH)
        self._container.setMinimumWidth(340)
        self._container.setSizePolicy(
            self._container.sizePolicy().horizontalPolicy().Expanding,
            self._container.sizePolicy().verticalPolicy().Preferred,
        )
        center_row.addWidget(self._container, 100)
        center_row.addStretch(1)

        col = QVBoxLayout(self._container)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(18)

        # 1. Minimal header row
        header = QHBoxLayout()
        header.setSpacing(10)

        self._app_mark = QLabel("Folio", self._container)
        self._app_mark.setFont(theme.make_font(serif=True, size_px=24, weight=QFont.Weight.Medium, letter_spacing=-0.3))
        self._app_mark.setStyleSheet(f"color: {theme.INK_PRIMARY};")
        header.addWidget(self._app_mark)

        header.addStretch(1)

        self._add_btn = QPushButton("Add PDF", self._container)
        self._add_btn.setProperty("variant", "outline")
        self._add_btn.setIcon(theme.svg_icon("plus", theme.INK_PRIMARY, 14))
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.setFont(theme.make_font(size_px=12, weight=QFont.Weight.Medium))
        self._add_btn.clicked.connect(self._browse_pdfs)
        header.addWidget(self._add_btn)

        self._theme_btn = QPushButton(self._container)
        self._theme_btn.setProperty("variant", "icon")
        self._theme_btn.setFixedSize(30, 30)
        self._theme_btn.setIcon(
            theme.svg_icon("sun" if theme.is_dark_mode() else "moon", theme.INK_MUTED, 15)
        )
        self._theme_btn.setToolTip("Toggle dark mode")
        self._theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_btn.clicked.connect(self._toggle_dark_mode)
        header.addWidget(self._theme_btn)

        self._settings_btn = QPushButton(self._container)
        self._settings_btn.setProperty("variant", "icon")
        self._settings_btn.setFixedSize(30, 30)
        self._settings_btn.setIcon(theme.svg_icon("settings", theme.INK_MUTED, 15))
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._open_settings_popover)
        header.addWidget(self._settings_btn)

        col.addLayout(header)

        # 2. Inline import prompt (shown only when adding PDFs)
        self.import_banner = ImportPromptBanner(self._container)
        self.import_banner.confirmed.connect(self.import_confirmed.emit)
        col.addWidget(self.import_banner)

        # 3. Quiet "Continue Reading" strip (shown once at least one PDF has been opened)
        self._continue_strip = ContinueReadingStrip(self._container)
        self._continue_strip.set_reduce_motion(self._reduce_motion)
        self._continue_strip.resume_requested.connect(self.open_document.emit)
        col.addWidget(self._continue_strip)

        # 4. Tabs + search + sort bar with hairline rule beneath
        controls_wrap = QVBoxLayout()
        controls_wrap.setSpacing(0)

        bar = QHBoxLayout()
        bar.setSpacing(14)

        self._tabs = SlidingTabBar(
            [("all", "All"), ("book", "Books"), ("module", "Modules")],
            initial_key=self._saved_tab,
            parent=self._container,
        )
        self._tabs.set_reduce_motion(self._reduce_motion)
        self._tabs.tab_changed.connect(self._on_tab_changed)
        bar.addWidget(self._tabs)

        bar.addStretch(1)

        self._search_edit = QLineEdit(self._container)
        self._search_edit.setPlaceholderText("Filter titles…")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setFixedWidth(190)
        self._search_edit.setFont(theme.make_font(size_px=12))
        self._search_edit.addAction(
            theme.svg_icon("search", theme.INK_SUBTLE, 13),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self._search_edit.textChanged.connect(lambda _t: self.refresh_shelf(animate=False))
        bar.addWidget(self._search_edit)

        self._sort_combo = _ChevronComboBox(self._container)
        self._sort_combo.setFont(theme.make_font(size_px=12))
        self._sort_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sort_options = [
            ("recent", "Recently Read"),
            ("title", "Title"),
            ("progress", "Progress"),
            ("added", "Added"),
        ]
        for key, label in self._sort_options:
            self._sort_combo.addItem(label, key)
        idx = next((i for i, (k, _) in enumerate(self._sort_options) if k == self._saved_sort), 0)
        self._sort_combo.setCurrentIndex(idx)
        self._sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        bar.addWidget(self._sort_combo)

        controls_wrap.addLayout(bar)
        controls_wrap.addWidget(HairlineRule(theme.BORDER_HAIRLINE, "h", self._container))
        col.addLayout(controls_wrap)

        # 5. Shelf grid / calm empty states
        self._grid = _ResponsiveShelfGrid(self._container)
        col.addWidget(self._grid)

        self._empty_drop = _QuietEmptyDropZone(self._container)
        self._empty_drop.browse_clicked.connect(self._browse_pdfs)
        self._empty_drop.hide()
        col.addWidget(self._empty_drop)

        self._no_match_lbl = QLabel("No items match this filter.", self._container)
        self._no_match_lbl.setFont(theme.make_font(serif=True, size_px=15, italic=True))
        self._no_match_lbl.setStyleSheet(f"color: {theme.INK_MUTED}; padding: 36px 0;")
        self._no_match_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._no_match_lbl.hide()
        col.addWidget(self._no_match_lbl)

        # 6. Hairline divider + calm Reading Log section
        col.addSpacing(8)
        col.addWidget(HairlineRule(theme.BORDER_HAIRLINE, "h", self._container))

        self.reading_log = ReadingLogSection(self._db, self._container)
        self.reading_log.set_reduce_motion(self._reduce_motion)
        col.addWidget(self.reading_log)

        col.addStretch(1)

        self.refresh_all(animate=True)

    def _toggle_dark_mode(self) -> None:
        self.dark_mode_changed.emit(not theme.is_dark_mode())

    def refresh_theme(self) -> None:
        self._scroll.setStyleSheet(f"QScrollArea {{ background: {theme.BG_SHELF}; border: none; }}")
        self._canvas.setStyleSheet(f"#ShelfCanvas {{ background: {theme.BG_SHELF}; }}")
        self._app_mark.setStyleSheet(f"color: {theme.INK_PRIMARY};")
        self._add_btn.setIcon(theme.svg_icon("plus", theme.INK_PRIMARY, 14))
        self._theme_btn.setIcon(
            theme.svg_icon("sun" if theme.is_dark_mode() else "moon", theme.INK_MUTED, 15)
        )
        self._settings_btn.setIcon(theme.svg_icon("settings", theme.INK_MUTED, 15))
        self._tabs.refresh_theme()
        self.import_banner.refresh_theme()
        self._continue_strip.refresh_theme()
        self._no_match_lbl.setStyleSheet(f"color: {theme.INK_MUTED}; padding: 36px 0;")
        self._empty_drop.update()
        self.reading_log.refresh_theme()
        for card in self._grid.cards():
            card.refresh_theme()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._tabs.set_reduce_motion(reduce)
        self._continue_strip.set_reduce_motion(reduce)
        self.reading_log.set_reduce_motion(reduce)
        for card in self._grid.cards():
            card.set_reduce_motion(reduce)

    def refresh_all(self, *, animate: bool = False) -> None:
        self.refresh_continue_strip()
        self.refresh_shelf(animate=animate and self._initial_load)
        self._initial_load = False
        self.reading_log.refresh(animate=animate)

    def refresh_continue_strip(self) -> None:
        recent = self._db.get_most_recent_opened()
        self._continue_strip.update_doc(recent)

    def refresh_shelf(self, *, animate: bool = False) -> None:
        total_docs = len(self._db.list_documents(category="all"))
        docs = self._db.list_documents(
            category=self._tabs.current_key(),
            search=self._search_edit.text(),
            sort_by=self._sort_combo.currentData() or "recent",
        )

        if total_docs == 0:
            self._grid.set_cards([])
            self._grid.hide()
            self._no_match_lbl.hide()
            self._empty_drop.show()
            return

        self._empty_drop.hide()
        if not docs:
            self._grid.set_cards([])
            self._grid.hide()
            self._no_match_lbl.show()
            return

        self._no_match_lbl.hide()
        self._grid.show()

        cards: list[CoverCard] = []
        for doc in docs:
            card = CoverCard(doc, reduce_motion=self._reduce_motion, parent=self._grid)
            card.open_requested.connect(self.open_document.emit)
            card.rename_requested.connect(self.rename_requested.emit)
            card.switch_type_requested.connect(self.switch_type_requested.emit)
            card.reset_progress_requested.connect(self.reset_progress_requested.emit)
            card.delete_requested.connect(self.delete_requested.emit)
            cards.append(card)
        self._grid.set_cards(cards, animate_stagger=animate and not self._reduce_motion)

    def clear_heatmap_pin(self) -> bool:
        return self.reading_log.clear_pinned_day()

    def _on_tab_changed(self, key: str) -> None:
        self._db.set_setting("last_tab", key)
        self.refresh_shelf(animate=False)

    def _on_sort_changed(self, _idx: int) -> None:
        key = self._sort_combo.currentData() or "recent"
        self._db.set_setting("last_sort", key)
        self.refresh_shelf(animate=False)

    def _browse_pdfs(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Add PDFs to Folio",
            "",
            "PDF Documents (*.pdf)",
        )
        if files:
            self.import_files_requested.emit(files)

    def _open_settings_popover(self) -> None:
        pop = AnchoredPopover(self.window())
        pop.card.setMinimumWidth(240)

        title = QLabel("Preferences", pop.card)
        title.setFont(theme.make_font(serif=True, size_px=14, weight=QFont.Weight.Medium))
        title.setStyleSheet(f"color: {theme.INK_PRIMARY};")
        pop.body.addWidget(title)

        rm_check = QCheckBox("Reduce motion", pop.card)
        rm_check.setChecked(self._reduce_motion)
        rm_check.setCursor(Qt.CursorShape.PointingHandCursor)
        rm_check.setFont(theme.make_font(size_px=12))
        rm_check.setStyleSheet(
            f"QCheckBox {{ color: {theme.INK_PRIMARY}; spacing: 8px; padding: 2px 0; }}"
            f"QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {theme.BORDER_STRONG}; "
            f"border-radius: 3px; background: {theme.BG_SURFACE}; }}"
            f"QCheckBox::indicator:checked {{ background: {theme.ACCENT}; border-color: {theme.ACCENT}; }}"
        )

        def _on_rm(checked: bool) -> None:
            self._db.set_setting("reduce_motion", "1" if checked else "0")
            self.set_reduce_motion(checked)
            self.reduce_motion_changed.emit(checked)

        rm_check.toggled.connect(_on_rm)
        pop.body.addWidget(rm_check)

        pop.body.addWidget(HairlineRule(theme.BORDER_HAIRLINE, "h", pop.card))

        log_lbl = QLabel("Reading log", pop.card)
        log_lbl.setFont(theme.make_font(size_px=11, weight=QFont.Weight.Medium))
        log_lbl.setStyleSheet(f"color: {theme.INK_SUBTLE};")
        pop.body.addWidget(log_lbl)

        reset_log_btn = QPushButton("Reset log history…", pop.card)
        reset_log_btn.setProperty("variant", "ghost")
        reset_log_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_log_btn.setStyleSheet(
            f"QPushButton {{ color: {theme.DANGER}; text-align: left; padding: 4px 6px; border-radius: 3px; }}"
            f"QPushButton:hover {{ background: {theme.BG_SURFACE_ALT}; }}"
        )

        def _ask_reset_log() -> None:
            pop.close()
            show_confirm_popover(
                self._settings_btn,
                message="Clear all Reading Log history?",
                subtext="Removes daily squares and page counts. Your PDFs and book progress stay intact.",
                confirm_text="Reset log",
                danger=True,
                on_confirm=self.reset_log_requested.emit,
            )

        reset_log_btn.clicked.connect(_ask_reset_log)
        pop.body.addWidget(reset_log_btn)

        pop.show_below(self._settings_btn, align_right=True)
